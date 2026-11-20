#pragma once
#include "ResidualPull.hpp"
#include "SpatialAssignment.hpp"
#include <cstdint>
#include <functional>
#include <vector>

namespace celluniverse::tracking {
struct Seed {
    std::string kind;
    std::vector<std::size_t> sources;
    residual::Cells bodies;
};
using FrameSolver = std::function<assignment::SolveResult(
    const YAML::Node&,const YAML::Node&,const YAML::Node&,double,double)>;
using PullOperation = std::function<residual::PullResult(
    const residual::Domain&,const residual::Cells&,int,const residual::Cell&,
    const std::string&,const YAML::Node&,const residual::TraceSink&,
    const residual::CancellationCheck&)>;
struct TrackingContext {
    std::size_t domainMemoryBytes=512ULL*1024*1024;
    std::size_t regionMemoryBytes=512ULL*1024*1024;
    residual::TraceSink trace;
    assignment::ProgressSink progress;
    residual::CancellationCheck cancelled;
    assignment::SolveSettings assignment;
    // A native scene-review solver can replace initial assignment here. It
    // receives all original hypotheses before identities or edges are emitted.
    // Empty uses the verified native global assignment, not a Python wrapper.
    FrameSolver solve;
    // Optional native observer around the same pull; no altered search policy.
    PullOperation pull;
    timing::Recorder* timing=nullptr;
};
struct TrackResult {
    YAML::Node cells,edges,decision,hypotheses;
    std::int64_t nextId=0;
};
YAML::Node proposalCoverage(const YAML::Node& settings);
std::vector<std::size_t> nearestCandidates(const std::vector<double>& distances);
YAML::Node ellipsoidContact(const YAML::Node& left,const YAML::Node& right,
                           double rtol=1e-10,int maxIterations=100);
YAML::Node unionGroups(const YAML::Node& graph,const YAML::Node& groups);
std::vector<Seed> extraSeeds(const scene::Volume&,const residual::Cell& parent,
    const residual::Cells& candidates,const std::vector<std::size_t>& allowed,
    const residual::Domain&,const residual::Vec3& spacing,int frame,
    const TrackingContext& context={});
// Inputs are read-only. All output geometry/metadata is independent. Trace and
// cancellation failures propagate; no missing proposal is silently accepted.
TrackResult trackFrame(const scene::Volume&,const YAML::Node& previous,
    const YAML::Node& candidates,int frame,const YAML::Node& settings,
    const residual::Vec3& spacing,std::int64_t nextId,
    const TrackingContext& context={});
}
