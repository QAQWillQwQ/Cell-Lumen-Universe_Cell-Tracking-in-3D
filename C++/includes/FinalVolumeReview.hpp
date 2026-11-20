#pragma once
#include "NativeRunIO.hpp"
#include "SceneImageIO.hpp"
#include <functional>
#include <map>
namespace celluniverse::pipeline {
struct FinalFrameContext {
    YAML::Node previous, chosen;
    std::map<std::pair<std::string,std::size_t>,YAML::Node> bodies;
};
FinalFrameContext finalFrameContext(const YAML::Node& data,std::size_t index);
struct FinalVolumeServices {
    std::function<YAML::Node(const YAML::Node&,const YAML::Node&,const YAML::Node&,const YAML::Node&)> collect;
    std::function<scene::TiffWithDigest(const Path&,std::size_t)> imageReader;
    std::function<YAML::Node(const scene::TiffWithDigest&,const YAML::Node&,const YAML::Node&,const YAML::Node&,const YAML::Node&)> review;
};
YAML::Node runFinalVolumeReview(const Path& source,const Path& manifest,const YAML::Node& settings,
                               const Path& output,const IOOptions& = {},FinalVolumeServices = {},
                               std::size_t imageBudget=512ULL*1024*1024);
}

