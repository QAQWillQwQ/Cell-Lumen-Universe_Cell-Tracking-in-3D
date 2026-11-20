#pragma once
#include "TemporalEvidence.hpp"
#include <functional>
namespace celluniverse::temporal {
using ImageLoader=std::function<const scene::Volume&(int)>;
struct TimingResult {YAML::Node lineage,decisions;};
YAML::Node proposePairs(int frame,const YAML::Node& lineage,const YAML::Node& registrations);
Eigen::VectorXd bodyWindow(const Eigen::MatrixXd& xyz,const YAML::Node& cell);
Eigen::VectorXd sourceTexture(const scene::Volume& image,const YAML::Node& source,const YAML::Node& destination,const Eigen::MatrixXd& xyz,const YAML::Node& neighbors,bool deform=false);
YAML::Node scoreTimingTexture(const Eigen::MatrixXd& X,const Eigen::VectorXd& y,const Eigen::MatrixXd& xyz,const Eigen::Vector3d& spacing);
YAML::Node timingEvidence(const YAML::Node& scores);
YAML::Node compareTimingFamily(int frame,const YAML::Node& family,const YAML::Node& frames,const ImageLoader& images,const Eigen::Vector3d& spacing,std::size_t memoryBudgetBytes=512ULL*1024*1024);
YAML::Node reviewTimingCase(const YAML::Node& input,const YAML::Node& frames,const ImageLoader& images,const Eigen::Vector3d& spacing,double extent=1.5);
bool timingSceneAcceptance(const YAML::Node& input);
TimingResult retime(const YAML::Node& lineage,const YAML::Node& cases,bool requireSceneEvidence=false);
}
