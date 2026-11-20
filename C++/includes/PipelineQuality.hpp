#pragma once
#include "NativeRunIO.hpp"

namespace celluniverse::pipeline {
struct EvidenceLimits {
    std::size_t tokenBytes = 16ULL * 1024 * 1024;
    std::size_t depth = 512;
    std::size_t records = 250000;
    std::size_t metadataBytes = 128ULL * 1024 * 1024;
};
// Stream JSON (or gzip JSON), keeping only statuses/model signatures. A
// missing or failed comparison never becomes a successful biological result.
YAML::Node scanStatuses(const Path&, EvidenceLimits = {});
YAML::Node stageQualityGate(const Path&, const IOOptions& = {}, EvidenceLimits = {});
YAML::Node pipelineQualityReport(const Path&, const YAML::Node& baseline,
                                const std::vector<std::string>& stages,
                                const IOOptions& = {});
}
