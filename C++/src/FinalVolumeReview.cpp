#include "FinalVolumeReview.hpp"
#include "PipelineQuality.hpp"
#include "PythonJson.hpp"
#include "SceneReviewSupport.hpp"
#include "VolumeSignalReview.hpp"
#include "VolumeSanityReview.hpp"
#include <algorithm>
#include <chrono>
#include <iomanip>
#include <set>
#include <sstream>
#include <stdexcept>
namespace celluniverse::pipeline {
namespace {
using namespace assignment;
void require(bool ok,const char* why){if(!ok)throw std::invalid_argument(why);}
YAML::Node seq(){return YAML::Node(YAML::NodeType::Sequence);}
YAML::Node nil(){return YAML::Node(YAML::NodeType::Null);}
std::string digest(const YAML::Node& value){return sha256(canonicalJson(value));}
std::string geometryDigest(const YAML::Node& cell){auto bodies=seq();auto cells=seq();cells.push_back(immutableCopy(cell));for(const auto& b:scene::geometryKey(cells)){auto values=seq();for(const auto& v:b)values.push_back(text(v));bodies.push_back(values);}return digest(bodies);}
const std::vector<std::string> workFields{"attempted_model_results","completed_model_results","cached_model_results","logically_rejected_comparisons","logically_unneeded_model_results","cached_logically_rejected_comparisons","cached_logically_unneeded_model_results"};
Path newAttempt(const Path& root){checkMount(root);std::filesystem::create_directories(root);for(std::size_t i=1;;++i){std::ostringstream name;name<<"attempt_"<<std::setw(4)<<std::setfill('0')<<i;const auto path=root/name.str();std::error_code error;if(std::filesystem::create_directory(path,error))return path;if(error&&error!=std::errc::file_exists)throw std::filesystem::filesystem_error("Could not create volume audit",path,error);}}
}
FinalFrameContext finalFrameContext(const YAML::Node& data,std::size_t index){
    const auto frames=data["frames"];require(frames.IsSequence()&&index<frames.size(),"Invalid final volume frame index");
    const auto frame=frames[index];const int number=frame["frame"].as<int>();const auto cells=frame["cells"];
    require(cells.IsSequence(),"Missing final volume observations");
    std::map<std::string,std::size_t> byId,parentIndex;for(std::size_t i=0;i<cells.size();++i)require(byId.emplace(cells[i]["cell_id"].as<std::string>(),i).second,"Duplicate final observation identity");
    FinalFrameContext result;result.previous=index?immutableCopy(frames[index-1]["cells"]):seq();result.chosen=seq();
    for(std::size_t i=0;i<result.previous.size();++i)require(parentIndex.emplace(result.previous[i]["cell_id"].as<std::string>(),i).second,"Duplicate previous observation identity");
    require(!index||frames[index-1]["frame"].as<int>()==number-1,"Final volume review requires consecutive frames");
    std::set<std::string> incoming;std::map<std::string,std::vector<YAML::Node>> grouped;
    for(const auto& edge:data["edges"]){
        if(edge["to_frame"].as<int>()!=number)continue;
        const auto from=edge["from_cell_id"].as<std::string>(),to=edge["to_cell_id"].as<std::string>(),kind=edge["kind"].as<std::string>();
        require(index&&edge["from_frame"].as<int>()==number-1&&parentIndex.count(from)&&byId.count(to)&&incoming.insert(to).second,"Final edge has no unique previous observation");
        require(kind=="continuation"||kind=="division","Unsupported final edge kind");
        require(kind!="continuation"||from==to,"Continuation changed identity");grouped[from].push_back(immutableCopy(edge));
    }
    // Iterate the actual previous observation order, never lexicographic IDs.
    for(std::size_t pi=0;pi<result.previous.size();++pi){
        const auto cid=result.previous[pi]["cell_id"].as<std::string>();const auto found=grouped.find(cid);if(found==grouped.end())continue;
        auto edges=found->second;std::sort(edges.begin(),edges.end(),[&](const auto& a,const auto& b){return byId.at(a["to_cell_id"].template as<std::string>())<byId.at(b["to_cell_id"].template as<std::string>());});
        std::set<std::string> kinds;for(const auto& edge:edges)kinds.insert(edge["kind"].as<std::string>());require(kinds.size()==1,"Incompatible final parent edge kinds");
        auto kind=*kinds.begin();require((kind=="continuation"&&edges.size()==1)||(kind=="division"&&edges.size()==2),"Final division or continuation has wrong child count");
        auto bodies=seq(),indices=seq();for(const auto& edge:edges){const auto i=byId.at(edge["to_cell_id"].as<std::string>());indices.push_back(i);bodies.push_back(immutableCopy(cells[i]));}
        if(kind=="continuation"&&bodies[0]["event"].as<std::string>("")=="unobserved_continuation"){kind="unobserved_continuation";indices=seq();}
        YAML::Node option;option["hypothesis_id"]=text("final_f"+std::to_string(number)+"_parent_"+std::to_string(pi));option["parent_index"]=pi;option["kind"]=text(kind);option["cells"]=bodies;option["source_indices"]=indices;result.chosen.push_back(option);
    }
    for(std::size_t i=0;i<cells.size();++i)if(!incoming.count(cells[i]["cell_id"].as<std::string>())){
        YAML::Node option;option["hypothesis_id"]=text("final_f"+std::to_string(number)+"_birth_"+std::to_string(i));option["parent_index"]=nil();option["kind"]="birth";option["cells"]=seq();option["cells"].push_back(immutableCopy(cells[i]));option["source_indices"]=seq();option["source_indices"].push_back(i);result.chosen.push_back(option);
    }
    for(const auto& option:result.chosen)for(std::size_t i=0;i<option["cells"].size();++i)result.bodies.emplace(std::make_pair(option["hypothesis_id"].as<std::string>(),i),immutableCopy(option["cells"][i]));
    require(result.bodies.size()==cells.size(),"Final body coverage changed during audit adaptation");return result;
}
YAML::Node runFinalVolumeReview(const Path& source,const Path& manifestPath,const YAML::Node& originalSettings,const Path& root,const IOOptions& io,FinalVolumeServices services,std::size_t imageBudget){
    require(originalSettings["volume_sanity_review"].IsMap(),"Final volume audit requires baseline policy");
    if(!services.collect)services.collect=collectVolumeTriggers;
    if(!services.imageReader)services.imageReader=scene::loadTiffWithDigest;
    if(!services.review)services.review=[](const scene::TiffWithDigest& image,const YAML::Node& parents,const YAML::Node& chosen,const YAML::Node& settings,const YAML::Node& spacing){
        review::VolumeReviewCache cache([&](const YAML::Node& plans,const YAML::Node& neighbors,const YAML::Node& options){return scene::compareScenes(image.image,plans,neighbors,spacing,options);});
        return review::reviewVolumeSanity(parents,chosen,settings,spacing,cache,"final_pipeline",[&]{return image.arraySha256;});
    };
    const Path output=newAttempt(root),sealPath=source.parent_path()/"prediction_seal.json";
    const auto started=std::chrono::steady_clock::now();const auto sourceHash=shaFile(source,io),manifestHash=shaFile(manifestPath,io),sealHash=shaFile(sealPath,io);
    const auto seal=readJson(sealPath,io);require(seal["status"].as<std::string>()=="complete"&&seal["lineage_sha256"].as<std::string>()==sourceHash,"Final volume audit requires exact complete seal");
    const auto data=readJson(source,io),manifest=readJson(manifestPath,io);auto settings=immutableCopy(originalSettings);const auto settingsHash=digest(settings);
    require(digest(manifest["settings"])==settingsHash,"Final audit settings differ from baseline inference");
    std::map<int,YAML::Node> images;for(const auto& f:manifest["frames"])require(images.emplace(f["frame"].as<int>(),immutableCopy(f)).second,"Duplicate raw frame");
    auto frames=seq();for(const auto& f:data["frames"])frames.push_back(f["frame"].as<int>());require(frames.size()==images.size(),"Final prediction and manifest scope differ");
    std::size_t j=0;for(const auto& f:images)require(frames[j++].as<int>()==f.first,"Final prediction and manifest frame order differ");
    const auto spacing=manifest["coordinate_system"]["spacing_xyz"];
    YAML::Node receipt;receipt["schema"]="final_volume_review_v1";receipt["status"]="running";receipt["source"]=text(source.string());receipt["source_sha256"]=text(sourceHash);receipt["seal_sha256"]=text(sealHash);
    receipt["manifest"]=text(manifestPath.string());receipt["manifest_sha256"]=text(manifestHash);receipt["settings_sha256"]=text(settingsHash);receipt["policy"]=immutableCopy(settings["volume_sanity_review"]);receipt["gt_access"]=false;receipt["attempt"]=text(output.string());
    receipt["resume_policy"]="Every invocation uses a new attempt and recomputes the audit. Prior failed or completed evidence is retained unchanged; no prior fit is adopted.";
    for(const auto* key:{"changes_geometry","changes_identity","changes_category"})receipt[key]=false;
    receipt["frame_numbers"]=frames;receipt["frames"]=seq();receipt["observations"]=seq();receipt["images_read"]=0;receipt["evidence_warnings"]=seq();
    for(const auto& key:workFields)receipt[key]=0;
    receipt["adapter_scope"]="source_indices here are final observation indices used only as an observed flag; they are not native source ownership. Parent association comes exclusively from final adjacent-frame edges.";
    receipt["scope"]="Completed signal support audit; neither segmentation boundaries nor biological correctness are certified.";
    YAML::Node activeAudit=nil();int activeFrame=0;
    try{
        for(std::size_t i=0;i<data["frames"].size();++i){
            activeAudit.reset(nil());const auto frame=data["frames"][i];activeFrame=frame["frame"].as<int>();
            auto context=finalFrameContext(data,i);auto before=seq();before.push_back(immutableCopy(context.previous));before.push_back(immutableCopy(context.chosen));const auto beforeHash=digest(before);
            const auto flags=services.collect(context.previous,context.chosen,settings,spacing);
            YAML::Node entry;entry["frame"]=activeFrame;entry["flagged_bodies"]=flags.size();entry["image_read"]=false;receipt["frames"].push_back(entry);
            entry.reset(receipt["frames"][receipt["frames"].size()-1]);
            if(!flags.size())continue;
            const auto imageRecord=images.at(activeFrame);const Path imagePath(imageRecord["image_path"].as<std::string>());auto extension=imagePath.extension().string();std::transform(extension.begin(),extension.end(),extension.begin(),::tolower);
            require(extension==".tif"||extension==".tiff","Final review image must be TIFF");const auto imageHash=imageRecord["image_sha256"].as<std::string>();
            require(shaFile(imagePath,io)==imageHash,"Raw TIFF changed before final review");
            {
                auto image=services.imageReader(imagePath,imageBudget);for(std::size_t axis=0;axis<3;++axis)require(image.image.shapeZYX[axis]==imageRecord["shape_zyx"][axis].as<std::size_t>(),"Final review image shape differs from manifest");
                receipt["images_read"]=receipt["images_read"].as<std::size_t>()+1;entry["image_read"]=true;
                activeAudit.reset(services.review(image,context.previous,context.chosen,settings,spacing));
            }
            review::requireCompletedSceneEvidence(activeAudit,"final_volume_review");require(activeAudit["status"].as<std::string>()=="complete","Final volume review did not complete");
            std::set<std::pair<std::string,std::size_t>> expected,actual;
            for(const auto& flag:flags)expected.emplace(flag["hypothesis_id"].as<std::string>(),flag["body_index"].as<std::size_t>());
            for(const auto& row:activeAudit["reviews"])require(actual.emplace(row["hypothesis_id"].as<std::string>(),row["body_index"].as<std::size_t>()).second,"Repeated final volume review");
            require(actual==expected,"Final review did not cover every flagged body exactly once");
            auto after=seq();after.push_back(immutableCopy(context.previous));after.push_back(immutableCopy(context.chosen));
            require(digest(after)==beforeHash&&digest(settings)==settingsHash,"Volume audit modified inference geometry or settings");
            require(shaFile(imagePath,io)==imageHash,"Raw TIFF changed during final review");
            activeAudit["frame"]=activeFrame;activeAudit["source_sha256"]=text(sourceHash);activeAudit["settings_sha256"]=text(settingsHash);activeAudit["raw_tiff"]=text(imagePath.string());activeAudit["raw_tiff_sha256"]=text(imageHash);
            std::ostringstream name;name<<'f'<<std::setw(4)<<std::setfill('0')<<activeFrame<<".json";const Path auditPath=output/name.str();
            writeNewBytes(auditPath,canonicalJson(activeAudit)+"\n",io);const auto auditHash=shaFile(auditPath,io);entry["audit_path"]=text(auditPath.string());entry["audit_sha256"]=text(auditHash);
            const auto work=scanStatuses(auditPath);require(work["execution_failures"].size()==0,"Final volume audit contains incomplete model records");
            for(const auto& field:workFields){const auto n=work[field].as<std::size_t>(0);entry[field]=n;receipt[field]=receipt[field].as<std::size_t>()+n;}
            for(const auto& warning:work["evidence_warnings"])receipt["evidence_warnings"].push_back(immutableCopy(warning));
            for(std::size_t ri=0;ri<activeAudit["reviews"].size();++ri){
                const auto row=activeAudit["reviews"][ri];const auto key=std::make_pair(row["hypothesis_id"].as<std::string>(),row["body_index"].as<std::size_t>());
                const auto& cell=context.bodies.at(key);
                require(row["status"].as<std::string>()=="completed_unresolved"&&canonicalJson(row["boundary_correctness_verified"])=="false","Signal support mislabeled as verified segmentation");
                YAML::Node observation;observation["frame"]=activeFrame;observation["cell_id"]=immutableCopy(cell["cell_id"]);observation["body_geometry_sha256"]=text(geometryDigest(cell));observation["audit_path"]=text(auditPath.string());observation["audit_sha256"]=text(auditHash);
                observation["review_index"]=ri;observation["status"]="completed_unresolved";observation["boundary_correctness_verified"]=false;
                for(const char* field:{"triggers","ratio_to_frame_median","ratio_to_previous"})observation[field]=immutableCopy(row[field]);observation["bounds"]=immutableCopy(settings["volume_sanity_review"]);receipt["observations"].push_back(observation);
            }
        }
        require(shaFile(source,io)==sourceHash&&shaFile(manifestPath,io)==manifestHash&&shaFile(sealPath,io)==sealHash,"Final source changed during volume review");
        receipt["status"]="complete";receipt["algorithm_execution_complete"]=true;receipt["flagged_bodies"]=receipt["observations"].size();receipt["unresolved_bodies"]=receipt["observations"].size();receipt["all_requested_comparisons_scored"]=receipt["evidence_warnings"].size()==0;receipt["accuracy_verified"]=false;
        receipt["seconds"]=real(std::chrono::duration<double>(std::chrono::steady_clock::now()-started).count());
        const Path path=output/"receipt.json";writeNewBytes(path,canonicalJson(receipt)+"\n",io);YAML::Node binding;binding["path"]=text(path.string());binding["sha256"]=text(shaFile(path,io));return binding;
    }catch(...){
        const auto error=std::current_exception();std::string reason="Unknown native error";
        try{std::rethrow_exception(error);}catch(const review::VolumeReviewFailure& e){reason=e.what();activeAudit.reset(immutableCopy(e.audit));}catch(const std::exception& e){reason=e.what();}catch(...){}
        try{
            if(!activeAudit.IsNull()){const auto path=output/"failed_model_evidence.json";YAML::Node evidence;evidence["frame"]=activeFrame;evidence["source_sha256"]=text(sourceHash);evidence["settings_sha256"]=text(settingsHash);evidence["audit"]=immutableCopy(activeAudit);writeNewBytes(path,canonicalJson(evidence)+"\n",io);
                receipt["failed_model_evidence"]["frame"]=activeFrame;receipt["failed_model_evidence"]["path"]=text(path.string());receipt["failed_model_evidence"]["sha256"]=text(shaFile(path,io));}
            receipt["status"]="failed";receipt["algorithm_execution_complete"]=false;receipt["error"]=text(reason);receipt["seconds"]=real(std::chrono::duration<double>(std::chrono::steady_clock::now()-started).count());
            writeNewBytes(output/"failed_receipt.json",canonicalJson(receipt)+"\n",io);
        }catch(...){}std::rethrow_exception(error);
    }
}
}

