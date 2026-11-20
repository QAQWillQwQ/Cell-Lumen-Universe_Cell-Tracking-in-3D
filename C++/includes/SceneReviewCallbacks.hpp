#pragma once
#include "SceneIdentity.hpp"
#include <yaml-cpp/yaml.h>
#include <functional>
#include <vector>
namespace celluniverse::review {
// Capture the caller-owned volume and spacing. Options are the native
// compareScenes options (extent, selected_name, motion_priors, etc.).
using SceneComparison=std::function<YAML::Node(const YAML::Node& plans,
    const YAML::Node& neighbors,const YAML::Node& options)>;
using HistoricalSeparation=std::function<YAML::Node(const std::vector<int>&)>;
struct ReviewPassResult {YAML::Node chosen,generated,audit;};
}
