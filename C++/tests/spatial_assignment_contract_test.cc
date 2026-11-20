#include "SpatialAssignment.hpp"
#include "PythonJson.hpp"
#include <unistd.h>
#include <cmath>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>

namespace a = celluniverse::assignment;
void require(bool value, const char* message) { if (!value) throw std::runtime_error(message); }
template<class F> void rejects(F run, const char* message) {
    bool rejected = false;
    try { run(); } catch (const std::exception&) { rejected = true; }
    require(rejected, message);
}
YAML::Node cell(const std::string& id, double x) {
    YAML::Node c;
    c["cell_id"] = id;
    c["center_xyz"] = YAML::Load("[0.0,0.0,0.0]"); c["center_xyz"][0] = x;
    c["shape_matrix"] = YAML::Load("[[1.0,0.0,0.0],[0.0,1.0,0.0],[0.0,0.0,1.0]]");
    return c;
}
YAML::Node option(const std::string& id, int parent, double x, double cost) {
    YAML::Node o; o["hypothesis_id"] = id; o["parent_index"] = parent;
    o["source_indices"] = YAML::Node(YAML::NodeType::Sequence);
    o["cells"].push_back(cell(id,x)); o["kind"] = "continuation";
    o["terms"]["total"] = cost; return o;
}
a::SolverOutcome optimal(std::vector<double> values, double objective = 2.) {
    a::SolverOutcome r; r.success = true; r.hasValues = true; r.status = 0;
    r.values = std::move(values); r.objective = objective; r.gap = 0.;
    r.message = "Optimization terminated successfully. (HiGHS Status 7: Optimal)";
    return r;
}
std::string read(const std::filesystem::path& path) {
    std::ifstream in(path); return {std::istreambuf_iterator<char>(in),std::istreambuf_iterator<char>()};
}
void write(const std::filesystem::path& path, const std::string& content) {
    std::ofstream out(path); out<<content; out.close(); require(bool(out),"Test evidence write failed");
}
int main(int argc,char** argv) {
    require(argc == 2 || (argc == 3 && std::string(argv[2]) == "--new-run"),
            "Provide an external test output directory, optionally --new-run");
    std::filesystem::path root(argv[1]);
    if(argc == 3) root /= "run-" + std::to_string(getpid()) + "-" +
        std::to_string(std::chrono::steady_clock::now().time_since_epoch().count());
    require(!std::filesystem::exists(root),"Contract test must preserve prior evidence");
    std::filesystem::create_directories(root);
    YAML::Node parents(YAML::NodeType::Sequence), candidates(YAML::NodeType::Sequence), options(YAML::NodeType::Sequence);
    parents.push_back(cell("p0",0)); parents.push_back(cell("p1",0.5));
    options.push_back(option("overlap",0,0,0));
    options.push_back(option("clear",0,10,2));
    options.push_back(option("other",1,0.5,0));
    const auto inputBefore=YAML::Dump(options);
    const auto canonicalBefore=a::canonicalJson(parents)+a::canonicalJson(candidates)+a::canonicalJson(options);
    int calls=0; std::vector<double> slices;
    a::SolveSettings settings; settings.seconds=.25; settings.checkpoint=root/"retry.json";
    settings.solver=[&](const a::SparseProblem& p,double seconds) {
        slices.push_back(seconds); ++calls;
        if(calls==1) { require(p.rows==2,"Initial parent coverage matrix");return optimal({1,0,1},0); }
        require(p.rows==3,"Spatial cut survives retry");
        require(std::isinf(p.lower.back())&&p.lower.back()<0&&p.upper.back()==1,"Pair exclusion bound");
        if(calls==2) {
            auto r=optimal({0,1,1});r.success=false;r.status=1;r.message="Time limit reached";
            return r; // A feasible incumbent is intentionally NOT final.
        }
        require(calls==3,"Unexpected retry"); return optimal({0,1,1});
    };
    const auto result=a::solveOptions(parents,candidates,options,settings);
    require(calls==3&&slices==std::vector<double>({.25,.25,.5}),"Time slice doubles only after timeout");
    require(result.chosen.size()==2&&result.chosen[0]["hypothesis_id"].as<std::string>()=="clear","Only proven conflict-free solution returned");
    require(result.report["pair_constraints_added"].as<int>()==1&&result.report["timeouts"].size()==1,"Cut and timeout audits retained");
    require(YAML::Dump(options)==inputBefore,"Input options must remain unchanged");
    auto returned=result.chosen;
    returned[0]["cells"][0]["center_xyz"][0]=999.;
    require(a::canonicalJson(parents)+a::canonicalJson(candidates)+a::canonicalJson(options)==canonicalBefore,
        "Mutating chosen output must never mutate caller inputs");
    const auto complete=read(settings.checkpoint);
    calls=0;
    settings.solver=[&](const a::SparseProblem& p,double seconds) {
        ++calls;require(p.rows==3&&seconds==.5,"Resume preserves cuts and next slice");return optimal({0,1,1});
    };
    const auto resumed=a::solveOptions(parents,candidates,options,settings);
    require(calls==1&&resumed.report["resumed_from_checkpoint"].as<bool>(),"Completed checkpoint must still solve again");

    auto changed=YAML::Clone(options); changed[1]["terms"]["total"]=3.;
    calls=0; rejects([&]{a::solveOptions(parents,candidates,changed,settings);},"Changed ordered input rejected");
    require(calls==0,"Checkpoint mismatch rejected before solver");
    // Mutate JSON by replacing the valid pair with a geometrically false cut.
    auto invalid=complete; auto at=invalid.find("\"pairs\":[[0,2]]");
    require(at!=std::string::npos,"Checkpoint uses compact standard JSON");
    invalid.replace(at,std::string("\"pairs\":[[0,2]]").size(),"\"pairs\":[[1,2]]");
    write(settings.checkpoint,invalid);
    rejects([&]{a::solveOptions(parents,candidates,options,settings);},"Forged spatial cut rejected");
    write(settings.checkpoint,complete);

    for(int failure=0;failure<5;++failure) {
        a::SolveSettings bad;int attempts=0;
        bad.solver=[&](const a::SparseProblem&,double) {
            ++attempts;auto r=optimal({0,1,1});
            if(failure==0) { r.success=false;r.status=2;r.message="Infeasible"; }
            if(failure==1) r.gap=.01;
            if(failure==2) r.values={0,.5,1};
            if(failure==3) r.values={0,1,0};
            if(failure==4) r.values={0,1,std::nan("")};
            return r;
        };
        rejects([&]{a::solveOptions(parents,candidates,options,bad);},"Failed or uncertified solver result rejected");
        require(attempts==1,"Only actual time limits may retry");
    }
    a::SolveSettings cancelled;bool stop=false;int beforeStop=0;
    cancelled.checkpoint=root/"cancelled.json";
    cancelled.cancelled=[&]{if(stop)throw std::runtime_error("cancelled by caller");};
    cancelled.progress=[&](const YAML::Node& event){if(event["status"].as<std::string>()=="cuts_added")stop=true;};
    cancelled.solver=[&](const a::SparseProblem&,double){++beforeStop;return optimal({1,0,1},0);};
    rejects([&]{a::solveOptions(parents,candidates,options,cancelled);},"Cancellation propagates");
    require(beforeStop==1&&read(cancelled.checkpoint).find("\"pairs\":[[0,2]]")!=std::string::npos,"Cancellation preserves learned cuts");
    a::SolveSettings io;write(root/"not-a-directory","preserve");io.checkpoint=root/"not-a-directory/cuts.json";
    calls=0;io.solver=[&](const a::SparseProblem&,double){++calls;return optimal({0,1,1});};
    rejects([&]{a::solveOptions(parents,candidates,options,io);},"Checkpoint output failure propagates");
    require(calls==0&&read(root/"not-a-directory")=="preserve","IO failure neither solves nor destroys other files");
    a::SolveSettings progressFailure;progressFailure.progress=[](const YAML::Node&){throw std::runtime_error("failed progress output");};
    progressFailure.solver=io.solver;calls=0;
    rejects([&]{a::solveOptions(parents,candidates,options,progressFailure);},"Progress callback failure propagates");
    require(calls==0,"No solving after failed progress output");
    a::SolveSettings collision;collision.checkpoint=root/"collision.json";
    auto partial=std::filesystem::path(collision.checkpoint.string()+"."+std::to_string(getpid())+".partial");
    write(partial,"preserve existing file");calls=0;collision.solver=io.solver;
    rejects([&]{a::solveOptions(parents,candidates,options,collision);},"Existing temporary file must not be truncated");
    require(calls==0&&read(partial)=="preserve existing file","Temporary collision must preserve earlier evidence");
    auto symlinkCheckpoint=root/"symlink-collision.json";
    auto symlinkPartial=std::filesystem::path(symlinkCheckpoint.string()+"."+std::to_string(getpid())+".partial");
    std::error_code linkError;std::filesystem::create_symlink(partial,symlinkPartial,linkError);
    if(!linkError) {
        collision.checkpoint=symlinkCheckpoint;
        rejects([&]{a::solveOptions(parents,candidates,options,collision);},"Temporary symlink must not be followed");
        require(read(partial)=="preserve existing file"&&std::filesystem::is_symlink(symlinkPartial),
            "Temporary symlink and source preserved");
    } else {
        std::cout<<"Temporary symlink check unavailable on this external filesystem: "<<linkError.message()<<"\n";
    }
    // Force publication to fail after successful write/fsync without a race:
    // the injected solver preserves the ready checkpoint, then puts a directory
    // at its destination. The unpublished file belongs to this process only.
    a::SolveSettings publishFailure;publishFailure.checkpoint=root/"publish-failure.json";
    const auto readyCopy=root/"preserved-ready.json";calls=0;
    publishFailure.solver=[&](const a::SparseProblem&,double){
        ++calls;std::filesystem::rename(publishFailure.checkpoint,readyCopy);
        std::filesystem::create_directory(publishFailure.checkpoint);
        write(publishFailure.checkpoint/"unrelated","preserve directory contents");
        return optimal({0,1,1});
    };
    rejects([&]{a::solveOptions(parents,candidates,options,publishFailure);},"Publication failure must propagate");
    require(calls==1&&read(readyCopy).find("\"status\":\"ready\"")!=std::string::npos,
        "Ready checkpoint evidence preserved after failed publication");
    require(read(publishFailure.checkpoint/"unrelated")=="preserve directory contents",
        "Failed publication must preserve unrelated destination directory");
    const auto failedPartial=publishFailure.checkpoint.string()+"."+std::to_string(getpid())+".partial";
    require(!std::filesystem::exists(failedPartial),"Flushed owned temporary file must be cleaned after failed publication");
    require(a::canonicalJson(parents)+a::canonicalJson(candidates)+a::canonicalJson(options)==canonicalBefore,
        "All contracts preserve input documents");
    std::cout<<"Spatial assignment recovery and failure contracts passed\n";
}
