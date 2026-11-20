#pragma once
#include "ResidualPull.hpp"
namespace celluniverse::residual {
PullResult observePull(const Domain&, const Cells& seed, int frame, const Cell& parent,
                       const std::string& hypothesisId, const YAML::Node& settings,
                       const TraceSink& trace = {}, const CancellationCheck& cancelled = {});
YAML::Node summarizeSelection(const YAML::Node& pullEvents, const std::vector<std::string>& selectedHypotheses);
}
