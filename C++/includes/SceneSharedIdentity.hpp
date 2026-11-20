#pragma once
#include "SceneReviewCallbacks.hpp"
#include <set>
#include <string>
namespace celluniverse::review {
ReviewPassResult reviewSharedFixedIdentities(const YAML::Node& parents,
    const YAML::Node& candidates,const YAML::Node& chosen,const YAML::Node& settings,
    const SceneComparison&,const HistoricalSeparation&,const FixedGeometryScore&,
    const HistoricalSeparation& ancestralSeparation={},
    const std::set<std::string>& protectedHypotheses={});
}
