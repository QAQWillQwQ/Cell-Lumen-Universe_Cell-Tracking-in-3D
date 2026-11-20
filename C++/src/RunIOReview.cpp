#include "NativeRunIO.hpp"
#include "PipelineQuality.hpp"
#include "StudioCsv.hpp"
#include "PythonJson.hpp"
#include <iostream>
#include <stdexcept>
int main(int argc, char** argv) {
    using namespace celluniverse;
    if (argc != 2) { std::cerr << "Usage: run_io_review request.json\n"; return 2; }
    YAML::Node output;
    try {
        pipeline::IOOptions options;
        options.retrySeconds.clear();
        const auto request = pipeline::readJson(argv[1], options);
        const auto operation = request["operation"].as<std::string>();
        if (request["json_limit_bytes"].IsDefined()) options.jsonLimitBytes = request["json_limit_bytes"].as<std::size_t>();
        if (operation == "scan") {
            pipeline::EvidenceLimits limits;
            if (request["token_limit_bytes"].IsDefined()) limits.tokenBytes = request["token_limit_bytes"].as<std::size_t>();
            if (request["depth_limit"].IsDefined()) limits.depth = request["depth_limit"].as<std::size_t>();
            if (request["record_limit"].IsDefined()) limits.records = request["record_limit"].as<std::size_t>();
            if (request["metadata_limit_bytes"].IsDefined()) limits.metadataBytes = request["metadata_limit_bytes"].as<std::size_t>();
            output = pipeline::scanStatuses(request["path"].as<std::string>(), limits);
        } else if (operation == "stage_gate") output = pipeline::stageQualityGate(request["path"].as<std::string>(), options);
        else if (operation == "pipeline_gate") {
            std::vector<std::string> stages; for (const auto& item : request["stages"]) stages.push_back(item.as<std::string>());
            output = pipeline::pipelineQualityReport(request["path"].as<std::string>(), request["baseline"], stages, options);
        } else if (operation == "sha") output["sha256"] = assignment::text(pipeline::shaFile(request["path"].as<std::string>(), options));
        else if (operation == "read") output = pipeline::readJson(request["path"].as<std::string>(), options, false);
        else if (operation == "write") { pipeline::writeJson(request["path"].as<std::string>(), request["value"], options); output["written"] = true; }
        else if (operation == "write_new") { pipeline::writeNewBytes(request["path"].as<std::string>(), request["bytes"].as<std::string>(), options); output["written"] = true; }
        else if (operation == "export_csv") output = pipeline::exportStudioCsv(request["source"].as<std::string>(), request["manifest"].as<std::string>(), request["schema"].as<std::string>(), request["target"].as<std::string>(), request["dataset"].as<std::string>(), {}, options,request["volume_audit"]);
        else if (operation == "export_reviewed") output = pipeline::exportReviewedExtension(request["source"].as<std::string>(), request["manifest"].as<std::string>(), request["boundary"].as<std::string>(), request["gt"].as<std::string>(), request["target"].as<std::string>(), request["dataset"].as<std::string>(),options,request["volume_audit"]);
        else if (operation == "stage_get") {
            pipeline::StageStore store(request["path"].as<std::string>(), request["stamp"], options);
            int calls = 0;
            const auto result = store.get(request["name"].as<std::string>(), [&] {
                ++calls; if (request["fail_compute"].as<bool>(false)) throw std::runtime_error("Injected computation failure");
                return assignment::immutableCopy(request["value"]);
            });
            output["result"] = result; output["compute_calls"] = calls;
            for (const auto& item : store.outputs()) output["outputs"][item.first] = assignment::text(item.second);
        } else throw std::invalid_argument("Unknown native run IO operation");
        std::cout << assignment::canonicalJson(output) << '\n'; std::cout.flush();
        if (!std::cout) throw std::runtime_error("Could not write complete native IO report");
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n'; return 1;
    }
}
