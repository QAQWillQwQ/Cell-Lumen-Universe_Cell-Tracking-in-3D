#pragma once
#include "SceneEvidence.hpp"
#include "NativeStageTiming.hpp"
#include <Eigen/Core>
#include <memory>
#include <string>
#include <vector>

namespace celluniverse::residual {
using Vec3 = Eigen::Vector3d;
using Mat3 = Eigen::Matrix3d;
struct Cell {
    std::string id;
    Vec3 center;
    Mat3 shape;
    // Never assign a YAML::Node member while sorting or replacing cells:
    // yaml-cpp assignment mutates referenced source documents.
    std::shared_ptr<const YAML::Node> metadata;
};
using Cells = std::vector<Cell>;
Cell cellFromNode(const YAML::Node&);
Cells cellsFromNode(const YAML::Node&);
YAML::Node cellToNode(const Cell&);
YAML::Node cellsToNode(const Cells&);
Vec3 spacingFromNode(const YAML::Node&);
Mat3 physicalShape(const Cell&, const Vec3& spacing);
double cellRadius(const Cell&, const Vec3& spacing);
Cell combine(const Cells&, const std::string& id);
Cell perturb(const Cell&, const std::string& operation, int axis, double amount,
             const Vec3& spacing, timing::Recorder* recorder = nullptr);

class Domain {
public:
    // The input volume is read without copying. This budget accounts for
    // additional ROI arrays, masks and score scratch buffers; it excludes
    // caller-owned input geometry, the decoded image and trace storage.
    // Exceeding the budget fails explicitly, without reducing support.
    Domain(const scene::Volume&, const Cell& parent, const Cells& candidates,
           const YAML::Node& settings, const Vec3& spacing,
           std::size_t memoryBudgetBytes = 512ULL * 1024 * 1024,
           timing::Recorder* recorder = nullptr);
    YAML::Node score(const Cells&, bool exact = false) const;
    bool valid(const Cells&) const;
    timing::Recorder* timingRecorder() const noexcept { return recorder_; }
    const Vec3 spacing;
    const Cell parent;
    const YAML::Node description;
private:
    struct Data;
    std::shared_ptr<const Data> data_;
    timing::Recorder* recorder_ = nullptr;
    Domain(std::shared_ptr<const Data>, const Cell&, const Vec3&, timing::Recorder*);
};
}
