#include "SceneTracking.hpp"
#include "PythonJson.hpp"
#include <algorithm>
#include <cmath>
#include <iomanip>
#include <limits>
#include <set>
#include <sstream>
#include <stdexcept>

namespace celluniverse::tracking {
namespace {
using assignment::real;using assignment::text;using assignment::number;using assignment::immutableCopy;
using residual::Cell;using residual::Cells;using residual::Vec3;
YAML::Node sequence(){return YAML::Node(YAML::NodeType::Sequence);}
YAML::Node get(const YAML::Node& n,const char* key){if(!n.IsMap())return YAML::Node(YAML::NodeType::Null);const auto x=n[key];return x.IsDefined()?x:YAML::Node(YAML::NodeType::Null);}
template<class T>YAML::Node integers(const T& values){auto n=sequence();for(auto v:values)n.push_back(v);return n;}
YAML::Node strings(const std::set<std::string>& values){auto n=sequence();for(const auto& v:values)n.push_back(text(v));return n;}
YAML::Node vector(const Vec3& v){auto n=sequence();for(int i=0;i<3;++i)n.push_back(real(v[i]));return n;}
std::string padded(std::int64_t v,int width){std::ostringstream s;if(v<0){s<<'-';--width;const auto magnitude=static_cast<std::uint64_t>(-(v+1))+1;s<<std::setfill('0')<<std::setw(width)<<magnitude;}else s<<std::setfill('0')<<std::setw(width)<<v;return s.str();}
std::string pairPolicy(const YAML::Node& settings){const auto value=get(settings,"nearest_supplement_pair_scope");const std::string policy=value.IsNull()?"all_sources":value.as<std::string>();if(policy!="all_sources"&&policy!="physical_support")throw std::invalid_argument("Unknown nearest_supplement_pair_scope");return policy;}
double norm(const Vec3& d){return std::sqrt((d[0]*d[0]+d[1]*d[1])+d[2]*d[2]);}
YAML::Node baseEvent(int frame,const Cell& parent,const char* kind,const std::string& hid,const char* reason){YAML::Node e;e["frame"]=frame;e["cell_id"]=text(parent.id);e["kind"]=kind;e["hypothesis_id"]=text(hid);e["previous"]=residual::cellsToNode({parent});e["proposed"]=sequence();e["accepted"]=sequence();e["cost_before"]=YAML::Node(YAML::NodeType::Null);e["cost_after"]=YAML::Node(YAML::NodeType::Null);e["terms"]=YAML::Node(YAML::NodeType::Map);e["decision"]="evaluated";e["reason"]=reason;return e;}
void emit(const TrackingContext& ctx,const YAML::Node& e){if(ctx.cancelled)ctx.cancelled();if(ctx.trace)ctx.trace(e);}
YAML::Node sourceIds(const YAML::Node& candidates,const YAML::Node& indices){auto out=sequence();for(const auto& index:indices)out.push_back(immutableCopy(candidates[index.as<std::size_t>()]["cell_id"]));return out;}
bool present(const YAML::Node& n){return n.IsDefined()&&!n.IsNull()&&((!n.IsMap()&&!n.IsSequence())||n.size()>0);}
}
std::vector<std::size_t> nearestCandidates(const std::vector<double>& distances){
    for(double v:distances)if(!std::isfinite(v))throw std::invalid_argument("Expected finite candidate distances");
    std::vector<std::size_t> out;if(distances.empty())return out;const double low=*std::min_element(distances.begin(),distances.end());for(std::size_t i=0;i<distances.size();++i)if(distances[i]==low)out.push_back(i);return out;
}
YAML::Node proposalCoverage(const YAML::Node& settings){const auto policy=pairPolicy(settings);YAML::Node out;out["schema"]="native_proposal_coverage_v2";out["correspondence"]="physical radius plus nearest coverage in both directions";out["nearest_supplement_pair_scope"]=policy;out["compound_sources"]=policy=="all_sources"?"all supplemented sources":"sources whose full 3D bodies intersect the original physical search sphere";out["single_source_internal_split"]="preserved; generated from image evidence";out["forced_ancestry"]=false;out["limitations"]="Nearest correspondence does not establish a compound event. Physical support is a proposal scope, not proof of division; single-source internal divisions remain possible and require image review. A true target can still be nonnearest.";return out;}

TrackResult trackFrame(const scene::Volume& volume,const YAML::Node& previousNode,const YAML::Node& candidateNode,
    int frame,const YAML::Node& settings,const Vec3& spacing,std::int64_t nextId,const TrackingContext& ctx){
    const auto policy=pairPolicy(settings);const auto previous=residual::cellsFromNode(previousNode),candidates=residual::cellsFromNode(candidateNode);
    if(!spacing.allFinite()||(spacing.array()<=0).any())throw std::invalid_argument("Spacing must be positive and finite");
    auto hypotheses=sequence();YAML::Node rawWinners(YAML::NodeType::Map);
    std::vector<std::vector<double>> distances(previous.size(),std::vector<double>(candidates.size()));
    for(std::size_t pi=0;pi<previous.size();++pi)for(std::size_t ci=0;ci<candidates.size();++ci)distances[pi][ci]=norm(((candidates[ci].center-previous[pi].center).array()*spacing.array()).matrix());
    for(std::size_t pi=0;pi<previous.size();++pi){
        if(ctx.cancelled)ctx.cancelled();const auto& parent=previous[pi];const double radius=residual::cellRadius(parent,spacing),multiplier=number(settings["search_radius_multiplier"]),searchRadius=multiplier*radius;
        std::vector<std::size_t> original,nearest;for(std::size_t ci=0;ci<candidates.size();++ci){if(distances[pi][ci]<=searchRadius)original.push_back(ci);double closest=distances[0][ci];for(std::size_t pj=1;pj<previous.size();++pj)closest=std::min(closest,distances[pj][ci]);if(distances[pi][ci]==closest)nearest.push_back(ci);}
        const auto parentNearest=nearestCandidates(distances[pi]);std::set<std::size_t> allowedSet(original.begin(),original.end());allowedSet.insert(nearest.begin(),nearest.end());allowedSet.insert(parentNearest.begin(),parentNearest.end());std::vector<std::size_t> allowed(allowedSet.begin(),allowedSet.end()),added;std::set_difference(allowed.begin(),allowed.end(),original.begin(),original.end(),std::back_inserter(added));
        auto e=baseEvent(frame,parent,"bidirectional_nearest_supplement","coverage","Both directions of nearest coverage supplement the physical search; these are proposals, not forced ancestry.");e["original_indices"]=integers(original);e["added_indices"]=integers(added);e["nearest_parent_indices"]=integers(nearest);e["nearest_candidate_indices"]=integers(parentNearest);emit(ctx,e);
        e.reset(baseEvent(frame,parent,"candidate_search","search","Physical search domain determined before looking at residual costs"));YAML::Node search;search["parent_equivalent_radius"]=real(radius);search["radius_multiplier"]=real(multiplier);search["radius"]=real(searchRadius);search["metric_spacing_xyz"]=vector(spacing);search["candidates"]=sequence();for(std::size_t ci=0;ci<candidates.size();++ci){YAML::Node row;row["cell_id"]=text(candidates[ci].id);row["distance"]=real(distances[pi][ci]);row["included"]=bool(allowedSet.count(ci));search["candidates"].push_back(row);}e["search"]=search;emit(ctx,e);
        Cells nearby;for(auto i:allowed)nearby.push_back(candidates[i]);const residual::Domain domain(volume,parent,nearby,settings,spacing,ctx.domainMemoryBytes,ctx.timing);
        std::vector<Seed> seeds;
        for(auto ci:allowed){const auto& candidate=candidates[ci];seeds.push_back({"continuation",{ci},{candidate}});seeds.push_back({"continuation",{ci},{Cell{parent.id,candidate.center,parent.shape,nullptr}}});}
        for(std::size_t a=0;a<allowed.size();++a)for(std::size_t b=a+1;b<allowed.size();++b){const std::vector<std::size_t> indices{allowed[a],allowed[b]};const Cells pair{candidates[indices[0]],candidates[indices[1]]};seeds.push_back({"division",indices,pair});seeds.push_back({"merge_correction",indices,{residual::combine(pair,parent.id)}});}
        if(allowed.empty())seeds.push_back({"unobserved_continuation",{},{parent}});
        auto extra=extraSeeds(volume,parent,candidates,allowed,domain,spacing,frame,ctx);seeds.insert(seeds.end(),std::make_move_iterator(extra.begin()),std::make_move_iterator(extra.end()));
        std::vector<std::size_t> compound;auto contacts=sequence();
        if(policy=="physical_support"){
            if(!std::isfinite(searchRadius)||searchRadius<=0)throw std::invalid_argument("Physical search requires positive finite radius and spacing");
            Cell sphere{parent.id,parent.center,residual::Mat3::Zero(),nullptr};for(int axis=0;axis<3;++axis){const double r=searchRadius/spacing[axis];sphere.shape(axis,axis)=r*r;}
            for(auto ci:allowed){auto contact=ellipsoidContact(residual::cellToNode(sphere),residual::cellToNode(candidates[ci]));const bool retained=contact["relation"].as<std::string>()!="separated";if(retained)compound.push_back(ci);YAML::Node row;row["source_index"]=ci;row["retained_for_compound"]=retained;row["contact"]=contact;contacts.push_back(row);}
        }else compound=allowed;
        const std::set<std::size_t> compoundSet(compound.begin(),compound.end());std::set<std::size_t> retained;auto excluded=sequence();std::set<std::vector<std::size_t>> combinations;
        for(std::size_t si=0;si<seeds.size();++si){const auto& seed=seeds[si];const bool multiple=(seed.kind=="division"||seed.kind=="merge_correction")&&seed.sources.size()>1;const bool physical=std::all_of(seed.sources.begin(),seed.sources.end(),[&](auto i){return compoundSet.count(i);});if(policy=="physical_support"&&multiple&&!physical){YAML::Node row;row["seed_index"]=si;row["kind"]=seed.kind;row["source_indices"]=integers(seed.sources);excluded.push_back(row);auto sources=seed.sources;std::sort(sources.begin(),sources.end());combinations.insert(sources);}else retained.insert(si);}
        e.reset(baseEvent(frame,parent,"nearest_pair_scope","source_scope","Nearest coverage remains available to every single-source proposal; compound source relations use the configured evidence scope."));e["policy"]=policy;e["physical_indices"]=integers(original);e["supplemented_indices"]=integers(added);e["compound_source_indices"]=integers(compound);e["physical_support_contacts"]=contacts;e["search_radius_physical"]=real(searchRadius);e["metric_spacing_xyz"]=vector(spacing);e["retained_seed_count"]=retained.size();e["excluded_seed_count"]=excluded.size();e["excluded_source_combination_count"]=combinations.size();e["excluded_seeds"]=excluded;emit(ctx,e);
        bool hasWinner=false;double bestResidual=0;std::string rawWinner;
        for(std::size_t si=0;si<seeds.size();++si){if(!retained.count(si))continue;const auto& seed=seeds[si];const std::string hid="f"+padded(frame,4)+"_"+parent.id+"_"+padded(si,4)+"_"+seed.kind;
            auto pulled=ctx.pull?ctx.pull(domain,seed.bodies,frame,parent,hid,settings,ctx.trace,ctx.cancelled):residual::pull(domain,seed.bodies,frame,parent,hid,settings,ctx.trace,ctx.cancelled);auto terms=immutableCopy(pulled.score);
            if(seed.kind=="unobserved_continuation"){const double penalty=number(settings["unobserved_penalty"]);terms["unobserved_penalty"]=real(penalty);terms["total"]=real(number(terms["total"])+penalty);}
            YAML::Node h;h["parent_index"]=pi;h["source_indices"]=integers(seed.sources);h["cells"]=residual::cellsToNode(pulled.cells);h["kind"]=seed.kind;h["hypothesis_id"]=text(hid);h["terms"]=terms;hypotheses.push_back(h);
            const double residual=number(terms["residual"]);if(!hasWinner||residual<bestResidual){hasWinner=true;bestResidual=residual;rawWinner=hid;}
        }
        if(hasWinner)rawWinners[parent.id]=text(rawWinner);
        if(ctx.progress){YAML::Node progress;progress["type"]="progress";progress["stage"]="tracking";progress["frame"]=frame;progress["current"]=pi+1;progress["total"]=previous.size();progress["message"]=text("Evaluated all hypotheses for "+parent.id);ctx.progress(progress);}
    }
    const double birth=number(settings["birth_cost"]),death=number(settings["disappearance_cost"]);
    const auto solved=ctx.solve?ctx.solve(previousNode,candidateNode,hypotheses,birth,death):assignment::solveAssignment(previousNode,candidateNode,hypotheses,birth,death,ctx.assignment);
    std::set<std::string> chosenIds;for(const auto& h:solved.chosen)chosenIds.insert(h["hypothesis_id"].as<std::string>());
    auto cells=sequence(),edges=sequence();
    for(const auto& h:solved.chosen){const auto pi=h["parent_index"];const bool hasParent=!pi.IsNull();const auto parent=hasParent?previousNode[pi.as<std::size_t>()]:YAML::Node(YAML::NodeType::Null);const std::string kind=h["kind"].as<std::string>();auto selected=sequence();
        for(const auto& child:h["cells"]){std::string cid;YAML::Node parentId(YAML::NodeType::Null);if(hasParent&&h["cells"].size()==1){cid=parent["cell_id"].as<std::string>();parentId.reset(immutableCopy(get(parent,"parent_id")));}else{if(nextId==std::numeric_limits<std::int64_t>::max())throw std::overflow_error("Cell identity counter exhausted");cid="cell_"+padded(nextId++,5);if(hasParent)parentId.reset(immutableCopy(parent["cell_id"]));}
            auto c=residual::cellFromNode(child);c.id=cid;c.metadata.reset();auto output=residual::cellToNode(c);output["parent_id"]=parentId;output["source_candidate_ids"]=sourceIds(candidateNode,h["source_indices"]);output["event"]=kind;output["hypothesis_id"]=immutableCopy(h["hypothesis_id"]);const auto shared=get(h,"shared_observation");if(present(shared)){output["shared_observation"]=immutableCopy(shared);output["source_candidate_ids"]=sourceIds(candidateNode,shared["source_indices"]);}selected.push_back(output);cells.push_back(output);
            if(hasParent){YAML::Node edge;edge["from_frame"]=static_cast<std::int64_t>(frame)-1;edge["from_cell_id"]=immutableCopy(parent["cell_id"]);edge["to_frame"]=frame;edge["to_cell_id"]=text(cid);edge["kind"]=h["cells"].size()==2?"division":"continuation";edges.push_back(edge);}
        }
        YAML::Node e;e["frame"]=frame;e["cell_id"]=immutableCopy(hasParent?parent["cell_id"]:selected[0]["cell_id"]);e["kind"]=hasParent?"decision":"birth";e["hypothesis_id"]=immutableCopy(h["hypothesis_id"]);e["previous"]=sequence();if(hasParent)e["previous"].push_back(immutableCopy(parent));e["proposed"]=immutableCopy(h["cells"]);e["accepted"]=immutableCopy(selected);e["cost_before"]=YAML::Node(YAML::NodeType::Null);e["cost_after"]=immutableCopy(h["terms"]["total"]);e["terms"]=immutableCopy(h["terms"]);e["decision"]="accepted";e["reason"]=text("Global assignment chose "+kind+"; candidate ownership jointly enforced");e["decision_kind"]=kind;e["global_assignment"]=immutableCopy(solved.report);e["shared_observation"]=immutableCopy(get(h,"shared_observation"));e["source_candidate_ids"]=sourceIds(candidateNode,h["source_indices"]);e["raw_residual_winner"]=hasParent?immutableCopy(get(rawWinners,parent["cell_id"].as<std::string>().c_str())):YAML::Node(YAML::NodeType::Null);emit(ctx,e);
    }
    auto rejected=immutableCopy(hypotheses);
    for(std::size_t pi=0;pi<previous.size();++pi){YAML::Node h;h["parent_index"]=pi;h["source_indices"]=sequence();h["cells"]=sequence();h["kind"]="disappearance";h["hypothesis_id"]=text(previous[pi].id+"_disappearance");h["terms"]["total"]=real(death);rejected.push_back(h);}
    for(std::size_t ci=0;ci<candidates.size();++ci){YAML::Node h;h["parent_index"]=YAML::Node(YAML::NodeType::Null);h["source_indices"].push_back(ci);h["cells"]=sequence();h["cells"].push_back(immutableCopy(candidateNode[ci]));h["kind"]="birth";h["hypothesis_id"]=text(candidates[ci].id+"_birth");h["terms"]["total"]=real(birth);rejected.push_back(h);}
    for(const auto& h:rejected){if(chosenIds.count(h["hypothesis_id"].as<std::string>()))continue;const auto pi=h["parent_index"];const bool hasParent=!pi.IsNull();const auto parent=hasParent?previousNode[pi.as<std::size_t>()]:YAML::Node(YAML::NodeType::Null);YAML::Node e;e["frame"]=frame;e["cell_id"]=immutableCopy(hasParent?parent["cell_id"]:h["cells"][0]["cell_id"]);e["kind"]="decision";e["hypothesis_id"]=immutableCopy(h["hypothesis_id"]);e["previous"]=sequence();if(hasParent)e["previous"].push_back(immutableCopy(parent));e["proposed"]=immutableCopy(h["cells"]);e["accepted"]=sequence();e["cost_before"]=YAML::Node(YAML::NodeType::Null);e["cost_after"]=immutableCopy(h["terms"]["total"]);e["terms"]=immutableCopy(h["terms"]);e["decision"]="rejected";e["reason"]="Not selected by global assignment; local improvement alone does not establish lineage";e["decision_kind"]=immutableCopy(h["kind"]);emit(ctx,e);}
    TrackResult result;result.cells.reset(cells);result.edges.reset(edges);result.hypotheses.reset(hypotheses);result.nextId=nextId;result.decision["frame"]=frame;result.decision["solver"]=immutableCopy(solved.report);result.decision["raw_residual_winners"]=rawWinners;result.decision["chosen_hypotheses"]=strings(chosenIds);result.decision["evaluated_hypotheses"]=hypotheses.size();return result;
}
}
