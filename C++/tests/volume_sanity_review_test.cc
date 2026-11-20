#include "VolumeSanityReview.hpp"
#include <cmath>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
void check(bool ok, const char* message) {
    if (!ok) throw std::runtime_error(message);
}
YAML::Node body(double volume) {
    YAML::Node out;
    out["center_xyz"] = std::vector<double>{0, 0, 0};
    YAML::Node matrix(YAML::NodeType::Sequence);
    matrix.push_back(std::vector<double>{volume * volume, 0, 0});
    matrix.push_back(std::vector<double>{0, 1, 0});
    matrix.push_back(std::vector<double>{0, 0, 1});
    out["shape_matrix"] = matrix;
    return out;
}
YAML::Node policy() {
    YAML::Node out;
    auto p = out["volume_sanity_review"];
    p["schema"] = "volume_sanity_review_v1";
    p["same_frame_volume_ratio"] = std::vector<double>{.1, 3.5};
    p["continuation_volume_ratio"] = std::vector<double>{.25, 2.5};
    p["calibration_sha256"] = std::string(64, 'a'); // Test policy only.
    return out;
}
YAML::Node choices(const std::vector<double>& volumes, bool hasParent = false) {
    YAML::Node out(YAML::NodeType::Sequence);
    for (std::size_t i = 0; i < volumes.size(); ++i) {
        YAML::Node option;
        option["hypothesis_id"] = "h" + std::to_string(i);
        option["parent_index"] = hasParent ? YAML::Node(i) : YAML::Node(YAML::NodeType::Null);
        option["kind"] = hasParent ? "continuation" : "birth";
        option["source_indices"] = std::vector<int>{static_cast<int>(i)};
        YAML::Node cells(YAML::NodeType::Sequence);
        cells.push_back(body(volumes[i]));
        option["cells"] = cells;
        out.push_back(option);
    }
    return out;
}
bool hasTrigger(const YAML::Node& row, const std::string& expected) {
    for (const auto& t : row["triggers"])
        if (t.as<std::string>() == expected) return true;
    return false;
}
}

int main() {
    try {
        const YAML::Node empty(YAML::NodeType::Sequence);
        const YAML::Node spacing = YAML::Load("[1, 1, 4]");
        const auto settings = policy();
        check(celluniverse::collectVolumeTriggers(empty, empty, settings, spacing).size() == 0,
              "Empty frame should have no triggers");
        check(celluniverse::collectVolumeTriggers(YAML::Node(), YAML::Node(), YAML::Load("{}"), YAML::Node()).size() == 0,
              "Disabled policy must not validate unused geometry");
        check(celluniverse::collectVolumeTriggers(empty, choices({1, 1, 1, 1}), settings, spacing).size() == 0,
              "Equal bodies must not be flagged");
        auto sparse = celluniverse::collectVolumeTriggers(empty, choices({1, 100}), settings, spacing);
        check(sparse.size() == 1, "Sparse frame must still apply empirical limits");
        check(std::abs(sparse[0]["ratio_to_frame_median"].as<double>() - 1. / 50.5) < 1e-14,
              "Even median must use arithmetic volume average");
        check(sparse[0]["peer_reference_status"].as<std::string>() == "insufficient_peers",
              "Low sample status must remain explicit");
        check(hasTrigger(sparse[0], "frame_median_volume_below_calibrated_limit"),
              "Empirical small body trigger missing");
        YAML::Node parents(YAML::NodeType::Sequence);
        for (int i = 0; i < 4; ++i) parents.push_back(body(1));
        auto continuations = choices({8, 8, 8, 8}, true);
        auto growth = celluniverse::collectVolumeTriggers(parents, continuations, settings, spacing);
        check(growth.size() == 4, "Empirical growth should catch uniform growth despite zero peer spread");
        check(hasTrigger(growth[0], "continuation_volume_above_calibrated_limit"), "Growth trigger missing");
        for (auto option : continuations) option["kind"] = "division";
        check(celluniverse::collectVolumeTriggers(parents, continuations, settings, spacing).size() == 0,
              "Division must not use continuation growth threshold");
        for (auto option : continuations) {
            option["kind"] = "unobserved_continuation";
            option["source_indices"] = empty;
        }
        check(celluniverse::collectVolumeTriggers(parents, continuations, settings, spacing).size() == 0,
              "Unobserved continuation must not become a growth peer");
        auto invalid = choices({1});
        invalid[0]["cells"][0]["shape_matrix"][0][0] = -1;
        bool rejected = false;
        try { celluniverse::collectVolumeTriggers(empty, invalid, settings, spacing); }
        catch (const std::exception&) { rejected = true; }
        check(rejected, "Invalid shape must fail rather than return partial triggers");
        std::cout << "Native volume contract checks passed\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
