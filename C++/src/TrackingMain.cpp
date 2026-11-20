#include "SceneTracking.hpp"
#include "SceneImageIO.hpp"
#include "PythonJson.hpp"
#include <filesystem>
#include <fstream>
#include <iostream>
#include <limits>
#include <stdexcept>

extern "C" void openblas_set_num_threads(int);
namespace {
using namespace celluniverse;
std::size_t limit(const YAML::Node& v,std::size_t fallback){if(!v.IsDefined())return fallback;if(!assignment::integerNode(v)||v.Scalar().empty()||v.Scalar()[0]=='-')throw std::invalid_argument("Memory limit must be a positive integer");const auto n=v.as<std::size_t>();if(!n)throw std::invalid_argument("Memory limit must be positive");return n;}
scene::Volume image(const YAML::Node& request,const std::filesystem::path& directory){const auto n=request["image"];const auto budget=limit(request["image_input_limit_bytes"],512ULL*1024*1024);const auto path=[&](const char* key){std::filesystem::path p(n[key].as<std::string>());return p.is_absolute()?p:directory/p;};if(n["tiff"].IsDefined())return scene::loadTiff(path("tiff"),budget);scene::Volume out;const auto dims=n["shape_zyx"];if(!dims.IsSequence()||dims.size()!=3)throw std::invalid_argument("Expected ZYX dimensions");std::size_t count=1;for(int i=0;i<3;++i){auto d=dims[i].as<std::int64_t>();if(d<0)throw std::invalid_argument("Negative image dimension");out.shapeZYX[i]=d;if(d&&count>budget/8/static_cast<std::size_t>(d))throw std::length_error("Input image exceeds budget");count*=static_cast<std::size_t>(d);}const auto file=path("raw_f64");if(std::filesystem::file_size(file)!=count*8)throw std::invalid_argument("Raw float64 size mismatch");out.values.resize(count);std::ifstream s(file,std::ios::binary);if(!s||(count&&!s.read(reinterpret_cast<char*>(out.values.data()),count*8)))throw std::runtime_error("Could not read complete image");return out;}
}
int main(int argc,char** argv){
    if(argc!=2){std::cerr<<"Usage: tracking_review REQUEST.json\n";return 2;}openblas_set_num_threads(1);YAML::Node out;int code=0;
    try{std::ifstream stream(argv[1]);if(!stream)throw std::invalid_argument("Could not read tracking request");const std::string bytes((std::istreambuf_iterator<char>(stream)),{});const auto first=bytes.find_first_not_of(" \t\r\n");const auto request=first!=std::string::npos&&(bytes[first]=='{'||bytes[first]=='[')?assignment::parseJson(bytes):YAML::Load(bytes);const auto operation=request["operation"].as<std::string>();out["status"]="evaluated";
        if(operation=="contact")out["value"]=tracking::ellipsoidContact(request["left"],request["right"],request["rtol"].as<double>(1e-10),request["max_iterations"].as<int>(100));
        else if(operation=="union_groups")out["value"]=tracking::unionGroups(request["graph"],request["groups"]);
        else if(operation=="coverage")out["value"]=tracking::proposalCoverage(request["settings"]);
        else if(operation=="nearest"){std::vector<double> d;for(const auto& v:request["distances"])d.push_back(assignment::number(v));out["value"]=YAML::Node(YAML::NodeType::Sequence);for(auto i:tracking::nearestCandidates(d))out["value"].push_back(i);}
        else if(operation=="track"){
            const auto raw=image(request,std::filesystem::absolute(argv[1]).parent_path());tracking::TrackingContext context;context.domainMemoryBytes=limit(request["domain_memory_bytes"],512ULL*1024*1024);context.regionMemoryBytes=limit(request["region_memory_bytes"],512ULL*1024*1024);context.assignment.seconds=request["solver_seconds"].as<double>(120.);
            YAML::Node traces(YAML::NodeType::Sequence),progress(YAML::NodeType::Sequence);std::size_t retained=0;const auto traceLimit=limit(request["trace_serialized_limit_bytes"],64ULL*1024*1024);
            context.trace=[&](const YAML::Node& event){const auto text=assignment::canonicalJson(event);if(text.size()>traceLimit-retained)throw std::length_error("Test CLI retained trace exceeds serialized byte limit; production uses streaming TraceSink");retained+=text.size();traces.push_back(assignment::parseJson(text));};
            context.progress=[&](const YAML::Node& event){progress.push_back(assignment::immutableCopy(event));};
            const auto result=tracking::trackFrame(raw,request["previous"],request["candidates"],request["frame"].as<int>(),request["settings"],residual::spacingFromNode(request["spacing"]),request["next_id"].as<std::int64_t>(),context);
            out["cells"]=assignment::immutableCopy(result.cells);out["edges"]=assignment::immutableCopy(result.edges);out["next_id"]=result.nextId;out["decision"]=assignment::immutableCopy(result.decision);out["hypotheses"]=assignment::immutableCopy(result.hypotheses);out["trace"]=traces;out["progress"]=progress;
        }else throw std::invalid_argument("Unknown tracking operation");
    }catch(const std::length_error& e){out.reset(YAML::Node(YAML::NodeType::Map));out["status"]="resource_limit";out["reason"]=assignment::text(e.what());code=1;}
    catch(const std::bad_alloc&){out.reset(YAML::Node(YAML::NodeType::Map));out["status"]="resource_limit";out["reason"]="Native tracking allocation failed";code=1;}
    catch(const std::exception& e){out.reset(YAML::Node(YAML::NodeType::Map));out["status"]="error";out["reason"]=assignment::text(e.what());code=1;}
    try{std::cout<<assignment::canonicalJson(out)<<'\n';std::cout.flush();if(!std::cout)throw std::runtime_error("Could not write complete tracking report");}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}return code;
}
