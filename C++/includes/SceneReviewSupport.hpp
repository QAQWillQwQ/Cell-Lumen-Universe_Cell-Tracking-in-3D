#pragma once
#include "SceneEvidence.hpp"
#include <yaml-cpp/yaml.h>
#include <map>
#include <optional>
#include <string>
#include <tuple>
#include <vector>
namespace celluniverse::review {
using ParentIndex=std::optional<int>;
using Allocation=std::tuple<ParentIndex,std::vector<int>,std::size_t>;
using ParentGeometry=std::pair<ParentIndex,scene::GeometryKey>;
struct SceneKey {
    std::vector<Allocation> allocation;
    std::vector<ParentGeometry> geometry;
    bool operator<(const SceneKey&) const;
};
struct PriorResult {YAML::Node priors,audit;};
struct Enumeration {YAML::Node scenes,outside;};
using Region=std::pair<std::string,std::string>;
using Competition=std::map<Region,YAML::Node>;
// All input documents remain read-only. Returned documents own their data.
YAML::Node optionsWithEndpoints(const YAML::Node& parents,const YAML::Node& candidates,
    const YAML::Node& hypotheses,double birthCost,double deathCost);
bool feasibleScene(const YAML::Node& scene,const std::vector<ParentIndex>& parents,
    const std::vector<int>& sources,const YAML::Node& outside);
SceneKey sceneKey(const YAML::Node& scene);
YAML::Node sceneKeyNode(const SceneKey&);
double cost(const YAML::Node& scene);
PriorResult structuralIdentityPriors(const YAML::Node& scenes,const YAML::Node& settings);
std::vector<std::string> independentScenes(const YAML::Node& scenes);
Enumeration enumerateScenes(const YAML::Node& chosen,const YAML::Node& options,
    const YAML::Node& merge,const YAML::Node& death,bool checkOutsideGeometry=true);
Competition identityCompetitionComponents(const YAML::Node& original,const YAML::Node& options,
    const std::vector<Region>& regions,const YAML::Node& parents);
void recordIdentityBasis(YAML::Node& evidence,const YAML::Node& audit);
void recordSolverSelection(YAML::Node& report,const YAML::Node& original,const YAML::Node& chosen);
void requireCompletedSceneEvidence(const YAML::Node&,const std::string& path="scene_review");
YAML::Node compactSceneReview(const YAML::Node&);
// Python default json.dumps separators; used for established proposal hashes.
std::string spacedJson(const YAML::Node&);
bool truth(const YAML::Node&);
YAML::Node get(const YAML::Node&,const std::string&);
}
