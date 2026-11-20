#include "SceneEvidence.hpp"
#include "SceneImageIO.hpp"
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <limits>
#include <regex>
#include <stdexcept>

extern "C" void openblas_set_num_threads(int);

namespace {
constexpr std::size_t defaultInputLimit = 512ULL * 1024 * 1024;
YAML::Node real(double value) {
    YAML::Node node(value); node.SetTag("tag:yaml.org,2002:float"); return node;
}
std::size_t multiply(std::size_t a, std::size_t b) {
    if (b && a > std::numeric_limits<std::size_t>::max() / b)
        throw std::invalid_argument("Image dimensions overflow");
    return a * b;
}
std::size_t imageInputLimit(const YAML::Node& input) {
    const auto value = input["image_input_limit_bytes"];
    if (!value.IsDefined()) return defaultInputLimit;
    const auto tag = value.Tag();
    if (!value.IsScalar() || (tag != "?" && !tag.empty() && tag != "tag:yaml.org,2002:int") ||
            !std::regex_match(value.Scalar(), std::regex("[+]?[0-9]+")))
        throw std::invalid_argument("Image input limit must be a positive integer number of bytes");
    const auto limit = value.as<std::size_t>();
    if (!limit) throw std::invalid_argument("Image input limit must be a positive integer number of bytes");
    return limit;
}
celluniverse::scene::Volume loadImage(const YAML::Node& input,
                                     const std::filesystem::path& directory) {
    const auto image = input["image"];
    const auto inputLimit = imageInputLimit(input);
    auto path = [&](const YAML::Node& node) {
        std::filesystem::path p(node.as<std::string>());
        return p.is_absolute() ? p : directory / p;
    };
    celluniverse::scene::Volume volume;
    if (image["raw_f64"] && image["tiff"])
        throw std::invalid_argument("Specify one image transport");
    if (image["tiff"]) return celluniverse::scene::loadTiff(path(image["tiff"]), inputLimit);
    const auto dimensions = image["shape_zyx"];
    if (!dimensions.IsSequence() || dimensions.size() != 3)
        throw std::invalid_argument("Expected three ZYX dimensions");
    std::size_t count = 1;
    for (std::size_t i = 0; i < 3; ++i) {
        const auto n = dimensions[i].as<std::int64_t>();
        if (n < 0) throw std::invalid_argument("Image dimensions must be nonnegative");
        volume.shapeZYX[i] = static_cast<std::size_t>(n);
        count = multiply(count, volume.shapeZYX[i]);
    }
    const auto bytes = multiply(count, sizeof(double));
    if (bytes > inputLimit) throw std::length_error("Decoded image exceeds input memory limit");
    const auto filename = path(image["raw_f64"]);
    if (std::filesystem::file_size(filename) != bytes)
        throw std::invalid_argument("Raw float64 file length differs from ZYX shape");
    const std::uint16_t endian = 1;
    if (*reinterpret_cast<const unsigned char*>(&endian) != 1)
        throw std::invalid_argument("Raw float64 transport requires little endian host");
    volume.values.resize(count);
    std::ifstream stream(filename, std::ios::binary);
    if (!stream || (bytes && !stream.read(reinterpret_cast<char*>(volume.values.data()), bytes)))
        throw std::invalid_argument("Could not read complete raw float64 image");
    return volume;
}
YAML::Node outputTree(const YAML::Node& value) {
    if(value.IsMap()) {
        YAML::Node result(YAML::NodeType::Map);
        for(const auto& pair:value) {
            YAML::Node key(pair.first.as<std::string>()); key.SetTag("tag:yaml.org,2002:str");
            result[key]=outputTree(pair.second);
        }
        return result;
    }
    if(value.IsSequence()) {
        YAML::Node result(YAML::NodeType::Sequence);
        for(const auto& child:value) result.push_back(outputTree(child));
        return result;
    }
    return YAML::Clone(value);
}
void emit(const YAML::Node& result) {
    YAML::Emitter emitter;
    emitter.SetDoublePrecision(17); emitter << outputTree(result);
    if (!emitter.good()) throw std::runtime_error(emitter.GetLastError());
    std::cout << emitter.c_str() << '\n';
    std::cout.flush();
    if (!std::cout) throw std::runtime_error("Could not write complete scene report to standard output");
}
int reportExitCode(const YAML::Node& result) {
    const auto status = result["status"].as<std::string>();
    // An inconclusive observation is valid. A computation failure must also
    // fail at the process boundary, even when its failure report was saved.
    for (const char* completed : {"scored", "selected", "needs_review", "ruled_out",
                                 "outside_image", "flat_image", "insufficient_blocks"})
        if (status == completed) return 0;
    return 1;
}
}

int main(int argc, char** argv) {
    if (argc != 2) { std::cerr << "Usage: scene_evidence_review INPUT.yaml\n"; return 2; }
    openblas_set_num_threads(1);
    try {
        const auto started = std::chrono::steady_clock::now();
        const auto input = YAML::LoadFile(argv[1]);
        const auto operation = input["operation"].as<std::string>("compare");
        if (operation == "validate_rejection") {
            YAML::Node result;
            result["valid"] = celluniverse::scene::validateDominanceRejection(input["result"]);
            emit(result); return 0;
        }
        if (operation != "score" && operation != "compare") throw std::invalid_argument("Unknown operation");
        const auto imageStarted = std::chrono::steady_clock::now();
        const auto image = loadImage(input, std::filesystem::absolute(argv[1]).parent_path());
        const double imageSeconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - imageStarted).count();
        const auto options = input["options"] ? input["options"] : YAML::Node(YAML::NodeType::Map);
        const auto neighbors = input["neighbors"] ? input["neighbors"] : YAML::Node(YAML::NodeType::Sequence);
        std::vector<celluniverse::scene::ModelTiming> timings;
        const auto algorithmStarted = std::chrono::steady_clock::now();
        auto result = operation == "score"
            ? celluniverse::scene::scoreScenes(image, input["plans"], neighbors, input["spacing"], options)
            : celluniverse::scene::compareScenes(image, input["plans"], neighbors, input["spacing"], options, &timings);
        const double algorithmSeconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - algorithmStarted).count();
        if (input["timing_output"]) {
            std::filesystem::path target(input["timing_output"].as<std::string>());
            if (target.is_relative()) target = std::filesystem::absolute(argv[1]).parent_path() / target;
            if (std::filesystem::exists(target)) throw std::invalid_argument("Timing output already exists");
            YAML::Node audit;
            audit["schema"] = "native_scene_timing_v1"; audit["operation"] = operation;
            audit["status"] = result["status"]; audit["image_read_seconds"] = real(imageSeconds);
            audit["algorithm_seconds"] = real(algorithmSeconds);
            audit["elapsed_before_output_seconds"] = real(std::chrono::duration<double>(std::chrono::steady_clock::now() - started).count());
            audit["models"] = YAML::Node(YAML::NodeType::Sequence);
            for (const auto& timing : timings) {
                YAML::Node row;
                row["background"] = timing.background; row["template"] = timing.bodyTemplate;
                row["status"] = timing.status; row["seconds"] = real(timing.seconds);
                audit["models"].push_back(row);
            }
            audit["scope"] = "Wall time; model times are included in algorithm time and must not be added twice. Output serialization is excluded.";
            YAML::Emitter output; output.SetDoublePrecision(17); output << audit;
            std::ofstream stream(target);
            if (!stream || !(stream << output.c_str() << '\n')) throw std::runtime_error("Could not write timing audit");
            stream.flush();
            if (!stream) throw std::runtime_error("Could not flush timing audit");
        }
        emit(result); return reportExitCode(result);
    } catch (const std::length_error& error) {
        YAML::Node result;
        result["status"] = "resource_limit"; result["phase"] = "image_input"; result["reason"] = error.what();
        // A full destination disk can also prevent the failure report itself.
        // Never recursively emit another report onto the failed stream.
        try { emit(result); }
        catch (const std::exception& outputError) { std::cerr << outputError.what() << '\n'; }
        return 1;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n'; return 1;
    }
}
