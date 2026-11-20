#pragma once
#include <array>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <exception>
#include <yaml-cpp/yaml.h>

namespace celluniverse::timing {
enum class Stage : std::size_t {
    RequestRead, ImageRead, DomainInitialization, SampledResidual, FullResidual,
    GeometryValidation, PerturbationGeometry, PerturbationSearch, TraceEmission,
    AssignmentAssembly, AssignmentSolve, SpatialConflictCheck, CheckpointIO,
    ResultSerialization, ResultWrite, Operation, Count
};

// Fixed-size counters: recording millions of calls does not retain millions
// of events. Concurrent threads accumulate work time, not process wall time.
class Recorder {
public:
    YAML::Node snapshot() const;
private:
    struct Counter {
        std::atomic<std::uint64_t> started{0}, finished{0}, failed{0};
        std::atomic<std::uint64_t> inclusiveNs{0}, exclusiveNs{0};
    };
    std::array<Counter, static_cast<std::size_t>(Stage::Count)> counters_{};
    friend class Scope;
};

class Scope {
public:
    Scope(Recorder* recorder, Stage stage) noexcept;
    ~Scope() noexcept;
    Scope(const Scope&) = delete;
    Scope& operator=(const Scope&) = delete;
    void fail() noexcept { failed_ = true; }
private:
    using Clock = std::chrono::steady_clock;
    Recorder* recorder_;
    Stage stage_;
    Scope* previous_ = nullptr;
    Clock::time_point started_{};
    std::uint64_t childNs_ = 0;
    int uncaught_ = 0;
    bool failed_ = false;
    static thread_local Scope* active_;
};
}  // namespace celluniverse::timing
