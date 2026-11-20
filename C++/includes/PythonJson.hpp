#pragma once
#include <yaml-cpp/yaml.h>
#include <string>
namespace celluniverse::assignment {
// Compact Python json.dumps(..., sort_keys=True, ensure_ascii=True,
// allow_nan=False) encoding for checkpoint compatibility.
std::string canonicalJson(const YAML::Node&);
YAML::Node parseJson(const std::string&);
std::string sha256(const std::string&);
YAML::Node real(double);
YAML::Node text(const std::string&);
bool integerNode(const YAML::Node&);
double number(const YAML::Node&);
YAML::Node immutableCopy(const YAML::Node&);
}
