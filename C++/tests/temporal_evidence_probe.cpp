#include "TemporalEvidence.hpp"
#include "PythonJson.hpp"
#include <fstream>
#include <iostream>
#include <filesystem>
extern "C" void openblas_set_num_threads(int);
using namespace celluniverse;
Eigen::VectorXd vector(const YAML::Node& n){Eigen::VectorXd v(n.size());for(std::size_t i=0;i<n.size();++i)v[i]=assignment::number(n[i]);return v;}
YAML::Node list(const std::vector<double>& v){YAML::Node n(YAML::NodeType::Sequence);for(double x:v)n.push_back(assignment::real(x));return n;}
scene::Volume image(const YAML::Node& n){scene::Volume v;std::size_t count=1;for(int a=0;a<3;++a){auto d=n["shape_zyx"][a].as<std::size_t>();if(!d||d>100000000/count)throw std::invalid_argument("Invalid fixture image dimensions");v.shapeZYX[a]=d;count*=d;}auto path=n["raw_f64"].as<std::string>();if(std::filesystem::file_size(path)!=count*8)throw std::invalid_argument("Fixture byte count differs");v.values.resize(count);std::ifstream in(path,std::ios::binary);if(!in.read(reinterpret_cast<char*>(v.values.data()),count*8))throw std::runtime_error("Fixture read incomplete");return v;}
temporal::TextureDescriptor texture(const YAML::Node& n){auto x=vector(n["intensity"]),w=vector(n["weights"]);return {std::vector<double>(x.data(),x.data()+x.size()),std::vector<double>(w.data(),w.data()+w.size())};}
int main(int argc,char** argv){try{if(argc!=2)throw std::invalid_argument("Provide one temporal fixture");openblas_set_num_threads(1);const auto r=YAML::LoadFile(argv[1]);const auto op=r["operation"].as<std::string>();YAML::Node out;
    if(op=="descriptor"){auto t=temporal::textureDescriptor(image(r["image"]),r["cell"],r["neighbors"],vector(r["spacing"]),r["grid"].as<int>(21),r["radius"].as<double>(1.5));out["intensity"]=list(t.intensity);out["weights"]=list(t.weights);}
    else if(op=="affinity")out=temporal::textureAffinity(texture(r["source"]),texture(r["target"]));
    else if(op=="features"){auto v=temporal::appearanceFeatures(r["affinity"]);out=list({v[0],v[1]});}
    else if(op=="feature_posterior")out=temporal::featurePosterior(r["samples"],vector(r["prior_mean"]),vector(r["prior_variance"]));
    else if(op=="feature_density")out=assignment::real(temporal::featureLogDensity(vector(r["value"]),r["model"]));
    else if(op=="calibrate")out=temporal::calibrateAppearance(r["frames"],r["edges"],r["affinities"],r["current"]);
    else if(op=="appearance_cost")out=assignment::real(temporal::appearanceCost(r["affinity"],r["model"]));
    else if(op=="motion_posterior"){Eigen::Matrix3d S;for(int i=0;i<3;++i)for(int j=0;j<3;++j)S(i,j)=assignment::number(r["spacing_matrix"][i][j]);out=temporal::motionPosterior(r["frames"],r["edges"],S);}
    else if(op=="motion_cost")out=assignment::real(temporal::motionCost(vector(r["delta"]),r["model"]));
    else if(op=="geometry_id")out=temporal::geometryId(r["cell"]);
    else if(op=="sample"){const auto v=image(r["image"]);out=YAML::Node(YAML::NodeType::Sequence);for(const auto& p:r["xyz"])out.push_back(assignment::real(temporal::sampleLinearNearest(v,vector(p))));}
    else throw std::invalid_argument("Unknown operation");
    std::cout<<assignment::canonicalJson(out)<<'\n';std::cout.flush();if(!std::cout)throw std::runtime_error("Incomplete temporal output");return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
