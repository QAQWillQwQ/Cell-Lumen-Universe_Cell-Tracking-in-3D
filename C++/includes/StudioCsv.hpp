#pragma once
#include "NativeRunIO.hpp"
#include <map>
#include <utility>

namespace celluniverse::pipeline {
struct CsvTable {
    std::vector<std::string> fields;
    std::vector<std::vector<std::string>> rows;
};
CsvTable readCsv(const Path&, std::size_t limitBytes = 128ULL * 1024 * 1024);
std::string encodeCsv(const CsvTable&, bool bom = true);
Path datasetTiffFolder(const YAML::Node& manifest);
using FrameIdentity = std::pair<int, std::string>;
struct CsvPrediction {
    CsvTable csv;
    YAML::Node receipt;
};
// Pure geometry, lineage and metadata conversion. The schema supplies only
// columns and voxel calibration, never GT centers, identities or connections.
CsvPrediction predictionCsv(const YAML::Node& lineage, const YAML::Node& manifest,
                            const CsvTable& schema, const std::string& dataset,
                            const std::string& sourceDescription,
                            const std::map<FrameIdentity, YAML::Node>& volumeLinks = {});
YAML::Node exportStudioCsv(const Path& source, const Path& manifest, const Path& schema,
                          const Path& target, const std::string& dataset,
                          const Path& seal = {}, const IOOptions& = {},
                          const YAML::Node& volumeAudit = {});
YAML::Node exportReviewedExtension(const Path& source, const Path& manifest, const Path& boundary, const Path& gt,
                                  const Path& target, const std::string& dataset,
                                  const IOOptions& = {}, const YAML::Node& volumeAudit = {});
}
