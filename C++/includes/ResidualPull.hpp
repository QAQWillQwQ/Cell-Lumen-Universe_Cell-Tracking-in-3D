#pragma once
#include "ResidualDomain.hpp"
#include <cstddef>
#include <functional>

namespace celluniverse::residual {
using TraceSink = std::function<void(const YAML::Node&)>;
using CancellationCheck = std::function<void()>;
struct PullResult {
    Cells cells;
    YAML::Node score;
    std::size_t attempted = 0, evaluated = 0, accepted = 0, traceEvents = 0;
    bool seedRestored = false;
};

// Preserve Python operation order and exact-ROI fallback. Trace callbacks may
// throw on an output failure; cancellation and IO errors never become a score.
PullResult pull(const Domain&, const Cells& seed, int frame, const Cell& parent,
                const std::string& hypothesisId, const YAML::Node& settings,
                const TraceSink& trace = {}, const CancellationCheck& cancelled = {});
}
