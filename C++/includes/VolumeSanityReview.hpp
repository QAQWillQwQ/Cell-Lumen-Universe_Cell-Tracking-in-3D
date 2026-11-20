#pragma once

#include <yaml-cpp/yaml.h>

namespace celluniverse {
// Native numerical port of collect_volume_triggers, not an image reviewer.
// No GT, TIFF, Python process, identity edit or automatic split is involved.
// Input and output use the existing Python request schema and audit fields.
YAML::Node collectVolumeTriggers(const YAML::Node& parents,
                                const YAML::Node& chosen,
                                const YAML::Node& settings,
                                const YAML::Node& spacing);
}
