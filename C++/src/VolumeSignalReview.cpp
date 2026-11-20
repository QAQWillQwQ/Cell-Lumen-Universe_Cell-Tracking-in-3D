#include "VolumeSignalReview.hpp"
#include "VolumeSanityReview.hpp"
#include "SceneReviewSupport.hpp"
#include "ScenePersistence.hpp"
#include "SceneEvidence.hpp"
#include "PythonJson.hpp"
#include <chrono>
#include <cmath>
#include <set>
#include <vector>

namespace celluniverse::review {
namespace {
using assignment::immutableCopy;using assignment::text;using assignment::real;
YAML::Node seq(){return YAML::Node(YAML::NodeType::Sequence);}
YAML::Node map(){return YAML::Node(YAML::NodeType::Map);}
YAML::Node nil(){return YAML::Node(YAML::NodeType::Null);}
YAML::Node policy(const YAML::Node& settings){
    const auto value=get(settings,"volume_sanity_review");if(value.IsNull())return nil();
    if(!value.IsMap()||get(value,"schema").as<std::string>("")!="volume_sanity_review_v1")throw std::invalid_argument("Expected explicit volume_sanity_review_v1 policy");
    const std::set<std::string> allowed{"schema","same_frame_volume_ratio","continuation_volume_ratio","calibration_sha256"};
    for(const auto& field:value)if(!allowed.count(field.first.as<std::string>()))throw std::invalid_argument("Unknown volume sanity policy fields");
    const auto digest=get(value,"calibration_sha256");const auto h=digest.as<std::string>("");
    if(!digest.IsScalar()||h.size()!=64||h.find_first_not_of("0123456789abcdef")!=std::string::npos)throw std::invalid_argument("Volume limits require a calibration SHA256");
    auto out=immutableCopy(value);
    for(const std::string key:{"same_frame_volume_ratio","continuation_volume_ratio"}){
        const auto limits=get(value,key);if(!limits.IsSequence()||limits.size()!=2)throw std::invalid_argument("Volume ratio limits require two positive numbers");
        for(const auto& n:limits){const auto j=assignment::canonicalJson(n);if(j=="true"||j=="false")throw std::invalid_argument("Volume ratio limits require two positive numbers");}
        const double lo=assignment::number(limits[0]),hi=assignment::number(limits[1]);
        if(!std::isfinite(lo)||!std::isfinite(hi)||!(0<lo&&lo<1&&1<hi))throw std::invalid_argument("Volume limits must straddle one with finite positive bounds");
        auto values=seq();values.push_back(real(lo));values.push_back(real(hi));out[key]=values;
    }return out;
}
YAML::Node geometry(const YAML::Node& bodies){auto result=seq();for(const auto& body:scene::geometryKey(bodies)){auto row=seq();for(const auto& x:body)row.push_back(text(x));result.push_back(row);}return result;}
YAML::Node related(const YAML::Node& value,const std::string& hid,const std::string& path="scene_review"){
    auto out=seq();if(value.IsMap()){
        bool match=false;for(const std::string k:{"selected_before","selected_after","hypothesis_id"}){const auto v=get(value,k);if(v.IsScalar()){if(v.as<std::string>()==hid)match=true;}else if(v.IsSequence())for(const auto& item:v)if(item.IsScalar()&&item.as<std::string>()==hid)match=true;}
        if(match&&(value["status"].IsDefined()||value["changed"].IsDefined())){YAML::Node row;row["path"]=text(path);row["status"]=immutableCopy(get(value,"status"));row["changed"]=immutableCopy(get(value,"changed"));row["reason"]=immutableCopy(get(value,"reason"));row["link_basis"]="explicit hypothesis reference";out.push_back(row);}
        for(const auto& child:value){const auto key=child.first.as<std::string>();if(key!="image_evidence")for(const auto& row:related(child.second,hid,path+"/"+key))out.push_back(row);}
    }else if(value.IsSequence())for(std::size_t i=0;i<value.size();++i)for(const auto& row:related(value[i],hid,path+"/"+std::to_string(i)))out.push_back(row);return out;
}
}
VolumeReviewCache::VolumeReviewCache(SceneComparison compare):compare_(std::move(compare)){if(!compare_)throw std::invalid_argument("Volume comparison callback required");}
VolumeReviewFailure::VolumeReviewFailure(const std::string& message,const YAML::Node& value):std::runtime_error(message),audit(assignment::immutableCopy(value)){}
YAML::Node reviewVolumeSanity(const YAML::Node& parents,const YAML::Node& chosen,const YAML::Node& settings,const YAML::Node& spacing,VolumeReviewCache& cache,const std::string& phase,const ImageDigest& imageDigest,const YAML::Node& relatedSceneReview){
    using assignment::immutableCopy;using assignment::text;using assignment::real;
    if(phase.empty()||phase.find_first_not_of(" \t\r\n\f\v")!=0||phase.find_last_not_of(" \t\r\n\f\v")!=phase.size()-1)throw std::invalid_argument("Volume review phase must be an explicit nonempty string");
    const auto started=std::chrono::steady_clock::now();const auto elapsed=[&](){return std::chrono::duration<double>(std::chrono::steady_clock::now()-started).count();};
    const auto p=policy(settings);YAML::Node audit;audit["schema"]="mandatory_volume_signal_review_v1";audit["phase"]=text(phase);audit["gt_access"]=false;audit["changes_geometry"]=false;audit["changes_identity"]=false;audit["changes_category"]=false;audit["policy"]=immutableCopy(p);audit["status"]=p.IsNull()?"not_enabled":"complete";audit["reviews"]=seq();audit["scope"]="Signal support only. A supported large ellipsoid may still contain multiple cells; one-body boundaries and ancestry are not certified.";audit["interpretation"]="Completed unresolved volume flags remain unresolved. Existing joint identity, component and division review own any actual repair.";std::size_t comparisons=0,reused=0;audit["comparison_count"]=comparisons;audit["cached_comparison_count"]=reused;
    std::size_t bodyCount=0;for(const auto& o:chosen)bodyCount+=o["cells"].size();YAML::Node reference;reference["body_count"]=bodyCount;reference["status"]=bodyCount>=4?"available":"insufficient_peers";reference["median_definition"]="np.median(V); even N uses arithmetic mean of central two volumes";reference["interpretation"]="Sparse peer ratios can be computed but do not establish normal size. Low N alone does not trigger fitting; an empirical ratio violation can still trigger review despite sparse peers.";audit["frame_reference"]=reference;
    if(p.IsNull()){audit["seconds"]=real(elapsed());return audit;}
    const auto flags=collectVolumeTriggers(parents,chosen,settings,spacing);audit["triggered_body_count"]=flags.size();if(!flags.size()){audit["seconds"]=real(elapsed());return audit;}
    if(!imageDigest)throw std::invalid_argument("Original image digest callback required for flagged volume review");const auto imageSha=imageDigest();if(imageSha.size()!=64||imageSha.find_first_not_of("0123456789abcdef")!=std::string::npos)throw std::invalid_argument("Invalid original image SHA256");
    for(std::size_t index=0;index<flags.size();++index){const auto flag=flags[index];const auto hid=flag["hypothesis_id"].as<std::string>();const auto bodyIndex=flag["body_index"].as<std::size_t>();auto target=seq(),others=seq();for(const auto& o:chosen)for(std::size_t i=0;i<o["cells"].size();++i){if(o["hypothesis_id"].as<std::string>()==hid&&i==bodyIndex){if(!target.size())target.push_back(immutableCopy(o["cells"][i]));}else others.push_back(immutableCopy(o["cells"][i]));}if(target.size()!=1)throw std::invalid_argument("Flagged volume body missing from selected frame");
        auto keyData=seq();keyData.push_back(text(imageSha));keyData.push_back(geometry(target));keyData.push_back(geometry(others));auto spacingKey=seq();for(const auto& s:spacing)spacingKey.push_back(real(assignment::number(s)));keyData.push_back(spacingKey);keyData.push_back(real(assignment::number(settings["roi_extent_multiplier"])));auto models=seq();for(const auto& m:history::models()){auto pair=seq();pair.push_back(text(m.first));pair.push_back(text(m.second));models.push_back(pair);}keyData.push_back(models);const auto key=assignment::canonicalJson(keyData);
        auto row=immutableCopy(flag);row["status"]="completed_unresolved";row["image_sha256"]=text(imageSha);row["linked_scene_reviews"]=related(relatedSceneReview,hid);const auto tick=std::chrono::steady_clock::now();const auto rowElapsed=[&](){return std::chrono::duration<double>(std::chrono::steady_clock::now()-tick).count();};YAML::Node evidence=nil();std::string status;bool wasReused=false;
        try{const auto found=cache.entries_.find(key);if(found!=cache.entries_.end()){evidence.reset(immutableCopy(found->second["image_evidence"]));row["evidence_reused"]=true;row["evidence_reference"]=immutableCopy(found->second["reference"]);++reused;wasReused=true;}else{++comparisons;auto plans=map();plans["selected"]=immutableCopy(target);plans["absent"]=seq();YAML::Node options;options["extent"]=immutableCopy(settings["roi_extent_multiplier"]);options["selected_name"]="selected";evidence.reset(cache.compare_(plans,others,options));row["evidence_reused"]=false;}audit["comparison_count"]=comparisons;audit["cached_comparison_count"]=reused;requireCompletedSceneEvidence(evidence,"volume_sanity/"+phase+"/"+std::to_string(index));status=get(evidence,"status").as<std::string>("");const std::set<std::string> accepted{"selected","needs_review","flat_image","outside_image","insufficient_blocks"};if(!accepted.count(status))throw std::runtime_error("Volume signal review has unknown or incomplete status: "+status);if((status=="selected"||status=="needs_review")&&!evidence["model_reports"].IsDefined())throw std::runtime_error("Volume signal review lacks completed six-model evidence");}
        catch(const std::bad_alloc&){throw;}
        catch(const std::exception& error){audit["comparison_count"]=comparisons;audit["cached_comparison_count"]=reused;row["status"]="failed";row["error"]=text(error.what());row["image_evidence"]=immutableCopy(evidence);row["seconds"]=real(rowElapsed());audit["reviews"].push_back(row);audit["status"]="failed";audit["seconds"]=real(elapsed());throw VolumeReviewFailure(error.what(),audit);}
        row["image_evidence"]=immutableCopy(evidence);const auto support=history::bodySupport(evidence,"selected",1);row["positive_support"]=immutableCopy(support);const bool supported=status=="selected"&&get(evidence,"selected_name").as<std::string>("")=="selected"&&truth(get(support,"supported"));row["signal_supported"]=supported;row["reason"]=supported?"All six models support the body signal; oversized or undersized boundary remains unresolved.":"The signal comparison is inconclusive or does not support this body; geometry and category remain unchanged.";row["boundary_correctness_verified"]=false;row["seconds"]=real(rowElapsed());
        if(!wasReused){YAML::Node entry;entry["image_evidence"]=immutableCopy(evidence);YAML::Node ref;ref["phase"]=text(phase);ref["review_index"]=index;ref["hypothesis_id"]=immutableCopy(flag["hypothesis_id"]);ref["body_index"]=immutableCopy(flag["body_index"]);entry["reference"]=ref;cache.entries_.emplace(key,entry);}audit["reviews"].push_back(row);
    }
    audit["seconds"]=real(elapsed());std::size_t count=0;for(const auto& row:audit["reviews"])if(truth(get(row,"evidence_reused")))++count;if(comparisons+reused!=audit["reviews"].size()||reused!=count)throw std::runtime_error("Volume audit comparison accounting mismatch");requireCompletedSceneEvidence(audit);return audit;
}
YAML::Node linkActualSceneRepairs(const YAML::Node& audit,const YAML::Node& sceneReview,const YAML::Node& finalChosen){auto result=assignment::immutableCopy(audit);std::set<std::string> finalKeys;for(const auto& o:finalChosen)for(const auto& body:o["cells"]){auto one=seq();one.push_back(body);finalKeys.insert(assignment::canonicalJson(geometry(one)));}auto rows=result["reviews"];if(rows.IsSequence())for(auto row:rows){row["linked_scene_reviews"]=related(sceneReview,row["hypothesis_id"].as<std::string>());const bool present=finalKeys.count(assignment::canonicalJson(row["body_geometry_key"]));row["original_geometry_still_present"]=present;row["replacement_scope"]=present?"Original shape retained; size warning remains unresolved.":"Original shape no longer present after scene review; this alone does not certify replacement boundary or ancestry.";}return result;}
}
