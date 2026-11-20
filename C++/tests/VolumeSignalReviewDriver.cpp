#include "VolumeSignalReview.hpp"
#include "VolumeSanityReview.hpp"
#include "SceneReviewSupport.hpp"
#include "PythonJson.hpp"
#include <cmath>
#include <fstream>
#include <iostream>
#include <memory>
using namespace celluniverse;
namespace {
YAML::Node untimed(const YAML::Node& value,bool nested=false){auto out=YAML::Node(YAML::NodeType::Map);for(const auto& field:value){const auto key=field.first.as<std::string>();if(key=="seconds"){const double x=assignment::number(field.second);if(!std::isfinite(x)||x<0)throw std::logic_error("Invalid measured time");continue;}if(!nested&&key=="reviews"){auto rows=YAML::Node(YAML::NodeType::Sequence);for(const auto& row:field.second)rows.push_back(untimed(row,true));out[key]=rows;}else out[key]=assignment::immutableCopy(field.second);}return out;}
}
int main(int argc,char** argv){try{
    if(argc!=2)throw std::invalid_argument("Expected fixture path");std::ifstream stream(argv[1]);if(!stream)throw std::runtime_error("Cannot read fixture");const std::string bytes((std::istreambuf_iterator<char>(stream)),{});const auto request=assignment::parseJson(bytes);const auto before=assignment::canonicalJson(request);auto results=YAML::Node(YAML::NodeType::Sequence);std::map<std::string,std::unique_ptr<review::VolumeReviewCache>> caches;YAML::Node events;std::size_t calls=0;
    const review::SceneComparison compare=[&](const YAML::Node& plans,const YAML::Node& neighbors,const YAML::Node& options){if(calls>=events.size())throw std::logic_error("Extra comparison");const auto event=events[calls++];YAML::Node query;query["plans"]=assignment::immutableCopy(plans);query["neighbors"]=assignment::immutableCopy(neighbors);query["options"]=assignment::immutableCopy(options);if(event["kind"].as<std::string>()!="compare"||assignment::canonicalJson(query)!=assignment::canonicalJson(event["query"]))throw std::logic_error("Comparison query or order differs");if(event["error_type"].IsDefined())throw std::runtime_error(event["reason"].as<std::string>());return assignment::immutableCopy(event["result"]);};
    const review::ImageDigest digest=[&](){if(calls>=events.size())throw std::logic_error("Extra image hash");const auto event=events[calls++];if(event["kind"].as<std::string>()!="digest")throw std::logic_error("Image digest order differs");return event["result"].as<std::string>();};
    for(const auto& q:request["calls"]){YAML::Node result;const auto operation=q["operation"].as<std::string>();events.reset(review::get(q,"events"));calls=0;try{if(operation=="collect")result["flags"]=collectVolumeTriggers(q["parents"],q["chosen"],q["settings"],q["spacing"]);else if(operation=="link")result["audit"]=untimed(review::linkActualSceneRepairs(q["audit"],q["scene_review"],q["final_chosen"]));else if(operation=="review"){const auto key=q["cache_id"].as<std::string>();auto& cache=caches[key];if(!cache)cache=std::make_unique<review::VolumeReviewCache>(compare);if(!q["phase"].IsScalar())throw std::invalid_argument("Invalid phase");result["audit"]=untimed(review::reviewVolumeSanity(q["parents"],q["chosen"],q["settings"],q["spacing"],*cache,q["phase"].as<std::string>(),digest,q["related"]));}else throw std::logic_error("Unknown operation");}
        catch(const review::VolumeReviewFailure& error){result["error_type"]="VolumeReviewFailure";result["audit"]=untimed(error.audit);}
        catch(const std::invalid_argument&){result["error_type"]="ValueError";}
        catch(const YAML::Exception&){result["error_type"]="ValueError";}
        if(operation=="review"){result["event_calls"]=calls;if(calls!=events.size())throw std::logic_error("Missing callback");}results.push_back(result);
    }if(before!=assignment::canonicalJson(request))throw std::logic_error("Input changed");YAML::Node out;out["status"]="evaluated";out["result"]=results;std::cout<<assignment::canonicalJson(out)<<'\n';std::cout.flush();if(!std::cout)throw std::runtime_error("Output failed");return 0;
}catch(const std::exception& error){std::cerr<<error.what()<<'\n';return 1;}}
