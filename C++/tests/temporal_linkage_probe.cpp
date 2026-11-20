#include "TemporalLinkage.hpp"
#include "PythonJson.hpp"
#include <fstream>
#include <iostream>
extern "C" void openblas_set_num_threads(int);
using namespace celluniverse;
Eigen::Vector3d vec(const YAML::Node& n){Eigen::Vector3d v;for(int i=0;i<3;++i)v[i]=assignment::number(n[i]);return v;}
Eigen::Matrix3d mat(const YAML::Node& n){Eigen::Matrix3d m;for(int i=0;i<3;++i)m.row(i)=vec(n[i]);return m;}
YAML::Node optional(const YAML::Node& n,const char* name){auto v=n[name];return v.IsDefined()?assignment::immutableCopy(v):YAML::Node();}
YAML::Node node(const Eigen::Matrix3d& m){YAML::Node n(YAML::NodeType::Sequence);for(int i=0;i<3;++i){YAML::Node r(YAML::NodeType::Sequence);for(int j=0;j<3;++j)r.push_back(assignment::real(m(i,j)));n.push_back(r);}return n;}
int main(int argc,char**argv){try{if(argc!=2)throw std::invalid_argument("Expected request JSON");openblas_set_num_threads(1);std::ifstream in(argv[1]);const auto r=assignment::parseJson(std::string(std::istreambuf_iterator<char>(in),{}));const auto op=r["operation"].as<std::string>();YAML::Node out;
if(op=="body")out=node(temporal::bodyCovariance(r["cell"],mat(r["S"])));
else if(op=="events")out=temporal::eventParameters(r["frames"],r["edges"],mat(r["S"]));
else if(op=="gaussian")out=assignment::real(temporal::gaussianCost(vec(r["delta"]),mat(r["covariance"])));
else if(op=="predictive")out=assignment::real(temporal::predictiveSeparation(vec(r["delta"]),mat(r["parent_covariance"]),mat(r["quantization"]),r["model"]));
else if(op=="choose"){auto result=temporal::chooseLinks(r["parents"],r["children"],r["frames"],r["edges"],mat(r["S"]),assignment::number(r["volume"]),r["affinities"],r["frame"].as<int>(),r["division_model"].as<std::string>("empirical_gaussian"),optional(r,"support"),optional(r,"reference"));out["chosen"]=result.chosen;out["solver"]=result.solver;out["model"]=result.model;}
else if(op=="merge_reference")out=temporal::referenceAfterBodyMerges(r["geometry"],r["reference"],r["reports"]);
else if(op=="reference")out=temporal::referenceEventsForFrame(r["lineage"],r["frame"].as<int>(),r["parents"],r["children"]);
else if(op=="sequence"){temporal::LinkageSettings settings;settings.divisionModel=r["division_model"].as<std::string>("empirical_gaussian");settings.referencePolicy=r["reference_policy"].as<std::string>("legacy");settings.continuationEvidence=optional(r,"continuation_evidence");out=temporal::linkSequence(r["lineage"],r["manifest"],r["affinities"],settings);}
else throw std::invalid_argument("Unknown linkage operation");std::cout<<assignment::canonicalJson(out)<<'\n';std::cout.flush();if(!std::cout)throw std::runtime_error("Incomplete output");return 0;
}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
