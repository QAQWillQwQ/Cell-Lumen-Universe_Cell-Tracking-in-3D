#pragma once
#include "SceneReviewCallbacks.hpp"
#include <functional>
#include <map>
#include <stdexcept>
#include <string>

namespace celluniverse::review {
using ImageDigest = std::function<std::string()>;
// One frame and one comparison callback per cache. Owning the callback makes
// callback identity explicit, rather than reusing a transient function address.
class VolumeReviewCache {
public:
    explicit VolumeReviewCache(SceneComparison compare);
private:
    SceneComparison compare_;
    std::map<std::string, YAML::Node> entries_;
    friend YAML::Node reviewVolumeSanity(const YAML::Node&, const YAML::Node&,
        const YAML::Node&, const YAML::Node&, VolumeReviewCache&, const std::string&,
        const ImageDigest&, const YAML::Node&);
};
class VolumeReviewFailure : public std::runtime_error {
public:
    VolumeReviewFailure(const std::string& message, const YAML::Node& audit);
    YAML::Node audit;
};
YAML::Node reviewVolumeSanity(const YAML::Node& parents, const YAML::Node& chosen,
    const YAML::Node& settings, const YAML::Node& spacing, VolumeReviewCache& cache,
    const std::string& phase, const ImageDigest& imageDigest,
    const YAML::Node& relatedSceneReview=YAML::Node(YAML::NodeType::Null));
YAML::Node linkActualSceneRepairs(const YAML::Node& audit,
    const YAML::Node& sceneReview, const YAML::Node& finalChosen);
}
