#include "TemporalEvidence.hpp"
#include "PythonJson.hpp"
#include <functional>
#include <iostream>
#include <limits>
using namespace celluniverse;
int main(){unsigned count=0;auto fails=[&](const std::function<void()>&f){try{f();}catch(const std::exception&){++count;return;}throw std::runtime_error("Expected explicit failure");};
scene::Volume image;image.shapeZYX={3,3,3};image.values.assign(27,2.);YAML::Node body=YAML::Load("{cell_id: a, center_xyz: [1,1,1], shape_matrix: [[1,0,0],[0,1,0],[0,0,1]]}");YAML::Node peers(YAML::NodeType::Sequence);const Eigen::Vector3d spacing=Eigen::Vector3d::Ones();
for(auto shape:{std::array<std::size_t,3>{0,3,3},std::array<std::size_t,3>{std::numeric_limits<std::size_t>::max(),3,3},std::array<std::size_t,3>{3,3,4}}){auto v=image;v.shapeZYX=shape;fails([&]{temporal::sampleLinearNearest(v,spacing);});}
fails([&]{temporal::sampleLinearNearest(image,{NAN,0,0});});auto v=image;v.values[13]=NAN;fails([&]{temporal::sampleLinearNearest(v,spacing);});
fails([&]{temporal::textureDescriptor(image,body,peers,{0,1,1});});fails([&]{temporal::textureDescriptor(image,body,peers,spacing,1);});fails([&]{temporal::textureDescriptor(image,body,peers,spacing,3,0);});fails([&]{temporal::textureDescriptor(image,body,peers,spacing,3,1.5,1);});fails([&]{temporal::textureDescriptor(image,body,peers,spacing,std::numeric_limits<int>::max());});
auto singular=assignment::immutableCopy(body);singular["shape_matrix"][0][0]=0;fails([&]{temporal::textureDescriptor(image,singular,peers,spacing);});peers.push_back(singular);fails([&]{temporal::textureDescriptor(image,body,peers,spacing);});peers=YAML::Node(YAML::NodeType::Sequence);
fails([&]{temporal::textureAffinity({{1},{0}},{{1},{1}});});fails([&]{temporal::textureAffinity({{1},{1}},{{1,2},{1,1}});});fails([&]{temporal::featurePosterior(YAML::Load("[[1,2,3]]"),Eigen::Vector2d::Zero(),Eigen::Vector2d::Ones());});fails([&]{temporal::motionCost(spacing,YAML::Load("{df: 3, scale: [[0,0,0],[0,1,0],[0,0,1]]}"));});
const auto before=assignment::canonicalJson(body);const auto result=temporal::textureDescriptor(image,body,peers,spacing,3);if(result.intensity.size()!=27||result.weights.size()!=27||assignment::canonicalJson(body)!=before)throw std::runtime_error("Valid descriptor changed source");++count;
std::cout<<"{\"status\":\"passed\",\"assertions\":"<<count<<"}\n";
}
