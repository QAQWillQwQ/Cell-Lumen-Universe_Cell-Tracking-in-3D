#include "SceneTracking.hpp"
#include "VolumeRegions.hpp"
#include "PythonJson.hpp"
#include <algorithm>
#include <cmath>
#include <map>
#include <numeric>
#include <set>
#include <stdexcept>

extern "C" void dgesv_(const int*,const int*,double*,const int*,int*,double*,const int*,int*);
namespace celluniverse::tracking {
namespace {
using assignment::real;using assignment::text;using assignment::number;using assignment::immutableCopy;
using residual::Cell;using residual::Cells;using residual::Vec3;using residual::Mat3;
YAML::Node sequence(){return YAML::Node(YAML::NodeType::Sequence);}
template<class T>YAML::Node integers(const T& values){auto out=sequence();for(const auto value:values)out.push_back(value);return out;}
YAML::Node vector(const Vec3& values){auto out=sequence();for(int i=0;i<3;++i)out.push_back(real(values[i]));return out;}
YAML::Node event(int frame,const Cell& parent,const char* kind,const char* id,const char* reason){YAML::Node e;e["frame"]=frame;e["cell_id"]=text(parent.id);e["kind"]=kind;e["hypothesis_id"]=id;e["previous"]=residual::cellsToNode({parent});e["proposed"]=sequence();e["accepted"]=sequence();e["cost_before"]=YAML::Node(YAML::NodeType::Null);e["cost_after"]=YAML::Node(YAML::NodeType::Null);e["terms"]=YAML::Node(YAML::NodeType::Map);e["decision"]="evaluated";e["reason"]=reason;return e;}
void emit(const TrackingContext& ctx,const YAML::Node& e){if(ctx.cancelled)ctx.cancelled();if(ctx.trace)ctx.trace(e);}
Mat3 inverse(const Mat3& source){Mat3 a=source,b=Mat3::Identity();int n=3,k=3,p[3],info=0;dgesv_(&n,&k,a.data(),&n,p,b.data(),&n,&info);if(info)throw std::runtime_error("Singular proposal shape matrix");return b;}
double quadratic(const Vec3& d,const Mat3& inv){double out=0;for(int i=0;i<3;++i)for(int j=0;j<3;++j)out+=(d[i]*inv(i,j))*d[j];return out;}
double rounded(double x){const double low=std::floor(x),part=x-low;return low+((part>.5||(part==.5&&std::fmod(low,2.)!=0))?1.:0.);}
int basinAt(const RegionResult& result,const Vec3& center,const Vec3& lo){std::array<std::size_t,3> xyz;for(int i=0;i<3;++i){const double r=rounded(center[i]-lo[i]);if(!std::isfinite(r)||r<0||r>=static_cast<double>(result.shapeZYX[2-i]))return 0;xyz[i]=static_cast<std::size_t>(r);}return result.labels[(xyz[2]*result.shapeZYX[1]+xyz[1])*result.shapeZYX[2]+xyz[0]];}
Cells selectedCells(const Cells& candidates,const std::vector<std::size_t>& sources){Cells out;for(auto index:sources)out.push_back(candidates.at(index));return out;}
YAML::Node candidateIds(const Cells& candidates,const std::vector<std::size_t>& sources){auto out=sequence();for(auto i:sources)out.push_back(text(candidates.at(i).id));return out;}
}
YAML::Node unionGroups(const YAML::Node& graph,const YAML::Node& groups){
    std::map<int,int> roots;std::map<int,std::set<int>> members;std::map<int,std::set<std::size_t>> owned;
    std::map<int,std::set<std::size_t>> supplied;for(const auto& e:groups)for(const auto& x:e.second)supplied[e.first.as<int>()].insert(x.as<std::size_t>());
    std::set<std::vector<std::size_t>> seen;
    for(const auto& node:graph["regions"]){const int id=node["id"].as<int>();roots[id]=id;members[id]={id};owned[id]=supplied[id];seen.emplace(owned[id].begin(),owned[id].end());}
    const auto find=[&](int i){while(roots.at(i)!=i){roots[i]=roots.at(roots.at(i));i=roots.at(i);}return i;};
    const auto edges=graph["edges"];std::vector<std::size_t> order(edges.size());std::iota(order.begin(),order.end(),0);
    std::stable_sort(order.begin(),order.end(),[&](auto a,auto b){return number(edges[a]["saddle"])>number(edges[b]["saddle"]);});
    auto out=sequence();
    for(std::size_t begin=0;begin<order.size();){const double level=number(edges[order[begin]]["saddle"]);std::size_t end=begin+1;while(end<order.size()&&number(edges[order[end]]["saddle"])==level)++end;std::set<int> touched;
        for(auto at=begin;at<end;++at){const auto edge=edges[order[at]];int a=find(edge["left"].as<int>()),b=find(edge["right"].as<int>());if(a==b)continue;if(a>b)std::swap(a,b);roots[b]=a;members[a].insert(members[b].begin(),members[b].end());members.erase(b);owned[a].insert(owned[b].begin(),owned[b].end());owned.erase(b);touched.insert(a);}
        std::set<int> current;for(auto t:touched)current.insert(find(t));
        for(auto root:current){std::vector<std::size_t> sources(owned[root].begin(),owned[root].end());if(sources.size()<=2||seen.count(sources))continue;seen.insert(sources);YAML::Node item;item["regions"]=integers(members[root]);item["sources"]=integers(sources);item["saddle"]=real(level);out.push_back(item);}begin=end;
    }return out;
}
std::vector<Seed> extraSeeds(const scene::Volume& volume,const Cell& parent,const Cells& candidates,
    const std::vector<std::size_t>& allowed,const residual::Domain& domain,const Vec3& spacing,int frame,const TrackingContext& ctx){
    Vec3 lo,hi;scene::Volume raw;std::size_t count=1;
    for(int i=0;i<3;++i){lo[i]=number(domain.description["low_xyz"][i]);hi[i]=number(domain.description["high_xyz_exclusive"][i]);if(!std::isfinite(lo[i])||!std::isfinite(hi[i])||lo[i]<0||hi[i]<=lo[i]||hi[i]>static_cast<double>(volume.shapeZYX[2-i])||std::floor(lo[i])!=lo[i]||std::floor(hi[i])!=hi[i])throw std::invalid_argument("Invalid proposal ROI bounds");raw.shapeZYX[2-i]=static_cast<std::size_t>(hi[i]-lo[i]);if(raw.shapeZYX[2-i]>ctx.regionMemoryBytes/sizeof(double)/count)throw std::length_error("Proposal ROI exceeds region memory budget");count*=raw.shapeZYX[2-i];}
    const std::size_t cropBytes=count*sizeof(double);if(cropBytes>=ctx.regionMemoryBytes)throw std::length_error("Proposal ROI leaves no region workspace budget");raw.values.reserve(count);
    for(std::size_t z=static_cast<std::size_t>(lo[2]);z<static_cast<std::size_t>(hi[2]);++z)for(std::size_t y=static_cast<std::size_t>(lo[1]);y<static_cast<std::size_t>(hi[1]);++y)for(std::size_t x=static_cast<std::size_t>(lo[0]);x<static_cast<std::size_t>(hi[0]);++x)raw.values.push_back(volume.values.at((z*volume.shapeZYX[1]+y)*volume.shapeZYX[2]+x));
    const double sigma=residual::cellRadius(parent,spacing)*.25;
    // All three original proposal families use exactly the same pure region
    // computation. Reuse its immutable result without changing proposal order.
    const auto region=regions(raw,sigma,spacing,ctx.regionMemoryBytes-cropBytes);
    const auto graph=region.graph;std::map<int,Vec3> peaks;std::vector<int> nodeOrder;
    for(const auto& node:graph["regions"]){const int id=node["id"].as<int>();Vec3 p;for(int i=0;i<3;++i)p[i]=number(node["peak_local_xyz"][i])+lo[i];peaks.emplace(id,p);nodeOrder.push_back(id);}
    std::map<int,std::vector<std::size_t>> groups;for(auto ci:allowed){const int label=basinAt(region,candidates.at(ci).center,lo);if(label)groups[label].push_back(ci);}
    std::vector<Seed> extra;std::set<std::size_t> available(allowed.begin(),allowed.end());
    if(!nodeOrder.empty()&&!candidates.empty()&&!allowed.empty()){
        std::map<int,std::size_t> owners;std::vector<Mat3> inverses;for(const auto& c:candidates)inverses.push_back(inverse(c.shape));
        for(auto id:nodeOrder){std::size_t best=0;double bestDistance=quadratic(peaks.at(id)-candidates[0].center,inverses[0]);for(std::size_t ci=1;ci<candidates.size();++ci){const double d=quadratic(peaks.at(id)-candidates[ci].center,inverses[ci]);if(d<bestDistance){best=ci;bestDistance=d;}}owners[id]=best;}
        const Mat3 tensor=parent.shape*std::pow(.5,2./3.);auto recorded=sequence();
        for(const auto& edge:graph["edges"]){const int left=edge["left"].as<int>(),right=edge["right"].as<int>();const auto li=owners.at(left),ri=owners.at(right);if(!available.count(li)||!available.count(ri))continue;std::set<std::size_t> sources{li,ri};const auto leftGroup=groups.find(left),rightGroup=groups.find(right);if(leftGroup!=groups.end())sources.insert(leftGroup->second.begin(),leftGroup->second.end());if(rightGroup!=groups.end())sources.insert(rightGroup->second.begin(),rightGroup->second.end());std::vector<std::size_t> indices(sources.begin(),sources.end());
            Cells pair{{"region_"+std::to_string(frame)+"_"+parent.id+"_"+std::to_string(left),peaks.at(left),tensor,nullptr},{"region_"+std::to_string(frame)+"_"+parent.id+"_"+std::to_string(right),peaks.at(right),tensor,nullptr}};
            extra.push_back({"division",indices,pair});extra.push_back({"merge_correction",indices,{residual::combine(pair,parent.id)}});
            YAML::Node row;row["region_ids"]=sequence();row["region_ids"].push_back(left);row["region_ids"].push_back(right);row["peak_xyz"]=sequence();row["peak_xyz"].push_back(vector(peaks.at(left)));row["peak_xyz"].push_back(vector(peaks.at(right)));row["source_candidate_ids"]=candidateIds(candidates,indices);row["interface"]=immutableCopy(edge);recorded.push_back(row);
        }
        auto e=event(frame,parent,"volume_pair_proposals","image_regions","Whole 3D watershed adjacency proposes two-body and one-body competitors, no valley acceptance gate.");e["roi"]=immutableCopy(domain.description);e["region_count"]=nodeOrder.size();e["pair_count"]=recorded.size();e["pairs"]=recorded;e["smoothing_sigma_physical"]=real(sigma);e["candidate_cap"]=YAML::Node(YAML::NodeType::Null);e["ownership"]="Nearest native ellipsoid owners plus every available native center inside either 3D basin; both nearest owners must be available to this parent.";e["shape_initialization"]="Previous parent tensor scaled for two equal-volume daughters; perturbation may change it.";emit(ctx,e);
    }
    auto recorded=sequence();
    for(const auto& [label,indices]:groups){const auto moment=residual::combine(selectedCells(candidates,indices),parent.id);const Cell moved{parent.id,peaks.at(label),parent.shape,nullptr};const std::string kind=indices.size()>1?"merge_correction":"continuation";extra.push_back({kind,indices,{moment}});extra.push_back({kind,indices,{moved}});YAML::Node row;row["region_id"]=label;row["peak_xyz"]=sequence();for(int axis=0;axis<3;++axis)row["peak_xyz"].push_back(static_cast<std::int64_t>(peaks.at(label)[axis]));row["source_candidate_ids"]=candidateIds(candidates,indices);recorded.push_back(row);}
    auto e=event(frame,parent,"volume_single_region_proposals","single_regions","Single 3D basin can explain every native detection inside it as one body; no count cap or forced acceptance.");e["roi"]=immutableCopy(domain.description);e["groups"]=recorded;e["limitations"]="Watershed partitions include background and depend on ROI and smoothing. This is candidate generation, not a validated biological identity rule.";emit(ctx,e);
    YAML::Node groupsNode(YAML::NodeType::Map);for(const auto& [label,indices]:groups)groupsNode[std::to_string(label)]=integers(indices);
    const auto unions=unionGroups(graph,groupsNode);std::size_t additional=0;
    for(const auto& group:unions){std::vector<std::size_t> indices;for(const auto& i:group["sources"])indices.push_back(i.as<std::size_t>());const auto moment=residual::combine(selectedCells(candidates,indices),parent.id);const Cell moved{parent.id,moment.center,parent.shape,nullptr};extra.push_back({"merge_correction",indices,{moment}});extra.push_back({"merge_correction",indices,{moved}});additional+=2;}
    e.reset(event(frame,parent,"volume_hierarchy_proposals","basin_merge_hierarchy","Supplement single and pair basin proposals with larger connected watershed unions at every measured saddle level."));e["groups"]=immutableCopy(unions);e["additional_seeds"]=additional;e["candidate_cap"]=YAML::Node(YAML::NodeType::Null);e["limitations"]="Watershed includes background; hierarchy is a proposal family, not a biological merge decision or exhaustive connected subset search.";emit(ctx,e);
    return extra;
}
}
