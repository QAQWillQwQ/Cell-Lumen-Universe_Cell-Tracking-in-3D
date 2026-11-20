#include "SceneIdentity.hpp"
#include "PythonJson.hpp"
#include <fstream>
#include <iostream>
#include <stdexcept>
using namespace celluniverse;
int main(int argc,char** argv){try{
    const bool contract=argc==3&&std::string(argv[1])=="--exception-contract";
    if(argc!=2&&!contract)throw std::invalid_argument("Expected fixture path");std::ifstream stream(argv[contract?2:1]);if(!stream)throw std::runtime_error("Cannot read fixture");std::string bytes((std::istreambuf_iterator<char>(stream)),{});const auto request=assignment::parseJson(bytes);const auto before=assignment::canonicalJson(request);std::size_t calls=0;
    if(contract){for(int kind=0;kind<3;++kind){calls=0;bool propagated=false;const review::FixedGeometryScore fail=[&](int,const std::vector<int>&,const YAML::Node&)->std::pair<YAML::Node,YAML::Node>{++calls;if(kind==0)throw std::bad_alloc();if(kind==1)throw std::length_error("fixture memory budget");throw std::runtime_error("fixture image IO failure");};try{review::reviewFixedGeometryIdentities(request["scenes"],request["outside"],request["parents"],request["candidates"],request["settings"],fail,request["competition_requires_review"].as<bool>(),request["shared_identity_evidence"]);}catch(const std::bad_alloc&){propagated=kind==0;}catch(const std::length_error&){propagated=kind==1;}catch(const std::runtime_error&){propagated=kind==2;}if(!propagated||calls!=1)throw std::runtime_error("Resource or IO failure was not propagated exactly once");if(before!=assignment::canonicalJson(request))throw std::runtime_error("Exception path mutated inputs");}std::cout<<"Identity exception contract passed\n";return 0;}
    const auto score=[&](int pi,const std::vector<int>& sources,const YAML::Node& cells){
        if(calls>=request["score_calls"].size())throw std::runtime_error("Unexpected extra score callback");const auto row=request["score_calls"][calls++];YAML::Node ids(YAML::NodeType::Sequence);for(int i:sources)ids.push_back(i);
        if(pi!=row["parent_index"].as<int>()||assignment::canonicalJson(ids)!=assignment::canonicalJson(row["source_indices"])||assignment::canonicalJson(cells)!=assignment::canonicalJson(row["cells"]))throw std::runtime_error("Score callback query order or fixed body differs from Python");
        if(row["error"].IsDefined())throw std::runtime_error(row["error"]["reason"].as<std::string>());
        // Reproduce only a deliberately malicious test callback mutation.
        if(assignment::canonicalJson(row["after_cells"])!=assignment::canonicalJson(cells))for(std::size_t i=0;i<cells.size();++i){auto target=cells[i];for(const auto& field:row["after_cells"][i])target[field.first.as<std::string>()]=assignment::immutableCopy(field.second);}
        return std::make_pair(assignment::immutableCopy(row["terms"]),assignment::immutableCopy(row["domain"]));
    };
    YAML::Node result;try{const auto out=review::reviewFixedGeometryIdentities(request["scenes"],request["outside"],request["parents"],request["candidates"],request["settings"],score,request["competition_requires_review"].as<bool>(),request["shared_identity_evidence"]);result["replacement"]=out.replacement;result["generated"]=out.generated;result["audit"]=out.audit;}
    catch(const std::invalid_argument& e){result["error_type"]="ValueError";result["reason"]=assignment::text(e.what());}
    result["score_calls"]=calls;if(calls!=request["score_calls"].size())throw std::runtime_error("Missing score callback");if(before!=assignment::canonicalJson(request))throw std::runtime_error("Identity function mutated input");YAML::Node output;output["status"]="evaluated";output["result"]=result;std::cout<<assignment::canonicalJson(output)<<'\n';std::cout.flush();if(!std::cout)throw std::runtime_error("Result output failed");return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
