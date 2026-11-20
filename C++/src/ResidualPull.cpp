#include "ResidualPull.hpp"
#include <cmath>
#include <chrono>
#include <memory>
#include <stdexcept>

namespace celluniverse::residual {
namespace {
YAML::Node text(const std::string& value) {
    YAML::Node node(value);
    node.SetTag("tag:yaml.org,2002:str");
    return node;
}
using Terms = std::shared_ptr<const YAML::Node>;
Terms observedScore(const Domain& domain, const Cells& cells, bool exact, const ScoreObserver& observer) {
    if (!observer) return std::make_shared<const YAML::Node>(domain.score(cells, exact));
    const auto started = std::chrono::steady_clock::now();
    Terms value;
    try { value = std::make_shared<const YAML::Node>(domain.score(cells, exact)); }
    catch (...) {
        try { observer(cells, exact, nullptr, std::chrono::duration<double>(std::chrono::steady_clock::now() - started).count()); } catch (...) {}
        throw;
    }
    observer(cells, exact, value.get(), std::chrono::duration<double>(std::chrono::steady_clock::now() - started).count());
    return value;
}
double total(const Terms& value) {
    const double result = (*value)["total"].as<double>();
    if (!std::isfinite(result)) throw std::runtime_error("Nonfinite pulling objective");
    return result;
}
}

PullResult pullWithObserver(const Domain& domain, const Cells& seed, int frame,
                const Cell& parent, const std::string& hypothesisId,
                const YAML::Node& settings, const TraceSink& trace,
                const CancellationCheck& cancelled, const ScoreObserver& observer) {
    timing::Scope searchTimer(domain.timingRecorder(), timing::Stage::PerturbationSearch);
    const auto fractions = settings["step_fractions"];
    if (!fractions.IsSequence()) throw std::invalid_argument("step_fractions must be a sequence");
    std::vector<double> steps;
    for (const auto& value : fractions) {
        const double fraction = value.as<double>();
        if (!std::isfinite(fraction)) throw std::invalid_argument("Nonfinite perturbation step");
        steps.push_back(fraction);
    }
    PullResult result;
    const auto score = [&](const Domain& scoringDomain, const Cells& cells, bool exact = false) { return observedScore(scoringDomain, cells, exact, observer); };
    Cells current = seed;
    auto best = score(domain, current);
    const auto seedExact = score(domain, current, true);
    const auto emit = [&](YAML::Node event) {
        timing::Scope traceTimer(domain.timingRecorder(), timing::Stage::TraceEmission);
        if (cancelled) cancelled();
        event["frame"] = frame;
        event["cell_id"] = text(parent.id);
        event["hypothesis_id"] = text(hypothesisId);
        event["previous"] = cellsToNode(Cells{parent});
        ++result.traceEvents;
        if (trace) trace(event);
    };
    const auto hypothesis = [&](const Cells& proposed, const Cells& accepted,
                                const Terms& terms, const YAML::Node& before,
                                double after, const std::string& decision,
                                const std::string& reason) {
        YAML::Node event;
        event["kind"] = "hypothesis";
        event["proposed"] = cellsToNode(proposed);
        event["accepted"] = cellsToNode(accepted);
        event["cost_before"] = YAML::Clone(before);
        event["cost_after"] = after;
        event["terms"] = YAML::Clone(*terms);
        event["decision"] = decision;
        event["reason"] = reason;
        event["roi"] = YAML::Clone(domain.description);
        emit(event);
    };
    hypothesis(current, current, seedExact, YAML::Node(YAML::NodeType::Null),
               total(seedExact), "evaluated",
               "Seed recomputed on every voxel before sampled search; retained as exact fallback");
    hypothesis(current, current, best, YAML::Node(YAML::NodeType::Null),
               total(best), "evaluated",
               "Seed evaluated on fixed search sample; global assignment pending");
    const double pi = std::acos(-1.);
    const char* operations[] = {"translation", "axis_scale", "rotation"};
    for (std::size_t round = 0; round < steps.size(); ++round) {
        for (std::size_t body = 0; body < current.size(); ++body) {
            for (const auto* operation : operations) {
                for (int axis = 0; axis < 3; ++axis) {
                    for (double sign : {-1., 1.}) {
                        if (cancelled) cancelled();
                        double amount = sign * steps[round];
                        const std::string op(operation);
                        if (op == "translation") amount *= cellRadius(parent, domain.spacing);
                        else if (op == "rotation") amount *= pi / 2.;
                        Cells trial = current;
                        trial[body] = perturb(trial[body], op, axis, amount, domain.spacing, domain.timingRecorder());
                        ++result.attempted;
                        YAML::Node event;
                        event["kind"] = "perturb";
                        event["proposed"] = cellsToNode(trial);
                        event["operation"] = op;
                        event["axis"] = axis;
                        event["amount"] = amount;
                        event["search_round"] = round;
                        event["cost_before"] = total(best);
                        if (!domain.valid(trial)) {
                            event["accepted"] = cellsToNode(current);
                            event["cost_after"] = YAML::Node(YAML::NodeType::Null);
                            event["terms"] = YAML::Node(YAML::NodeType::Map);
                            event["decision"] = "rejected";
                            event["reason"] = "Outside fixed ROI or minimum numerical axis; residual not evaluated";
                            event["evaluated"] = false;
                            emit(event);
                            continue;
                        }
                        auto value = score(domain, trial);
                        ++result.evaluated;
                        const double before = total(best);
                        const bool improved = total(value) < before - 1e-12;
                        if (improved) {
                            current = trial;
                            best = value;
                            ++result.accepted;
                        }
                        event["accepted"] = cellsToNode(current);
                        event["cost_before"] = before;
                        event["cost_after"] = total(value);
                        event["terms"] = YAML::Clone(*value);
                        event["decision"] = improved ? "accepted" : "rejected";
                        event["reason"] = improved
                            ? "Local objective improved; global assignment pending"
                            : "Local objective did not improve";
                        event["evaluated"] = true;
                        emit(event);
                    }
                }
            }
        }
    }
    auto exact = score(domain, current, true);
    if (total(exact) > total(seedExact) + 1e-12) {
        hypothesis(current, seed, exact, YAML::Node(total(seedExact)),
                   total(exact), "rejected",
                   "Sampled pulling worsened full ROI objective; exact seed restored");
        current = seed;
        exact = seedExact;
        result.seedRestored = true;
    }
    hypothesis(current, current, exact, YAML::Node(YAML::NodeType::Null),
               total(exact), "evaluated",
               "Finalist recomputed on every voxel of fixed ROI; global assignment pending");
    result.cells = std::move(current);
    result.score.reset(YAML::Clone(*exact));
    return result;
}
PullResult pull(const Domain& domain, const Cells& seed, int frame, const Cell& parent,
                const std::string& hypothesisId, const YAML::Node& settings,
                const TraceSink& trace, const CancellationCheck& cancelled) {
    return pullWithObserver(domain, seed, frame, parent, hypothesisId, settings, trace, cancelled, {});
}
}
