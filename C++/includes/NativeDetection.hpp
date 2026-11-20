#pragma once
#include "NativeRunIO.hpp"
#include <cstdint>
#include <functional>
#include <map>
namespace celluniverse::pipeline {
struct NativeDetector {
    Path executable;
    std::string sha256;
};
struct DetectionResult {
    YAML::Node cells,receipt;
    double nativeZScale=0.;
    Path csv,log;
};
struct ReviewedSeed { YAML::Node seed,exportIdentityMapping; };
YAML::Node brightnessConfig(const YAML::Node& source);
std::map<int,Path> discoverFrames(const Path&,int start,int end);
std::pair<YAML::Node,double> readNativeDetections(const Path& csv,
    const std::string& successfulLog,int frame);
// Invokes only a hash-bound native Cell Lumen executable. It reproduces the
// current empty selected-route retry, preserving the successful calibration.
// A failed process, cancellation or incomplete CSV never returns detections.
DetectionResult dispatchNativeDetector(const NativeDetector&,const Path& raw,
    const Path& folder,const Path& config,const Path& outputCsv,int frame,
    const IOOptions& io={},const std::function<void()>& cancelled={});
// Only the explicitly supplied reviewed frame supplies inference geometry.
// Other source rows are retained solely for source-byte hashing and export.
ReviewedSeed prepareReviewedBoundary(const Path& csv,int frame);
}
