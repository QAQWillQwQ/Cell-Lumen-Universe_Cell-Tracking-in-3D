#include "PerturbationAudit.hpp"
#include "PythonJson.hpp"
#include <iostream>
#include <stdexcept>
using namespace celluniverse;
using namespace residual;
struct Injected : std::runtime_error{using std::runtime_error::runtime_error;};
void need(bool v){if(!v)throw std::runtime_error("Native observer contract failed");}
int main(){
 try {
    scene::Volume image;image.shapeZYX={5,7,9};image.values.assign(315,3.);
    auto node=assignment::parseJson(R"({"cell_id":"parent","center_xyz":[4,3,2],"shape_matrix":[[4,0,0],[0,2.25,0],[0,0,1]],"note":"0012"})");
    auto settings=assignment::parseJson(R"({"roi_extent_multiplier":1.5,"screen_voxels":31,"extra_body_penalty":0.03,"motion_weight":0.01,"volume_weight":0.01,"minimum_axis":0.5,"step_fractions":[0.2]})");
    const Cell parent=cellFromNode(node);const Cells seed{parent};const auto before=assignment::canonicalJson(cellsToNode(seed));Domain domain(image,parent,seed,settings,Vec3(1,1,4));
    YAML::Node events(YAML::NodeType::Sequence);
    const auto plain=pull(domain,seed,4,parent,"test",settings);
    auto observed=observePull(domain,seed,4,parent,"test",settings,[&](const YAML::Node& e){events.push_back(assignment::immutableCopy(e));});
    need(assignment::canonicalJson(cellsToNode(plain.cells))==assignment::canonicalJson(cellsToNode(observed.cells)));
    need(assignment::canonicalJson(plain.score)==assignment::canonicalJson(observed.score));
    const auto summary=events[events.size()-1];need(summary["status"].as<std::string>()=="complete");
    std::size_t screen=0,full=0;
    pullWithObserver(domain,seed,4,parent,"test",settings,{}, {},[&](const Cells&,bool exact,const YAML::Node* score,double seconds){need(score&&seconds>=0);++(exact?full:screen);});
    need(screen==summary["score_calls"]["screen"]["calls"].as<std::size_t>()&&full==summary["score_calls"]["full_roi"]["calls"].as<std::size_t>());
    int failed=0,complete=0;bool caught=false;
    auto failureTrace=[&](const YAML::Node& e){if(e["kind"].as<std::string>()=="pull_summary"){if(e["status"].as<std::string>()=="failed")++failed;else ++complete;}else throw Injected("original write failure");};
    try{observePull(domain,seed,4,parent,"test",settings,failureTrace);}catch(const Injected& e){caught=std::string(e.what())=="original write failure";}
    need(caught&&failed==1&&complete==0);
    caught=false;
    try{observePull(domain,seed,4,parent,"test",settings,[](const YAML::Node&){throw std::runtime_error("secondary write failure");},[]{throw Injected("original cancellation");});}
    catch(const Injected& e){caught=std::string(e.what())=="original cancellation";}need(caught);
    caught=false;try{pullWithObserver(domain,seed,4,parent,"test",settings,{}, {},[](const Cells&,bool,const YAML::Node*,double){throw Injected("observer failure");});}catch(const Injected&){caught=true;}need(caught);
    auto invalid=assignment::immutableCopy(settings);invalid["step_fractions"]=false;events=YAML::Node(YAML::NodeType::Sequence);caught=false;
    try{observePull(domain,seed,4,parent,"test",invalid,[&](const YAML::Node& e){events.push_back(assignment::immutableCopy(e));});}catch(const std::invalid_argument&){caught=true;}
    need(caught&&events.size()==1&&events[0]["status"].as<std::string>()=="failed");
    caught=false;try{observePull(domain,seed,4,parent,"test",settings,[](const YAML::Node& e){if(e["kind"].as<std::string>()=="pull_summary")throw Injected("summary write failure");});}catch(const Injected&){caught=true;}need(caught);
    need(assignment::canonicalJson(cellsToNode(seed))==before);
    std::cout<<"8 native observer contracts passed\n";return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}

