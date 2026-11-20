#include "ResidualDomain.hpp"
#include <array>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
using namespace celluniverse;
using namespace celluniverse::residual;
void check(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
int main(){
 try {
    const auto settings=YAML::Load("roi_extent_multiplier: 2.0\nscreen_voxels: 16\nextra_body_penalty: 0.03\nmotion_weight: 0.01\nvolume_weight: 0.01\nminimum_axis: 0.5\n");
    Cell wide;wide.id="guard";wide.center=Vec3::Zero();wide.shape=Mat3::Identity()*1e38;
    const auto maxInt=static_cast<std::size_t>(std::numeric_limits<std::int64_t>::max());
    unsigned rejected=0;
    const auto reject=[&](std::array<std::size_t,3> dimensions,std::size_t actual,const char* reason){
        scene::Volume image;image.shapeZYX=dimensions;image.values.assign(actual,1.);
        bool failed=false;
        try {Domain domain(image,wide,{wide},settings,Vec3::Ones());}
        catch(const std::invalid_argument& error){
            failed=std::string(error.what()).find(reason)!=std::string::npos;
            if(!failed)throw;
        }
        check(failed,"Invalid dimensions were not rejected before ROI conversion");++rejected;
    };
    // First case reproduced float-cast-overflow in the previous implementation:
    // double(INT64_MAX) == 2^63, while the backing vector is empty.
    reject({1,1,maxInt},0,"Image length");
    reject({1,maxInt,1},0,"Image length");
    reject({maxInt,1,1},0,"Image length");
    reject({1,1,maxInt+1},0,"integer range");
    reject({maxInt,2,2},0,"Image size overflow");
    reject({5,0,5},0,"integer range");
    reject({5,5,5},124,"Image length");
    reject({5,5,5},126,"Image length");
    scene::Volume valid;valid.shapeZYX={5,5,5};valid.values.assign(125,3.);
    Cell normal;normal.id="normal";normal.center=Vec3(2,2,2);normal.shape=Mat3::Identity();
    Domain domain(valid,normal,{normal},settings,Vec3::Ones());
    check(domain.description["full_voxels"].as<std::size_t>()==125,"Normal ROI changed");
    check(domain.score({normal},true)["total"].as<double>()==0.,"Normal constant image score changed");
    for(double center:{1e300,-1e300}){
        Cell far=normal;far.center=Vec3::Constant(center);bool failed=false;
        try {Domain d(valid,far,{far},settings,Vec3::Ones());}
        catch(const std::invalid_argument&){failed=true;}
        check(failed,"Out of range ROI endpoint was converted");++rejected;
    }
    std::cout<<"Dimension guards passed: "<<rejected<<" invalid requests rejected; normal ROI and score preserved\n";
    return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}

