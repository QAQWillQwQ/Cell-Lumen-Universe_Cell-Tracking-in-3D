#pragma once
#include "StandaloneRuntimeProfileSelectorTypes.hpp"
#include <cmath>
#include <string>

namespace NeuralDomainProbe {
// This grants permission only to extract image features and check the frozen
// training domain. It does not authorize a model forward or change the profile.
inline bool eligible(bool enabled, int responseSchema, bool optIn,
                     bool selectorEnabled, bool needsPilot,
                     const StandaloneRuntimeProfileSelection &selection,
                     const std::string &activeProfile,
                     const std::string &modelProfile) {
    if (!enabled || responseSchema != 2 || !optIn || !selectorEnabled || needsPilot ||
        modelProfile.empty() || activeProfile != modelProfile || !selection.ambiguous ||
        !selection.selectedProfile.empty() || !selection.matchingProfiles.empty() ||
        selection.reason != "soft_evidence_margin_ambiguous") return false;
    const auto winner = selection.softProfileScores.find(modelProfile);
    if (winner == selection.softProfileScores.end() || !std::isfinite(winner->second)) return false;
    for (const auto &entry : selection.softProfileScores) {
        if (!std::isfinite(entry.second) || entry.second < 0 || entry.second > 1) return false;
        if (entry.first != modelProfile && entry.second >= winner->second) return false;
    }
    return selection.softProfileScores.size() > 1;
}
}
