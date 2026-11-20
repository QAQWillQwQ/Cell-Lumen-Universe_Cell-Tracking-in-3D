#include "SceneReviewSupport.hpp"
#include "SpatialAssignment.hpp"
#include "PythonJson.hpp"
#include <fstream>
#include <iostream>
#include <stdexcept>
using namespace celluniverse;
int main(int argc,char** argv){try{
    if(argc!=2)throw std::invalid_argument("Expected request path");std::ifstream input(argv[1]);if(!input)throw std::runtime_error("Cannot read fixture");std::string bytes((std::istreambuf_iterator<char>(input)),{});const auto request=assignment::parseJson(bytes);const auto before=assignment::canonicalJson(request);const auto op=request["operation"].as<std::string>();YAML::Node result;
    if(op=="options")result["options"]=review::optionsWithEndpoints(request["parents"],request["candidates"],request["hypotheses"],assignment::number(request["birth_cost"]),assignment::number(request["death_cost"]));
    else if(op=="feasible"){std::vector<review::ParentIndex> parents;for(const auto& p:request["parents"])parents.push_back(p.IsNull()?review::ParentIndex{}:review::ParentIndex{p.as<int>()});result["feasible"]=review::feasibleScene(request["scene"],parents,request["sources"].as<std::vector<int>>(),request["outside"]);}
    else if(op=="key")result["key"]=review::sceneKeyNode(review::sceneKey(request["scene"]));
    else if(op=="enumerate"){const auto e=review::enumerateScenes(request["chosen"],request["options"],request["merge"],request["death"],request["check_outside"].as<bool>(true));result["scenes"]=e.scenes;result["outside"]=e.outside;}
    else if(op=="priors"){const auto p=review::structuralIdentityPriors(request["scenes"],request["settings"]);result["priors"]=p.priors;result["audit"]=p.audit;}
    else if(op=="competition"){std::vector<review::Region> regions;for(const auto& r:request["regions"])regions.emplace_back(r[0].as<std::string>(),r[1].as<std::string>());result["components"]=YAML::Node(YAML::NodeType::Sequence);for(const auto& entry:review::identityCompetitionComponents(request["original"],request["options"],regions,request["parents"])){YAML::Node row;row["edge"].push_back(assignment::text(entry.first.first));row["edge"].push_back(assignment::text(entry.first.second));row["audit"]=entry.second;result["components"].push_back(row);}}
    else if(op=="solver_record"){auto report=assignment::immutableCopy(request["report"]);try{review::recordSolverSelection(report,request["original"],request["chosen"]);result["report"]=report;result["accepted"]=true;}catch(const std::invalid_argument& e){result["accepted"]=false;result["reason"]=assignment::text(e.what());}}
    else if(op=="identity_basis"){auto e=assignment::immutableCopy(request["evidence"]);review::recordIdentityBasis(e,request["audit"]);result["evidence"]=e;}
    else if(op=="spaced_json"){result["json"]=assignment::text(review::spacedJson(request["value"]));result["sha256"]=assignment::text(assignment::sha256(review::spacedJson(request["value"])));}
    else if(op=="completion"){try{review::requireCompletedSceneEvidence(request["value"]);result["accepted"]=true;}catch(const std::runtime_error& e){result["accepted"]=false;std::string reason=e.what();if(reason.rfind("Unverified dominance rejection",0)==0)reason=reason.substr(0,reason.find(": "));result["reason"]=assignment::text(reason);}}
    else if(op=="compact")result["value"]=review::compactSceneReview(request["value"]);
    else if(op=="conflicts"){const auto c=assignment::selectedConflicts(request["options"],request["selected"].as<std::vector<int>>());result["internal"]=YAML::Node(YAML::NodeType::Sequence);result["external"]=YAML::Node(YAML::NodeType::Sequence);for(int i:c.internal)result["internal"].push_back(i);for(const auto& p:c.external){YAML::Node row;row.push_back(p.first);row.push_back(p.second);result["external"].push_back(row);}result["details"]=c.details;}
    else throw std::invalid_argument("Unknown test operation");
    if(before!=assignment::canonicalJson(request))throw std::runtime_error("Library mutated fixture input");YAML::Node out;out["status"]="evaluated";out["result"]=result;std::cout<<assignment::canonicalJson(out)<<'\n';std::cout.flush();if(!std::cout)throw std::runtime_error("Failed writing result");return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
