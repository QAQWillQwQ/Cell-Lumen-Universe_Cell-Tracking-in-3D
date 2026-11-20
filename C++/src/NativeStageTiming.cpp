#include "NativeStageTiming.hpp"
#include <algorithm>

namespace celluniverse::timing {
thread_local Scope* Scope::active_ = nullptr;
namespace {
const char* names[] = {
    "request_read", "image_read", "residual_domain_initialization",
    "sampled_residual_score", "full_roi_residual_score", "geometry_validation",
    "perturbation_geometry", "perturbation_search", "trace_emission",
    "assignment_assembly", "assignment_solve", "spatial_conflict_check",
    "checkpoint_io", "result_serialization", "result_write", "operation"
};
YAML::Node real(double value) {
    YAML::Node node(value); node.SetTag("tag:yaml.org,2002:float"); return node;
}
}
Scope::Scope(Recorder* recorder, Stage stage) noexcept
    : recorder_(recorder), stage_(stage) {
    if (!recorder_) return;
    uncaught_ = std::uncaught_exceptions();
    previous_ = active_;
    active_ = this;
    recorder_->counters_[static_cast<std::size_t>(stage_)].started.fetch_add(1, std::memory_order_relaxed);
    started_ = Clock::now();
}
Scope::~Scope() noexcept {
    if (!recorder_) return;
    const auto raw = std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now() - started_).count();
    const auto ns = static_cast<std::uint64_t>(std::max<std::int64_t>(raw, 0));
    auto& counter = recorder_->counters_[static_cast<std::size_t>(stage_)];
    counter.inclusiveNs.fetch_add(ns, std::memory_order_relaxed);
    counter.exclusiveNs.fetch_add(ns - std::min(ns, childNs_), std::memory_order_relaxed);
    if (failed_ || std::uncaught_exceptions() > uncaught_)
        counter.failed.fetch_add(1, std::memory_order_relaxed);
    counter.finished.fetch_add(1, std::memory_order_release);
    active_ = previous_;
    // The closest same-recorder ancestor removes nested time exactly once,
    // even if a different recorder was used between the two scopes.
    for (auto* parent = previous_; parent; parent = parent->previous_) {
        if (parent->recorder_ == recorder_) { parent->childNs_ += ns; break; }
    }
}
YAML::Node Recorder::snapshot() const {
    YAML::Node out, stages(YAML::NodeType::Sequence);
    std::uint64_t totalSelf = 0, active = 0, failures = 0;
    for (std::size_t i = 0; i < counters_.size(); ++i) {
        const auto& counter = counters_[i];
        // Snapshot is authoritative only after callers have joined workers.
        // Concurrent snapshots are approximate, not completion certificates.
        const auto started = counter.started.load(std::memory_order_acquire);
        const auto finished = counter.finished.load(std::memory_order_acquire);
        const auto failed = counter.failed.load(std::memory_order_acquire);
        const auto inclusive = counter.inclusiveNs.load(std::memory_order_acquire);
        const auto exclusive = counter.exclusiveNs.load(std::memory_order_acquire);
        if (!started) continue;
        YAML::Node row;
        row["stage"] = names[i]; row["started"] = started;
        row["completed"] = finished; row["failed"] = failed;
        row["active"] = started > finished ? started - finished : 0;
        row["inclusive_seconds"] = real(inclusive * 1e-9);
        row["exclusive_seconds"] = real(exclusive * 1e-9);
        stages.push_back(row); totalSelf += exclusive;
        active += started > finished ? started - finished : 0; failures += failed;
    }
    for (auto row : stages) {
        row["exclusive_percent_of_recorded_work"] = totalSelf
            ? real(100. * row["exclusive_seconds"].as<double>() / (totalSelf * 1e-9))
            : real(0.);
    }
    out["schema"] = "native_stage_timing_v1";
    out["complete"] = active == 0;
    out["active_spans"] = active; out["failed_spans"] = failures;
    out["recorded_work_seconds"] = real(totalSelf * 1e-9);
    out["stages"] = stages;
    out["semantics"] = "Inclusive times overlap. Exclusive times subtract nested same-thread scopes and sum to recorded work. Concurrent thread work may exceed elapsed wall time. Snapshot after joining all workers; this report is not an accuracy certificate.";
    return out;
}
}  // namespace celluniverse::timing
