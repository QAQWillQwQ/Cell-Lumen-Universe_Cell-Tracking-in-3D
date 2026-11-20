#include "ResidualPull.hpp"
#include <cmath>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

using namespace celluniverse;
using namespace celluniverse::residual;
void require(bool value, const std::string& message) {
    if (!value) throw std::runtime_error(message);
}
struct Cancelled : std::runtime_error { using std::runtime_error::runtime_error; };
struct TraceFailure : std::runtime_error { using std::runtime_error::runtime_error; };

int main() {
    try {
        YAML::Node input = YAML::Load(R"(
parent:
  cell_id: "null"
  center_xyz: [6.0, 5.0, 4.0]
  shape_matrix: [[4.0, 0.0, 0.0], [0.0, 4.0, 0.0], [0.0, 0.0, 4.0]]
  note: preserve source metadata
settings:
  roi_extent_multiplier: 1.5
  screen_voxels: 64
  extra_body_penalty: 0.03
  motion_weight: 0.01
  volume_weight: 0.01
  minimum_axis: 0.5
  step_fractions: [0.0]
)");
        const std::string original = YAML::Dump(input);
        scene::Volume image;
        image.shapeZYX = {9, 11, 13};
        for (int z=0; z<9; ++z) for (int y=0; y<11; ++y) for (int x=0; x<13; ++x) {
            const double r2 = (x-6.)*(x-6.)+(y-5.)*(y-5.)+(z-4.)*(z-4.);
            image.values.push_back(20. + .1*x + .2*y + .3*z + 50.*std::exp(-r2/4.));
        }
        const Cell parent = cellFromNode(input["parent"]);
        const Cells seed{parent};
        Domain domain(image, parent, seed, input["settings"], Vec3(1.,1.,1.));
        const auto originalScore = domain.score(seed, true);
        std::vector<YAML::Node> events;
        std::string firstEvent;
        const auto result = pull(domain, seed, 95, parent, "h:test", input["settings"],
            [&](const YAML::Node& event) {
                if (events.empty()) firstEvent = YAML::Dump(event);
                events.push_back(event);
            });
        require(result.attempted == 18 && result.evaluated == 18 && result.accepted == 0,
                "One body and one zero step must evaluate 18 unchanged proposals");
        require(result.traceEvents == 21 && events.size() == 21, "Pull trace accounting differs");
        require(YAML::Dump(events.front()) == firstEvent, "Later scores mutated the first trace event");
        require(result.score["exact_full_roi"].as<bool>(), "Returned score is not exact on full ROI");
        require(std::abs(result.score["total"].as<double>()-originalScore["total"].as<double>()) < 1e-14,
                "Unchanged seed score differs");
        require(cellToNode(result.cells.at(0))["note"].as<std::string>() == "preserve source metadata",
                "Unchanged result lost metadata");
        require(!events.at(2)["proposed"][0]["note"].IsDefined(),
                "Perturbed proposal retained metadata discarded by Python geometry()");
        require(events.at(2)["accepted"][0]["note"].IsDefined(), "Rejected proposal modified accepted metadata");
        require(events.at(2)["operation"].as<std::string>() == "translation" &&
                events.at(2)["axis"].as<int>() == 0 && events.at(2)["search_round"].as<int>() == 0,
                "First proposal order differs");
        require(events.at(19)["operation"].as<std::string>() == "rotation" &&
                events.at(19)["axis"].as<int>() == 2, "Last proposal order differs");
        require(YAML::Dump(input) == original, "Scoring or pulling mutated caller YAML");

        auto noSteps = YAML::Clone(input["settings"]);
        noSteps["step_fractions"] = YAML::Node(YAML::NodeType::Sequence);
        const auto noSearch = pull(domain, seed, 95, parent, "empty_steps", noSteps);
        require(noSearch.attempted == 0 && noSearch.traceEvents == 3, "Empty search did not retain exact evaluations");

        auto impossible = YAML::Clone(input["settings"]);
        impossible["minimum_axis"] = 5.;
        Domain bounded(image, parent, seed, impossible, Vec3(1.,1.,1.));
        std::vector<YAML::Node> invalidEvents;
        const auto rejected = pull(bounded, seed, 95, parent, "outside", impossible,
            [&](const YAML::Node& event) { invalidEvents.push_back(event); });
        require(rejected.attempted == 18 && rejected.evaluated == 0 && rejected.accepted == 0,
                "Invalid trials were scored or accepted");
        for (std::size_t i=2; i<20; ++i) {
            require(!invalidEvents[i]["evaluated"].as<bool>() && invalidEvents[i]["cost_after"].IsNull() &&
                    invalidEvents[i]["terms"].IsMap() && invalidEvents[i]["terms"].size() == 0,
                    "Invalid proposal fabricated a residual score");
        }

        bool returned = false, caught = false;
        try {
            pull(domain, seed, 95, parent, "cancelled", input["settings"], {},
                 [] { throw Cancelled("requested cancellation"); });
            returned = true;
        } catch (const Cancelled&) { caught = true; }
        require(caught && !returned, "Cancellation returned a successful result");
        returned = caught = false;
        std::size_t writes = 0;
        try {
            pull(domain, seed, 95, parent, "io", input["settings"],
                 [&](const YAML::Node&) { if (++writes == 2) throw TraceFailure("trace write failed"); });
            returned = true;
        } catch (const TraceFailure&) { caught = true; }
        require(caught && !returned && writes == 2, "Trace failure returned a successful result");
        require(YAML::Dump(input) == original, "Failure path mutated caller YAML");
        std::cout << "Residual pull contracts passed: trace order, metadata, immutable inputs, invalid trials, cancellation and output failure\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
