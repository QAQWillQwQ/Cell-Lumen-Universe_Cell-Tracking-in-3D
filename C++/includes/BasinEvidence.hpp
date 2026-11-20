#pragma once
#include "SceneEvidence.hpp"
#include <yaml-cpp/yaml.h>
namespace celluniverse::history {
// Exact historical 3D basin statistic from hayes_joint.physical_evidence._saddle.
// Reads the complete local ROI. Oversized or invalid inputs fail explicitly.
double basinSeparation(const scene::Volume& image, const YAML::Node& cells,
                       const YAML::Node& spacing);
}

