#include "SceneComponent.hpp"
#include "SceneSharedIdentity.hpp"
#include "PythonJson.hpp"
#include <fstream>
#include <iostream>
#include <stdexcept>
using namespace celluniverse;
YAML::Node read(const char* path){std::ifstream in(path);if(!in)throw std::runtime_error("Fixture missing");return assignment::parseJson({std::istreambuf_iterator<char>(in),{}});}
int main(int argc,char** argv){try{if(argc!=3)throw std::invalid_argument("Expected shared and component fixtures");const auto shared=read(argv[1]),component=read(argv[2]);int passed=0;
for(int which=0;which<2;++which)for(int failure=0;failure<3;++failure){const auto& q=which?component:shared;const auto before=assignment::canonicalJson(q);std::size_t calls=0;int thrown=0;const auto fail=[&](){++thrown;if(failure==0)throw std::bad_alloc();if(failure==1)throw std::length_error("review budget contract");throw std::runtime_error("review IO contract");};const auto replay=[&](const char* kind){if(calls>=q["events"].size())throw std::logic_error("Missing event");const auto e=q["events"][calls++];if(e["kind"].as<std::string>()!=kind)throw std::logic_error("Event order changed");return assignment::immutableCopy(e["result"]);};const review::SceneComparison compare=[&](const auto&,const auto&,const auto&){return replay("compare");};const review::HistoricalSeparation history=[&](const auto&){return replay("history");};bool caught=false;
try{if(which){const review::ComponentSolver solve=[&](const auto&,const auto&,const auto&,double)->assignment::SolveResult{fail();throw std::logic_error("unreachable");};review::reviewComponents(q["parents"],q["candidates"],q["options"],q["chosen"],q["settings"],compare,history,{},solve);}else{const review::FixedGeometryScore score=[&](int,const auto&,const auto&)->std::pair<YAML::Node,YAML::Node>{fail();throw std::logic_error("unreachable");};review::reviewSharedFixedIdentities(q["parents"],q["candidates"],q["chosen"],q["settings"],compare,history,score);}}
catch(const std::bad_alloc&){caught=failure==0;}
catch(const std::length_error& e){caught=failure==1&&std::string(e.what())=="review budget contract";}
catch(const std::runtime_error& e){caught=failure==2&&std::string(e.what())=="review IO contract";}
if(!caught||thrown!=1||before!=assignment::canonicalJson(q))throw std::logic_error("Failure was swallowed, retried or mutated input");++passed;}
std::cout<<"{\"status\":\"passed\",\"passed\":"<<passed<<"}\n";return 0;}catch(const std::exception& error){std::cerr<<error.what()<<'\n';return 1;}}
