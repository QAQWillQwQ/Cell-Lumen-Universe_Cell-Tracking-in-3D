#pragma once

#include <yaml-cpp/yaml.h>
#include <array>
#include <cstddef>
#include <string>
#include <vector>

namespace celluniverse::scene {

// A caller-owned real ZYX image. Scoring never copies the complete volume.
struct Volume {
    std::array<std::size_t, 3> shapeZYX{};
    std::vector<double> values;
};

using GeometryKey = std::vector<std::vector<std::string>>;
GeometryKey geometryKey(const YAML::Node& cells);
bool isSceneName(const YAML::Node& node);
double sceneExtent(const YAML::Node& options);
void validateSceneInputs(const Volume& image, const YAML::Node& plans,
                         const YAML::Node& neighbors, const YAML::Node& spacing,
                         double extent);

// The options and report fields follow hayes_tracking.scene_evidence. Geometry
// stays fixed and all voxels in shared support are scored. A failed or
// resource-limited comparison is returned explicitly, never a fallback winner.
YAML::Node scoreScenes(const Volume& image, const YAML::Node& plans,
                       const YAML::Node& neighbors, const YAML::Node& spacing,
                       const YAML::Node& options);
struct ModelTiming {
    std::string background, bodyTemplate, status;
    double seconds = 0.;
};
YAML::Node compareScenes(const Volume& image, const YAML::Node& plans,
                         const YAML::Node& neighbors, const YAML::Node& spacing,
                         const YAML::Node& options,
                         std::vector<ModelTiming>* timings = nullptr);
bool validateDominanceRejection(const YAML::Node& result);

}  // namespace celluniverse::scene
