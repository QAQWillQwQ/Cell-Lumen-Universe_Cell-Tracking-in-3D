#pragma once
#include "SceneEvidence.hpp"
#include <Eigen/Core>
#include <array>
#include <cstddef>
#include <cstdint>
#include <vector>
namespace celluniverse::tracking {
struct RegionResult {
    YAML::Node graph;
    std::array<std::size_t,3> shapeZYX;
    std::vector<std::int32_t> labels;
};
// Exact regional maxima/26-connected watershed used by hayes_tracking.regions.
// Memory errors propagate. No peak cap, smaller ROI, or approximate fallback.
RegionResult regions(const scene::Volume& raw,double sigma,const Eigen::Vector3d& spacing,
                     std::size_t memoryBudgetBytes=512ULL*1024*1024);
}
