#include "SceneReviewSupport.hpp"
#include "SpatialAssignment.hpp"
#include "PythonJson.hpp"
#include "SceneContact.hpp"
#include <algorithm>
#include <cmath>
#include <iomanip>
#include <limits>
#include <numeric>
#include <set>
#include <sstream>
#include <stdexcept>
namespace celluniverse::review {
using assignment::immutableCopy;using assignment::text;using assignment::real;using assignment::number;
namespace {
YAML::Node seq(){return YAML::Node(YAML::NodeType::Sequence);}
YAML::Node map(){return YAML::Node(YAML::NodeType::Map);}
YAML::Node nil(){return YAML::Node(YAML::NodeType::Null);}
void require(bool yes,const char* reason){if(!yes)throw std::invalid_argument(reason);}
std::string str(const YAML::Node& n){require(n.IsScalar()&&scene::isSceneName(n),"Expected string identifier");return n.Scalar();}
int index(const YAML::Node& n){require(assignment::integerNode(n),"Expected integer source or parent index");const auto v=n.as<long long>();require(v>=std::numeric_limits<int>::min()&&v<=std::numeric_limits<int>::max(),"Index exceeds native range");return static_cast<int>(v);}
ParentIndex parent(const YAML::Node& n){require(n.IsDefined(),"Missing parent index");return n.IsNull()?ParentIndex{}:ParentIndex{index(n)};}
std::vector<int> indices(const YAML::Node& n){require(n.IsSequence(),"Expected source indices sequence");std::vector<int> out;for(const auto& x:n)out.push_back(index(x));return out;}
std::vector<std::string> ids(const YAML::Node& n){std::vector<std::string> out;for(const auto& o:n)out.push_back(str(o["hypothesis_id"]));return out;}
std::set<std::string> idSet(const YAML::Node& n){const auto values=ids(n);return{values.begin(),values.end()};}
bool parentLess(ParentIndex a,ParentIndex b){if(a==b)return false;require(a.has_value()==b.has_value(),"Cannot order None and integer parent indices");return *a<*b;}
bool allocationLess(const Allocation& a,const Allocation& b){if(std::get<0>(a)!=std::get<0>(b))return parentLess(std::get<0>(a),std::get<0>(b));if(std::get<1>(a)!=std::get<1>(b))return std::get<1>(a)<std::get<1>(b);return std::get<2>(a)<std::get<2>(b);}
bool geometryLess(const ParentGeometry& a,const ParentGeometry& b){return a.first==b.first?a.second<b.second:parentLess(a.first,b.first);}
template<class T> std::map<T,std::size_t> counts(const std::vector<T>& values){std::map<T,std::size_t> out;for(const auto& x:values)++out[x];return out;}
YAML::Node parentNode(ParentIndex p){return p?YAML::Node(*p):nil();}
YAML::Node strings(const std::vector<std::string>& values){auto n=seq();for(const auto& x:values)n.push_back(text(x));return n;}
std::optional<double> finiteNumber(const YAML::Node& n){if(!n.IsDefined()||!n.IsScalar())return {};try{const auto value=number(n);if(std::isfinite(value))return value;}catch(const std::invalid_argument&){}catch(const YAML::BadConversion&){}return {};}
}
YAML::Node get(const YAML::Node& n,const std::string& key){if(!n.IsDefined()||!n.IsMap())return nil();const auto value=n[key];return value.IsDefined()?value:nil();}
bool truth(const YAML::Node& n){if(!n.IsDefined()||n.IsNull())return false;if(n.IsSequence()||n.IsMap())return n.size()!=0;if(n.Tag()=="!"||n.Tag()=="tag:yaml.org,2002:str"||scene::isSceneName(n))return !n.Scalar().empty();return number(n)!=0.;}
bool SceneKey::operator<(const SceneKey& other)const{if(allocation!=other.allocation)return std::lexicographical_compare(allocation.begin(),allocation.end(),other.allocation.begin(),other.allocation.end(),allocationLess);return std::lexicographical_compare(geometry.begin(),geometry.end(),other.geometry.begin(),other.geometry.end(),geometryLess);}
YAML::Node optionsWithEndpoints(const YAML::Node& parents,const YAML::Node& candidates,const YAML::Node& hypotheses,double birthCost,double deathCost){
    require(parents.IsSequence()&&candidates.IsSequence()&&hypotheses.IsSequence(),"Expected parents, candidates and hypotheses sequences");auto out=immutableCopy(hypotheses);
    for(std::size_t i=0;i<parents.size();++i){YAML::Node o;o["parent_index"]=i;o["source_indices"]=seq();o["cells"]=seq();o["kind"]="disappearance";o["hypothesis_id"]=text(str(parents[i]["cell_id"])+"_disappearance");o["terms"]["total"]=real(deathCost);out.push_back(o);}
    for(std::size_t i=0;i<candidates.size();++i){YAML::Node o;o["parent_index"]=nil();o["source_indices"].push_back(i);o["cells"].push_back(immutableCopy(candidates[i]));o["kind"]="birth";o["hypothesis_id"]=text(str(candidates[i]["cell_id"])+"_birth");o["terms"]["total"]=real(birthCost);out.push_back(o);}return out;
}
bool feasibleScene(const YAML::Node& scene,const std::vector<ParentIndex>& parents,const std::vector<int>& sources,const YAML::Node& outside){
    require(scene.IsSequence()&&outside.IsSequence(),"Expected scene and outside sequences");std::vector<ParentIndex> actualParents;std::vector<int> actualSources;
    for(const auto& o:scene){actualParents.push_back(parent(o["parent_index"]));const auto s=indices(o["source_indices"]);actualSources.insert(actualSources.end(),s.begin(),s.end());}
    if(counts(actualParents)!=counts(parents)||counts(actualSources)!=counts(sources))return false;
    auto all=seq();for(const auto& o:scene)all.push_back(o);for(const auto& o:outside)all.push_back(o);std::vector<int> selected(all.size());std::iota(selected.begin(),selected.end(),0);const auto conflicts=assignment::selectedConflicts(all,selected);return conflicts.internal.empty()&&conflicts.external.empty();
}
SceneKey sceneKey(const YAML::Node& scene){
    require(scene.IsSequence(),"Expected scene sequence");SceneKey key;bool shared=false;
    for(const auto& o:scene){auto s=indices(o["source_indices"]);std::sort(s.begin(),s.end());require(o["cells"].IsSequence(),"Expected option cells");key.allocation.emplace_back(parent(o["parent_index"]),std::move(s),o["cells"].size());shared=shared||truth(get(o,"shared_observation"));}
    std::sort(key.allocation.begin(),key.allocation.end(),allocationLess);
    if(shared){for(const auto& o:scene)key.geometry.emplace_back(parent(o["parent_index"]),scene::geometryKey(o["cells"]));std::sort(key.geometry.begin(),key.geometry.end(),geometryLess);}return key;
}
YAML::Node sceneKeyNode(const SceneKey& key){auto allocation=seq(),geometry=seq();for(const auto& row:key.allocation){auto item=seq();item.push_back(parentNode(std::get<0>(row)));auto sources=seq();for(int i:std::get<1>(row))sources.push_back(i);item.push_back(sources);item.push_back(std::get<2>(row));allocation.push_back(item);}for(const auto& row:key.geometry){auto item=seq(),bodies=seq();item.push_back(parentNode(row.first));for(const auto& values:row.second)bodies.push_back(strings(values));item.push_back(bodies);geometry.push_back(item);}auto out=seq();out.push_back(allocation);out.push_back(geometry);return out;}
double cost(const YAML::Node& scene){double value=0.;for(const auto& o:scene)value+=number(o["terms"]["total"]);return value;}
PriorResult structuralIdentityPriors(const YAML::Node& scenes,const YAML::Node& settings){
    require(scenes.IsMap()&&settings.IsMap(),"Expected scene and settings mappings");auto plans=map(),priors=map(),unresolved=seq();bool allComplete=true;
    for(const auto& entry:scenes){const auto name=str(entry.first);auto components=seq();bool valid=true;double total=0.;
        for(const auto& o:entry.second){const auto kind=str(o["kind"]);const auto terms=get(o,"terms");std::vector<std::string> required;std::string origin;
            const bool endpoint=kind=="birth"||kind=="disappearance";if(endpoint){required={kind=="birth"?"birth_cost":"disappearance_cost"};origin="declared endpoint cost";}else{required={"motion","shape","complexity"};if(kind=="unobserved_continuation"||(terms.IsMap()&&terms["unobserved_penalty"].IsDefined()))required.push_back("unobserved_penalty");origin="recorded structural terms";}
            auto numbers=map(),missing=seq();double sum=0.;for(const auto& term:required){const auto value=finiteNumber(get(endpoint?settings:terms,term));if(value){numbers[term]=real(*value);sum+=*value;}else{numbers[term]=nil();missing.push_back(text(term));}}
            bool complete=missing.size()==0;if(complete&&!std::isfinite(sum)){complete=false;missing.push_back("structural_sum");}valid=valid&&complete;
            YAML::Node component;component["hypothesis_id"]=immutableCopy(o["hypothesis_id"]);component["kind"]=text(kind);component["origin"]=text(origin);component["components"]=numbers;component["complete"]=complete;component["missing_or_nonfinite"]=missing;component["value"]=complete?real(sum):nil();components.push_back(component);if(complete)total+=sum;
        }
        if(valid&&!std::isfinite(total))valid=false;YAML::Node plan;plan["complete"]=valid;plan["value"]=valid?real(total):nil();plan["hypotheses"]=components;plans[name]=plan;if(valid)priors[name]=real(total);else{allComplete=false;unresolved.push_back(text(name));}
    }
    YAML::Node audit;audit["policy"]="Explicit motion, shape, complexity, applicable unobserved penalty and declared endpoint costs; image residuals and legacy total are excluded. Same-geometry identity ties and complete component review apply these finite priors under separately recorded policies, not as historical image evidence.";audit["plans"]=plans;audit["supplied_to_motion_priors"]=allComplete;audit["unresolved_plans"]=unresolved;audit["missing_term_policy"]="If any plan lacks a finite required term, no identity priors are supplied; a geometric tie remains unresolved.";return {allComplete?priors:nil(),audit};
}
std::vector<std::string> independentScenes(const YAML::Node& scenes){std::vector<std::string> out;for(const auto& entry:scenes)if(history::isIndependentContinuationScene(entry.second))out.push_back(str(entry.first));return out;}
Enumeration enumerateScenes(const YAML::Node& chosen,const YAML::Node& options,const YAML::Node& merge,const YAML::Node& death,bool checkOutsideGeometry){
    const std::vector<ParentIndex> parents{parent(merge["parent_index"]),parent(death["parent_index"])};const auto sourceList=indices(merge["source_indices"]);const std::set<int> sources(sourceList.begin(),sourceList.end());auto outside=seq();for(const auto& o:chosen){const auto p=parent(o["parent_index"]);if(p!=parents[0]&&p!=parents[1])outside.push_back(immutableCopy(o));}
    std::array<std::vector<std::size_t>,2> buckets;for(std::size_t j=0;j<options.size();++j){const auto o=options[j];const auto pi=parent(o["parent_index"]);const auto s=indices(o["source_indices"]);if(!std::all_of(s.begin(),s.end(),[&](int i){return sources.count(i);}))continue;for(int k=0;k<2;++k)if(pi==parents[k])buckets[k].push_back(j);}
    // Store option indices, never sort/assign YAML::Node handles (which alias).
    std::map<SceneKey,std::pair<std::size_t,std::size_t>> representatives;
    const auto makeScene=[&](std::size_t a,std::size_t b){auto pair=seq();pair.push_back(options[a]);pair.push_back(options[b]);return pair;};
    for(auto left:buckets[0])for(auto right:buckets[1]){const auto pair=makeScene(left,right);if((truth(get(pair[0],"shared_observation"))||truth(get(pair[1],"shared_observation")))&&!history::isIndependentContinuationScene(pair))continue;if(!feasibleScene(pair,parents,{sources.begin(),sources.end()},checkOutsideGeometry?outside:seq()))continue;const auto key=sceneKey(pair);auto found=representatives.find(key);if(found==representatives.end()){representatives.emplace(key,std::make_pair(left,right));continue;}const auto previous=makeScene(found->second.first,found->second.second);if(std::make_pair(cost(pair),ids(pair))<std::make_pair(cost(previous),ids(previous)))found->second={left,right};}
    auto scenes=map(),selected=seq();selected.push_back(immutableCopy(merge));selected.push_back(immutableCopy(death));scenes["selected"]=selected;const auto selectedIds=idSet(selected);std::size_t i=0;for(const auto& item:representatives){const auto pair=makeScene(item.second.first,item.second.second);if(idSet(pair)!=selectedIds){std::ostringstream name;name<<"alternative_"<<std::setw(4)<<std::setfill('0')<<i;scenes[name.str()]=immutableCopy(pair);}++i;}return{scenes,outside};
}
Competition identityCompetitionComponents(const YAML::Node& original,const YAML::Node& options,const std::vector<Region>& regions,const YAML::Node& parents){
    std::map<std::string,std::size_t> byId;for(std::size_t i=0;i<original.size();++i)byId[str(original[i]["hypothesis_id"])]=i;using Vertex=std::pair<std::string,std::string>;std::map<Vertex,std::set<Vertex>> adjacent;
    for(const auto& r:regions){const auto m=original[byId.at(r.first)],d=original[byId.at(r.second)];const auto result=enumerateScenes(original,options,m,d,false);if(independentScenes(result.scenes).empty())continue;Vertex merge{"merge",r.first},death{"death",r.second};adjacent[merge].insert(death);adjacent[death].insert(merge);}
    Competition components;std::set<Vertex> unseen;for(const auto& item:adjacent)unseen.insert(item.first);
    while(!unseen.empty()){std::vector<Vertex> pending{*unseen.begin()};std::set<Vertex> nodes;while(!pending.empty()){const auto node=pending.back();pending.pop_back();if(!nodes.insert(node).second)continue;for(const auto& neighbor:adjacent.at(node))if(!nodes.count(neighbor))pending.push_back(neighbor);}std::vector<std::string> merges,deaths;for(const auto& node:nodes){unseen.erase(node);(node.first=="merge"?merges:deaths).push_back(node.second);}std::sort(merges.begin(),merges.end());std::sort(deaths.begin(),deaths.end());std::vector<Region> edges;for(const auto& mid:merges)for(const auto& v:adjacent.at({"merge",mid}))edges.emplace_back(mid,v.second);std::sort(edges.begin(),edges.end());
        const auto parentId=[&](const std::string& hid){const auto pi=parent(original[byId.at(hid)]["parent_index"]);require(pi&&*pi>=0&&std::size_t(*pi)<parents.size(),"Invalid competition parent index");return str(parents[*pi]["cell_id"]);};std::vector<std::string> mergeParents,deathParents;for(const auto& id:merges)mergeParents.push_back(parentId(id));for(const auto& id:deaths)deathParents.push_back(parentId(id));std::sort(mergeParents.begin(),mergeParents.end());std::sort(deathParents.begin(),deathParents.end());YAML::Node audit;audit["competing_merged_hypothesis_ids"]=strings(merges);audit["competing_merged_parent_ids"]=strings(mergeParents);audit["competing_disappearing_hypothesis_ids"]=strings(deaths);audit["competing_disappearing_parent_ids"]=strings(deathParents);audit["identity_competition_edges"]=seq();for(const auto& e:edges){YAML::Node row;row["merged_hypothesis_id"]=text(e.first);row["disappearing_hypothesis_id"]=text(e.second);row["merged_parent_id"]=text(parentId(e.first));row["disappearing_parent_id"]=text(parentId(e.second));audit["identity_competition_edges"].push_back(row);}audit["identity_competition_requires_review"]=edges.size()>1;for(const auto& e:edges)components.emplace(e,immutableCopy(audit));
    }return components;
}
void recordIdentityBasis(YAML::Node& evidence,const YAML::Node& audit){evidence["identity_prior_basis"]=immutableCopy(audit["policy"]);if(truth(get(evidence,"identity_resolution")))evidence["identity_resolution"]="Unique lowest explicit structural prior among identical geometries; no image residual or legacy total used";}
void recordSolverSelection(YAML::Node& report,const YAML::Node& original,const YAML::Node& chosen){
    auto alternatives=report["alternatives"];const bool available=alternatives.IsDefined()&&!alternatives.IsNull();if(!report["original_solver_selection"].IsDefined()){std::vector<std::string> selected;if(available){for(const auto& o:alternatives)if(truth(o["selected"]))selected.push_back(str(o["hypothesis_id"]));}else selected=ids(original);std::sort(selected.begin(),selected.end());YAML::Node record;record["selected_hypotheses"]=strings(selected);for(const char* key:{"objective","status","mip_gap"})record[key]=immutableCopy(get(report,key));record["selection_basis"]=available?"recorded solver alternatives":"caller chosen options; solver alternatives absent";report["original_solver_selection"]=record;}
    if(available){const auto selected=idSet(chosen),all=idSet(alternatives);for(const auto& id:selected)require(all.count(id),"Reviewed selection is absent from solver alternatives");for(std::size_t i=0;i<alternatives.size();++i){auto option=alternatives[i];if(!option["original_selected"].IsDefined())option["original_selected"]=immutableCopy(option["selected"]);option["selected"]=selected.count(str(option["hypothesis_id"]))!=0;}}
}
std::string spacedJson(const YAML::Node& value){const auto compact=assignment::canonicalJson(value);std::string result;result.reserve(compact.size());bool quoted=false,escaped=false;for(char c:compact){result.push_back(c);if(quoted){if(escaped)escaped=false;else if(c=='\\')escaped=true;else if(c=='"')quoted=false;}else if(c=='"')quoted=true;else if(c==','||c==':')result.push_back(' ');}return result;}
void requireCompletedSceneEvidence(const YAML::Node& value,const std::string& path){
    if(value.IsMap()){
        const auto statusNode=get(value,"status");const auto status=statusNode.IsScalar()?statusNode.Scalar():std::string();
        if(status=="resource_limit"||status=="fit_failed"||status=="invalid_input"){
            const auto reason=get(value,"reason");throw std::runtime_error("Incomplete scene computation at "+path+": "+status+"; "+(reason.IsScalar()?reason.Scalar():std::string()));
        }
        if(status=="ruled_out"){
            try{scene::validateDominanceRejection(value);}
            catch(const std::invalid_argument& e){throw std::runtime_error("Unverified dominance rejection at "+path+": "+e.what());}
            catch(const YAML::Exception& e){throw std::runtime_error("Unverified dominance rejection at "+path+": "+e.what());}
        }
        if(value["model_reports"].IsDefined()&&(status=="selected"||status=="needs_review")){
            const auto models=value["model_reports"];std::set<std::pair<std::string,std::string>> actual;bool scored=true;
            if(models.IsSequence())for(const auto& model:models){const auto b=get(model,"background"),t=get(model,"template"),s=get(model,"status");actual.emplace(b.IsScalar()?b.Scalar():"",t.IsScalar()?t.Scalar():"");scored=scored&&s.IsScalar()&&s.Scalar()=="scored";}
            const std::set<std::pair<std::string,std::string>> expected(history::models().begin(),history::models().end());
            if(!models.IsSequence()||models.size()!=expected.size()||actual!=expected||!scored)throw std::runtime_error("Incomplete six model comparison at "+path);
        }
        for(const auto& entry:value)requireCompletedSceneEvidence(entry.second,path+"/"+entry.first.as<std::string>());
    }else if(value.IsSequence())for(std::size_t i=0;i<value.size();++i)requireCompletedSceneEvidence(value[i],path+"/"+std::to_string(i));
}
YAML::Node compactSceneReview(const YAML::Node& value){
    if(value.IsMap()){auto result=map();for(const auto& entry:value){const auto key=entry.first.as<std::string>();if(key=="image_evidence")continue;if(key=="positive_support"&&entry.second.IsMap()){YAML::Node supported;supported["supported"]=immutableCopy(get(entry.second,"supported"));result[key]=supported;}else result[key]=compactSceneReview(entry.second);}return result;}
    if(value.IsSequence()){auto result=seq();for(const auto& item:value)result.push_back(compactSceneReview(item));return result;}
    return immutableCopy(value);
}
}
