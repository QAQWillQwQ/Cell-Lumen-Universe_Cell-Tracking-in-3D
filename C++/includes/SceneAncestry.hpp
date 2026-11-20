#pragma once
#include "ScenePersistence.hpp"

namespace celluniverse::history {
// Walk two distinct, fully recorded ancestor lines. The callback receives the
// actual simultaneous ancestor bodies; a common mother is never duplicated.
// Image IO, allocation and budget errors propagate to the caller.
YAML::Node ancestralBasinSeparation(const YAML::Node& lineage, int frame,
    const YAML::Node& parents, const YAML::Node& indices,
    const YAML::Node& spacing, const BasinEvidence& basin);
}
