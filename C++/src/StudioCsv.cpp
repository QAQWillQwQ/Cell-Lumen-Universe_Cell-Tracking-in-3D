#include "StudioCsv.hpp"
#include "PythonJson.hpp"
#include "ResidualDomain.hpp"
#include "SceneNumerics.hpp"
#include "SceneReviewSupport.hpp"
#include <Eigen/Dense>
#include <algorithm>
#include <cmath>
#include <cctype>
#include <fstream>
#include <limits>
#include <memory>
#include <set>
#include <stdexcept>
#include <tuple>

extern "C" void dsyevd_(const char*, const char*, const int*, double*, const int*, double*, double*, const int*, int*, const int*, int*);
namespace celluniverse::pipeline {
namespace {
using namespace assignment;
using Vec3 = Eigen::Vector3d;
using Mat3 = Eigen::Matrix3d;
using Row = std::map<std::string, std::string>;
using Edge = std::tuple<int, std::string, int, std::string, std::string>;
void require(bool condition, const std::string& message) { if (!condition) throw std::invalid_argument(message); }
std::string decimal(double value) { require(std::isfinite(value), "Nonfinite CSV value"); return canonicalJson(real(value)); }
std::string optionalText(const YAML::Node& node) { return !node.IsDefined() || node.IsNull() ? "" : node.as<std::string>(); }
std::string rowValue(const CsvTable& table, std::size_t row, const std::string& key) {
    const auto found = std::find(table.fields.begin(), table.fields.end(), key);
    if (found == table.fields.end()) throw std::invalid_argument("Missing calibration field: " + key);
    return table.rows.at(row).at(static_cast<std::size_t>(found - table.fields.begin()));
}
double parseNumber(const std::string& value) {
    std::size_t used = 0; const double number = std::stod(value, &used);
    while (used < value.size() && std::isspace(static_cast<unsigned char>(value[used]))) ++used;
    require(used == value.size() && std::isfinite(number), "Invalid CSV number"); return number;
}
void appendField(CsvTable& csv, const std::string& field) {
    if (std::find(csv.fields.begin(), csv.fields.end(), field) == csv.fields.end()) csv.fields.push_back(field);
}
std::pair<Vec3, Mat3> eigenSystem(const Mat3& value) {
    Mat3 vectors = value; Vec3 eigenvalues;
    char job = 'V', lower = 'L'; int n = 3, lda = 3, lwork = -1, liwork = -1, info = 0, iquery = 0; double query = 0;
    dsyevd_(&job, &lower, &n, vectors.data(), &lda, eigenvalues.data(), &query, &lwork, &iquery, &liwork, &info);
    require(info == 0 && std::isfinite(query) && query >= 1 && query < std::numeric_limits<int>::max() && iquery > 0, "Invalid CSV eigensolver workspace");
    lwork = static_cast<int>(query); liwork = iquery;
    std::vector<double> work(lwork); std::vector<int> integers(liwork);
    dsyevd_(&job, &lower, &n, vectors.data(), &lda, eigenvalues.data(), work.data(), &lwork, integers.data(), &liwork, &info);
    require(info == 0 && eigenvalues.allFinite() && eigenvalues.minCoeff() > 0, "Invalid CSV ellipsoid tensor");
    Mat3 descending; Vec3 sorted;
    for (int column = 0; column < 3; ++column) {
        sorted[column] = eigenvalues[2 - column]; descending.col(column) = vectors.col(2 - column);
        int maximum = 0; for (int row = 1; row < 3; ++row) if (std::abs(descending(row, column)) > std::abs(descending(maximum, column))) maximum = row;
        if (descending(maximum, column) < 0) descending.col(column) *= -1;
    }
    if (descending.determinant() < 0) descending.col(2) *= -1;
    return {sorted, descending};
}
Vec3 toEuler(const Mat3& rotation) {
    Vec3 angles; angles[1] = std::asin(std::clamp(-rotation(2, 0), -1., 1.));
    if (std::abs(std::cos(angles[1])) > 1e-7) {
        angles[0] = std::atan2(rotation(2, 1), rotation(2, 2)); angles[2] = std::atan2(rotation(1, 0), rotation(0, 0));
    } else { angles[0] = std::atan2(-rotation(1, 2), rotation(1, 1)); angles[2] = 0; }
    return angles;
}
Mat3 fromEuler(const Vec3& a) {
    double cx = std::cos(a[0]), sx = std::sin(a[0]), cy = std::cos(a[1]), sy = std::sin(a[1]), cz = std::cos(a[2]), sz = std::sin(a[2]);
    Mat3 r; r << cz*cy, cz*sy*sx-sz*cx, cz*sy*cx+sz*sx,
                 sz*cy, sz*sy*sx+cz*cx, sz*sy*cx-cz*sx,
                 -sy, cy*sx, cy*cx; return r;
}
std::string color(std::size_t root) {
    const double h = std::fmod(static_cast<double>(root) * .61803398875, 1.);
    const double scaled = h * 6.; const int i = static_cast<int>(scaled); const double f = scaled - i;
    const double p = 1. - .72, q = 1. - .72 * f, t = 1. - .72 * (1. - f);
    std::array<double, 3> rgb;
    switch (i % 6) { case 0: rgb = {1., t, p}; break; case 1: rgb = {q, 1., p}; break;
        case 2: rgb = {p, 1., t}; break; case 3: rgb = {p, q, 1.}; break; case 4: rgb = {t, p, 1.}; break; default: rgb = {1., p, q}; }
    const char* digits = "0123456789abcdef"; std::string result = "#";
    for (double v : rgb) { const int byte = static_cast<int>(std::nearbyint(v * 255.)); result += digits[byte / 16]; result += digits[byte % 16]; }
    return result;
}
std::pair<std::map<FrameIdentity,YAML::Node>,YAML::Node> volumeReviewLinks(
        const YAML::Node& binding, const Path& source, const Path& manifest, const IOOptions& options) {
    std::map<FrameIdentity,YAML::Node> linked;
    if (!binding.IsDefined() || binding.IsNull()) return {linked,YAML::Node(YAML::NodeType::Null)};
    const Path path(binding["path"].as<std::string>());
    require(shaFile(path,options)==binding["sha256"].as<std::string>(),"Final volume receipt hash changed");
    const auto receipt=readJson(path,options);
    require(receipt["schema"].as<std::string>()=="final_volume_review_v1" && receipt["status"].as<std::string>()=="complete" &&
            receipt["algorithm_execution_complete"].as<bool>() && canonicalJson(receipt["gt_access"])=="false" &&
            receipt["source_sha256"].as<std::string>()==shaFile(source,options) && receipt["manifest_sha256"].as<std::string>()==shaFile(manifest,options),
            "Final volume audit is incomplete or bound to other predictions");
    const auto lineage=readJson(source,options);std::map<FrameIdentity,YAML::Node> nodes;
    for(const auto& f:lineage["frames"])for(const auto& c:f["cells"])nodes.emplace(FrameIdentity(f["frame"].as<int>(),c["cell_id"].as<std::string>()),immutableCopy(c));
    std::map<Path,std::shared_ptr<const YAML::Node>> verified;
    for(const auto& row:receipt["observations"]){
        const FrameIdentity key(row["frame"].as<int>(),row["cell_id"].as<std::string>());
        require(!linked.count(key)&&nodes.count(key),"Final volume audit body binding changed");
        YAML::Node cells(YAML::NodeType::Sequence);cells.push_back(immutableCopy(nodes.at(key)));
        YAML::Node geometry(YAML::NodeType::Sequence);
        for(const auto& body:scene::geometryKey(cells)){YAML::Node values(YAML::NodeType::Sequence);for(const auto& v:body)values.push_back(text(v));geometry.push_back(values);}
        require(sha256(canonicalJson(geometry))==row["body_geometry_sha256"].as<std::string>(),"Final volume audit geometry hash changed");
        const Path audit(row["audit_path"].as<std::string>());
        require(std::filesystem::canonical(audit.parent_path())==std::filesystem::canonical(path.parent_path()),"Final volume evidence lies outside its audit directory");
        if(!verified.count(audit)){
            require(shaFile(audit,options)==row["audit_sha256"].as<std::string>(),"Final volume image evidence hash changed");
            auto evidence=readJson(audit,options);review::requireCompletedSceneEvidence(evidence);
            verified.emplace(audit,std::make_shared<const YAML::Node>(immutableCopy(evidence)));
        }
        const auto index=row["review_index"].as<std::size_t>();const auto reviews=(*verified.at(audit))["reviews"];
        require(reviews.IsSequence()&&index<reviews.size(),"Final volume review index changed");
        require(row["status"].as<std::string>()=="completed_unresolved"&&reviews[index]["status"].as<std::string>()=="completed_unresolved","Final volume review status changed");
        linked.emplace(key,immutableCopy(row));
    }
    require(linked.size()==receipt["flagged_bodies"].as<std::size_t>()&&linked.size()==receipt["unresolved_bodies"].as<std::size_t>(),"Final volume observation count changed");
    auto summary=immutableCopy(binding);summary["flagged_bodies"]=linked.size();summary["unresolved_bodies"]=linked.size();summary["algorithm_execution_complete"]=true;
    for(const char* field:{"all_requested_comparisons_scored","evidence_warnings","attempted_model_results","completed_model_results","cached_model_results","logically_rejected_comparisons","logically_unneeded_model_results","cached_logically_rejected_comparisons","cached_logically_unneeded_model_results"})summary[field]=immutableCopy(receipt[field]);
    summary["accuracy_verified"]=false;summary["gt_access"]=false;return {std::move(linked),summary};
}
}

CsvTable readCsv(const Path& path, std::size_t limit) {
    checkMount(path); const auto size = std::filesystem::file_size(path);
    if (size > limit) throw std::length_error("CSV exceeds explicit input budget");
    std::ifstream stream(path, std::ios::binary); if (!stream) throw std::runtime_error("Could not read CSV");
    std::string bytes((std::istreambuf_iterator<char>(stream)), {});
    require(!stream.bad() && bytes.size() <= limit, "Incomplete or oversized CSV read");
    std::size_t offset = bytes.compare(0, 3, "\xef\xbb\xbf") == 0 ? 3 : 0;
    std::vector<std::vector<std::string>> lines; std::vector<std::string> row; std::string cell;
    bool quoted = false, afterQuote = false, atFieldStart = true, rowStarted = false;
    const auto finishCell = [&] { row.push_back(cell); cell.clear(); atFieldStart = true; afterQuote = false; };
    const auto finishRow = [&] { finishCell(); lines.push_back(row); row.clear(); rowStarted = false; };
    for (; offset < bytes.size(); ++offset) {
        const char c = bytes[offset]; rowStarted = true;
        if (quoted) {
            if (c == '"') {
                if (offset + 1 < bytes.size() && bytes[offset + 1] == '"') { cell += '"'; ++offset; }
                else { quoted = false; afterQuote = true; }
            } else cell += c;
            continue;
        }
        if (c == ',' ) { finishCell(); continue; }
        if (c == '\n' || c == '\r') { if (c == '\r' && offset + 1 < bytes.size() && bytes[offset + 1] == '\n') ++offset; finishRow(); continue; }
        if (c == '"' && atFieldStart) { quoted = true; atFieldStart = false; continue; }
        require(!afterQuote, "Unexpected content after quoted CSV field");
        cell += c; atFieldStart = false;
    }
    require(!quoted, "Truncated quoted CSV field");
    if (rowStarted || !row.empty() || !cell.empty()) finishRow();
    require(!lines.empty(), "CSV has no header");
    CsvTable result; result.fields = std::move(lines.front());
    require(std::set<std::string>(result.fields.begin(), result.fields.end()).size() == result.fields.size(), "Duplicate CSV header");
    for (std::size_t i = 1; i < lines.size(); ++i) {
        if (lines[i].size() == 1 && lines[i][0].empty()) continue;
        require(lines[i].size() == result.fields.size(), "CSV row width differs from header"); result.rows.push_back(std::move(lines[i]));
    }
    return result;
}
std::string encodeCsv(const CsvTable& csv, bool bom) {
    std::string result = bom ? "\xef\xbb\xbf" : "";
    const auto emit = [&](const std::vector<std::string>& row) {
        for (std::size_t i = 0; i < row.size(); ++i) {
            if (i) result += ',';
            if (row[i].find_first_of(",\"\r\n") != std::string::npos) {
                result += '"'; for (char c : row[i]) { if (c == '"') result += '"'; result += c; } result += '"';
            } else result += row[i];
        }
        result += '\n';
    };
    emit(csv.fields); for (const auto& row : csv.rows) { require(row.size() == csv.fields.size(), "Invalid CSV output row width"); emit(row); } return result;
}

Path datasetTiffFolder(const YAML::Node& manifest) {
    Path folder;
    for (const auto& frame : manifest["frames"]) {
        const Path image = frame["image_path"].as<std::string>();
        require(!image.empty(), "Missing TIFF path in export manifest");
        const auto parent = std::filesystem::weakly_canonical(std::filesystem::absolute(image).parent_path());
        require(folder.empty() || parent == folder, "A Studio CSV must refer to one TIFF dataset folder");
        folder = parent;
    }
    require(!folder.empty(), "No TIFF dataset folder in export manifest");
    return folder;
}

CsvPrediction predictionCsv(const YAML::Node& lineage, const YAML::Node& manifest, const CsvTable& schema,
                            const std::string& dataset, const std::string& description,
                            const std::map<FrameIdentity, YAML::Node>& volumeLinks) {
    require(lineage["coordinate_system"]["order"].as<std::string>() == "xyz" && lineage["coordinate_system"]["units"].as<std::string>() == "raw_voxel", "Predictions must declare raw voxel XYZ coordinates");
    require(!schema.rows.empty(), "Schema has no voxel calibration");
    const Vec3 voxel(parseNumber(rowValue(schema, 0, "voxel_size_x")), parseNumber(rowValue(schema, 0, "voxel_size_y")), parseNumber(rowValue(schema, 0, "voxel_size_z")));
    require(voxel.minCoeff() > 0 && voxel[0] == voxel[1], "Invalid CSV calibration"); const double scale = voxel[2] / voxel[0];
    const Mat3 scaling = Vec3(1, 1, scale).asDiagonal();
    require(!dataset.empty(), "Missing dataset name for Studio CSV");
    const auto tiffFolder = datasetTiffFolder(manifest).string();
    std::map<int, Path> volumes;
    for (const auto& row : manifest["frames"]) require(volumes.emplace(row["frame"].as<int>(), row["image_path"].as<std::string>()).second, "Duplicate TIFF manifest frame");
    std::map<FrameIdentity, YAML::Node> observations, incoming;
    std::vector<FrameIdentity> order; std::vector<int> frames;
    std::set<int> frameSet; std::map<FrameIdentity, std::vector<Edge>> outgoing; std::set<Edge> edges;
    for (const auto& frame : lineage["frames"]) {
        const int f = frame["frame"].as<int>(); require(frameSet.insert(f).second, "Duplicate prediction frame"); frames.push_back(f);
        require(frame["cells"].IsSequence() && frame["cells"].size(), "Cannot export an empty prediction frame as complete Studio inventory");
        for (const auto& cell : frame["cells"]) {
            const std::string id = cell["cell_id"].as<std::string>(); const FrameIdentity key(f, id);
            require(!id.empty() && observations.emplace(key, immutableCopy(cell)).second, "Duplicate or empty frame identity");
            const auto geometry = residual::cellFromNode(cell);
            require(geometry.center.allFinite() && geometry.shape.allFinite() && scene::symmetricEigenvalues(geometry.shape).minCoeff() > 0, "Invalid prediction geometry");
            for (int i = 0; i < 3; ++i) for (int j = 0; j < 3; ++j) require(std::abs(geometry.shape(i,j)-geometry.shape(j,i)) <= 1e-8 + 1e-5*std::abs(geometry.shape(j,i)), "Nonsymmetric prediction tensor");
            order.push_back(key);
        }
    }
    std::sort(frames.begin(), frames.end()); require(!frames.empty() && frames.size() == volumes.size(), "Prediction and manifest frame ranges differ");
    for (std::size_t i = 0; i < frames.size(); ++i) require(volumes.count(frames[i]) && (i == 0 || static_cast<std::int64_t>(frames[i]) == static_cast<std::int64_t>(frames[i-1]) + 1), "Incomplete prediction frame range");
    for (const auto& row : lineage["edges"]) {
        const FrameIdentity from(row["from_frame"].as<int>(), row["from_cell_id"].as<std::string>()), to(row["to_frame"].as<int>(), row["to_cell_id"].as<std::string>());
        const auto kind = row["kind"].as<std::string>(); const Edge edge(from.first, from.second, to.first, to.second, kind);
        require(observations.count(from) && observations.count(to) && static_cast<std::int64_t>(to.first) == static_cast<std::int64_t>(from.first) + 1, "Invalid or nonadjacent prediction edge");
        require((kind == "continuation" || kind == "division") && edges.insert(edge).second, "Invalid kind or duplicate edge");
        require(kind != "continuation" || from.second == to.second, "Continuation changed identity");
        require(kind != "division" || optionalText(observations.at(to)["parent_id"]) == from.second, "Division disagrees with daughter parent identity");
        require(incoming.emplace(to, immutableCopy(row)).second, "Prediction has multiple parents"); outgoing[from].push_back(edge);
    }
    for (const auto& item : outgoing) { require(item.second.size() <= 2, "More than two offspring"); if (item.second.size() == 2) for (const auto& e : item.second) require(std::get<4>(e) == "division", "Invalid branching"); }
    std::map<std::string, int> starts; std::map<std::string, std::string> parents, roots; std::map<std::string, std::size_t> rootOrder;
    for (const auto& key : order) {
        const auto& cell = observations.at(key); const auto found = incoming.find(key);
        if (starts.count(key.second)) require(found != incoming.end() && found->second["kind"].as<std::string>() == "continuation" && found->second["from_cell_id"].as<std::string>() == key.second, "Repeated track lacks continuation");
        else {
            starts[key.second] = key.first;
            const auto parent = found == incoming.end() ? "" : found->second["from_cell_id"].as<std::string>();
            require(found == incoming.end() || found->second["kind"].as<std::string>() == "division", "New identity must be root or daughter");
            parents[key.second] = parent; roots[key.second] = parent.empty() ? key.second : roots.at(parent);
            if (!rootOrder.count(roots[key.second])) rootOrder.emplace(roots[key.second], rootOrder.size());
        }
        require(optionalText(cell["parent_id"]) == parents.at(key.second), "Parent identity changed along track");
        if (key.first > std::numeric_limits<int>::min()) {
            const FrameIdentity previous(key.first - 1, key.second);
            if (observations.count(previous)) require(edges.count(Edge(previous.first, previous.second, key.first, key.second, "continuation")), "Missing stable identity continuation");
        }
    }
    std::string lower = dataset; for (char& c : lower) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    const std::string prefix = lower + "_prediction_"; const auto name = [&](const std::string& id) { return id.empty() ? "" : prefix + id; };
    CsvPrediction output; output.csv.fields = schema.fields; appendField(output.csv, "lineageColorMode"); appendField(output.csv, "cellLabels");
    const std::vector<std::string> generated{"file","name","cellType","x","y","z","displayZ","aRadius","bRadius","cRadius","displayCRadius","theta_x","theta_y","theta_z","finalized","isTrash","cellAge","nodeId","parentId","lineageRoot","lineageColor","lineageColorMode","manualLineageLinked","annotationGeometrySchema","cellLabels","autoLineageStatus","autoLineageReviewStatus","autoLineageSource","autoLineageEvidence","notes","description","voxel_size_x","voxel_size_y","voxel_size_z"};
    for (const auto& field : generated) appendField(output.csv, field);
    // Studio uses this inventory to decide which saved geometry fields exist.
    // A calibration-only template must therefore describe the generated full
    // row, rather than its original header that has no radii or angles.
    YAML::Node schemaFields(YAML::NodeType::Sequence); for (const auto& field : output.csv.fields) schemaFields.push_back(text(field));
    appendField(output.csv, "datasetName");
    appendField(output.csv, "datasetTiffFolder");
    double maximumTensorError = 0;
    for (const auto& key : order) {
        const auto& cell = observations.at(key); const auto body = residual::cellFromNode(cell);
        const Mat3 physical = scaling * body.shape * scaling;
        const auto eig = eigenSystem(physical); const Vec3 radius = eig.first.array().sqrt(); const Vec3 angles = toEuler(eig.second);
        const Mat3 reconstructed = scaling.inverse() * fromEuler(angles) * radius.array().square().matrix().asDiagonal() * fromEuler(angles).transpose() * scaling.inverse();
        const double relativeError = (reconstructed - body.shape).norm() / body.shape.norm(); maximumTensorError = std::max(maximumTensorError, relativeError);
        require(relativeError < 1e-10, "CSV rotation round trip changed tensor");
        YAML::Node labels = cell["cellLabels"].IsDefined() ? immutableCopy(cell["cellLabels"]) : YAML::Node(YAML::NodeType::Sequence);
        require(labels.IsSequence(), "Cell labels must be a list"); for (const auto& label : labels) require(scene::isSceneName(label) || (label.IsScalar() && label.Scalar().empty()), "Cell labels must be strings");
        YAML::Node evidence; evidence["event"] = immutableCopy(cell["event"]); evidence["track_id"] = text(key.second);
        evidence["incoming_edge"] = incoming.count(key) ? immutableCopy(incoming.at(key)) : YAML::Node(YAML::NodeType::Null);
        if (volumeLinks.count(key)) evidence["final_volume_review"] = immutableCopy(volumeLinks.at(key));
        for (const char* field : {"abnormal_review", "abnormal_fragment_review", "spatial_background_review", "classification_review"}) if (cell[field].IsDefined()) evidence[field] = immutableCopy(cell[field]);
        Row row;
        row["datasetName"] = dataset;
        row["datasetTiffFolder"] = tiffFolder;
        row["file"] = volumes.at(key.first).filename().string(); row["name"] = name(key.second); row["cellType"] = "Mature cell";
        row["x"] = decimal(body.center[0]); row["y"] = decimal(body.center[1]); row["z"] = decimal(body.center[2] * scale); row["displayZ"] = decimal(body.center[2]);
        row["aRadius"] = decimal(radius[0]); row["bRadius"] = decimal(radius[1]); row["cRadius"] = decimal(radius[2]); row["displayCRadius"] = decimal(radius[2] / scale);
        row["theta_x"] = decimal(angles[0]); row["theta_y"] = decimal(angles[1]); row["theta_z"] = decimal(angles[2]);
        row["finalized"] = "0"; row["isTrash"] = "0"; row["cellAge"] = std::to_string(static_cast<std::int64_t>(key.first) - starts.at(key.second) + 1);
        row["nodeId"] = name(key.second); row["parentId"] = name(parents.at(key.second)); row["lineageRoot"] = name(roots.at(key.second)); row["lineageColor"] = color(rootOrder.at(roots.at(key.second)));
        row["lineageColorMode"] = "family"; row["manualLineageLinked"] = "0"; row["annotationGeometrySchema"] = canonicalJson(schemaFields); row["cellLabels"] = canonicalJson(labels);
        row["autoLineageStatus"] = "needs_review"; row["autoLineageReviewStatus"] = "not_reviewed"; row["autoLineageSource"] = description; row["autoLineageEvidence"] = canonicalJson(evidence);
        row["notes"] = "Algorithm prediction, not human GT. Cell type is generic; biological stage not inferred."; row["description"] = dataset + " predicted geometry and lineage; manual review required.";
        for (int axis = 0; axis < 3; ++axis) row[std::string("voxel_size_") + "xyz"[axis]] = decimal(voxel[axis]);
        std::vector<std::string> values; for (const auto& field : output.csv.fields) values.push_back(row[field]); output.csv.rows.push_back(std::move(values));
    }
    output.receipt["rows"] = order.size(); output.receipt["tracks"] = starts.size(); output.receipt["root_count"] = rootOrder.size(); output.receipt["edges"] = edges.size(); output.receipt["maximum_relative_tensor_error"] = real(maximumTensorError);
    output.receipt["frames"] = YAML::Node(YAML::NodeType::Sequence); for (int f : frames) output.receipt["frames"].push_back(f);
    output.receipt["manual_linked"] = 0; output.receipt["accuracy_verified"] = false;
    return output;
}

YAML::Node exportStudioCsv(const Path& source, const Path& manifestPath, const Path& schemaPath, const Path& target,
                          const std::string& dataset, const Path& suppliedSeal, const IOOptions& options, const YAML::Node& volumeAudit) {
    const auto sealPath = suppliedSeal.empty() ? source.parent_path() / "prediction_seal.json" : suppliedSeal;
    auto receiptPath = target; receiptPath.replace_extension(".review.json");
    for (const auto& path : {target, receiptPath}) {
        std::error_code error; const auto status = std::filesystem::symlink_status(path, error);
        if (error && error != std::errc::no_such_file_or_directory) throw std::filesystem::filesystem_error("Could not inspect CSV output", path, error);
        require(status.type() == std::filesystem::file_type::not_found, "Use a new CSV output name; existing results will not be replaced");
    }
    const auto sourceHash = shaFile(source, options), manifestHash = shaFile(manifestPath, options), schemaHash = shaFile(schemaPath, options), sealHash = shaFile(sealPath, options);
    const auto seal = readJson(sealPath, options);
    require(seal["status"].as<std::string>() == "complete" && seal["lineage_sha256"].as<std::string>() == sourceHash, "Export requires complete seal matching exact prediction bytes");
    const auto links=volumeReviewLinks(volumeAudit,source,manifestPath,options);
    const auto prediction = predictionCsv(readJson(source, options), readJson(manifestPath, options), readCsv(schemaPath), dataset, source.parent_path().filename().string() + "; sha256=" + sourceHash,links.first);
    require(shaFile(source, options) == sourceHash && shaFile(manifestPath, options) == manifestHash && shaFile(schemaPath, options) == schemaHash && shaFile(sealPath, options) == sealHash, "Input changed during CSV conversion");
    const auto bytes = encodeCsv(prediction.csv);
    writeNewBytes(target, bytes, options);
    const auto reread = readCsv(target);
    require(reread.fields == prediction.csv.fields && reread.rows == prediction.csv.rows, "CSV output changed on read back");
    auto receipt = immutableCopy(prediction.receipt); receipt["schema"] = "native_studio_prediction_export_v1";
    receipt["source"] = text(source.string()); receipt["source_sha256"] = text(sourceHash); receipt["seal_sha256"] = text(sealHash); receipt["manifest_sha256"] = text(manifestHash); receipt["schema_template_sha256"] = text(schemaHash);
    receipt["csv"] = text(target.string()); receipt["csv_sha256"] = text(shaFile(target, options));
    receipt["template_usage"] = "Header and saved voxel calibration only; no GT geometry, identities or links";
    receipt["validation_scope"] = "Native geometry, graph and CSV round trip. Installed Studio reader compatibility is established by separate regression tests.";
    if(volumeAudit.IsDefined()&&!volumeAudit.IsNull()){
        require(canonicalJson(volumeReviewLinks(volumeAudit,source,manifestPath,options).second)==canonicalJson(links.second),"Final volume audit changed during export");
        receipt["final_volume_audit"]=immutableCopy(links.second);
    }
    require(shaFile(source, options) == sourceHash && shaFile(manifestPath, options) == manifestHash && shaFile(schemaPath, options) == schemaHash && shaFile(sealPath, options) == sealHash, "Input changed during CSV writing and verification");
    writeNewBytes(receiptPath, canonicalJson(receipt) + '\n', options);
    return receipt;
}
}
