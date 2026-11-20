#pragma once
#include "SceneReviewCallbacks.hpp"
namespace celluniverse::review {
ReviewPassResult reviewMergedIdentities(const YAML::Node& parents,const YAML::Node& options,
 const YAML::Node& chosen,const YAML::Node& settings,const SceneComparison&,
 const HistoricalSeparation&);
}
