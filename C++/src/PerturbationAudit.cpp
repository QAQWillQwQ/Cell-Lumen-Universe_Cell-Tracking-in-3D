#include "PerturbationAudit.hpp"
#include "PythonJson.hpp"
#include <chrono>
#include <cmath>
#include <exception>
#include <limits>
#include <map>
#include <memory>
#include <set>
#include <stdexcept>
extern "C" void dgetrf_(const int*,const int*,double*,const int*,int*,int*);
namespace celluniverse::residual {
namespace {
using namespace assignment;
using Counts = std::map<std::string, std::size_t>;
const std::vector<std::string> countNames{"attempted","scored","invalid_not_scored","accepted","rejected_after_scoring","residual_improved_but_total_rejected","accepted_without_residual_improvement"};
Counts emptyCounts() { Counts value; for(const auto& name:countNames)value[name]=0; return value; }
YAML::Node countNode(const Counts& value) { YAML::Node node;for(const auto& item:value)node[item.first]=item.second;return node; }
YAML::Node delta(const YAML::Node& before,const YAML::Node& after) {
    YAML::Node result(YAML::NodeType::Map);
    for(const char* field:{"residual","normalized_residual","null_residual","total","complexity","motion","shape","absolute_difference"})
        if(before[field].IsDefined()&&after[field].IsDefined())result[field]=real(number(after[field])-number(before[field]));
    if(result["complexity"].IsDefined()&&result["motion"].IsDefined()&&result["shape"].IsDefined())
        result["prior_sum"]=real(number(result["complexity"])+number(result["motion"])+number(result["shape"]));
    return result;
}
double determinant(const Mat3& matrix) {
    Mat3 a=matrix;int n=3,info=0,piv[3];dgetrf_(&n,&n,a.data(),&n,piv,&info);
    if(info<0)throw std::runtime_error("Invalid audit determinant input");if(info>0)return 0;
    double sign=1,logdet=0;
    for(int i=0;i<3;++i){if(piv[i]!=i+1)sign=-sign;if(a(i,i)<0)sign=-sign;logdet+=std::log(std::abs(a(i,i)));}
    return sign*std::exp(logdet);
}
YAML::Node geometryDifference(const Cells& seed,const Cells& retained,const Vec3& spacing) {
    YAML::Node result;result["bodies"]=YAML::Node(YAML::NodeType::Sequence);result["body_count_changed"]=seed.size()!=retained.size();
    if(seed.size()!=retained.size()){result["changed"]=true;return result;}
    bool changed=false;
    for(std::size_t i=0;i<seed.size();++i){
        const auto& a=seed[i];const auto& b=retained[i];const Vec3 shift=b.center-a.center;
        YAML::Node row;row["body_index"]=i;row["center_shift_xyz"]=YAML::Node(YAML::NodeType::Sequence);
        for(int j=0;j<3;++j)row["center_shift_xyz"].push_back(real(shift[j]));
        row["center_shift_raw_voxel_norm"]=real(shift.norm());row["center_shift_calibrated_norm"]=real((shift.array()*spacing.array()).matrix().norm());
        row["relative_shape_matrix_change"]=real((b.shape-a.shape).norm()/std::max(a.shape.norm(),std::numeric_limits<double>::min()));
        row["volume_ratio"]=real(std::sqrt(determinant(b.shape)/determinant(a.shape)));
        result["bodies"].push_back(row);changed=changed||(a.center.array()!=b.center.array()).any()||(a.shape.array()!=b.shape.array()).any();
    }
    result["changed"]=changed;return result;
}
struct ScoreCalls{std::size_t calls=0,failed=0,voxels=0;double seconds=0;};
YAML::Node scoreCallsNode(const std::map<std::string,ScoreCalls>& calls){
    YAML::Node result;for(const auto& item:calls){auto row=result[item.first];row["calls"]=item.second.calls;row["failed_calls"]=item.second.failed;row["seconds"]=real(item.second.seconds);row["evaluated_voxels"]=item.second.voxels;}return result;
}
std::string reasonFor(std::exception_ptr error){
    try{std::rethrow_exception(error);}catch(const std::bad_alloc&){return "MemoryError: native allocation failed";}
    catch(const std::length_error& e){return std::string("MemoryError: ")+e.what();}
    catch(const std::invalid_argument& e){return std::string("ValueError: ")+e.what();}
    catch(const std::exception& e){return std::string("RuntimeError: ")+e.what();}
    catch(...){return "Native nonstandard exception";}
}
}

PullResult observePull(const Domain& domain,const Cells& seed,int frame,const Cell& parent,const std::string& hid,
                       const YAML::Node& settings,const TraceSink& trace,const CancellationCheck& cancelled){
    std::shared_ptr<const YAML::Node> screen,seedExact,fittedExact;
    Cells fittedGeometry;bool exactFallback=false;
    Counts counts=emptyCounts();std::map<std::string,Counts> operations;
    std::map<std::string,ScoreCalls> calls{{"screen",{}},{"full_roi",{}}};
    const ScoreObserver observer=[&](const Cells& cells,bool exact,const YAML::Node* score,double seconds){
        auto& counter=calls.at(exact?"full_roi":"screen");++counter.calls;counter.seconds+=seconds;
        if(!score){++counter.failed;return;}
        counter.voxels+=(*score)["evaluated_voxels"].as<std::size_t>(0);
        if(exact){if(!seedExact)seedExact=std::make_shared<const YAML::Node>(immutableCopy(*score));fittedExact=std::make_shared<const YAML::Node>(immutableCopy(*score));fittedGeometry=cells;}
        else if(!screen)screen=std::make_shared<const YAML::Node>(immutableCopy(*score));
    };
    const TraceSink decorated=[&](const YAML::Node& original){
        auto event=immutableCopy(original);const auto kind=event["kind"].as<std::string>();
        if(kind=="perturb"){
            ++counts["attempted"];const auto operation=event["operation"].as<std::string>();
            auto found=operations.find(operation);if(found==operations.end())found=operations.emplace(operation,emptyCounts()).first;auto& op=found->second;++op["attempted"];
            if(!screen)throw std::runtime_error("Perturbation trace arrived before initial score");
            event["score_terms_before"]=immutableCopy(*screen);
            event["comparison_basis"]="same fixed screening sample and normalization; not full ROI validation";
            const bool evaluated=event["evaluated"].as<bool>(false);const std::string key=evaluated?"scored":"invalid_not_scored";++counts[key];++op[key];
            if(evaluated){
                const auto after=event["terms"];event["score_terms_delta_after_minus_before"]=delta(*screen,after);
                const bool residualGain=number(after["normalized_residual"])<number((*screen)["normalized_residual"]);
                const bool accepted=event["decision"].as<std::string>()=="accepted";const std::string status=accepted?"accepted":"rejected_after_scoring";++counts[status];++op[status];
                if(residualGain&&!accepted){++counts["residual_improved_but_total_rejected"];++op["residual_improved_but_total_rejected"];}
                if(accepted&&!residualGain){++counts["accepted_without_residual_improvement"];++op["accepted_without_residual_improvement"];}
                if(accepted)screen=std::make_shared<const YAML::Node>(immutableCopy(after));
            }else event["score_terms_delta_after_minus_before"]=YAML::Node(YAML::NodeType::Null);
        }else if(kind=="hypothesis"&&event["decision"].as<std::string>("")=="rejected"&&event["terms"]["exact_full_roi"].as<bool>(false))exactFallback=true;
        if(trace)trace(event);
    };
    const auto started=std::chrono::steady_clock::now();PullResult result;
    try{result=pullWithObserver(domain,seed,frame,parent,hid,settings,decorated,cancelled,observer);}
    catch(...){
        const auto original=std::current_exception();
        try{YAML::Node event;event["frame"]=frame;event["cell_id"]=text(parent.id);event["hypothesis_id"]=text(hid);event["kind"]="pull_summary";event["schema"]="perturb_effect_v1";
            event["status"]="failed";event["reason"]=text(reasonFor(original));event["previous"]=cellsToNode(Cells{parent});event["proposed"]=cellsToNode(seed);event["accepted"]=YAML::Node(YAML::NodeType::Sequence);
            event["cost_before"]=YAML::Node(YAML::NodeType::Null);event["cost_after"]=YAML::Node(YAML::NodeType::Null);event["terms"]=YAML::Node(YAML::NodeType::Map);event["decision"]="failed";
            event["attempt_counts"]=countNode(counts);event["score_calls"]=scoreCallsNode(calls);if(trace)trace(event);
        }catch(...){}std::rethrow_exception(original);
    }
    if(!seedExact||!fittedExact)throw std::runtime_error("Completed pull lacks full ROI audit scores");
    const double elapsed=std::chrono::duration<double>(std::chrono::steady_clock::now()-started).count();
    YAML::Node event;event["frame"]=frame;event["cell_id"]=text(parent.id);event["hypothesis_id"]=text(hid);
    event["kind"]="pull_summary";event["schema"]="perturb_effect_v1";event["status"]="complete";
    event["seed_full_roi_terms"]=immutableCopy(*seedExact);event["fitted_full_roi_terms_before_fallback"]=immutableCopy(*fittedExact);event["retained_full_roi_terms"]=immutableCopy(result.score);
    event["full_roi_delta_after_minus_before"]=delta(*seedExact,result.score);event["exact_seed_restored"]=exactFallback;
    event["geometry_effect"]=geometryDifference(seed,result.cells,domain.spacing);event["fitted_geometry_effect_before_fallback"]=geometryDifference(seed,fittedGeometry,domain.spacing);
    event["attempt_counts"]=countNode(counts);event["operations"]=YAML::Node(YAML::NodeType::Map);for(const auto& item:operations)event["operations"][item.first]=countNode(item.second);
    event["score_calls"]=scoreCallsNode(calls);event["elapsed_seconds_before_summary_write"]=real(elapsed);
    event["comparison_basis"]="seed and actual retained geometry scored on every voxel of the same ROI with the same normalization";
    event["final_selection"]="pending; join frame and hypothesis_id to later chosen_hypotheses or decision events";
    event["interpretation"]="Local image and objective change only. Not a causal GT accuracy improvement or a full algorithm ablation.";
    event["previous"]=cellsToNode(seed);event["proposed"]=cellsToNode(result.cells);event["accepted"]=cellsToNode(result.cells);
    event["cost_before"]=real(number((*seedExact)["total"]));event["cost_after"]=real(number(result.score["total"]));event["terms"]=immutableCopy(result.score);event["decision"]="evaluated";
    event["reason"]="Observed perturbation outcome; later global assignment can reject this hypothesis";if(trace)trace(event);return result;
}

YAML::Node summarizeSelection(const YAML::Node& pullEvents,const std::vector<std::string>& selected){
    std::vector<std::shared_ptr<const YAML::Node>> events,complete,selectedComplete;std::set<int> frames;
    std::map<std::string,std::shared_ptr<const YAML::Node>> latest;
    for(const auto& e:pullEvents)if(e["kind"].as<std::string>("")=="pull_summary"){
        auto copy=std::make_shared<const YAML::Node>(immutableCopy(e));events.push_back(copy);latest[e["hypothesis_id"].as<std::string>()]=copy;
        if(e["frame"].IsDefined())frames.insert(e["frame"].as<int>());if(e["status"].as<std::string>("")=="complete")complete.push_back(copy);
    }
    if(frames.size()>1)throw std::invalid_argument("Selection summary requires pull events from only one frame");
    YAML::Node records(YAML::NodeType::Sequence);std::set<std::string> seen;
    const auto ends=[](const std::string& value,const std::string& tail){return value.size()>=tail.size()&&value.compare(value.size()-tail.size(),tail.size(),tail)==0;};
    for(const auto& hid:selected){
        if(!seen.insert(hid).second)continue;const auto found=latest.find(hid);YAML::Node row;row["hypothesis_id"]=text(hid);
        if(found==latest.end()||(*found->second)["status"].as<std::string>("")!="complete"){
            std::string reason=found!=latest.end()?"pull_failed_or_incomplete":ends(hid,"_birth")?"birth_uses_fixed_cost_without_pull":ends(hid,"_disappearance")?"disappearance_uses_fixed_cost_without_pull":hid.rfind("fixed_identity_",0)==0?"scene_identity_reuses_fixed_geometry_without_a_new_pull":"no_observed_pull_summary_for_this_hypothesis";
            row["pull_observed"]=false;row["status"]="no_complete_pull";row["reason"]=text(reason);row["full_roi_delta_after_minus_before"]=YAML::Node(YAML::NodeType::Null);
        }else{
            const auto& event=*found->second;selectedComplete.push_back(found->second);row["cell_id"]=event["cell_id"].IsDefined()?immutableCopy(event["cell_id"]):YAML::Node(YAML::NodeType::Null);row["pull_observed"]=true;row["status"]="complete";
            for(const char* key:{"seed_full_roi_terms","fitted_full_roi_terms_before_fallback","retained_full_roi_terms","full_roi_delta_after_minus_before","attempt_counts","exact_seed_restored","geometry_effect"})row[key]=immutableCopy(event[key]);
        }records.push_back(row);
    }
    const auto countsFor=[&](const std::vector<std::shared_ptr<const YAML::Node>>& items){
        auto counters=emptyCounts();std::size_t rollbacks=0,changed=0,residual=0,total=0;
        for(const auto& item:items){const auto& e=*item;for(const auto& count:e["attempt_counts"])counters[count.first.as<std::string>()]+=count.second.as<std::size_t>();
            rollbacks+=e["exact_seed_restored"].as<bool>();changed+=e["geometry_effect"]["changed"].as<bool>();
            residual+=e["full_roi_delta_after_minus_before"]["normalized_residual"].as<double>(0)<0;total+=e["full_roi_delta_after_minus_before"]["total"].as<double>(0)<0;}
        YAML::Node result;result["hypotheses"]=items.size();result["attempt_counts"]=countNode(counters);result["full_roi_seed_rollbacks"]=rollbacks;result["retained_geometry_changed"]=changed;result["retained_residual_improved"]=residual;result["retained_total_improved"]=total;return result;
    };
    YAML::Node result;result["schema"]="perturb_selection_v1";result["scope"]="initial_tracking_frame_selection";result["frame"]=frames.empty()?YAML::Node(YAML::NodeType::Null):YAML::Node(*frames.begin());
    result["all_completed_pulls"]=countsFor(complete);result["failed_or_incomplete_pulls"]=events.size()-complete.size();result["duplicate_hypothesis_summaries"]=events.size()-latest.size();result["selected_pulls"]=countsFor(selectedComplete);result["selected_without_complete_pull"]=records.size()-selectedComplete.size();result["selected_hypotheses"]=records;
    result["interpretation"]="Initial tracking selection only, before downstream scene fitting and lineage postprocessing. Per-hypothesis image and objective changes do not establish GT accuracy or causal benefit. Pull scores exclude penalties added later; residuals from different ROIs are not summed.";return result;
}
}
