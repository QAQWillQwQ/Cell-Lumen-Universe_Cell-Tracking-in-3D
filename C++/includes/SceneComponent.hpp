#pragma once
#include "SceneReviewCallbacks.hpp"
#include "SpatialAssignment.hpp"
#include <set>
#include <string>
namespace celluniverse::review {
using ComponentSolver=std::function<assignment::SolveResult(const YAML::Node& parents,
    const YAML::Node& candidates,const YAML::Node& options,double seconds)>;
struct ComponentResult {YAML::Node chosen,audit;};
bool observedContinuation(const YAML::Node& option);
ComponentResult reviewComponents(const YAML::Node& parents,const YAML::Node& candidates,
    const YAML::Node& options,const YAML::Node& chosen,const YAML::Node& settings,
    const SceneComparison&,const HistoricalSeparation&,
    const std::set<std::string>& protectedHypotheses={},const ComponentSolver& solve={});
}
