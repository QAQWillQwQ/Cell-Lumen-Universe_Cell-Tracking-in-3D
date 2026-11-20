#include "ContinuationEvidence.hpp"
#include "PythonJson.hpp"
#include <fstream>
#include <iostream>
extern "C" void openblas_set_num_threads(int);
using namespace celluniverse;
int main(int argc,char**argv){try{if(argc!=2)throw std::invalid_argument("Expected request JSON");openblas_set_num_threads(1);std::ifstream in(argv[1]);const auto r=assignment::parseJson(std::string(std::istreambuf_iterator<char>(in),{}));const auto op=r["operation"].as<std::string>();const auto budget=r["memory_budget"].as<std::size_t>(512ULL*1024*1024);YAML::Node out;
if(op=="assignment"){const auto a=r["matrix"];auto rows=a.size(),cols=rows?a[0].size():r["empty_columns"].as<std::size_t>(0);Eigen::MatrixXd m(rows,cols);for(std::size_t i=0;i<rows;++i)for(std::size_t j=0;j<cols;++j)m(i,j)=assignment::number(a[i][j]);auto selected=temporal::rectangularAssignment(m,budget);out=YAML::Node(YAML::NodeType::Sequence);for(auto [i,j]:selected){YAML::Node pair(YAML::NodeType::Sequence);pair.push_back(i);pair.push_back(j);out.push_back(pair);}}
else if(op=="correspondence")out=temporal::bodyCorrespondence(r["cells"],r["baseline"],budget);
else if(op=="support")out=temporal::continuationSupport(r["frames"],r["baseline"],budget);
else throw std::invalid_argument("Unknown operation");std::cout<<assignment::canonicalJson(out)<<'\n';std::cout.flush();if(!std::cout)throw std::runtime_error("Incomplete output");return 0;
}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
