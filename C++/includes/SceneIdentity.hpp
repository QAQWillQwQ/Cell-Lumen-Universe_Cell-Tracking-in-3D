#pragma once
#include <yaml-cpp/yaml.h>
#include <functional>
#include <utility>
#include <vector>
namespace celluniverse::review {
using FixedGeometryScore=std::function<std::pair<YAML::Node,YAML::Node>(int,const std::vector<int>&,const YAML::Node&)>;
struct IdentityResult {YAML::Node replacement,generated,audit;};
// Callback must return actual exact full-ROI score and domain description,
// without fitting or mutating supplied fixed body geometry/metadata.
IdentityResult reviewFixedGeometryIdentities(const YAML::Node& scenes,const YAML::Node& outside,
    const YAML::Node& parents,const YAML::Node& candidates,const YAML::Node& settings,
    const FixedGeometryScore&,bool competitionRequiresReview=false,
    const YAML::Node& sharedIdentityEvidence=YAML::Node(YAML::NodeType::Null));
}
