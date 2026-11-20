#pragma once
#include <yaml-cpp/yaml.h>
#include <array>
#include <optional>
#include <string>
#include <utility>
namespace celluniverse::history {
struct Choice { std::optional<std::string> winner; YAML::Node audit; };
const std::array<std::pair<std::string,std::string>,6>& models();
bool isIndependentContinuationScene(const YAML::Node&);
std::pair<bool,std::string> established(const YAML::Node&);
YAML::Node positiveBodies(const YAML::Node& weights,int bodies,int perbody);
YAML::Node modelSupport(const YAML::Node& model,const std::string& representative);
Choice contactSceneChoice(const YAML::Node& scenes,const YAML::Node& evidence,
    const YAML::Node& structural,const YAML::Node& history,bool competing=false);
}
