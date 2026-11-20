#include "SceneContact.hpp"
#include "PythonJson.hpp"
#include "SceneEvidence.hpp"
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <functional>
#include <limits>
#include <map>
#include <set>
#include <vector>

namespace celluniverse::history {
using assignment::real;using assignment::text;using assignment::number;using assignment::integerNode;using assignment::immutableCopy;
namespace {
bool present(const YAML::Node& n){return n.IsDefined()&&!n.IsNull();}
YAML::Node lookup(const YAML::Node& n,const std::string& key){if(!n.IsDefined()||!n.IsMap())return YAML::Node(YAML::NodeType::Null);const auto value=n[key];return value.IsDefined()?value:YAML::Node(YAML::NodeType::Null);}
YAML::Node get(const YAML::Node& n,const char* key){return lookup(n,key);}
std::string string(const YAML::Node& n){return n.IsScalar()?n.as<std::string>():"";}
bool isString(const YAML::Node& n){return n.IsScalar()&&scene::isSceneName(n);}
bool yes(const YAML::Node& n){if(!n.IsScalar()||n.Tag()=="!"||n.Tag()=="tag:yaml.org,2002:str")return false;const auto s=n.Scalar();return s=="true"||s=="True"||s=="TRUE"||s=="yes"||s=="Yes"||s=="YES"||s=="on"||s=="On"||s=="ON";}
bool nonnegativeInt(const YAML::Node& n){if(!integerNode(n))return false;try{return n.as<long long>()>=0;}catch(const std::invalid_argument&){return false;}catch(const YAML::BadConversion&){return false;}}
std::vector<long long> ints(const YAML::Node& n){std::vector<long long> out;if(!n.IsSequence())return out;for(const auto& x:n)out.push_back(x.as<long long>());return out;}
std::set<std::string> parentsOf(const YAML::Node& list){std::set<std::string> out;for(const auto& o:list)out.insert(assignment::canonicalJson(get(o,"parent_index")));return out;}
using ModelKey=std::pair<std::string,std::string>;
ModelKey key(const YAML::Node& m){return{string(get(m,"background")),string(get(m,"template"))};}
std::set<ModelKey> expected(){return{models().begin(),models().end()};}
bool sameNumeric(const YAML::Node& a,const YAML::Node& b){try{return !isString(a)&&!isString(b)&&number(a)==number(b);}catch(const std::invalid_argument&){return false;}catch(const YAML::BadConversion&){return false;}}
bool sameList(const YAML::Node& a,const YAML::Node& b){if(!a.IsSequence()||!b.IsSequence()||a.size()!=b.size())return false;for(std::size_t i=0;i<a.size();++i)if(assignment::canonicalJson(a[i])!=assignment::canonicalJson(b[i])&&!sameNumeric(a[i],b[i]))return false;return true;}
}
const std::array<std::pair<std::string,std::string>,6>& models(){static const std::array<ModelKey,6> value{{{"constant","mask"},{"constant","smooth"},{"affine","mask"},{"affine","smooth"},{"quadratic","mask"},{"quadratic","smooth"}}};return value;}
bool isIndependentContinuationScene(const YAML::Node& list){
    if(!list.IsSequence()||list.size()!=2)return false;
    std::vector<long long> parents,tokens;std::array<YAML::Node,2> sources,groups;
    for(int i=0;i<2;++i){const auto o=list[i];const auto kind=string(get(o,"kind"));const auto cells=get(o,"cells");if((kind!="continuation"&&kind!="merge_correction")||!cells.IsSequence()||cells.size()!=1)return false;const auto p=get(o,"parent_index");if(!nonnegativeInt(p))return false;parents.push_back(p.as<long long>());sources[i].reset(get(o,"source_indices"));if(!sources[i].IsSequence())return false;for(const auto& source:sources[i]){if(!nonnegativeInt(source))return false;tokens.push_back(source.as<long long>());}groups[i].reset(get(o,"shared_observation"));}
    if(parents[0]==parents[1]||std::set<long long>(tokens.begin(),tokens.end()).size()!=tokens.size())return false;
    if(!present(groups[0])&&!present(groups[1]))return sources[0].size()&&sources[1].size();
    if(!groups[0].IsMap()||!groups[1].IsMap())return false;
    const auto id=get(groups[0],"group_id"),expectedSources=get(groups[0],"source_indices");
    if(!isString(id)||id.Scalar().empty()||!expectedSources.IsSequence()||expectedSources.size()!=1||!nonnegativeInt(expectedSources[0])||tokens!=ints(expectedSources))return false;
    const std::set<long long> expectedParents(parents.begin(),parents.end());
    for(const auto& group:groups){const auto groupId=get(group,"group_id"),members=get(group,"parent_indices");if(!isString(groupId)||groupId.Scalar()!=id.Scalar()||!sameList(get(group,"source_indices"),expectedSources)||!members.IsSequence()||members.size()!=2)return false;for(const auto& m:members)if(!integerNode(m))return false;const auto values=ints(members);if(std::set<long long>(values.begin(),values.end())!=expectedParents)return false;}
    return true;
}
std::pair<bool,std::string> established(const YAML::Node& history){
    if(!yes(get(history,"complete")))return{false,"Historical identity evidence is incomplete or conflicting"};
    if(yes(get(history,"separated")))return{true,"Earlier image evidence established two independent basins"};
    const auto boundary=get(history,"reviewed_independent_initialization");
    if(boundary.IsMap()){const auto ids=get(boundary,"cell_ids"),frame=get(boundary,"frame");if(integerNode(frame)&&ids.IsSequence()&&ids.size()==2&&isString(ids[0])&&isString(ids[1])&&!ids[0].Scalar().empty()&&!ids[1].Scalar().empty()&&ids[0].Scalar()!=ids[1].Scalar())return{true,"Two distinct identities were explicitly reviewed at initialization"};}
    return{false,"No independent historical basins or reviewed two-identity initialization"};
}
YAML::Node positiveBodies(const YAML::Node& weights,int bodies,int perbody){
    if(bodies<=0||perbody<=0)throw std::invalid_argument("Body coefficient dimensions must be positive");
    YAML::Node report;report["supported"]=false;
    std::vector<double> values;std::vector<std::size_t> shape;
    try{
        std::function<std::vector<std::size_t>(const YAML::Node&,int)> convert;
        convert=[&](const YAML::Node& value,int depth)->std::vector<std::size_t>{
            if(depth>256||value.IsMap())throw std::invalid_argument("Nonnumeric coefficient array");
            if(!value.IsSequence()){values.push_back(present(value)?number(value):std::numeric_limits<double>::quiet_NaN());return{};}
            std::vector<std::size_t> childShape;bool first=true;
            for(const auto& child:value){const auto next=convert(child,depth+1);if(!first&&childShape!=next)throw std::invalid_argument("Ragged coefficient array");childShape=next;first=false;}
            std::vector<std::size_t> result{value.size()};result.insert(result.end(),childShape.begin(),childShape.end());return result;
        };
        shape=convert(weights,0);
    }catch(const std::invalid_argument&){report["reason"]="Missing or nonnumeric target coefficients";return report;}
    catch(const YAML::BadConversion&){report["reason"]="Missing or nonnumeric target coefficients";return report;}
    const std::int64_t expectedCount=static_cast<std::int64_t>(bodies)*perbody;
    if(shape.size()!=1||expectedCount<0||values.size()!=static_cast<std::uint64_t>(expectedCount)||std::any_of(values.begin(),values.end(),[](double x){return !std::isfinite(x)||x<0;})){report["reason"]="Invalid target coefficient count or values";return report;}
    std::vector<double> sums(bodies,0.);for(int i=0;i<bodies;++i)for(int j=0;j<perbody;++j)sums[i]+=values[i*perbody+j];
    if(std::any_of(sums.begin(),sums.end(),[](double x){return !std::isfinite(x);})){report["reason"]="Nonfinite total target amplitude";return report;}
    double maximum=1.;for(double value:values)maximum=std::max(maximum,std::abs(value));const double tolerance=(std::numeric_limits<double>::epsilon()*std::max(values.size(),std::size_t(1)))*maximum;
    const bool good=std::all_of(sums.begin(),sums.end(),[&](double s){return s>tolerance;});report["supported"]=good;report["body_amplitudes"]=YAML::Node(YAML::NodeType::Sequence);for(double s:sums)report["body_amplitudes"].push_back(real(s));report["numerical_tolerance"]=real(tolerance);report["reason"]=good?"Every target has positive fluorescence support":"At least one target lacks positive fluorescence support";return report;
}
YAML::Node modelSupport(const YAML::Node& model,const std::string& representative){
    YAML::Node report;report["background"]=immutableCopy(get(model,"background"));report["template"]=immutableCopy(get(model,"template"));report["representative"]=text(representative);report["supported"]=false;
    const auto plans=get(model,"plans");const auto plan=lookup(plans,representative);const auto count=get(plan,"body_count");
    if(!plan.IsMap()||!sameNumeric(count,real(2.))){report["reason"]="Missing two-body model fit";return report;}
    const int perbody=string(get(model,"template"))=="mask"?1:2;report["full_fit"]=positiveBodies(get(plan,"target_weights"),2,perbody);const auto folds=get(plan,"cv_fits");
    if(!folds.IsSequence()||folds.size()!=2){report["reason"]="Both cross-validation fits must be recorded";return report;}
    YAML::Node reports(YAML::NodeType::Sequence);bool supported=yes(report["full_fit"]["supported"]);
    for(const auto& fold:folds){const auto weights=get(fold,"body_weights");YAML::Node next;if(!weights.IsSequence()||weights.size()<std::size_t(2*perbody)){next["supported"]=false;next["reason"]="Missing cross-validation target weights";}else{YAML::Node tail(YAML::NodeType::Sequence);for(std::size_t i=weights.size()-2*perbody;i<weights.size();++i)tail.push_back(immutableCopy(weights[i]));next=positiveBodies(tail,2,perbody);}supported=supported&&yes(next["supported"]);reports.push_back(next);}
    report["cross_validation_fits"]=reports;report["supported"]=supported;report["reason"]=supported?"Both targets remain supported in full fit and both folds":"A target is unsupported in a fitted model or fold";return report;
}
Choice contactSceneChoice(const YAML::Node& scenes,const YAML::Node& evidence,const YAML::Node& structural,const YAML::Node& history,bool competing){
    YAML::Node audit;audit["schema"]="established_contact_continuity_v1";audit["status"]="needs_review";audit["changed"]=false;audit["gt_access"]=false;audit["history"]=immutableCopy(history);audit["candidates"]=YAML::Node(YAML::NodeType::Map);audit["policy"]="Established independent identities cannot fuse solely because the current fluorescence favors one body. Require positive support for both bodies in all six models and both validation folds. Discard independent geometries robustly dominated by another supported independent geometry in all six models, then select the unique lowest structural prior among survivors.";audit["image_ranking_overridden"]=false;
    for(const char* limitation:{"Positive fitted amplitudes are observational support, not calibrated evidence of biological identity.","This is an explicit nonfusion model assumption and may retain shape uncertainty.","Only existing feasible two-parent alternatives are considered; absent alternatives require a separate proposal mechanism."})audit["limitations"].push_back(limitation);
    const auto selected=get(scenes,"selected");std::size_t bodies=0,deaths=0;if(selected.IsSequence())for(const auto& o:selected){bodies+=get(o,"cells").size();deaths+=string(get(o,"kind"))=="disappearance";}
    const auto reject=[&](const std::string& reason){audit["reason"]=text(reason);return Choice{std::nullopt,audit};};
    if(competing||!selected.IsSequence()||selected.size()!=2||bodies!=1||deaths!=1){audit["status"]="not_applicable";return reject("Requires an unambiguous merged observation plus one lost identity");}
    const auto establishedResult=established(history);audit["established_identity_basis"]=text(establishedResult.second);if(!establishedResult.first)return reject(establishedResult.second);
    if(!present(structural))return reject("Missing explicit structural priors");
    const auto reports=get(evidence,"model_reports");const auto status=string(get(evidence,"status"));std::set<ModelKey> keys;bool allScored=true;if(reports.IsSequence())for(const auto& m:reports){keys.insert(key(m));allScored=allScored&&string(get(m,"status"))=="scored";}
    if((status!="selected"&&status!="needs_review")||!reports.IsSequence()||reports.size()!=models().size()||keys!=expected()||!allScored)return reject("All six image models must complete before contact persistence is considered");
    std::map<std::string,std::string> representatives;const auto groups=get(evidence,"geometry_groups");if(groups.IsSequence())for(const auto& group:groups)if(group.IsSequence()&&group.size())for(const auto& name:group)representatives[string(name)]=string(group[0]);
    const auto representative=[&](const std::string& name){const auto found=representatives.find(name);return found==representatives.end()?name:found->second;};
    const auto expectedParents=parentsOf(selected);std::vector<std::pair<double,std::string>> eligible;
    for(const auto& entry:scenes){const auto name=entry.first.as<std::string>();const auto candidate=entry.second;if(!isIndependentContinuationScene(candidate)||parentsOf(candidate)!=expectedParents||expectedParents.size()!=2||expectedParents.count("null"))continue;
        const auto prior=lookup(structural,name);double value=0;bool finite=false;try{if(present(prior)){value=number(prior);finite=std::isfinite(value);}}catch(const std::invalid_argument&){}catch(const YAML::BadConversion&){}
        YAML::Node support(YAML::NodeType::Sequence);bool supported=true;for(const auto& model:reports){const auto row=modelSupport(model,representative(name));supported=supported&&yes(row["supported"]);support.push_back(row);}
        YAML::Node row;row["structural_prior"]=finite?real(value):YAML::Node(YAML::NodeType::Null);row["all_models_and_folds_support_both_bodies"]=supported;row["eligible"]=finite&&supported;row["model_support"]=support;audit["candidates"][name]=row;if(finite&&supported)eligible.emplace_back(value,name);
    }
    if(eligible.empty())return reject("No feasible independent continuation has complete current support for both targets");
    std::vector<std::pair<double,std::string>> survivors;const auto dominance=get(evidence,"dominance");
    for(const auto& candidate:eligible){const auto& name=candidate.second;YAML::Node dominated(YAML::NodeType::Sequence);for(const auto& other:eligible){const auto otherRep=representative(other.second);if(otherRep==representative(name))continue;const auto records=lookup(dominance,otherRep);std::size_t count=0;std::set<ModelKey> seen;bool passes=true;if(records.IsSequence())for(const auto& d:records)if(string(get(d,"other"))==representative(name)){++count;seen.insert(key(d));passes=passes&&yes(get(d,"passes"));}if(count==models().size()&&seen==expected()&&passes)dominated.push_back(text(other.second));}audit["candidates"][name]["dominated_by_independent_scenes"]=dominated;audit["candidates"][name]["survives_geometry_pruning"]=dominated.size()==0;if(!dominated.size())survivors.push_back(candidate);}
    if(survivors.empty())return reject("Conflicting geometric dominance leaves no independent scene");
    std::sort(survivors.begin(),survivors.end());double scale=1.;for(const auto& x:survivors)scale=std::max(scale,std::abs(x.first));const double tolerance=(16*std::numeric_limits<double>::epsilon())*scale;audit["structural_numeric_tie_tolerance"]=real(tolerance);
    if(survivors.size()>1&&survivors[1].first-survivors[0].first<=tolerance)return reject("Independent continuation plans tie on structural prior; identity remains unresolved");
    const auto winner=survivors[0].second;audit["status"]="corrected";audit["changed"]=true;audit["selected_name"]=text(winner);audit["image_ranking_overridden"]=true;audit["reason"]="Historical independent identities and current support preserve two touching cells despite the current image ranking";return{winner,audit};
}
}
