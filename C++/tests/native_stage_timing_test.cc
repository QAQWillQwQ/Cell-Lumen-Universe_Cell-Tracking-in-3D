#include "NativeStageTiming.hpp"
#include "ResidualPull.hpp"
#include <cmath>
#include <iostream>
#include <stdexcept>
#include <thread>
#include <vector>

using namespace celluniverse;
void check(bool value, const char* message) { if (!value) throw std::runtime_error(message); }
YAML::Node stage(const YAML::Node& report, const std::string& name) {
    for (const auto& row : report["stages"]) if (row["stage"].as<std::string>() == name) return row;
    throw std::runtime_error("Missing timing stage " + name);
}
int main() {
    using timing::Scope; using timing::Stage; using timing::Recorder;
    static_assert(sizeof(Recorder) < 4096, "Recorder should retain only fixed aggregate counters");
    Recorder record, other;
    {
        Scope root(&record, Stage::Operation);
        {
            Scope nested(&record, Stage::SampledResidual);
            Scope middle(&other, Stage::Operation);
            Scope deepest(&record, Stage::FullResidual);
            auto active = record.snapshot();
            check(!active["complete"].as<bool>() && active["active_spans"].as<int>() == 3, "Active scopes must be incomplete");
        }
        try { Scope failed(&record, Stage::GeometryValidation); throw std::runtime_error("probe"); }
        catch (const std::runtime_error&) {}
        { Scope failed(&record, Stage::TraceEmission); failed.fail(); }
        { Scope unused(nullptr, Stage::CheckpointIO); }
    }
    auto report = record.snapshot();
    check(report["complete"].as<bool>() && report["failed_spans"].as<int>() == 2, "Failures and completion must remain separate");
    double exclusive = 0., percent = 0.;
    for (const auto& row : report["stages"]) {
        const auto self = row["exclusive_seconds"].as<double>();
        check(self >= 0. && self <= row["inclusive_seconds"].as<double>() + 1e-15, "Nonnegative nested accounting");
        exclusive += self; percent += row["exclusive_percent_of_recorded_work"].as<double>();
    }
    check(std::abs(exclusive - stage(report, "operation")["inclusive_seconds"].as<double>()) < 1e-12, "Nested time counted exactly once");
    check(std::abs(percent - 100.) < 1e-9, "Exclusive percentages sum to 100");
    check(other.snapshot()["complete"].as<bool>(), "Separate recorder completes independently");
    Recorder concurrent;
    std::vector<std::thread> threads;
    for (int n = 0; n < 3; ++n) threads.emplace_back([&] {
        for (int i = 0; i < 30; ++i) { Scope root(&concurrent, Stage::Operation); Scope child(&concurrent, Stage::AssignmentSolve); }
    });
    for (auto& thread : threads) thread.join();
    auto joined = concurrent.snapshot();
    check(joined["complete"].as<bool>() && stage(joined, "assignment_solve")["completed"].as<int>() == 90, "Thread scopes and counters stay independent");

    scene::Volume image; image.shapeZYX = {12,12,12}; image.values.resize(1728, 1.);
    const auto parent = residual::cellFromNode(YAML::Load("{cell_id: parent, center_xyz: [6,6,6], shape_matrix: [[4,0,0],[0,4,0],[0,0,4]]}"));
    const auto settings = YAML::Load("{roi_extent_multiplier: 1.5, screen_voxels: 100, minimum_axis: 0.5, extra_body_penalty: 0.03, motion_weight: 0.01, volume_weight: 0.01, step_fractions: [0.0]}");
    Recorder algorithm;
    const residual::Domain domain(image, parent, {parent}, settings, residual::Vec3::Ones(), 1024*1024, &algorithm);
    auto pulled = residual::pull(domain, {parent}, 1, parent, "test", settings);
    const auto metrics = algorithm.snapshot();
    check(metrics["complete"].as<bool>() && metrics["failed_spans"].as<int>() == 0, "Successful pull timing complete");
    check(stage(metrics,"residual_domain_initialization")["completed"].as<int>()==1, "One ROI initialization");
    check(stage(metrics,"sampled_residual_score")["completed"].as<std::size_t>()==1+pulled.evaluated, "Initial sample and each evaluated trial recorded");
    check(stage(metrics,"full_roi_residual_score")["completed"].as<int>()==2, "Both seed and finalist full ROI recorded");
    check(stage(metrics,"perturbation_geometry")["completed"].as<std::size_t>()==pulled.attempted, "Every geometric perturbation recorded");
    check(stage(metrics,"geometry_validation")["completed"].as<std::size_t>()==pulled.attempted, "Every validity check recorded");
    check(stage(metrics,"trace_emission")["completed"].as<std::size_t>()==pulled.traceEvents, "Every trace callback recorded");
    try {
        residual::pull(domain,{parent},1,parent,"bad-output",settings,[](const YAML::Node&){throw std::runtime_error("disk failure");});
        throw std::logic_error("Trace failure was swallowed");
    } catch(const std::runtime_error&) {}
    auto failed = algorithm.snapshot();
    check(stage(failed,"trace_emission")["failed"].as<int>()==1 && stage(failed,"perturbation_search")["failed"].as<int>()==1, "Failed output and enclosing search both recorded");
    std::cout << "Native aggregate timing contracts passed\n";
}
