#include "SceneRestoration.hpp"
#include "SceneReviewSupport.hpp"
#include "ScenePersistence.hpp"
#include "PythonJson.hpp"
#include <algorithm>
#include <cmath>
#include <set>
#include <stdexcept>
namespace celluniverse::review {
namespace {
using assignment::immutableCopy;using assignment::text;
YAML::Node seq(){return YAML::Node(YAML::NodeType::Sequence);}
std::string id(const YAML::Node& n){return n["hypothesis_id"].as<std::string>();}
std::set<int> sources(const YAML::Node& n){std::set<int> s;for(const auto& i:n["source_indices"])s.insert(i.as<int>());return s;}
YAML::Node bodies(const YAML::Node& options){auto cells=seq();for(const auto& o:options)for(const auto& c:o["cells"])cells.push_back(immutableCopy(c));return cells;}
}
ReviewPassResult reviewMergedIdentities(const YAML::Node& parents,const YAML::Node& options,
 const YAML::Node& original,const YAML::Node& settings,const SceneComparison& compare,
 const HistoricalSeparation& historical){
 auto chosen=immutableCopy(original);std::set<Region> regions;
 for(const auto& merge:original){if(merge["parent_index"].IsNull()||!merge["cells"].size()||merge["source_indices"].size()<2)continue;const auto ms=sources(merge);
  for(const auto& death:original){if(death["kind"].as<std::string>()!="disappearance")continue;
   for(const auto& option:options){if(option["parent_index"].IsNull()||option["parent_index"].as<int>()!=death["parent_index"].as<int>()||option["cells"].size()!=1)continue;const auto os=sources(option);
    if(!os.empty()&&os.size()<ms.size()&&std::includes(ms.begin(),ms.end(),os.begin(),os.end()))regions.emplace(id(merge),id(death));
   }
  }
 }
 const std::vector<Region> ordered(regions.begin(),regions.end());const auto competition=identityCompetitionComponents(original,options,ordered,parents);auto audits=seq();
 for(const auto& region:ordered){YAML::Node merge,death;for(const auto& o:chosen){if(id(o)==region.first)merge.reset(o);if(id(o)==region.second)death.reset(o);}if(!merge.IsDefined()||merge.IsNull()||!death.IsDefined()||death.IsNull())continue;
  auto enumeration=enumerateScenes(chosen,options,merge,death);const auto independent=independentScenes(enumeration.scenes);YAML::Node audit;audit["merged"]=text(region.first);audit["disappearing"]=text(region.second);audit["changed"]=false;
  if(independent.empty()){audit["status"]="needs_review";audit["reason"]="No feasible independent continuation proposal";audits.push_back(audit);continue;}
  const auto priors=structuralIdentityPriors(enumeration.scenes,settings);YAML::Node plans;for(const auto& e:enumeration.scenes)plans[e.first.as<std::string>()]=bodies(e.second);
  YAML::Node opt;opt["extent"]=immutableCopy(settings["roi_extent_multiplier"]);opt["selected_name"]="selected";opt["motion_priors"]=immutableCopy(priors.priors);
  auto evidence=compare(plans,bodies(enumeration.outside),opt);requireCompletedSceneEvidence(evidence);recordIdentityBasis(evidence,priors.audit);audit["image_evidence"]=immutableCopy(evidence);
  const auto comp=competition.find(region);bool ambiguous=comp!=competition.end()&&truth(get(comp->second,"identity_competition_requires_review"));
  double alternative=cost(enumeration.scenes[independent.front()]);for(const auto& n:independent)alternative=std::min(alternative,cost(enumeration.scenes[n]));const double gap=alternative-cost(enumeration.scenes["selected"]);audit["legacy_cost_gap"]=assignment::real(gap);audit["close_legacy_costs"]=std::abs(gap)<=assignment::number(settings["extra_body_penalty"]);
  std::string winner=evidence["status"].as<std::string>()=="selected"?get(evidence,"selected_name").as<std::string>(""):"";
  if(ambiguous){winner.clear();audit["reason"]="Competing regions need a complete component decision";}
  const bool accepted=std::find(independent.begin(),independent.end(),winner)!=independent.end();
  if(!accepted&&!ambiguous&&bodies(enumeration.scenes["selected"]).size()==1&&historical){
   const auto history=historical({merge["parent_index"].as<int>(),death["parent_index"].as<int>()});audit["history"]=immutableCopy(history);
   if(evidence["status"].as<std::string>()=="needs_review"){const auto p=history::persistentSceneChoice(enumeration.scenes,evidence,priors.priors,history,false);audit["persistence"]=immutableCopy(p.audit);if(p.winner)winner=*p.winner;}
   if(std::find(independent.begin(),independent.end(),winner)==independent.end()){const auto c=history::contactSceneChoice(enumeration.scenes,evidence,priors.priors,history,false);audit["contact"]=immutableCopy(c.audit);if(c.winner)winner=*c.winner;}
  }
  if(!ambiguous&&std::find(independent.begin(),independent.end(),winner)!=independent.end()){
   const std::vector<ParentIndex> ps{merge["parent_index"].as<int>(),death["parent_index"].as<int>()};const auto ss=sources(merge);const std::vector<int> indices(ss.begin(),ss.end());
   if(feasibleScene(enumeration.scenes[winner],ps,indices,enumeration.outside)){chosen.reset(immutableCopy(enumeration.outside));for(const auto& o:enumeration.scenes[winner])chosen.push_back(immutableCopy(o));audit["changed"]=true;audit["selected_after"]=text(winner);}
  }
  audit["status"]=truth(audit["changed"])?"corrected":"needs_review";audits.push_back(audit);
 }
 YAML::Node audit;audit["status"]="complete";audit["regions"]=audits;audit["scope"]="Existing multiple-source merge and disappearance restoration; no new contact geometry generated";
 return {chosen,seq(),audit};
}
}
