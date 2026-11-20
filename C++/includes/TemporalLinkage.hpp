#pragma once
#include "TemporalEvidence.hpp"
#include "SpatialAssignment.hpp"
#include <functional>
namespace celluniverse::temporal {
struct LinkageChoice {YAML::Node chosen,solver,model;};
struct LinkageSettings {
 std::string divisionModel="empirical_gaussian",referencePolicy="legacy";
 YAML::Node continuationEvidence;
 assignment::SolveSettings assignment;
 std::function<void(int,const YAML::Node&,const YAML::Node&,const YAML::Node&)> onFrame;
};
Eigen::Matrix3d bodyCovariance(const YAML::Node& cell,const Eigen::Matrix3d& spacing);
YAML::Node eventParameters(const YAML::Node& frames,const YAML::Node& edges,const Eigen::Matrix3d& spacing);
double gaussianCost(const Eigen::Vector3d& delta,const Eigen::Matrix3d& covariance);
double predictiveSeparation(const Eigen::Vector3d& delta,const Eigen::Matrix3d& parentCovariance,const Eigen::Matrix3d& quantization,const YAML::Node& model);
LinkageChoice chooseLinks(const YAML::Node& parents,const YAML::Node& children,const YAML::Node& frames,const YAML::Node& edges,const Eigen::Matrix3d& spacing,double volume,const YAML::Node& affinities,int frame,const std::string& divisionModel="empirical_gaussian",const YAML::Node& continuationSupport={},const YAML::Node& referenceEvents={},const assignment::SolveSettings& settings={});
YAML::Node referenceAfterBodyMerges(const YAML::Node& geometry,const YAML::Node& reference,const YAML::Node& reports);
YAML::Node referenceEventsForFrame(const YAML::Node& lineage,int frame,const YAML::Node& parents,const YAML::Node& children);
YAML::Node linkSequence(const YAML::Node& lineage,const YAML::Node& manifest,const YAML::Node& affinities,const LinkageSettings& settings={});
}
