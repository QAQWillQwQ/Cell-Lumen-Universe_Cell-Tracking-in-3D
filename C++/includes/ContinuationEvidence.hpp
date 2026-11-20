#pragma once
#include <yaml-cpp/yaml.h>
#include <Eigen/Core>
#include <vector>
#include <utility>
namespace celluniverse::temporal {
std::vector<std::pair<std::size_t,std::size_t>> rectangularAssignment(const Eigen::MatrixXd&,std::size_t memoryBudgetBytes=512ULL*1024*1024);
YAML::Node bodyCorrespondence(const YAML::Node& cells,const YAML::Node& baseline,std::size_t memoryBudgetBytes=512ULL*1024*1024);
YAML::Node continuationSupport(const YAML::Node& frames,const YAML::Node& baseline,std::size_t memoryBudgetBytes=512ULL*1024*1024);
}
