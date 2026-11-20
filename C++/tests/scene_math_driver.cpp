#include "SceneNumerics.hpp"
#include <yaml-cpp/yaml.h>
#include <iostream>
using namespace celluniverse::scene;
YAML::Node real(double value) {YAML::Node n(value);n.SetTag("tag:yaml.org,2002:float");return n;}
Eigen::MatrixXd mat(const YAML::Node& n) {int m=n.size(), k=m?n[0].size():0;Eigen::MatrixXd a(m,k);for(int i=0;i<m;++i)for(int j=0;j<k;++j)a(i,j)=n[i][j].as<double>();return a;}
YAML::Node matrix(const Eigen::MatrixXd& a) {YAML::Node n(YAML::NodeType::Sequence);for(int i=0;i<a.rows();++i) {YAML::Node row(YAML::NodeType::Sequence);for(int j=0;j<a.cols();++j)row.push_back(real(a(i,j)));n.push_back(row);}return n;}
YAML::Node vector(const Eigen::VectorXd& a) {YAML::Node n(YAML::NodeType::Sequence);for(int i=0;i<a.size();++i)n.push_back(real(a[i]));return n;}
int main(int argc,char** argv) {if(argc!=2){std::cerr<<"Usage: scene_numerics_driver INPUT.yaml\n";return 2;}try {auto n=YAML::LoadFile(argv[1]);auto op=n["op"].as<std::string>();YAML::Node r;
if(op=="fit") {auto bg=mat(n["bg"]),p=mat(n["positive"]);Eigen::VectorXd y(n["y"].size());for(int i=0;i<y.size();++i)y[i]=n["y"][i].as<double>();auto f=fit(bg,p,y,n["original_rows"].as<std::size_t>(0));r["background"]=vector(f.background);r["weights"]=vector(f.weights);}
else if(op=="qr")r["r"]=matrix(thinR(mat(n["a"])));
else if(op=="rank")r["rank"]=matrixRank(mat(n["a"]));
else if(op=="eigen")r["values"]=vector(symmetricEigenvalues(mat(n["a"])));
else if(op=="columns") {Eigen::Vector3d c;for(int i=0;i<3;++i)c[i]=n["center"][i].as<double>();r["columns"]=matrix(bodyColumns(mat(n["xyz"]),c,mat(n["shape"]),n["template"].as<std::string>()));}
YAML::Emitter e;e.SetDoublePrecision(17);e<<r;std::cout<<e.c_str()<<"\n";return 0;
}catch(const std::exception& e) {std::cerr<<e.what()<<"\n";return 1;}}
