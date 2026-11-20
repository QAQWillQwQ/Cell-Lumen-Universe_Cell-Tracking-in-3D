#pragma once
#include "SceneContact.hpp"
#include <functional>

namespace celluniverse::history {
YAML::Node bodySupport(const YAML::Node& evidence, const std::string& name, int count);
Choice persistentSceneChoice(const YAML::Node& scenes, const YAML::Node& evidence,
                             const YAML::Node& structural, const YAML::Node& history,
                             bool competing = false);
// The callback must use raw images of the requested earlier frame. Traversal
// supplies the actual observed daughter bodies, never a duplicated mother.
using BasinEvidence = std::function<double(int, const YAML::Node&, const YAML::Node&)>;
YAML::Node historicalBasinSeparation(const YAML::Node& lineage, int frame,
                                    const YAML::Node& parents, const YAML::Node& indices,
                                    const YAML::Node& spacing, const BasinEvidence& basin,
                                    bool observedDivisionEndpoints = false);
}
