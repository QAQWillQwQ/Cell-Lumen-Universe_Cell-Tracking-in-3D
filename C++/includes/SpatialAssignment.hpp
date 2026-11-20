#pragma once
#include <yaml-cpp/yaml.h>
#include <array>
#include <filesystem>
#include <functional>
#include <string>
#include <set>
#include <vector>
namespace celluniverse::assignment {
struct SparseProblem {
    int rows=0,columns=0;
    std::vector<int> indptr,indices;
    std::vector<double> data,costs,lower,upper,columnLower,columnUpper;
};
struct SolverOutcome {
    bool success=false;
    int status=-1;
    bool hasValues=false;
    std::vector<double> values;
    double objective=0,gap=0;
    std::string message;
};
using Solver = std::function<SolverOutcome(const SparseProblem&,double)>;
using ProgressSink = std::function<void(const YAML::Node&)>;
using CancellationCheck = std::function<void()>;
struct SolveSettings {
    double seconds=120.;
    std::filesystem::path checkpoint;
    ProgressSink progress;
    CancellationCheck cancelled;
    Solver solver;
};
struct SolveResult { YAML::Node chosen,report; };
struct ConflictResult {
    std::set<int> internal;
    std::set<std::pair<int,int>> external;
    YAML::Node details{YAML::NodeType::Sequence};
};
// Inspect only the supplied selection, retaining selected order in details.
// This is the same containment core used by the assignment cutting loop.
ConflictResult selectedConflicts(const YAML::Node& options,const std::vector<int>& chosen);
// Input documents are retained read-only for the duration of each call.
// The caller must not mutate them concurrently; returned chosen records are
// independent copies and never expose mutable aliases to the input options.
std::array<double,2> containment(const YAML::Node&,const YAML::Node&);
YAML::Node constraints(const YAML::Node& parents,const YAML::Node& candidates,const YAML::Node& options);
std::string inputDigest(const YAML::Node& parents,const YAML::Node& candidates,const YAML::Node& options);
SolveResult solveOptions(const YAML::Node& parents,const YAML::Node& candidates,const YAML::Node& options,const SolveSettings& settings={});
SolveResult solveAssignment(const YAML::Node& parents,const YAML::Node& candidates,const YAML::Node& hypotheses,double birthCost,double disappearanceCost,const SolveSettings& settings={});
SolverOutcome nativeHighs(const SparseProblem&,double seconds);
}
