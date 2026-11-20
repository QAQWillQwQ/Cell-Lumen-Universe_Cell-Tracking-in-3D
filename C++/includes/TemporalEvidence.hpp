#pragma once
#include "SceneEvidence.hpp"
#include <Eigen/Core>
#include <vector>
namespace celluniverse::temporal {
struct TextureDescriptor {std::vector<double> intensity,weights;};
YAML::Node geometryId(const YAML::Node& cell);
TextureDescriptor textureDescriptor(const scene::Volume& image,const YAML::Node& cell,const YAML::Node& neighbors,const Eigen::Vector3d& spacing,int grid=21,double radius=1.5,std::size_t budget=512ULL*1024*1024);
YAML::Node textureAffinity(const TextureDescriptor& source,const TextureDescriptor& target);
Eigen::Vector2d appearanceFeatures(const YAML::Node& affinity);
YAML::Node featurePosterior(const YAML::Node& samples,const Eigen::VectorXd& priorMean,const Eigen::VectorXd& priorVariance);
double featureLogDensity(const Eigen::VectorXd& value,const YAML::Node& model);
YAML::Node calibrateAppearance(const YAML::Node& frames,const YAML::Node& edges,const YAML::Node& affinities,const YAML::Node& current);
double appearanceCost(const YAML::Node& affinity,const YAML::Node& model);
YAML::Node motionPosterior(const YAML::Node& frames,const YAML::Node& edges,const Eigen::Matrix3d& spacingMatrix);
double motionCost(const Eigen::Vector3d& delta,const YAML::Node& model);
// Shared with registration/timing; SciPy order=1, nearest, prefilter=False.
double sampleLinearNearest(const scene::Volume& image,const Eigen::Vector3d& xyz);
}
