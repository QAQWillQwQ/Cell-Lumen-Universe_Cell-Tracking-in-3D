#include "ResidualDomain.hpp"
#include "ResidualPull.hpp"
#include "PerturbationAudit.hpp"
#include "SceneImageIO.hpp"
#include <filesystem>
#include <fstream>
#include <iostream>
#include <limits>
#include <regex>
#include <unistd.h>
#include <fcntl.h>
#include <cerrno>
#include <sys/stat.h>

extern "C" void openblas_set_num_threads(int);
namespace {
std::size_t limit(const YAML::Node& n,std::size_t fallback) {
    if(!n.IsDefined()) return fallback;
    if(!n.IsScalar()||(n.Tag()!="?"&&!n.Tag().empty()&&n.Tag()!="tag:yaml.org,2002:int")||!std::regex_match(n.Scalar(),std::regex("[+]?[0-9]+"))) throw std::invalid_argument("Memory limit must be a positive integer");
    const auto value=n.as<std::size_t>(); if(!value) throw std::invalid_argument("Memory limit must be positive"); return value;
}
std::size_t multiply(std::size_t a,std::size_t b) { if(b&&a>std::numeric_limits<std::size_t>::max()/b) throw std::invalid_argument("Image size overflow"); return a*b; }
celluniverse::scene::Volume load(const YAML::Node& request,const std::filesystem::path& directory) {
    const auto image=request["image"]; const auto maximum=limit(request["image_input_limit_bytes"],512ULL*1024*1024);
    auto resolve=[&](const YAML::Node& n) { std::filesystem::path p(n.as<std::string>()); return p.is_absolute()?p:directory/p; };
    if(image["tiff"]&&image["raw_f64"]) throw std::invalid_argument("Specify one image transport");
    if(image["tiff"]) return celluniverse::scene::loadTiff(resolve(image["tiff"]),maximum);
    const auto dimensions=image["shape_zyx"];
    if(!dimensions.IsSequence()||dimensions.size()!=3) throw std::invalid_argument("Expected ZYX image dimensions");
    celluniverse::scene::Volume v; std::size_t count=1;
    for(int i=0;i<3;++i) { auto n=dimensions[i].as<std::int64_t>(); if(n<=0) throw std::invalid_argument("Image dimensions must be positive"); v.shapeZYX[i]=n; count=multiply(count,n); }
    const auto bytes=multiply(count,sizeof(double)); if(bytes>maximum) throw std::length_error("Decoded image exceeds input memory limit");
    const auto path=resolve(image["raw_f64"]);
    if(std::filesystem::file_size(path)!=bytes) throw std::invalid_argument("Raw image size differs from dimensions");
    const std::uint16_t endian=1; if(*reinterpret_cast<const unsigned char*>(&endian)!=1) throw std::invalid_argument("Raw float64 transport requires little endian host");
    v.values.resize(count); std::ifstream in(path,std::ios::binary);
    if(!in.read(reinterpret_cast<char*>(v.values.data()),bytes)) throw std::invalid_argument("Could not read complete image"); return v;
}
YAML::Node outputTree(const YAML::Node& input) {
    if(input.IsMap()) { YAML::Node out(YAML::NodeType::Map); for(const auto& entry:input) { YAML::Node key(entry.first.as<std::string>()); key.SetTag("tag:yaml.org,2002:str"); out[key]=outputTree(entry.second); } return out; }
    if(input.IsSequence()) { YAML::Node out(YAML::NodeType::Sequence); for(const auto& item:input) out.push_back(outputTree(item)); return out; }
    return YAML::Clone(input);
}
void emit(const YAML::Node& result, celluniverse::timing::Recorder* recorder) {
    std::string content;
    {
        celluniverse::timing::Scope timer(recorder, celluniverse::timing::Stage::ResultSerialization);
        YAML::Emitter out; out.SetDoublePrecision(17); out<<outputTree(result);
        if(!out.good()) throw std::runtime_error(out.GetLastError());
        content=out.c_str();
    }
    celluniverse::timing::Scope timer(recorder, celluniverse::timing::Stage::ResultWrite);
    std::cout<<content<<'\n'; std::cout.flush();
    if(!std::cout) throw std::runtime_error("Could not write complete residual report");
}
void writeTiming(const std::filesystem::path& path, YAML::Node report, int code) {
    report["operation_exit_code"]=code;
    report["operation_succeeded"]=code==0;
    report["output_scope"]="Includes result serialization and stdout write. Timing sidecar serialization and write are excluded to avoid recursive accounting.";
    YAML::Emitter out; out.SetDoublePrecision(17); out<<report;
    if(!out.good()) throw std::runtime_error(out.GetLastError());
    auto partial=path;partial+="."+std::to_string(getpid())+".partial";
    int fd=open(partial.c_str(),O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0600);
    if(fd<0) throw std::runtime_error("Could not create native timing audit temporary file");
    struct stat created{};
    bool identified=fstat(fd,&created)==0;
    try {
        if(!identified) throw std::runtime_error("Could not identify native timing audit temporary file");
        const std::string bytes=std::string(out.c_str())+'\n';
        std::size_t offset=0;
        while(offset<bytes.size()) {
            const auto count=write(fd,bytes.data()+offset,bytes.size()-offset);
            if(count<0&&errno==EINTR) continue;
            if(count<=0) throw std::runtime_error("Could not write native timing audit");
            offset+=static_cast<std::size_t>(count);
        }
        int flushed;do { flushed=fsync(fd); } while(flushed<0&&errno==EINTR);
        if(flushed) throw std::runtime_error("Could not flush native timing audit");
        // Some external filesystems assign a new inode when a new file lands
        // on disk. The close/rename failure path must use the flushed identity.
        identified=fstat(fd,&created)==0;
        if(!identified) throw std::runtime_error("Could not identify flushed native timing audit");
        const int closing=fd;fd=-1;
        if(close(closing)) throw std::runtime_error("Could not close native timing audit");
        std::filesystem::rename(partial,path);
    } catch(...) {
        // Check ownership while the descriptor is still open: close itself
        // may change a provisional inode. Never remove a replaced path.
        if(fd>=0) identified=fstat(fd,&created)==0;
        struct stat current{};
        if(identified&&lstat(partial.c_str(),&current)==0
           &&current.st_dev==created.st_dev&&current.st_ino==created.st_ino) {
            unlink(partial.c_str());
        }
        if(fd>=0){const int closing=fd;fd=-1;close(closing);}
        throw;
    }
}
std::size_t traceBytes(const YAML::Node& node,std::size_t limit) {
    // Conservative accounting for the small-fixture CLI's retained YAML tree.
    // This is separate from the ROI budget. Production callers can stream
    // each event directly through the library TraceSink without retaining it.
    std::size_t bytes=256;
    const auto add=[&](std::size_t n) { if(bytes>limit||n>limit-bytes) throw std::length_error("Retained perturbation trace exceeds its separate memory budget"); bytes+=n; };
    if(node.IsScalar()) add(node.Scalar().size());
    else if(node.IsSequence()) for(const auto& item:node) add(traceBytes(item,limit));
    else if(node.IsMap()) for(const auto& entry:node) { add(traceBytes(entry.first,limit)); add(traceBytes(entry.second,limit)); }
    if(bytes>limit) throw std::length_error("Retained perturbation trace exceeds its separate memory budget"); return bytes;
}
}
int main(int argc,char** argv) {
    if(argc!=2) { std::cerr<<"Usage: residual_review INPUT.yaml\n"; return 2; }
    openblas_set_num_threads(1);
    YAML::Node result;
    celluniverse::timing::Recorder recorder;
    std::filesystem::path timingOutput;
    int exitCode=1;
    {
    celluniverse::timing::Scope operationTimer(&recorder, celluniverse::timing::Stage::Operation);
    try {
        using namespace celluniverse::residual;
        YAML::Node request;
        {
            celluniverse::timing::Scope timer(&recorder, celluniverse::timing::Stage::RequestRead);
            request=YAML::LoadFile(argv[1]);
        }
        if(request["timing_output"]) {
            timingOutput=request["timing_output"].as<std::string>();
            if(timingOutput.is_relative()) timingOutput=std::filesystem::absolute(argv[1]).parent_path()/timingOutput;
            const auto samePath=[&](const std::filesystem::path& input) {
                return std::filesystem::weakly_canonical(timingOutput)==std::filesystem::weakly_canonical(input)
                    || (std::filesystem::exists(timingOutput)&&std::filesystem::exists(input)&&std::filesystem::equivalent(timingOutput,input));
            };
            bool overlaps=samePath(std::filesystem::absolute(argv[1]));
            if(request["image"].IsMap()) for(const auto* key:{"tiff","raw_f64"}) {
                if(request["image"][key]) {
                    std::filesystem::path input(request["image"][key].as<std::string>());
                    if(input.is_relative()) input=std::filesystem::absolute(argv[1]).parent_path()/input;
                    overlaps=overlaps||samePath(input);
                }
            }
            if(overlaps) { timingOutput.clear(); throw std::invalid_argument("Timing output must not overwrite request or image inputs"); }
        }
        const auto operation=request["operation"].as<std::string>("score");
        const auto spacing=spacingFromNode(request["spacing_xyz"]);
        if(operation=="selection") {
            result=celluniverse::residual::summarizeSelection(request["events"],request["selected"].as<std::vector<std::string>>()); result["status"]="summarized";
        } else if(operation=="perturb") {
            result["status"]="perturbed"; result["evaluations"]=YAML::Node(YAML::NodeType::Sequence);
            for(const auto& e:request["evaluations"]) { YAML::Node r; r["name"]=YAML::Clone(e["name"]); r["cell"]=cellToNode(perturb(cellFromNode(e["cell"]),e["operation"].as<std::string>(),e["axis"].as<int>(),e["amount"].as<double>(),spacing,&recorder)); result["evaluations"].push_back(r); }
        } else {
            const auto image=[&] {
                celluniverse::timing::Scope timer(&recorder, celluniverse::timing::Stage::ImageRead);
                return load(request,std::filesystem::absolute(argv[1]).parent_path());
            }();
            const auto parent=cellFromNode(request["parent"]);
            const auto candidates=cellsFromNode(request["candidates"]);
            const Domain domain(image,parent,candidates,request["settings"],spacing,limit(request["memory_budget_bytes"],512ULL*1024*1024),&recorder);
            result["roi"]=YAML::Clone(domain.description);
            if(operation=="score") {
                result["status"]="scored"; result["evaluations"]=YAML::Node(YAML::NodeType::Sequence);
                for(const auto& e:request["evaluations"]) { const auto cells=cellsFromNode(e["cells"]); YAML::Node row; row["name"]=YAML::Clone(e["name"]); row["terms"]=domain.score(cells,e["exact"].as<bool>(false)); row["valid"]=domain.valid(cells); result["evaluations"].push_back(row); }
            } else if(operation=="pull"||operation=="observe") {
                YAML::Node events(YAML::NodeType::Sequence);
                const auto traceLimit=limit(request["trace_memory_limit_bytes"],64ULL*1024*1024); std::size_t retained=0;
                const auto outcome=(operation=="observe"?observePull:pull)(domain,cellsFromNode(request["seed"]),request["frame"].as<int>(1),parent,request["hypothesis_id"].as<std::string>("native_parity"),request["settings"],[&](const YAML::Node& event){ retained+=traceBytes(event,traceLimit-retained); events.push_back(YAML::Clone(event)); },{});
                result["status"]="pulled"; result["cells"]=cellsToNode(outcome.cells); result["score"]=YAML::Clone(outcome.score); result["events"]=events;
                result["stats"]["attempted"]=outcome.attempted; result["stats"]["evaluated"]=outcome.evaluated; result["stats"]["accepted"]=outcome.accepted; result["stats"]["trace_events"]=outcome.traceEvents; result["stats"]["seed_restored"]=outcome.seedRestored;
            } else throw std::invalid_argument("Unknown residual operation");
        }
    } catch(const std::length_error& e) { result=YAML::Node(YAML::NodeType::Map); result["status"]="resource_limit"; result["reason"]=e.what(); }
      catch(const std::bad_alloc&) { result=YAML::Node(YAML::NodeType::Map); result["status"]="resource_limit"; result["reason"]="Native allocation failed"; }
      catch(const std::exception& e) { result=YAML::Node(YAML::NodeType::Map); result["status"]="invalid_input"; result["reason"]=e.what(); }
    const auto status=result["status"].as<std::string>();
    exitCode=status=="scored"||status=="perturbed"||status=="pulled"||status=="summarized"?0:1;
    try { emit(result,&recorder); }
    catch(const std::exception& e) { std::cerr<<e.what()<<'\n'; exitCode=1; }
    if(exitCode) operationTimer.fail();
    }
    if(!timingOutput.empty()) {
        try { writeTiming(timingOutput,recorder.snapshot(),exitCode); }
        catch(const std::exception& e) { std::cerr<<e.what()<<'\n';return 1; }
    }
    return exitCode;
}
