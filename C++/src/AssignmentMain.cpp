#include "SpatialAssignment.hpp"
#include "PythonJson.hpp"
#include <atomic>
#include <csignal>
#include <fstream>
#include <iostream>
#include <stdexcept>

extern "C" void openblas_set_num_threads(int);
namespace {volatile std::sig_atomic_t stopped=0;void stop(int){stopped=1;}struct Cancelled:std::runtime_error{using std::runtime_error::runtime_error;};}
int main(int argc,char** argv){
    if(argc!=2){std::cerr<<"Usage: assignment_review INPUT.json\n";return 2;}openblas_set_num_threads(1);std::signal(SIGINT,stop);std::signal(SIGTERM,stop);
    using namespace celluniverse::assignment;YAML::Node output;int code=0;
    try{
        std::ifstream stream(argv[1]);if(!stream)throw std::invalid_argument("Could not read assignment request");const std::string bytes((std::istreambuf_iterator<char>(stream)),{});const auto first=bytes.find_first_not_of(" \r\n\t");const auto request=first!=std::string::npos&&(bytes[first]=='{'||bytes[first]=='[')?parseJson(bytes):YAML::Load(bytes);
        const auto op=request["operation"].as<std::string>("solve_options");
        if(op=="containment"){const auto d=containment(request["left"],request["right"]);output["status"]="contained";output["qa"]=real(d[0]);output["qb"]=real(d[1]);}
        else if(op=="digest"){output["status"]="digested";output["input_sha256"]=text(inputDigest(request["parents"],request["candidates"],request["options"]));}
        else if(op=="constraints")output=constraints(request["parents"],request["candidates"],request["options"]);
        else if(op=="solve_options"||op=="solve_assignment"){
            SolveSettings settings;if(request["seconds"].IsDefined())settings.seconds=number(request["seconds"]);if(request["checkpoint_path"].IsDefined()&&!request["checkpoint_path"].IsNull()){settings.checkpoint=request["checkpoint_path"].as<std::string>();if(settings.checkpoint.is_relative())settings.checkpoint=std::filesystem::absolute(argv[1]).parent_path()/settings.checkpoint;
                const auto source=std::filesystem::absolute(argv[1]);
                if(std::filesystem::weakly_canonical(settings.checkpoint)==std::filesystem::weakly_canonical(source)||(std::filesystem::exists(settings.checkpoint)&&std::filesystem::equivalent(settings.checkpoint,source)))throw std::invalid_argument("Spatial checkpoint must not overwrite its input request");
            }
            YAML::Node events(YAML::NodeType::Sequence);settings.progress=[&](const YAML::Node& event){events.push_back(immutableCopy(event));};settings.cancelled=[](){if(stopped)throw Cancelled("Assignment cancelled at a saved solver boundary");};
            auto result=op=="solve_options"?solveOptions(request["parents"],request["candidates"],request["options"],settings):solveAssignment(request["parents"],request["candidates"],request["hypotheses"],number(request["birth_cost"]),number(request["disappearance_cost"]),settings);
            output["status"]="solved";output["chosen"]=immutableCopy(result.chosen);output["report"]=immutableCopy(result.report);output["progress"]=events;
        }else throw std::invalid_argument("Unknown assignment operation");
    }catch(const Cancelled& e){output.reset(YAML::Node(YAML::NodeType::Map));output["status"]="cancelled";output["reason"]=text(e.what());code=1;}
    catch(const std::bad_alloc&){output.reset(YAML::Node(YAML::NodeType::Map));output["status"]="resource_limit";output["reason"]="Native assignment allocation failed";code=1;}
    catch(const std::invalid_argument& e){output.reset(YAML::Node(YAML::NodeType::Map));output["status"]="invalid_input";output["reason"]=text(e.what());code=1;}
    catch(const YAML::Exception& e){output.reset(YAML::Node(YAML::NodeType::Map));output["status"]="invalid_input";output["reason"]=text(e.what());code=1;}
    catch(const std::exception& e){output.reset(YAML::Node(YAML::NodeType::Map));output["status"]="solver_failed";output["reason"]=text(e.what());code=1;}
    try{std::cout<<canonicalJson(output)<<'\n';std::cout.flush();if(!std::cout)throw std::runtime_error("Could not write complete assignment report");}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}return code;
}
