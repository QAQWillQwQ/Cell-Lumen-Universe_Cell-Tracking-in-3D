#include "SceneEvidence.hpp"
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <map>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>

namespace celluniverse::scene {
namespace {
const std::array<std::pair<const char*, const char*>, 6> models{{
    {"constant", "mask"}, {"constant", "smooth"}, {"affine", "mask"},
    {"affine", "smooth"}, {"quadratic", "mask"}, {"quadratic", "smooth"}}};
const char* heuristic =
    "Consensus across six declared fluorescence models; paired block mean exceeds two naive block standard errors, "
    "voxel validation error decreases, and BIC including nine geometry parameters per body improves. "
    "This is not a probability or a biological identity certificate. Geometry was not independently held out.";
YAML::Node sequence() { return YAML::Node(YAML::NodeType::Sequence); }
YAML::Node nullValue() { return YAML::Node(YAML::NodeType::Null); }
bool present(const YAML::Node& n) { return n.IsDefined() && !n.IsNull(); }
void require(bool condition, const char* message) {
    if (!condition) throw std::invalid_argument(message);
}
YAML::Node real(double value) {
    YAML::Node n(value);
    n.SetTag("tag:yaml.org,2002:float");
    return n;
}
YAML::Node text(const std::string& value) {
    YAML::Node n(value); n.SetTag("tag:yaml.org,2002:str"); return n;
}
YAML::Node texts(const std::vector<std::string>& values) {
    auto out=sequence(); for(const auto& value:values) out.push_back(text(value)); return out;
}
YAML::Node textGroups(const std::vector<std::vector<std::string>>& groups) {
    auto out=sequence(); for(const auto& group:groups) out.push_back(texts(group)); return out;
}
double priorNumber(const YAML::Node& n) {
    if(n.IsScalar() && n.Tag()!="!" && n.Tag()!="tag:yaml.org,2002:str") {
        const auto s=n.Scalar();
        if(s=="true" || s=="True" || s=="TRUE") return 1.;
        if(s=="false" || s=="False" || s=="FALSE") return 0.;
    }
    return n.as<double>();
}
YAML::Node direction(const YAML::Node& report, const std::string& winner,
                     const std::string& other) {
    for (const auto& pair : report["comparisons"]) {
        const auto left = pair["left"].as<std::string>();
        const auto right = pair["right"].as<std::string>();
        if (!((left == winner && right == other) || (left == other && right == winner))) continue;
        const double sign = left == other ? 1. : -1.;
        const double mean = sign * pair["equal_block_mean_delta"].as<double>();
        const double se = pair["equal_block_naive_se"].as<double>();
        const double cv = sign * pair["cv_normalized_mse_delta"].as<double>();
        const double bic = sign * pair["selected_geometry_bic_delta"].as<double>();
        YAML::Node result;
        result["winner"] = text(winner); result["other"] = text(other);
        result["paired_improvement"] = real(mean); result["paired_naive_se"] = real(se);
        result["cv_improvement"] = real(cv); result["selected_bic_improvement"] = real(bic);
        result["passes"] = mean > 2 * se && cv > 0 && bic > 0;
        return result;
    }
    throw std::invalid_argument("Missing comparison");
}
YAML::Node modelProof(const YAML::Node& report, const std::string& winner,
                      const std::string& other) {
    auto result = direction(report, winner, other);
    result["background"] = report["background"];
    result["template"] = report["template"];
    return result;
}
YAML::Node omittedModels(std::size_t completed) {
    auto result = sequence();
    for (std::size_t i = completed; i < models.size(); ++i) {
        YAML::Node model;
        model["background"] = models[i].first; model["template"] = models[i].second;
        result.push_back(model);
    }
    return result;
}
std::set<std::string> mapKeys(const YAML::Node& n) {
    require(n.IsMap(), "Expected mapping");
    std::set<std::string> keys;
    for (const auto& pair : n) keys.insert(pair.first.as<std::string>());
    return keys;
}
bool sameProof(const YAML::Node& saved, const YAML::Node& expected) {
    if (!saved.IsMap() || mapKeys(saved) != mapKeys(expected)) return false;
    for (const auto& pair : expected) {
        const auto key = pair.first.as<std::string>();
        if (key == "passes") {
            if (saved[key].as<bool>() != pair.second.as<bool>()) return false;
        } else if (key == "paired_improvement" || key == "paired_naive_se" ||
                   key == "cv_improvement" || key == "selected_bic_improvement") {
            if (saved[key].as<double>() != pair.second.as<double>()) return false;
        } else if (saved[key].as<std::string>() != pair.second.as<std::string>()) return false;
    }
    return true;
}
}

YAML::Node compareScenes(const Volume& image, const YAML::Node& plans,
                         const YAML::Node& neighbors, const YAML::Node& spacing,
                         const YAML::Node& options, std::vector<ModelTiming>* timings) {
    auto selected = present(options["selected_name"]) ? YAML::Clone(options["selected_name"]) : nullValue();
    if(isSceneName(selected)) selected.SetTag("tag:yaml.org,2002:str");
    const auto priors = options["motion_priors"];
    const auto requested = options["required_dominance"];
    std::vector<std::vector<std::string>> groups;
    YAML::Node representatives(YAML::NodeType::Map);
    std::map<std::string, std::vector<std::string>> groupMap;
    std::vector<std::string> representativeOrder, required;
    try {
        const double extent = sceneExtent(options);
        validateSceneInputs(image, plans, neighbors, spacing, extent);
        if (present(selected)) require(isSceneName(selected) && present(plans[selected.as<std::string>()]), "Selected scene not found");
        if (present(priors)) {
            require(priors.IsMap() && mapKeys(priors) == mapKeys(plans),
                    "Motion priors must give one finite value for every scene");
            for (const auto& pair : priors)
                require(isSceneName(pair.first) && std::isfinite(priorNumber(pair.second)), "Motion priors must give one finite value for every scene");
        }
        std::map<GeometryKey, std::vector<std::string>> grouped;
        for (const auto& plan : plans) grouped[geometryKey(plan.second)].push_back(plan.first.as<std::string>());
        for (auto& item : grouped) {
            auto& names = item.second;
            std::sort(names.begin(), names.end());
            groups.push_back(names);
            representatives[text(names.front())] = plans[names.front()];
            groupMap[names.front()] = names;
            representativeOrder.push_back(names.front());
        }
        if (present(requested)) {
            require(requested.IsSequence() && requested.size() == 2, "Required dominance must name two existing scenes");
            for (const auto& nameNode : requested) {
                require(isSceneName(nameNode), "Required dominance must name two existing scenes");
                const auto name = nameNode.as<std::string>();
                require(present(plans[name]), "Required dominance must name two existing scenes");
                for (const auto& group : groups)
                    if (std::find(group.begin(), group.end(), name) != group.end()) required.push_back(group.front());
            }
            require(required.size() == 2 && required[0] != required[1], "Required dominance needs distinct geometries");
        }
    } catch (const std::exception& error) {
        YAML::Node result;
        result["status"] = "invalid_input"; result["reason"] = error.what();
        result["selected_name"] = YAML::Clone(selected); result["changed"] = false;
        return result;
    }
    auto reports = sequence();
    for (const auto& model : models) {
        auto scorerOptions = YAML::Clone(options);
        scorerOptions["background"] = model.first; scorerOptions["template"] = model.second;
        const auto started = std::chrono::steady_clock::now();
        const auto report = scoreScenes(image, representatives, neighbors, spacing, scorerOptions);
        if (timings) timings->push_back({model.first, model.second, report["status"].as<std::string>(),
            std::chrono::duration<double>(std::chrono::steady_clock::now() - started).count()});
        reports.push_back(report);
        if (report["status"].as<std::string>() != "scored") {
            YAML::Node result;
            result["status"] = report["status"];
            result["reason"] = present(report["reason"]) ? report["reason"] : report["status"];
            result["selected_name"] = YAML::Clone(selected); result["changed"] = false;
            result["geometry_groups"] = textGroups(groups); result["model_reports"] = reports;
            result["heuristic"] = heuristic;
            result["memory_budget_bytes"] = present(report["memory_budget_bytes"]) ? report["memory_budget_bytes"] : nullValue();
            result["estimated_peak_bytes"] = present(report["estimated_peak_bytes"]) ? report["estimated_peak_bytes"] : nullValue();
            return result;
        }
        if (!required.empty()) {
            auto proof = modelProof(report, required[0], required[1]);
            if (!proof["passes"].as<bool>()) {
                YAML::Node result;
                result["status"] = "ruled_out"; result["selected_name"] = YAML::Clone(selected); result["changed"] = false;
                result["geometry_groups"] = textGroups(groups); result["model_reports"] = reports;
                result["heuristic"] = heuristic; result["required_dominance"] = texts(requested.as<std::vector<std::string>>());
                result["representative_dominance"] = texts(required); result["rejection_proof"] = proof;
                result["omitted_models"] = omittedModels(reports.size());
                result["reason"] = "A completed model disproves required all-model dominance. Remaining models cannot make this candidate eligible; no alternative winner is inferred.";
                return result;
            }
        }
    }
    YAML::Node dominance(YAML::NodeType::Map);
    std::vector<std::string> winners;
    for (const auto& name : representativeOrder) {
        auto comparisons = sequence(); bool passes = true;
        for (const auto& report : reports) {
            for (const auto& other : representativeOrder) {
                if (name == other) continue;
                auto proof = modelProof(report, name, other);
                passes = passes && proof["passes"].as<bool>();
                comparisons.push_back(proof);
            }
        }
        dominance[text(name)] = comparisons;
        if (passes) winners.push_back(name);
    }
    YAML::Node result;
    result["status"] = "needs_review"; result["selected_name"] = YAML::Clone(selected); result["changed"] = false;
    result["geometry_groups"] = textGroups(groups); result["model_reports"] = reports;
    result["dominance"] = dominance; result["heuristic"] = heuristic; result["reasons"] = sequence();
    if (winners.size() != 1) {
        result["reasons"].push_back("No unique scene dominates all alternatives across six models");
        return result;
    }
    const auto& identities = groupMap.at(winners.front());
    result["geometry_winner"] = texts(identities);
    std::string chosen;
    if (identities.size() == 1) chosen = identities.front();
    else if (present(priors)) {
        double minimum = priorNumber(priors[identities.front()]);
        for (const auto& name : identities) minimum = std::min(minimum, priorNumber(priors[name]));
        std::vector<std::string> best;
        for (const auto& name : identities) if (priorNumber(priors[name]) == minimum) best.push_back(name);
        if (best.size() != 1) {
            result["reasons"].push_back("Identical geometry has tied motion priors; identity remains ambiguous");
            return result;
        }
        chosen = best.front();
        result["identity_resolution"] = "Unique lowest caller-supplied motion prior among identical geometries";
    } else {
        result["reasons"].push_back("Identical geometry has multiple identity plans without motion priors");
        return result;
    }
    result["status"] = "selected"; result["selected_name"] = text(chosen);
    result["changed"] = present(selected) && selected.as<std::string>() != chosen;
    return result;
}

bool validateDominanceRejection(const YAML::Node& result) {
    require(result["status"].as<std::string>("") == "ruled_out" &&
            present(result["changed"]) && !result["changed"].as<bool>(),
            "Expected an unchanged, logically rejected comparison");
    const auto reports = result["model_reports"];
    require(reports.IsSequence() && reports.size() >= 1 && reports.size() <= models.size(), "Missing completed rejection models");
    for (std::size_t i = 0; i < reports.size(); ++i) {
        require(reports[i]["background"].as<std::string>() == models[i].first &&
                reports[i]["template"].as<std::string>() == models[i].second, "Rejection models are not an ordered prefix");
        require(reports[i]["status"].as<std::string>() == "scored", "A failed computation is not a dominance counterexample");
    }
    const auto omitted = result["omitted_models"];
    require(omitted.IsSequence() && omitted.size() == models.size() - reports.size(), "Omitted model ledger mismatch");
    for (std::size_t i = 0; i < omitted.size(); ++i)
        require(mapKeys(omitted[i]) == std::set<std::string>{"background", "template"} &&
                omitted[i]["background"].as<std::string>() == models[i + reports.size()].first &&
                omitted[i]["template"].as<std::string>() == models[i + reports.size()].second, "Omitted model ledger mismatch");
    const auto names = result["required_dominance"], groups = result["geometry_groups"];
    require(names.IsSequence() && names.size() == 2 && groups.IsSequence(), "Missing two required scene names");
    std::vector<std::string> representatives;
    for (const auto& name : names) {
        std::vector<std::string> found;
        for (const auto& group : groups) {
            if (!group.IsSequence() || group.size() == 0) continue;
            for (const auto& member : group) if (member.as<std::string>() == name.as<std::string>()) {
                found.push_back(group[0].as<std::string>()); break;
            }
        }
        require(found.size() == 1, "Ambiguous required scene representative");
        representatives.push_back(found.front());
    }
    require(representatives[0] != representatives[1] &&
            result["representative_dominance"].as<std::vector<std::string>>() == representatives,
            "Invalid required geometry pair");
    YAML::Node proof;
    for (std::size_t i = 0; i < reports.size(); ++i) {
        proof = modelProof(reports[i], representatives[0], representatives[1]);
        for (const char* field : {"paired_improvement", "paired_naive_se", "cv_improvement", "selected_bic_improvement"})
            require(std::isfinite(proof[field].as<double>()), "Nonfinite or invalid counterexample values");
        require(proof["paired_naive_se"].as<double>() >= 0, "Nonfinite or invalid counterexample values");
        if (i + 1 < reports.size()) require(proof["passes"].as<bool>(), "Rejection must stop at its first counterexample");
    }
    require(!proof["passes"].as<bool>(), "Saved comparison does not disprove required dominance");
    require(sameProof(result["rejection_proof"], proof), "Saved rejection proof differs from recorded model comparison");
    return true;
}
}
