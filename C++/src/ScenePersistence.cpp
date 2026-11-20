#include "ScenePersistence.hpp"
#include "PythonJson.hpp"
#include "SceneEvidence.hpp"
#include "SpatialAssignment.hpp"
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <limits>
#include <map>
#include <set>
#include <tuple>
#include <stdexcept>
#include <vector>

namespace celluniverse::history {
namespace {
using assignment::immutableCopy; using assignment::number;
using assignment::real; using assignment::text;
YAML::Node get(const YAML::Node& n, const std::string& key) {
    if(!n.IsMap()) return YAML::Node(YAML::NodeType::Null);
    auto value=n[key]; return value.IsDefined()?value:YAML::Node(YAML::NodeType::Null);
}
YAML::Node sequence(const YAML::Node& n) {
    return n.IsSequence()?n:YAML::Node(YAML::NodeType::Sequence);
}
bool truth(const YAML::Node& n) {
    if(!n.IsDefined()||n.IsNull()) return false;
    if(n.IsMap()||n.IsSequence())return n.size()!=0;
    if(scene::isSceneName(n))return !n.Scalar().empty();
    return number(n)!=0;
}
bool isTrue(const YAML::Node& n) { return !n.IsNull()&&assignment::canonicalJson(n)=="true"; }
std::string string(const YAML::Node& n) { return n.IsScalar()?n.as<std::string>():""; }
bool finite(const YAML::Node& n) {
    if(n.IsNull())return false;
    try{return std::isfinite(number(n));}
    catch(const std::invalid_argument&){return false;}
    catch(const YAML::BadConversion&){return false;}
}
using Model=std::pair<std::string,std::string>;
const std::set<Model>& expectedModels() {
    static const std::set<Model> expected(models().begin(),models().end());
    return expected;
}
bool modelListComplete(const YAML::Node& list, bool requireScored) {
    if(!list.IsSequence()||list.size()!=expectedModels().size())return false;
    std::set<Model> actual;
    for(const auto& entry:list) {
        actual.emplace(string(get(entry,"background")),string(get(entry,"template")));
        if(requireScored&&string(get(entry,"status"))!="scored")return false;
    }
    return actual==expectedModels();
}
std::string representative(const YAML::Node& evidence,const std::string& name) {
    for(const auto& group:sequence(get(evidence,"geometry_groups"))) {
        for(const auto& item:sequence(group)) if(string(item)==name)return string(group[0]);
    }
    return name;
}
YAML::Node tailWeights(const YAML::Node& input,std::int64_t count) {
    if(count<0||!input.IsSequence()||input.size()<static_cast<std::uint64_t>(count))return YAML::Node(YAML::NodeType::Null);
    YAML::Node result(YAML::NodeType::Sequence);
    for(std::size_t i=input.size()-count;i<input.size();++i)result.push_back(immutableCopy(input[i]));
    return result;
}
}

YAML::Node bodySupport(const YAML::Node& evidence,const std::string& name,int count) {
    const auto modelReports=get(evidence,"model_reports");
    const auto status=string(get(evidence,"status"));
    YAML::Node result;
    if((status!="selected"&&status!="needs_review")||!modelListComplete(modelReports,true)) {
        result["supported"]=false;result["reason"]="All six image models must complete";return result;
    }
    const auto rep=representative(evidence,name);
    YAML::Node reports(YAML::NodeType::Sequence);bool all=true;
    for(const auto& model:modelReports) {
        const auto plan=get(get(model,"plans"),rep);
        const int per=string(get(model,"template"))=="mask"?1:2;
        auto full=positiveBodies(get(plan,"target_weights"),count,per);
        const auto folds=get(plan,"cv_fits");
        YAML::Node checks(YAML::NodeType::Sequence);bool validFolds=true;
        if(folds.IsSequence()&&folds.size()==2) {
            for(const auto& fold:folds) {
                auto check=positiveBodies(tailWeights(get(fold,"body_weights"),static_cast<std::int64_t>(count)*per),count,per);
                validFolds=validFolds&&truth(check["supported"]);checks.push_back(check);
            }
        }
        const auto bodyCount=get(plan,"body_count");
        const bool supported=finite(bodyCount)&&number(bodyCount)==count&&truth(full["supported"])
            &&checks.size()==2&&validFolds;
        YAML::Node row;row["background"]=immutableCopy(get(model,"background"));
        row["template"]=immutableCopy(get(model,"template"));row["full"]=full;
        row["folds"]=checks;row["supported"]=supported;reports.push_back(row);all=all&&supported;
    }
    result["supported"]=all;result["models"]=reports;return result;
}

Choice persistentSceneChoice(const YAML::Node& scenes,const YAML::Node& evidence,
                             const YAML::Node& structural,const YAML::Node& history,bool competing) {
    YAML::Node audit;
    audit["schema"]="historical_scene_continuity_v1";audit["changed"]=false;
    audit["status"]="needs_review";audit["gt_access"]=false;audit["history"]=immutableCopy(history);
    audit["candidates"]=YAML::Node(YAML::NodeType::Map);
    audit["policy"]="Previously separated independent identities; every declared model improves held-out voxel MSE and paired block loss versus merged scene, at least one passes the existing full comparison gate. Unique lowest explicit structural prior selects among feasible independent continuations. No residual or endpoint total is used for this final geometric choice.";
    const auto selected=get(scenes,"selected");int bodies=0,deaths=0;
    for(const auto& option:sequence(selected)) {
        bodies+=sequence(get(option,"cells")).size();
        deaths+=string(get(option,"kind"))=="disappearance";
    }
    if(competing||string(get(evidence,"status"))!="needs_review"||bodies!=1||selected.size()!=2||deaths!=1) {
        audit["status"]="not_applicable";
        audit["reason"]="Requires one merged body and one lost identity, unresolved image review, and no competing identity restoration";
        return {std::nullopt,audit};
    }
    if(!truth(get(history,"complete"))||!truth(get(history,"separated"))) {
        audit["reason"]="No completed historical image evidence of separated independent bodies";return {std::nullopt,audit};
    }
    if(structural.IsNull()||!structural.IsDefined()) {
        audit["reason"]="Missing finite explicit structural priors";return {std::nullopt,audit};
    }
    if(!modelListComplete(get(evidence,"model_reports"),true)) {
        audit["reason"]="Image comparison did not complete all declared fluorescence models";return {std::nullopt,audit};
    }
    std::vector<std::pair<double,std::string>> eligible;
    for(const auto& entry:scenes) {
        const auto name=entry.first.as<std::string>();const auto scene=entry.second;
        if(!isIndependentContinuationScene(scene))continue;
        YAML::Node comparisons(YAML::NodeType::Sequence);
        for(const auto& c:sequence(get(get(evidence,"dominance"),name)))
            if(string(get(c,"other"))=="selected")comparisons.push_back(immutableCopy(c));
        const bool complete=modelListComplete(comparisons,false);
        bool positive=complete,strong=false;
        for(const auto& c:comparisons) {
            const auto cv=get(c,"cv_improvement"),paired=get(c,"paired_improvement");
            positive=positive&&finite(cv)&&number(cv)>0&&finite(paired)&&number(paired)>0;
            strong=strong||isTrue(get(c,"passes"));
        }
        strong=complete&&strong;
        const auto prior=get(structural,name);
        YAML::Node support(YAML::NodeType::Null);
        if(truth(get(history,"observed_division_endpoint_used"))) {
            int count=0;for(const auto& option:scene)count+=option["cells"].size();
            support.reset(bodySupport(evidence,name,count));
        }
        const bool supported=support.IsNull()||truth(support["supported"]);
        const bool accepted=positive&&strong&&finite(prior)&&supported;
        YAML::Node candidate;candidate["all_models_improve"]=positive;
        candidate["some_model_passes_full_gate"]=strong;candidate["structural_prior"]=immutableCopy(prior);
        candidate["eligible"]=accepted;candidate["comparisons"]=comparisons;
        candidate["birth_endpoint_current_body_support"]=support;
        audit["candidates"][text(name)]=candidate;
        if(accepted)eligible.emplace_back(number(prior),name);
    }
    if(eligible.empty()) {
        audit["reason"]="No independent continuation scene has consistent current image support";return {std::nullopt,audit};
    }
    std::sort(eligible.begin(),eligible.end());double scale=1;
    for(const auto& entry:eligible)scale=std::max(scale,std::abs(entry.first));
    const double tolerance=16*std::numeric_limits<double>::epsilon()*scale;
    audit["structural_numeric_tie_tolerance"]=real(tolerance);
    if(eligible.size()>1&&eligible[1].first-eligible[0].first<=tolerance) {
        audit["reason"]="Independent continuation scenes tie on structural prior; identity remains unresolved";return {std::nullopt,audit};
    }
    const auto winner=eligible[0].second;
    audit["status"]="corrected";audit["changed"]=true;audit["selected_name"]=text(winner);
    audit["reason"]="Historical separation and consistent current image support preserve two existing identities";
    return {winner,audit};
}
}  // namespace celluniverse::history
