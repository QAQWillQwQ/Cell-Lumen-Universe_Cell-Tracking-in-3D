#include "NativeDetection.hpp"
#include "PythonJson.hpp"
#include <chrono>
#include <csignal>
#include <cerrno>
#include <fcntl.h>
#include <fstream>
#include <spawn.h>
#include <stdexcept>
#include <system_error>
#include <sys/wait.h>
#include <thread>
#include <unistd.h>
extern char** environ;
namespace celluniverse::pipeline {
namespace {
std::string readText(const Path& path){std::ifstream s(path,std::ios::binary);if(!s)throw std::runtime_error("Cannot read native detector log");const std::string bytes((std::istreambuf_iterator<char>(s)),{});if(s.bad())throw std::runtime_error("Cannot read complete native detector log");return bytes;}
struct Attempt{int code;Path csv,log;};
Attempt attempt(const NativeDetector& binary,const Path& folder,const Path& raw,const Path& config,const std::function<void()>& cancelled){
    if(!std::filesystem::create_directory(folder))throw std::invalid_argument("Native detector attempt directory already exists");const auto csv=folder/"cells.csv",log=folder/"native.log";const int fd=::open(log.c_str(),O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0600);if(fd<0)throw std::system_error(errno,std::generic_category(),"Create detector log");
    posix_spawn_file_actions_t actions;int err=posix_spawn_file_actions_init(&actions);if(err){::close(fd);throw std::system_error(err,std::generic_category(),"Native spawn actions");}
    err=posix_spawn_file_actions_adddup2(&actions,fd,STDOUT_FILENO);if(!err)err=posix_spawn_file_actions_adddup2(&actions,fd,STDERR_FILENO);if(!err&&fd!=STDOUT_FILENO&&fd!=STDERR_FILENO)err=posix_spawn_file_actions_addclose(&actions,fd);
    std::vector<std::string> args{binary.executable.string(),"--cell-lumen",raw.string(),folder.string(),config.string(),csv.string()};std::vector<char*> argv;for(auto& value:args)argv.push_back(value.data());argv.push_back(nullptr);pid_t pid=-1;if(!err)err=posix_spawn(&pid,binary.executable.c_str(),&actions,nullptr,argv.data(),environ);posix_spawn_file_actions_destroy(&actions);::close(fd);if(err)throw std::system_error(err,std::generic_category(),"Start native detector");
    int status=0;try{while(true){const auto result=waitpid(pid,&status,WNOHANG);if(result==pid)break;if(result<0){if(errno==EINTR)continue;throw std::system_error(errno,std::generic_category(),"Wait native detector");}if(cancelled)cancelled();std::this_thread::sleep_for(std::chrono::milliseconds(200));}}catch(...){kill(pid,SIGTERM);while(waitpid(pid,&status,0)<0&&errno==EINTR){}throw;}
    return {WIFEXITED(status)?WEXITSTATUS(status):-WTERMSIG(status),csv,log};
}

}
DetectionResult dispatchNativeDetector(const NativeDetector& binary,const Path& input,const Path& directory,
    const Path& configInput,const Path& csvTarget,int frame,const IOOptions& io,const std::function<void()>& cancelled){
    const auto raw=std::filesystem::canonical(input),config=std::filesystem::canonical(configInput),folder=std::filesystem::weakly_canonical(directory),target=std::filesystem::weakly_canonical(csvTarget);
    if(binary.sha256.size()!=64||shaFile(binary.executable,io)!=binary.sha256)throw std::invalid_argument("Pinned native Cell Lumen executable changed");if(target==raw||target==config||target==std::filesystem::canonical(binary.executable))throw std::invalid_argument("Detector output overlaps a required input");std::filesystem::create_directories(folder);auto doc=YAML::LoadFile(config.string());auto first=attempt(binary,folder/"primary_attempt",raw,config,cancelled);YAML::Node attempts(YAML::NodeType::Sequence);const auto stamp=[&](const Attempt& a,const Path& used){YAML::Node n;n["config_sha256"]=assignment::text(shaFile(used,io));n["returncode"]=a.code;n["log_sha256"]=assignment::text(shaFile(a.log,io));attempts.push_back(n);};stamp(first,config);std::string reason,log=readText(first.log);auto metadata=doc["unified_density_profile_yaml"];
    const auto enabled=metadata.IsMap()?metadata["standalone_runtime_profile_selection_enabled"]:YAML::Node(YAML::NodeType::Null);const bool automatic=enabled.IsDefined()&&assignment::canonicalJson(enabled)=="true";
    if(first.code&&log.find("CellLumen found no valid connected components after preprocessing.")!=std::string::npos&&log.find("Runtime Profile Apply")!=std::string::npos&&automatic){reason="Selected profile discarded all components. Retry with the declared default.";metadata["standalone_runtime_profile_selection_enabled"]=false;const auto fallback=folder/"default_brightness.yaml";writeNewBytes(fallback,YAML::Dump(doc)+"\n",io);first=attempt(binary,folder/"default_attempt",raw,fallback,cancelled);stamp(first,fallback);log=readText(first.log);}
    YAML::Node receipt;receipt["raw_sha256"]=assignment::text(shaFile(raw,io));receipt["native_sha256"]=assignment::text(binary.sha256);receipt["attempts"]=attempts;receipt["reason"]=assignment::text(reason);
    if(first.code!=0||!std::filesystem::is_regular_file(first.csv)){writeJson(folder/"native_route_receipt.json",receipt,io);throw std::runtime_error("Native detector failed; no complete candidate CSV was published");}
    const auto parsed=readNativeDetections(first.csv,log,frame);if(cancelled)cancelled();
    // A newly completed attempt is the immutable source; publish only after its
    // complete CSV and calibration parse passed. No successful state is emitted
    // for an unreadable file or a failed native process.
    const auto bytes=readText(first.csv);if(std::filesystem::exists(target))throw std::invalid_argument("Detector target CSV already exists");writeNewBytes(target,bytes,io);receipt["csv_sha256"]=assignment::text(shaFile(target,io));writeJson(folder/"native_route_receipt.json",receipt,io);return {parsed.first,receipt,parsed.second,target,first.log};
}
}
