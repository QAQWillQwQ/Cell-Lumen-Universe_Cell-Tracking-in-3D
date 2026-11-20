#include "PipelineQuality.hpp"
#include "PythonJson.hpp"
#include <CommonCrypto/CommonDigest.h>
#include <array>
#include <cerrno>
#include <fstream>
#include <iomanip>
#include <limits>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <system_error>
#include <zlib.h>

namespace celluniverse::pipeline {
namespace {
using namespace assignment;
using Location = std::vector<std::pair<bool, std::string>>;
const std::set<std::string> fatal{"resource_limit", "fit_failed", "invalid_input", "failed", "cancelled", "incomplete"};
const std::set<std::string> warning{"flat_image", "insufficient_blocks", "outside_image"};
const std::vector<std::string> counts{"attempted_model_results", "completed_model_results", "logically_rejected_comparisons", "logically_unneeded_model_results", "cached_model_results", "cached_logically_rejected_comparisons", "cached_logically_unneeded_model_results"};

class Input {
public:
    explicit Input(const Path& path) : compressed_(path.extension() == ".gz") {
        checkMount(path);
        if (compressed_) { gzip_ = gzopen(path.c_str(), "rb"); if (!gzip_) throw std::system_error(errno, std::generic_category(), "Could not open gzip evidence"); }
        else { plain_.open(path, std::ios::binary); if (!plain_) throw std::system_error(errno, std::generic_category(), "Could not open JSON evidence"); }
    }
    ~Input() { if (gzip_) gzclose(gzip_); }
    int peek() { if (offset_ == size_ && !fill()) return -1; return static_cast<unsigned char>(buffer_[offset_]); }
    int get() { const int c = peek(); if (c >= 0) ++offset_; return c; }
private:
    bool fill() {
        offset_ = 0;
        if (compressed_) {
            const int n = gzread(gzip_, buffer_.data(), static_cast<unsigned>(buffer_.size()));
            int code = Z_OK; const char* message = gzerror(gzip_, &code);
            if (n < 0 || (code != Z_OK && code != Z_STREAM_END)) throw std::runtime_error(std::string("Incomplete gzip evidence: ") + message);
            size_ = static_cast<std::size_t>(n);
        } else {
            plain_.read(buffer_.data(), buffer_.size());
            size_ = static_cast<std::size_t>(plain_.gcount());
            if (plain_.bad() || (plain_.fail() && !plain_.eof())) throw std::runtime_error("Could not read complete JSON evidence");
        }
        return size_ != 0;
    }
    bool compressed_; gzFile gzip_ = nullptr; std::ifstream plain_;
    std::array<char, 65536> buffer_{}; std::size_t offset_ = 0, size_ = 0;
};
using Event = std::function<void(const Location&, const std::string&, const std::string&)>;
class Events {
public:
    Events(Input& input, EvidenceLimits limits, Event emit) : input_(input), limits_(limits), emit_(std::move(emit)) {}
    void run() { Location location; value(location); spaces(); if (input_.peek() >= 0) throw std::invalid_argument("Trailing JSON evidence content"); }
private:
    void spaces() { for (;;) { int c = input_.peek(); if (c != ' ' && c != '\t' && c != '\n' && c != '\r') return; input_.get(); } }
    void expected(int c) { if (input_.get() != c) throw std::invalid_argument("Malformed or truncated JSON evidence"); }
    void append(std::string& token, int c) {
        if (c < 0) throw std::invalid_argument("Truncated JSON evidence token");
        if (token.size() == limits_.tokenBytes) throw std::length_error("Evidence token exceeds explicit memory budget");
        token.push_back(static_cast<char>(c));
    }
    std::string string() {
        std::string raw; expected('"'); append(raw, '"');
        for (;;) {
            const int c = input_.get(); append(raw, c);
            if (c == '"') break;
            if (c < 32) throw std::invalid_argument("Invalid JSON string control byte");
            if (c == '\\') append(raw, input_.get());
        }
        return parseJson(raw).as<std::string>();
    }
    std::string number() {
        std::string token;
        const auto take = [&] { append(token, input_.get()); };
        if (input_.peek() == '-') take();
        int c = input_.peek();
        if (c == '0') take();
        else if (c >= '1' && c <= '9') { do { take(); c = input_.peek(); } while (c >= '0' && c <= '9'); }
        else throw std::invalid_argument("Invalid JSON number");
        if (input_.peek() == '.') {
            take(); c = input_.peek(); if (c < '0' || c > '9') throw std::invalid_argument("Invalid JSON fraction");
            do { take(); c = input_.peek(); } while (c >= '0' && c <= '9');
        }
        c = input_.peek();
        if (c == 'e' || c == 'E') {
            take(); c = input_.peek(); if (c == '+' || c == '-') take();
            c = input_.peek(); if (c < '0' || c > '9') throw std::invalid_argument("Invalid JSON exponent");
            do { take(); c = input_.peek(); } while (c >= '0' && c <= '9');
        }
        return token;
    }
    void value(Location& path) {
        if (path.size() > limits_.depth) throw std::length_error("Evidence nesting exceeds explicit depth budget");
        spaces(); const int c = input_.peek();
        if (c == '{') {
            input_.get(); emit_(path, "start_map", ""); spaces();
            if (input_.peek() != '}') for (;;) {
                if (input_.peek() != '"') throw std::invalid_argument("Invalid JSON object key");
                const auto key = string(); spaces(); expected(':');
                path.emplace_back(false, key); value(path); path.pop_back(); spaces();
                if (input_.peek() == '}') break;
                expected(','); spaces();
            }
            expected('}'); emit_(path, "end_map", "");
        } else if (c == '[') {
            input_.get(); emit_(path, "start_array", ""); spaces();
            std::size_t index = 0;
            if (input_.peek() != ']') for (;;) {
                path.emplace_back(true, std::to_string(index++)); value(path); path.pop_back(); spaces();
                if (input_.peek() == ']') break;
                expected(','); spaces();
            }
            expected(']'); emit_(path, "end_array", "");
        } else if (c == '"') emit_(path, "string", string());
        else if (c == '-' || (c >= '0' && c <= '9')) emit_(path, "number", number());
        else if (c == 't' || c == 'f' || c == 'n') {
            const std::string literal = c == 't' ? "true" : (c == 'f' ? "false" : "null");
            for (char part : literal) expected(part);
            emit_(path, "literal", literal);
        } else throw std::invalid_argument("Invalid JSON evidence value");
    }
    Input& input_; EvidenceLimits limits_; Event emit_;
};
Location parent(Location path) { path.pop_back(); return path; }
Location key(Location path, const std::string& item) { path.emplace_back(false, item); return path; }
bool last(const Location& location, const std::string& name) { return !location.empty() && !location.back().first && location.back().second == name; }
std::string field(const Location& path) { std::string result; for (const auto& item : path) { if (!result.empty()) result += '/'; result += item.second; } return result; }
YAML::Node record(const Path& path, const Location& location, const std::string& status) {
    YAML::Node row; row["file"] = text(path.string()); row["field"] = text(field(location)); row["status"] = text(status); return row;
}
bool contains(const std::set<std::string>& set, const std::string& value) { return set.count(value) != 0; }
std::string decompressedSha(const Path& path) {
    Input input(path); CC_SHA256_CTX context; CC_SHA256_Init(&context);
    std::array<unsigned char, 65536> buffer{}; std::size_t n = 0;
    for (;;) { const int c = input.get(); if (c < 0) break; buffer[n++] = static_cast<unsigned char>(c);
        if (n == buffer.size()) { CC_SHA256_Update(&context, buffer.data(), static_cast<CC_LONG>(n)); n = 0; } }
    if (n) CC_SHA256_Update(&context, buffer.data(), static_cast<CC_LONG>(n));
    unsigned char digest[CC_SHA256_DIGEST_LENGTH]; CC_SHA256_Final(digest, &context);
    std::ostringstream out; out << std::hex << std::setfill('0');
    for (unsigned char c : digest) out << std::setw(2) << static_cast<unsigned>(c);
    return out.str();
}
Path safeRelative(const std::string& value) {
    Path path(value); if (path.is_absolute()) throw std::invalid_argument("Unsafe stage ledger path");
    for (const auto& part : path) if (part == "..") throw std::invalid_argument("Unsafe stage ledger path");
    return path;
}
}

YAML::Node scanStatuses(const Path& path, EvidenceLimits limits) {
    YAML::Node result; result["execution_failures"] = YAML::Node(YAML::NodeType::Sequence);
    result["evidence_warnings"] = YAML::Node(YAML::NodeType::Sequence);
    std::set<Location> reused; std::vector<Location> rejected, unneeded;
    std::map<Location, std::string> models, statuses;
    std::map<Location, std::map<std::string, std::string>> modelFields;
    std::map<Location, std::vector<Location>> modelGroups;
    std::vector<Location> modelOrder;
    std::size_t retained = 0, metadata = 0;
    const auto reserveMetadata = [&](const Location& location, const std::string& value) {
        if (retained >= limits.records) throw std::length_error("Evidence status record count exceeds explicit budget");
        // Charge conservatively for duplicated map keys, path strings, tree
        // nodes and emitted YAML diagnostics. This allowance is separate from
        // the current token, decoder and caller-owned report.
        std::size_t bytes = 2048;
        const auto add = [&](std::size_t size) {
            if (size > (std::numeric_limits<std::size_t>::max() - bytes) / 8)
                throw std::length_error("Evidence metadata size overflows");
            bytes += size * 8;
        };
        add(value.size()); for (const auto& item : location) add(item.second.size() + 64);
        if (metadata > limits.metadataBytes || bytes > limits.metadataBytes - metadata)
            throw std::length_error("Evidence metadata exceeds explicit memory allowance");
        ++retained; metadata += bytes;
    };
    Input input(path);
    Events events(input, limits, [&](const Location& location, const std::string& event, const std::string& value) {
        if ((last(location, "evidence_reused") && event == "literal" && value == "true") ||
                (event == "start_map" && location.size() >= 2 && (last(parent(location), "omitted_models") || last(parent(location), "model_reports"))) ||
                (!location.empty() && modelFields.count(parent(location)) && (last(location, "background") || last(location, "template"))) ||
                (last(location, "status") && (event == "string" || event == "number" || event == "literal")))
            reserveMetadata(location, value);
        if (last(location, "evidence_reused") && event == "literal" && value == "true") reused.insert(parent(location));
        if (event == "start_map" && location.size() >= 2 && last(parent(location), "omitted_models")) unneeded.push_back(location);
        if (event == "start_map" && location.size() >= 2 && last(parent(location), "model_reports")) {
            if (!models.count(location)) modelOrder.push_back(location);
            models[location] = ""; modelFields[location] = {}; modelGroups[parent(location)].push_back(location);
        }
        if (!location.empty() && modelFields.count(parent(location)) && (last(location, "background") || last(location, "template")))
            modelFields[parent(location)][location.back().second] = value;
        if (last(location, "status") && (event == "string" || event == "number" || event == "literal")) {
            statuses[parent(location)] = value;
            if (value == "ruled_out") rejected.push_back(parent(location));
            if (contains(fatal, value)) result["execution_failures"].push_back(record(path, location, value));
            if (contains(warning, value)) result["evidence_warnings"].push_back(record(path, location, value));
            if (models.count(parent(location))) models[parent(location)] = value;
        }
    });
    events.run();
    const auto cached = [&](const Location& path) {
        Location prefix;
        if (reused.count(prefix)) return true;
        for (const auto& part : path) { prefix.push_back(part); if (reused.count(prefix)) return true; }
        return false;
    };
    for (const auto& location : modelOrder) {
        const auto& status = models.at(location);
        if (!contains(fatal, status) && !contains(warning, status) && status != "scored") {
            auto failure = record(path, location, "unknown_model_status");
            failure["recorded_status"] = status.empty() ? YAML::Node(YAML::NodeType::Null) : text(status);
            result["execution_failures"].push_back(failure);
        }
    }
    std::set<std::pair<std::string, std::string>> declared;
    for (const char* b : {"constant", "affine", "quadratic"}) for (const char* t : {"mask", "smooth"}) declared.emplace(b, t);
    for (const auto& prefix : reused) {
        const auto evidencePath = key(prefix, "image_evidence");
        const auto found = statuses.find(evidencePath); const auto status = found == statuses.end() ? "" : found->second;
        if (!contains(fatal, status) && !contains(warning, status) && status != "selected" && status != "needs_review" && status != "ruled_out")
            result["execution_failures"].push_back(record(path, evidencePath, "missing_or_unknown_cached_evidence"));
        if (status == "selected" || status == "needs_review") {
            const auto& rows = modelGroups[key(evidencePath, "model_reports")];
            std::set<std::pair<std::string, std::string>> signatures; bool scored = true;
            for (const auto& row : rows) { signatures.emplace(modelFields[row]["background"], modelFields[row]["template"]); scored = scored && models[row] == "scored"; }
            if (rows.size() != 6 || signatures != declared || !scored)
                result["execution_failures"].push_back(record(path, evidencePath, "incomplete_cached_six_model_evidence"));
        }
    }
    for (const auto& name : counts) result[name] = 0;
    const auto increment = [&](const std::string& name) { result[name] = result[name].as<unsigned long long>() + 1; };
    for (const auto& item : models) {
        if (cached(item.first)) increment("cached_model_results");
        else { increment("attempted_model_results"); if (item.second == "scored") increment("completed_model_results"); }
    }
    for (const auto& p : rejected) increment(cached(p) ? "cached_logically_rejected_comparisons" : "logically_rejected_comparisons");
    for (const auto& p : unneeded) increment(cached(p) ? "cached_logically_unneeded_model_results" : "logically_unneeded_model_results");
    return result;
}

YAML::Node stageQualityGate(const Path& folder, const IOOptions& options, EvidenceLimits limits) {
    const auto sealPath = folder / "prediction_seal.json";
    const auto sealed = readJson(sealPath, options);
    if (sealed["status"].as<std::string>() != "complete") throw std::invalid_argument("Incomplete downstream seal");
    YAML::Node files(YAML::NodeType::Map); files["lineage.json"] = immutableCopy(sealed["lineage_sha256"]);
    if (sealed["stage_hashes"].IsDefined()) {
        if (!sealed["stage_hashes"].IsMap()) throw std::invalid_argument("Invalid stage hash ledger");
        const auto stamp = sealed["stamp"]; const auto schema = stamp.IsMap() ? stamp["schema"].as<std::string>("") : "";
        const auto storeRoot = schema == "hayes_temporal_runtime_v1" ? folder : folder / "stages";
        std::set<std::string> recorded, actual;
        for (const auto& item : sealed["stage_hashes"]) {
            const auto relative = (storeRoot / safeRelative(item.first.as<std::string>())).lexically_relative(folder).generic_string();
            files[relative] = immutableCopy(item.second); recorded.insert(relative);
        }
        if (std::filesystem::exists(storeRoot)) for (const auto& entry : std::filesystem::recursive_directory_iterator(storeRoot)) {
            if (!entry.is_regular_file() || entry.path().extension() != ".json") continue;
            bool metadata = false; for (const auto& part : entry.path().lexically_relative(storeRoot)) if (part.string().rfind("._", 0) == 0) metadata = true;
            if (!metadata) actual.insert(entry.path().lexically_relative(folder).generic_string());
        }
        if (storeRoot == folder) for (const char* name : {"lineage.json", "prediction_seal.json", "quality_gate.json"}) actual.erase(name);
        if (actual != recorded) throw std::invalid_argument("Downstream stage ledger does not cover its complete record set");
    } else if (sealed["evidence_sha256"].IsDefined() && sealed["evidence_decompressed_sha256"].IsDefined()) {
        files["ownership_evidence.json.gz"] = immutableCopy(sealed["evidence_sha256"]);
        if (decompressedSha(folder / "ownership_evidence.json.gz") != sealed["evidence_decompressed_sha256"].as<std::string>())
            throw std::invalid_argument("Decompressed downstream evidence changed");
    } else throw std::invalid_argument("Downstream seal lacks a supported complete evidence ledger");
    YAML::Node report; report["stage"] = text(folder.filename().string()); report["seal_sha256"] = text(shaFile(sealPath, options)); report["files"] = immutableCopy(files);
    report["execution_failures"] = YAML::Node(YAML::NodeType::Sequence); report["evidence_warnings"] = YAML::Node(YAML::NodeType::Sequence);
    for (const auto& name : counts) report[name] = 0;
    report["status_scan"] = "Streaming JSON tokens; trace JSONL and perturbation payloads are not scanned";
    for (const auto& item : files) {
        const auto path = folder / item.first.as<std::string>(); const auto expected = item.second.as<std::string>();
        if (shaFile(path, options) != expected) throw std::invalid_argument("Sealed downstream evidence changed: " + path.string());
        const auto scan = scanStatuses(path, limits);
        for (const char* key : {"execution_failures", "evidence_warnings"}) for (const auto& row : scan[key]) report[key].push_back(immutableCopy(row));
        for (const auto& key : counts) report[key] = report[key].as<unsigned long long>() + scan[key].as<unsigned long long>();
        if (shaFile(path, options) != expected) throw std::invalid_argument("Downstream evidence changed during validation");
    }
    const bool complete = report["execution_failures"].size() == 0;
    report["algorithm_execution_complete"] = complete; report["all_requested_comparisons_scored"] = complete && report["evidence_warnings"].size() == 0; report["accuracy_verified"] = false;
    writeJson(folder / "quality_gate.json", report, options);
    if (!complete) throw std::runtime_error("Incomplete downstream computation; final export blocked: " + folder.string());
    return report;
}

YAML::Node pipelineQualityReport(const Path& location, const YAML::Node& baseline, const std::vector<std::string>& stages, const IOOptions& options) {
    YAML::Node reports; reports["baseline"] = immutableCopy(baseline);
    for (const auto& name : stages) {
        const auto folder = location / safeRelative(name); const auto report = readJson(folder / "quality_gate.json", options);
        if (!report["algorithm_execution_complete"].as<bool>() || shaFile(folder / "prediction_seal.json", options) != report["seal_sha256"].as<std::string>())
            throw std::invalid_argument("Downstream quality receipt no longer matches completed stage");
        for (const auto& item : report["files"]) if (shaFile(folder / safeRelative(item.first.as<std::string>()), options) != item.second.as<std::string>())
            throw std::invalid_argument("Downstream evidence changed before export");
        reports[name] = immutableCopy(report);
    }
    YAML::Node result; result["stages"] = immutableCopy(reports); result["algorithm_execution_complete"] = true; result["all_requested_comparisons_scored"] = true;
    for (const auto& name : counts) result[name] = 0;
    result["evidence_warnings"] = YAML::Node(YAML::NodeType::Sequence);
    for (const auto& item : reports) {
        const auto report = item.second;
        for (const char* name : {"algorithm_execution_complete", "all_requested_comparisons_scored"}) result[name] = result[name].as<bool>() && report[name].as<bool>();
        for (const auto& name : counts) result[name] = result[name].as<unsigned long long>() + report[name].as<unsigned long long>(0);
        for (const auto& warning : report["evidence_warnings"]) { auto row = immutableCopy(warning); row["stage"] = text(item.first.as<std::string>()); result["evidence_warnings"].push_back(row); }
    }
    result["comparison_count_scope"] = "Attempted and completed count newly computed model reports; reused complete evidence and models omitted after a proven necessary-condition failure are separate and never counted as new scored work.";
    result["accuracy_verified"] = false; writeJson(location / "pipeline_quality_gate.json", result, options);
    if (!result["algorithm_execution_complete"].as<bool>()) throw std::runtime_error("Full pipeline quality gate failed");
    return result;
}
}
