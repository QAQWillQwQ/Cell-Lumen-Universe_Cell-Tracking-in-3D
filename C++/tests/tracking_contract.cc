#include "SceneTracking.hpp"
#include "PythonJson.hpp"
#include <cmath>
#include <iostream>
#include <limits>
#include <stdexcept>

using namespace celluniverse;
namespace {
int checked=0;
void require(bool ok,const char* why){if(!ok)throw std::runtime_error(why);++checked;}
template<class F>void rejects(F&& f,const char* why){bool failed=false;try{f();}catch(const std::exception&){failed=true;}require(failed,why);}
YAML::Node geometry(const char* id,double x){residual::Cell c{id,residual::Vec3(x,8,6),residual::Mat3::Identity()*4,nullptr};return residual::cellToNode(c);}
YAML::Node sequence(){return YAML::Node(YAML::NodeType::Sequence);}
}
int main(){try{
    scene::Volume image;image.shapeZYX={13,17,29};image.values.resize(13*17*29);
    for(int z=0;z<13;++z)for(int y=0;y<17;++y)for(int x=0;x<29;++x)image.values[(z*17+y)*29+x]=10+80*std::exp(-((x-8.2)*(x-8.2)+(y-8)*(y-8)+(z-6)*(z-6))/6.);
    auto settings=YAML::Load("{roi_extent_multiplier: 1.5, screen_voxels: 4096, minimum_axis: 0.5, extra_body_penalty: 0.03, motion_weight: 0.01, volume_weight: 0.01, step_fractions: [], search_radius_multiplier: 2.5, birth_cost: 0.6, disappearance_cost: 1.05, unobserved_penalty: 0.5}");
    auto previous=sequence(),candidates=sequence();auto p=geometry("p",8),c=geometry("d",8.2);
    auto metadata=YAML::Load("{truth: 'false', number: '0012', id: 'null'}");p["custom"]=metadata;c["custom"]=metadata;p["parent_id"]=assignment::text("grand");previous.push_back(p);candidates.push_back(c);
    YAML::Node input;input["previous"]=previous;input["candidates"]=candidates;input["settings"]=settings;const auto before=assignment::canonicalJson(input);
    auto traces=sequence();tracking::TrackingContext context;int calls=0;
    context.trace=[&](const YAML::Node& e){traces.push_back(assignment::immutableCopy(e));};
    context.solve=[&](const YAML::Node& prev,const YAML::Node& cand,const YAML::Node& h,double birth,double death){
        ++calls;require(assignment::canonicalJson(prev)==assignment::canonicalJson(previous),"solver parent input changed");require(assignment::canonicalJson(cand)==assignment::canonicalJson(candidates),"solver candidates changed");require(h.size()>=4,"solver did not receive complete construction");require(birth==.6&&death==1.05,"solver parameters changed");
        assignment::SolveResult result;result.chosen=sequence();result.chosen.push_back(assignment::immutableCopy(h[0]));result.report["status"]="contract_selected";return result;
    };
    auto result=tracking::trackFrame(image,previous,candidates,2,settings,residual::Vec3::Ones(),7,context);
    require(calls==1,"native review callback was not called once");require(result.cells.size()==1&&result.edges.size()==1,"callback selection ignored");require(result.cells[0]["cell_id"].as<std::string>()=="p","continuation identity changed");require(result.cells[0]["parent_id"].as<std::string>()=="grand","continuation ancestry changed");require(result.nextId==7,"continuation consumed an id");require(result.hypotheses.size()>=4,"hypotheses incomplete");require(assignment::canonicalJson(input)==before,"aliased input mutated");
    const auto savedTrace=assignment::canonicalJson(traces);result.cells[0]["center_xyz"][0]=999.;result.hypotheses[0]["cells"][0]["center_xyz"][0]=888.;require(assignment::canonicalJson(input)==before,"output geometry aliases input");require(assignment::canonicalJson(traces)==savedTrace,"output geometry aliases trace");
    for(int failure=0;failure<7;++failure){tracking::TrackingContext bad;bool solved=false;bad.solve=[&](const YAML::Node&,const YAML::Node&,const YAML::Node&,double,double)->assignment::SolveResult{solved=true;throw std::runtime_error("solver callback failure");};
        if(failure==0)bad.domainMemoryBytes=1;
        if(failure==1)bad.regionMemoryBytes=1;
        if(failure==2)bad.trace=[](const YAML::Node&){throw std::runtime_error("trace output failure");};
        if(failure==3)bad.cancelled=[](){throw std::runtime_error("cancelled");};
        if(failure==4)bad.pull=[](const residual::Domain&,const residual::Cells&,int,const residual::Cell&,const std::string&,const YAML::Node&,const residual::TraceSink&,const residual::CancellationCheck&)->residual::PullResult{throw std::bad_alloc();};
        if(failure==5)bad.progress=[](const YAML::Node&){throw std::runtime_error("progress failure");};
        rejects([&]{tracking::trackFrame(image,previous,candidates,2,settings,residual::Vec3::Ones(),7,bad);},"failed stage returned a result");require(solved==(failure==6),"assignment ran after upstream failure");require(assignment::canonicalJson(input)==before,"failure changed caller inputs");
    }
    const auto parent=residual::cellFromNode(previous[0]),candidate=residual::cellFromNode(candidates[0]);
    for(double high:{0.,-1.,std::numeric_limits<double>::infinity(),1.5,1000.}){
        residual::Domain domain(image,parent,{candidate},settings,residual::Vec3::Ones());auto desc=domain.description;desc["high_xyz_exclusive"][0]=high;
        rejects([&]{tracking::extraSeeds(image,parent,{candidate},{0},domain,residual::Vec3::Ones(),2);},"malformed public ROI accepted");
    }
    tracking::TrackingContext birth;birth.solve=[](const YAML::Node&,const YAML::Node& cand,const YAML::Node&,double,double){assignment::SolveResult out;out.chosen=sequence();YAML::Node h;h["parent_index"]=YAML::Node(YAML::NodeType::Null);h["source_indices"].push_back(0);h["cells"]=sequence();h["cells"].push_back(assignment::immutableCopy(cand[0]));h["kind"]="birth";h["hypothesis_id"]="test_birth";h["terms"]["total"]=.6;out.chosen.push_back(h);return out;};
    rejects([&]{tracking::trackFrame(image,sequence(),candidates,2,settings,residual::Vec3::Ones(),std::numeric_limits<std::int64_t>::max(),birth);},"identity overflow accepted");
    std::cout<<"{\"status\":\"passed\",\"checks\":"<<checked<<"}\n";return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
