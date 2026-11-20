#include "ResidualDomain.hpp"
#include "ResidualPull.hpp"
#include "SceneImageIO.hpp"
#include <filesystem>
#include <fstream>
#include <iostream>
#include <limits>
#include <regex>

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
void emit(const YAML::Node& result) { YAML::Emitter out; out.SetDoublePrecision(17); out<<outputTree(result); if(!out.good()) throw std::runtime_error(out.GetLastError()); std::cout<<out.c_str()<<'\n'; std::cout.flush(); if(!std::cout) throw std::runtime_error("Could not write complete residual report"); }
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
    try {
        using namespace celluniverse::residual;
        const auto request=YAML::LoadFile(argv[1]);
        const auto operation=request["operation"].as<std::string>("score");
        const auto spacing=spacingFromNode(request["spacing_xyz"]);
        if(operation=="perturb") {
            result["status"]="perturbed"; result["evaluations"]=YAML::Node(YAML::NodeType::Sequence);
            for(const auto& e:request["evaluations"]) { YAML::Node r; r["name"]=YAML::Clone(e["name"]); r["cell"]=cellToNode(perturb(cellFromNode(e["cell"]),e["operation"].as<std::string>(),e["axis"].as<int>(),e["amount"].as<double>(),spacing)); result["evaluations"].push_back(r); }
        } else {
            const auto image=load(request,std::filesystem::absolute(argv[1]).parent_path());
            const auto parent=cellFromNode(request["parent"]);
            const auto candidates=cellsFromNode(request["candidates"]);
            const Domain domain(image,parent,candidates,request["settings"],spacing,limit(request["memory_budget_bytes"],512ULL*1024*1024));
            result["roi"]=YAML::Clone(domain.description);
            if(operation=="score") {
                result["status"]="scored"; result["evaluations"]=YAML::Node(YAML::NodeType::Sequence);
                for(const auto& e:request["evaluations"]) { const auto cells=cellsFromNode(e["cells"]); YAML::Node row; row["name"]=YAML::Clone(e["name"]); row["terms"]=domain.score(cells,e["exact"].as<bool>(false)); row["valid"]=domain.valid(cells); result["evaluations"].push_back(row); }
            } else if(operation=="pull") {
                YAML::Node events(YAML::NodeType::Sequence);
                const auto traceLimit=limit(request["trace_memory_limit_bytes"],64ULL*1024*1024); std::size_t retained=0;
                const auto outcome=pull(domain,cellsFromNode(request["seed"]),request["frame"].as<int>(1),parent,request["hypothesis_id"].as<std::string>("native_parity"),request["settings"],[&](const YAML::Node& event){ retained+=traceBytes(event,traceLimit-retained); events.push_back(YAML::Clone(event)); });
                result["status"]="pulled"; result["cells"]=cellsToNode(outcome.cells); result["score"]=YAML::Clone(outcome.score); result["events"]=events;
                result["stats"]["attempted"]=outcome.attempted; result["stats"]["evaluated"]=outcome.evaluated; result["stats"]["accepted"]=outcome.accepted; result["stats"]["trace_events"]=outcome.traceEvents; result["stats"]["seed_restored"]=outcome.seedRestored;
            } else throw std::invalid_argument("Unknown residual operation");
        }
    } catch(const std::length_error& e) { result=YAML::Node(YAML::NodeType::Map); result["status"]="resource_limit"; result["reason"]=e.what(); }
      catch(const std::bad_alloc&) { result=YAML::Node(YAML::NodeType::Map); result["status"]="resource_limit"; result["reason"]="Native allocation failed"; }
      catch(const std::exception& e) { result=YAML::Node(YAML::NodeType::Map); result["status"]="invalid_input"; result["reason"]=e.what(); }
    try { emit(result); } catch(const std::exception& e) { std::cerr<<e.what()<<'\n'; return 1; }
    const auto status=result["status"].as<std::string>();
    return status=="scored"||status=="perturbed"||status=="pulled"?0:1;
}
