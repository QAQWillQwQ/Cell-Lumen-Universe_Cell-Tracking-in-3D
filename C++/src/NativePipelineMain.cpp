#include "NativeDetection.hpp"
#include "NativeRunIO.hpp"
#include "StudioCsv.hpp"
#include "SceneTracking.hpp"
#include "PerturbationAudit.hpp"
#include "SceneSharedIdentity.hpp"
#include "SceneComponent.hpp"
#include "SceneRestoration.hpp"
#include "SceneReviewSupport.hpp"
#include "SceneAncestry.hpp"
#include "BasinEvidence.hpp"
#include "VolumeSignalReview.hpp"
#include "FinalVolumeReview.hpp"
#include "PythonJson.hpp"
#include <chrono>
#include <csignal>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <unistd.h>
extern "C" void openblas_set_num_threads(int);
using namespace celluniverse;
using namespace celluniverse::pipeline;
using assignment::immutableCopy;
using assignment::text;
using assignment::real;
namespace {
volatile std::sig_atomic_t stopped=0;
void stop(int){stopped=1;}
void cancelled(){if(stopped)throw std::runtime_error("Native pipeline cancelled; completed checkpoints retained");}
YAML::Node seq(){return YAML::Node(YAML::NodeType::Sequence);}
std::string frameName(int f){std::ostringstream s;s<<'f'<<std::setw(4)<<std::setfill('0')<<f;return s.str();}
std::string identity(std::int64_t id){std::ostringstream s;s<<"cell_"<<std::setw(5)<<std::setfill('0')<<id;return s.str();}
Path resource(const YAML::Node& n,const Path& root){auto value=n.as<std::string>();const std::string scheme="celluniverse://";if(value.rfind(scheme,0)==0)return root/value.substr(scheme.size());Path p(value);if(!p.is_absolute())throw std::invalid_argument("Resource must be absolute or celluniverse://");return p;}
template<class F> auto timed(YAML::Node& times,const char* key,F&& fn){const auto start=std::chrono::steady_clock::now();auto result=fn();times[key]=real(std::chrono::duration<double>(std::chrono::steady_clock::now()-start).count());return result;}
void progress(const std::string& stage,int frame){std::cout<<"{\"stage\":\""<<stage<<"\",\"frame\":"<<frame<<"}"<<std::endl;}
struct Lock {Path path; explicit Lock(Path p):path(std::move(p)){if(!std::filesystem::create_directory(path))throw std::runtime_error("Run lock exists; confirm no active process before removing it");std::ofstream(path/"pid")<<getpid()<<'\n';}~Lock(){std::error_code e;std::filesystem::remove(path/"pid",e);std::filesystem::remove(path,e);}};
}
int main(int argc,char** argv){Path output;IOOptions io;io.retrySeconds={1,2,4};try{
 if(argc!=3){std::cerr<<"Usage: celluniverse_pipeline CONFIG.yaml CPP_ROOT\n";return 2;}
 std::signal(SIGINT,stop);std::signal(SIGTERM,stop);openblas_set_num_threads(1);
 const auto config=YAML::LoadFile(argv[1]);if(config["schema"].as<std::string>()!="native_pipeline_development_v1")throw std::invalid_argument("Wrong native pipeline schema");
const Path root=std::filesystem::canonical(argv[2]);output=resource(config["output"],root);checkMount(output);std::filesystem::create_directories(output);Lock lock(output/"active.lock");
 const auto settings=immutableCopy(config["settings"]),spacingNode=immutableCopy(config["spacing_xyz"]);const auto spacing=residual::spacingFromNode(spacingNode);
 const auto memory=config["memory_bytes"].as<std::size_t>();if(memory<1024*1024)throw std::invalid_argument("Memory budget too small");
 const int first=config["start"].as<int>(),last=config["end"].as<int>();const auto images=discoverFrames(resource(config["input_dir"],root),first,last);
 NativeDetector detector{resource(config["detector"]["path"],root),config["detector"]["sha256"].as<std::string>()};
 const Path sourceConfig=resource(config["detector_config"],root),schema=resource(config["csv_schema"],root),csv=resource(config["csv_output"],root);
 YAML::Node stamp;stamp["config"]=immutableCopy(config);stamp["detector_sha256"]=text(shaFile(detector.executable,io));stamp["source_config_sha256"]=text(shaFile(sourceConfig,io));stamp["schema_sha256"]=text(shaFile(schema,io));stamp["runner_sha256"]=text(shaFile(std::filesystem::canonical(argv[0]),io));
 if(config["runtime"].IsMap()&&config["runtime"]["sha256"].IsDefined()&&stamp["runner_sha256"].as<std::string>()!=config["runtime"]["sha256"].as<std::string>())throw std::runtime_error("Native pipeline binary differs from YAML binding");
 if(stamp["detector_sha256"].as<std::string>()!=detector.sha256)throw std::runtime_error("Detector binary hash mismatch");
 const bool reviewed=config["reviewed_csv"].IsDefined();Path reviewedPath;if(reviewed){reviewedPath=resource(config["reviewed_csv"],root);stamp["reviewed_sha256"]=text(shaFile(reviewedPath,io));}
 stamp["images"]=seq();for(const auto& [f,p]:images){cancelled();YAML::Node n;n["frame"]=f;n["path"]=text(p.string());n["sha256"]=text(shaFile(p,io));stamp["images"].push_back(n);}
 if(std::filesystem::exists(output/"run_stamp.json")&&assignment::canonicalJson(readJson(output/"run_stamp.json",io))!=assignment::canonicalJson(stamp))throw std::runtime_error("Run inputs or binary changed; use a new output directory");
 if(std::filesystem::exists(output/"delivery.json")){
   const auto saved=readJson(output/"delivery.json",io);
   if(shaFile(csv,io)!=saved["csv_sha256"].as<std::string>()||shaFile(output/"lineage.json",io)!=saved["source_sha256"].as<std::string>()||shaFile(output/"manifest.json",io)!=saved["manifest_sha256"].as<std::string>())throw std::runtime_error("Delivered result has changed");
   progress("already_delivered",last);std::cout<<assignment::canonicalJson(saved)<<std::endl;return 0;
 }
 io.progress=[](const YAML::Node& event){std::cout<<assignment::canonicalJson(event)<<std::endl;};
 StageStore store(output/"checkpoints",stamp,io);const auto brightness=brightnessConfig(YAML::LoadFile(sourceConfig.string()));writeJson(output/"run_stamp.json",stamp,io);const Path brightnessPath=output/"brightness.yaml";
 // Native Cell Lumen accepts YAML; retain the original resource bindings.
 if(!std::filesystem::exists(brightnessPath))writeNewBytes(brightnessPath,YAML::Dump(brightness)+"\n",io);
 else if(assignment::canonicalJson(YAML::LoadFile(brightnessPath.string()))!=assignment::canonicalJson(brightness))throw std::runtime_error("Saved detector configuration changed");
 YAML::Node lineage,manifest;lineage["coordinate_system"]["order"]="xyz";lineage["coordinate_system"]["units"]="raw_voxel";lineage["frames"]=seq();lineage["edges"]=seq();manifest["coordinate_system"]["spacing_xyz"]=immutableCopy(spacingNode);manifest["settings"]=immutableCopy(settings);manifest["frames"]=seq();
 lineage["algorithm_variant"]="native_development_v1";lineage["legacy_postprocessing_equivalent"]=false;
 YAML::Node previous=seq();std::int64_t nextId=1;
 for(const auto& imageEntry:images){const int frame=imageEntry.first;const Path path=imageEntry.second;cancelled();progress("frame",frame);const auto name=frameName(frame);const auto result=store.get(name,[&]{
   YAML::Node result,times;timing::Recorder recorder;
   auto image=timed(times,"image_read",[&]{return scene::loadTiffWithDigest(path,memory);});
   if(shaFile(path,io)!=stamp["images"][frame-first]["sha256"].as<std::string>())throw std::runtime_error("Input TIFF changed during run");
   result["shape_zyx"]=seq();for(auto d:image.image.shapeZYX)result["shape_zyx"].push_back(d);result["edges"]=seq();
   if(frame==first&&reviewed){auto seed=prepareReviewedBoundary(reviewedPath,first);std::filesystem::create_directories(output/"boundary");writeJson(output/"boundary/seed.json",seed.seed,io);writeJson(output/"boundary/export_identity_mapping.json",seed.exportIdentityMapping,io);result["cells"]=immutableCopy(seed.seed["cells"]);result["next_id"]=result["cells"].size()+1;}
   else {
     auto detection=timed(times,"cell_lumen",[&]{
       const auto attemptRoot=output/"detections"/name;std::filesystem::create_directories(attemptRoot);Path attempt;for(int i=1;;++i){attempt=attemptRoot/("attempt_"+std::to_string(i));if(!std::filesystem::exists(attempt))break;}
       return dispatchNativeDetector(detector,path,attempt,brightnessPath,attempt/"verified.csv",frame,io,cancelled);
     });result["detection"]=immutableCopy(detection.receipt);
     if(frame==first){auto cells=immutableCopy(detection.cells);std::int64_t id=1;for(std::size_t i=0;i<cells.size();++i){auto c=cells[i];c["cell_id"]=text(identity(id++));c["parent_id"]=YAML::Node(YAML::NodeType::Null);c["event"]="initialization";}result["cells"]=cells;result["next_id"]=id;}
     else {
       tracking::TrackingContext context;context.domainMemoryBytes=memory;context.regionMemoryBytes=memory;context.timing=&recorder;context.cancelled=cancelled;context.assignment.seconds=config["solver_seconds"].as<double>(120.);context.assignment.cancelled=cancelled;
       context.progress=[&](const YAML::Node& event){std::cout<<assignment::canonicalJson(event)<<std::endl;};
       std::filesystem::create_directories(output/"perturbation_summaries");
       const Path tracePath=output/"perturbation_summaries"/(name+"_"+std::to_string(getpid())+"_"+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count())+".jsonl");
       std::ofstream traceStream(tracePath,std::ios::binary);if(!traceStream)throw std::runtime_error("Cannot create perturbation summary log");
       std::size_t traceCount=0;YAML::Node traceCounts;context.trace=[&](const YAML::Node& e){++traceCount;const auto kind=e["kind"].as<std::string>("unspecified");traceCounts[kind]=traceCounts[kind].as<std::size_t>(0)+1;
         if(kind=="pull_summary"||((kind=="decision"||kind=="birth")&&e["decision"].as<std::string>("")=="accepted")){traceStream<<assignment::canonicalJson(e)<<'\n';if(!traceStream)throw std::runtime_error("Perturbation summary write failed");}
       };
       context.pull=residual::observePull;
       context.solve=[&](const YAML::Node& parents,const YAML::Node& candidates,const YAML::Node& hypotheses,double birth,double death){
         auto solved=timed(times,"initial_assignment",[&]{return assignment::solveAssignment(parents,candidates,hypotheses,birth,death,context.assignment);});
         const auto options=review::optionsWithEndpoints(parents,candidates,hypotheses,birth,death);
         const review::SceneComparison compare=[&](const auto& plans,const auto& neighbors,const auto& requested){cancelled();auto opt=immutableCopy(requested);opt["memory_budget_bytes"]=memory;return scene::compareScenes(image.image,plans,neighbors,spacingNode,opt);};
         const history::BasinEvidence basin=[&](int f,const YAML::Node& cells,const YAML::Node& s){cancelled();const auto prior=scene::loadTiff(images.at(f),memory);return history::basinSeparation(prior,cells,s);};
         const auto indices=[](const std::vector<int>& values){auto a=seq();for(int v:values)a.push_back(v);return a;};
         const review::HistoricalSeparation history=[&](const std::vector<int>& v){return history::historicalBasinSeparation(lineage,frame,parents,indices(v),spacingNode,basin,true);};
         const review::HistoricalSeparation ancestral=[&](const std::vector<int>& v){return history::ancestralBasinSeparation(lineage,frame,parents,indices(v),spacingNode,basin);};
         const review::FixedGeometryScore score=[&](int pi,const std::vector<int>& sources,const YAML::Node& bodies){residual::Cells near;for(int i:sources)near.push_back(residual::cellFromNode(candidates[i]));residual::Domain domain(image.image,residual::cellFromNode(parents[pi]),near,settings,spacing,memory,&recorder);return std::make_pair(domain.score(residual::cellsFromNode(bodies),true),immutableCopy(domain.description));};
         auto original=immutableCopy(solved.chosen);auto reviewedResult=timed(times,"scene_review",[&]{
           auto restored=review::reviewMergedIdentities(parents,options,solved.chosen,settings,compare,history);
           result["review"]["merged_identities"]=immutableCopy(restored.audit);
           auto shared=review::reviewSharedFixedIdentities(parents,candidates,restored.chosen,settings,compare,history,score,ancestral);
           auto expanded=immutableCopy(options);for(const auto& o:shared.generated)expanded.push_back(immutableCopy(o));
           const review::ComponentSolver componentSolve=[&](const auto& p,const auto& c,const auto& o,double seconds){auto spec=context.assignment;spec.seconds=seconds;return assignment::solveOptions(p,c,o,spec);};
           auto component=review::reviewComponents(parents,candidates,expanded,shared.chosen,settings,compare,history,{},componentSolve);
           result["review"]["shared_identity"]=immutableCopy(shared.audit);result["review"]["components"]=immutableCopy(component.audit);
           review::VolumeReviewCache cache(compare);result["review"]["volume"]=review::reviewVolumeSanity(parents,component.chosen,settings,spacingNode,cache,"native_final",[&]{return image.arraySha256;});
           review::requireCompletedSceneEvidence(result["review"]);return immutableCopy(component.chosen);
         });solved.chosen.reset(reviewedResult);review::recordSolverSelection(solved.report,original,solved.chosen);return solved;
       };
       auto tracked=timed(times,"tracking_total_includes_assignment_and_review",[&]{return tracking::trackFrame(image.image,previous,detection.cells,frame,settings,spacing,nextId,context);});
       traceStream.flush();if(!traceStream)throw std::runtime_error("Perturbation summary flush failed");traceStream.close();result["perturbation_summary_path"]=text(tracePath.string());result["perturbation_summary_sha256"]=text(shaFile(tracePath,io));
       result["cells"]=immutableCopy(tracked.cells);result["edges"]=immutableCopy(tracked.edges);result["next_id"]=tracked.nextId;result["decision"]=immutableCopy(tracked.decision);result["hypotheses"]=immutableCopy(tracked.hypotheses);result["trace_counts"]=traceCounts;result["trace_records_counted"]=traceCount;
     }
   }
   result["timings_seconds"]=times;result["timing_counters"]=recorder.snapshot();return result;
 });
 previous.reset(immutableCopy(result["cells"]));nextId=result["next_id"].as<std::int64_t>();YAML::Node f;f["frame"]=frame;f["cells"]=immutableCopy(previous);lineage["frames"].push_back(f);for(const auto& e:result["edges"])lineage["edges"].push_back(immutableCopy(e));
 YAML::Node m;m["frame"]=frame;m["image_path"]=text(path.string());m["image_sha256"]=immutableCopy(stamp["images"][frame-first]["sha256"]);m["shape_zyx"]=immutableCopy(result["shape_zyx"]);manifest["frames"].push_back(m);progress("frame_complete",frame);
 }
 cancelled();writeJson(output/"lineage.json",lineage,io);writeJson(output/"manifest.json",manifest,io);YAML::Node seal;seal["status"]="complete";seal["lineage_sha256"]=text(shaFile(output/"lineage.json",io));seal["algorithm_variant"]="native_development_v1";seal["legacy_postprocessing_equivalent"]=false;seal["accuracy_verified"]=false;writeJson(output/"prediction_seal.json",seal,io);
 const auto audit=runFinalVolumeReview(output/"lineage.json",output/"manifest.json",settings,output/"final_volume_review",io,{},memory);
 const auto receipt=reviewed?exportReviewedExtension(output/"lineage.json",output/"manifest.json",output/"boundary",reviewedPath,csv,config["dataset"].as<std::string>(),io,audit):exportStudioCsv(output/"lineage.json",output/"manifest.json",schema,csv,config["dataset"].as<std::string>(),{},io,audit);
 writeJson(output/"delivery.json",receipt,io);std::cout<<assignment::canonicalJson(receipt)<<std::endl;return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<std::endl;if(!output.empty())try{YAML::Node failure;failure["status"]="failed";failure["reason"]=text(e.what());writeJson(output/"failure.json",failure,io);}catch(...){}return 1;}
}
