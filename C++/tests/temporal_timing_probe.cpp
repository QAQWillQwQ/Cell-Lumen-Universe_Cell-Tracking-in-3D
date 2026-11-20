#include "TemporalTiming.hpp"
#include "SceneNumerics.hpp"
#include "PythonJson.hpp"
#include <fstream>
#include <filesystem>
#include <iostream>
#include <map>
extern "C" void openblas_set_num_threads(int);
using namespace celluniverse;
Eigen::VectorXd vec(const YAML::Node& n){Eigen::VectorXd v(n.size());for(std::size_t i=0;i<n.size();++i)v[i]=assignment::number(n[i]);return v;}
Eigen::MatrixXd mat(const YAML::Node& n){std::size_t cols=n.size()?n[0].size():0;Eigen::MatrixXd m(n.size(),cols);for(std::size_t i=0;i<n.size();++i){if(n[i].size()!=cols)throw std::invalid_argument("Ragged matrix");m.row(i)=vec(n[i]);}return m;}
YAML::Node list(const Eigen::VectorXd& v){YAML::Node n(YAML::NodeType::Sequence);for(Eigen::Index i=0;i<v.size();++i)n.push_back(assignment::real(v[i]));return n;}
scene::Volume image(const YAML::Node& n){scene::Volume v;std::size_t count=1;for(int a=0;a<3;++a){auto d=n["shape_zyx"][a].as<std::size_t>();if(!d||d>100000000/count)throw std::invalid_argument("Invalid image shape");v.shapeZYX[a]=d;count*=d;}const auto path=n["raw_f64"].as<std::string>();if(std::filesystem::file_size(path)!=count*8)throw std::invalid_argument("Image length mismatch");v.values.resize(count);std::ifstream in(path,std::ios::binary);if(!in.read(reinterpret_cast<char*>(v.values.data()),count*8))throw std::runtime_error("Image read failed");return v;}
int main(int argc,char**argv){try{if(argc!=2)throw std::invalid_argument("Expected request JSON");openblas_set_num_threads(1);std::ifstream in(argv[1]);const auto r=assignment::parseJson(std::string(std::istreambuf_iterator<char>(in),{}));auto op=r["operation"].as<std::string>();YAML::Node out;std::map<int,scene::Volume> images;auto load=[&](int f)->const scene::Volume&{auto it=images.find(f);if(it!=images.end())return it->second;return images.emplace(f,image(r["images"][std::to_string(f)])).first->second;};
if(op=="window")out=list(temporal::bodyWindow(mat(r["xyz"]),r["cell"]));
else if(op=="texture")out=list(temporal::sourceTexture(image(r["image"]),r["source"],r["destination"],mat(r["xyz"]),r["neighbors"],r["deform"].as<bool>(false)));
else if(op=="score")out=temporal::scoreTimingTexture(mat(r["X"]),vec(r["y"]),mat(r["xyz"]),vec(r["spacing"]));
else if(op=="nnls")out=list(scene::rawNonnegativeLeastSquares(mat(r["X"]),vec(r["y"])));
else if(op=="evidence")out=temporal::timingEvidence(r["scores"]);
else if(op=="pairs")out=temporal::proposePairs(r["frame"].as<int>(),r["lineage"],r["registrations"]);
else if(op=="family")out=temporal::compareTimingFamily(r["frame"].as<int>(),r["family"],r["frames"],load,vec(r["spacing"]),r["memory_budget"].as<std::size_t>(512ULL*1024*1024));
else if(op=="review")out=temporal::reviewTimingCase(r["case"],r["frames"],load,vec(r["spacing"]));
else if(op=="acceptance")out=temporal::timingSceneAcceptance(r["case"]);
else if(op=="retime"){auto result=temporal::retime(r["lineage"],r["cases"],r["require_scene"].as<bool>(false));out["lineage"]=result.lineage;out["decisions"]=result.decisions;}
else throw std::invalid_argument("Unknown timing operation");std::cout<<assignment::canonicalJson(out)<<'\n';std::cout.flush();if(!std::cout)throw std::runtime_error("Incomplete output");return 0;
}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
