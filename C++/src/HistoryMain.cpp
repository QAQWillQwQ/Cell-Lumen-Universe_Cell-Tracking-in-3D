#include "SceneContact.hpp"
#include "ScenePersistence.hpp"
#include "SceneAncestry.hpp"
#include "BasinEvidence.hpp"
#include "SceneImageIO.hpp"
#include "PythonJson.hpp"
#include <filesystem>
#include <fstream>
#include <iostream>
#include <memory>
#include <stdexcept>

extern "C" void openblas_set_num_threads(int);
int main(int argc,char** argv){
    if(argc!=2){std::cerr<<"Usage: history_review INPUT.json\n";return 2;}openblas_set_num_threads(1);
    using namespace celluniverse;YAML::Node result;int exitCode=0;
    try{
        std::ifstream stream(argv[1]);if(!stream)throw std::invalid_argument("Could not read history request");const std::string bytes((std::istreambuf_iterator<char>(stream)),{});const auto first=bytes.find_first_not_of(" \t\r\n");const auto request=first!=std::string::npos&&(bytes[first]=='{'||bytes[first]=='[')?assignment::parseJson(bytes):YAML::Load(bytes);
        const auto operation=request["operation"].as<std::string>();result["status"]="evaluated";
        if(operation=="contact"||operation=="persistent"){
            const auto outcome=operation=="contact"?history::contactSceneChoice(request["scenes"],request["evidence"],request["structural"],request["history"],request["competing"].as<bool>(false)):history::persistentSceneChoice(request["scenes"],request["evidence"],request["structural"],request["history"],request["competing"].as<bool>(false));
            result["winner"]=outcome.winner?assignment::text(*outcome.winner):YAML::Node(YAML::NodeType::Null);result["audit"]=assignment::immutableCopy(outcome.audit);
        }else if(operation=="independent")result["value"]=history::isIndependentContinuationScene(request["scene"]);
        else if(operation=="positive_bodies")result["value"]=history::positiveBodies(request["weights"],request["bodies"].as<int>(),request["perbody"].as<int>());
        else if(operation=="model_support")result["value"]=history::modelSupport(request["model"],request["representative"].as<std::string>());
        else if(operation=="body_support")result["value"]=history::bodySupport(request["evidence"],request["name"].as<std::string>(),request["count"].as<int>());
        else if(operation=="established"){const auto value=history::established(request["history"]);result["value"].push_back(value.first);result["value"].push_back(assignment::text(value.second));}
        else if(operation=="history"||operation=="ancestry"){
            bool observedDivisionEndpoints=false;
            if(request["observed_division_endpoints"].IsDefined()){
                const auto explicitValue=assignment::canonicalJson(request["observed_division_endpoints"]);
                if(explicitValue!="true"&&explicitValue!="false")throw std::invalid_argument("observed_division_endpoints must be an explicit boolean");
                observedDivisionEndpoints=explicitValue=="true";
            }
            std::size_t inputLimit=512ULL*1024*1024;
            if(request["image_input_limit_bytes"].IsDefined()){
                const auto limit=request["image_input_limit_bytes"];
                if(!assignment::integerNode(limit)||limit.Scalar().empty()||limit.Scalar()[0]=='-')throw std::invalid_argument("Image input limit must be a positive integer");
                inputLimit=limit.as<std::size_t>();if(!inputLimit)throw std::invalid_argument("Image input limit must be positive");
            }
            const auto directory=std::filesystem::absolute(argv[1]).parent_path();
            std::unique_ptr<scene::Volume> cached;int cachedFrame=0;
            const history::BasinEvidence basin=[&](int frame,const YAML::Node& cells,const YAML::Node& spacing){
                if(!cached||cachedFrame!=frame){
                    const auto images=request["images"];
                    if(!images.IsDefined()||!images.IsMap())throw std::invalid_argument("Historical raw TIFF images must be supplied by frame");
                    const auto spec=images[std::to_string(frame)];
                    if(!spec.IsDefined()||!spec.IsMap()||!spec["tiff"].IsDefined())throw std::invalid_argument("Missing raw TIFF for requested historical frame "+std::to_string(frame));
                    std::filesystem::path path(spec["tiff"].as<std::string>());if(path.is_relative())path=directory/path;
                    cached.reset(); // Do not hold two decoded volumes while loading a new frame.
                    cached=std::make_unique<scene::Volume>(scene::loadTiff(path,inputLimit));cachedFrame=frame;
                }
                return history::basinSeparation(*cached,cells,spacing);
            };
            result["value"]=operation=="ancestry"
                ?history::ancestralBasinSeparation(request["lineage"],request["frame"].as<int>(),request["parents"],request["indices"],request["spacing"],basin)
                :history::historicalBasinSeparation(request["lineage"],request["frame"].as<int>(),request["parents"],request["indices"],request["spacing"],basin,observedDivisionEndpoints);
        }
        else throw std::invalid_argument("Unknown history operation");
    }catch(const std::length_error& e){result.reset(YAML::Node(YAML::NodeType::Map));result["status"]="resource_limit";result["reason"]=assignment::text(e.what());exitCode=1;
    }catch(const std::bad_alloc&){result.reset(YAML::Node(YAML::NodeType::Map));result["status"]="resource_limit";result["reason"]="Native history allocation failed";exitCode=1;}
    catch(const std::exception& e){result.reset(YAML::Node(YAML::NodeType::Map));result["status"]="invalid_input";result["reason"]=assignment::text(e.what());exitCode=1;}
    try{std::cout<<assignment::canonicalJson(result)<<'\n';std::cout.flush();if(!std::cout)throw std::runtime_error("Could not write complete history report");}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}return exitCode;
}
