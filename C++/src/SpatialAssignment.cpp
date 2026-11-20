#include "SpatialAssignment.hpp"
#include "PythonJson.hpp"
#include "SceneNumerics.hpp"
#include "SceneEvidence.hpp"
#include <CommonCrypto/CommonDigest.h>
#include <Eigen/Core>
#include <algorithm>
#include <chrono>
#include <cctype>
#include <cerrno>
#include <cmath>
#include <fcntl.h>
#include <fstream>
#include <iomanip>
#include <limits>
#include <map>
#include <memory>
#include <set>
#include <sstream>
#include <stdexcept>
#include <sys/stat.h>
#include <unistd.h>

extern "C" void dgesv_(const int*,const int*,double*,const int*,int*,double*,const int*,int*);
namespace celluniverse::assignment {
namespace {
void require(bool ok,const char* message){if(!ok)throw std::invalid_argument(message);}
using Pair=std::pair<int,int>;
using Clock=std::chrono::steady_clock;
struct Body { Eigen::Vector3d center;Eigen::Matrix3d tensor; };
Body body(const YAML::Node& value) {
    const auto c=value["center_xyz"],t=value["shape_matrix"];
    require(c.IsSequence()&&c.size()==3&&t.IsSequence()&&t.size()==3,"Invalid body geometry dimensions");Body b;
    for(int i=0;i<3;++i){b.center[i]=number(c[i]);require(t[i].IsSequence()&&t[i].size()==3,"Invalid tensor dimensions");for(int j=0;j<3;++j)b.tensor(i,j)=number(t[i][j]);}
    require(b.center.allFinite()&&b.tensor.allFinite(),"Nonfinite body geometry");
    for(int i=0;i<3;++i)for(int j=0;j<3;++j)require(std::abs(b.tensor(i,j)-b.tensor(j,i))<=1e-8+1e-5*std::abs(b.tensor(j,i)),"Shape matrix must be symmetric positive definite");
    require(scene::symmetricEigenvalues(b.tensor).minCoeff()>0,"Shape matrix must be symmetric positive definite");return b;
}
std::array<double,2> distances(const Body& a,const Body& b) {
    const Eigen::Vector3d delta=a.center-b.center;std::array<double,2> result{};int n=3,rhs=1;
    for(int k=0;k<2;++k){auto matrix=k?b.tensor:a.tensor;Eigen::Vector3d solution=delta;int info=0,piv[3];dgesv_(&n,&rhs,matrix.data(),&n,piv,solution.data(),&n,&info);if(info)throw std::runtime_error("Singular containment tensor");result[k]=delta[0]*solution[0]+delta[1]*solution[1]+delta[2]*solution[2];require(std::isfinite(result[k]),"Nonfinite containment distance");}
    return result;
}
int index(const YAML::Node& value,std::size_t count,const char* message){require(integerNode(value),message);const auto i=value.as<long long>();require(i>=0&&static_cast<unsigned long long>(i)<count,message);return static_cast<int>(i);}
struct Option {std::shared_ptr<const YAML::Node> source;std::string id;int parent=-1;std::vector<int> sources;std::vector<Body> bodies;double cost=0;std::string group;};
struct Group {std::array<int,2> parents{};int source=-1;std::vector<int> entries;};
struct Prepared {std::vector<Option> options;SparseProblem base;YAML::Node groups{YAML::NodeType::Sequence};int sharedRows=0;};
void columnMatrix(SparseProblem& matrix,const std::vector<std::map<int,double>>& columns) {
    matrix.indptr.clear();matrix.indices.clear();matrix.data.clear();matrix.indptr.push_back(0);
    for(const auto& column:columns){for(const auto& entry:column){matrix.indices.push_back(entry.first);matrix.data.push_back(entry.second);}require(matrix.data.size()<=static_cast<std::size_t>(std::numeric_limits<int>::max()),"Too many sparse coefficients");matrix.indptr.push_back(static_cast<int>(matrix.data.size()));}
}
Prepared prepare(const YAML::Node& parents,const YAML::Node& candidates,const YAML::Node& input) {
    require(parents.IsSequence()&&candidates.IsSequence()&&input.IsSequence(),"Expected parent, candidate and option sequences");
    require(input.size()<=std::size_t(std::numeric_limits<int>::max())&&parents.size()+candidates.size()<=std::size_t(std::numeric_limits<int>::max()),"Problem exceeds solver index range");
    Prepared result;std::set<std::string> ids;std::map<std::string,Group> groups;
    const int count=static_cast<int>(parents.size()+candidates.size());
    result.base.columns=input.size();std::vector<std::map<int,double>> columns(input.size());
    for(std::size_t j=0;j<input.size();++j){
        const auto item=input[j];Option option;option.source=std::make_shared<const YAML::Node>(item);
        require(item["hypothesis_id"].IsDefined(),"Missing hypothesis ID");option.id=canonicalJson(item["hypothesis_id"]);require(ids.insert(option.id).second,"Duplicate hypothesis IDs");
        option.cost=number(item["cost"].IsDefined()?item["cost"]:item["terms"]["total"]);require(std::isfinite(option.cost),"Nonfinite costs");result.base.costs.push_back(option.cost);
        require(item["parent_index"].IsDefined(),"Missing parent index");
        if(!item["parent_index"].IsNull()){option.parent=index(item["parent_index"],parents.size(),"Invalid parent index");columns[j][option.parent]+=1.;}
        require(item["source_indices"].IsSequence(),"Source indices must be a list");std::set<int> uniqueSources;
        for(const auto& source:item["source_indices"]){const int i=index(source,candidates.size(),"Invalid candidate index");require(uniqueSources.insert(i).second,"Duplicate source indices");option.sources.push_back(i);columns[j][static_cast<int>(parents.size())+i]+=1.;}
        require(item["cells"].IsSequence(),"Cells must be a list");for(const auto& cell:item["cells"])option.bodies.push_back(body(cell));
        const auto shared=item["shared_observation"];
        if(shared.IsDefined()&&!shared.IsNull()){
            require(shared.IsMap(),"Invalid shared observation");const auto group=shared["group_id"],members=shared["parent_indices"],sources=shared["source_indices"];
            require(group.IsScalar()&&scene::isSceneName(group)&&!group.Scalar().empty()&&members.IsSequence()&&members.size()==2&&sources.IsSequence()&&sources.size()==1,"Shared observations require two distinct parents and one real source");
            std::array<int,2> member{index(members[0],parents.size(),"Invalid shared parent"),index(members[1],parents.size(),"Invalid shared parent")};require(member[0]!=member[1],"Shared parents must differ");std::sort(member.begin(),member.end());const int source=index(sources[0],candidates.size(),"Invalid shared source");
            const auto kind=item["kind"].as<std::string>("");require((option.parent==member[0]||option.parent==member[1])&&(kind=="continuation"||kind=="merge_correction")&&option.bodies.size()==1,"Invalid shared observation member option");
            for(int owned:option.sources)require(owned==source,"Invalid shared observation source ownership");
            option.group=group.as<std::string>();auto found=groups.find(option.group);
            if(found==groups.end())found=groups.emplace(option.group,Group{member,source,{}}).first;
            require(found->second.parents==member&&found->second.source==source,"Conflicting shared observation group metadata");found->second.entries.push_back(j);
        }
        result.options.push_back(std::move(option));
    }
    int row=count;
    for(const auto& entry:groups){const auto& group=entry.second;std::set<int> available;
        for(int j:group.entries){const auto& o=result.options[j];const int coefficient=int(o.parent==group.parents[1])-int(o.parent==group.parents[0]);if(coefficient)columns[j][row]=coefficient;available.insert(o.parent);}++row;
        for(int j:group.entries){const auto& o=result.options[j];const int coefficient=static_cast<int>(o.sources.size())-int(o.parent==group.parents[0]);if(coefficient)columns[j][row]=coefficient;}++row;
        YAML::Node audit;audit["group_id"]=text(entry.first);audit["parent_indices"].push_back(group.parents[0]);audit["parent_indices"].push_back(group.parents[1]);audit["source_indices"].push_back(group.source);audit["available_parent_indices"]=YAML::Node(YAML::NodeType::Sequence);for(int p:available)audit["available_parent_indices"].push_back(p);audit["proposal_count"]=group.entries.size();audit["policy"]="All declared members together or none; group owns its native token exactly once";result.groups.push_back(audit);
    }
    result.sharedRows=row-count;result.base.rows=row;result.base.lower.assign(row,0.);std::fill(result.base.lower.begin(),result.base.lower.begin()+count,1.);result.base.upper=result.base.lower;result.base.columnLower.assign(input.size(),0.);result.base.columnUpper.assign(input.size(),1.);columnMatrix(result.base,columns);return result;
}
struct Conflicts {std::set<int> internal;std::set<Pair> external;YAML::Node details{YAML::NodeType::Sequence};};
Conflicts conflicts(const std::vector<Option>& options,const std::vector<int>& chosen) {
    Conflicts out;const auto append=[&](int i,int j,int a,int b,const std::array<double,2>& d,bool internal){YAML::Node row;row["left_option"]=i;row["right_option"]=j;row["left_body"]=a;row["right_body"]=b;row["squared_distances"].push_back(real(d[0]));row["squared_distances"].push_back(real(d[1]));row["internal"]=internal;out.details.push_back(row);};
    for(std::size_t k=0;k<chosen.size();++k){const int i=chosen[k];const auto& bodies=options[i].bodies;
        for(std::size_t a=0;a<bodies.size();++a)for(std::size_t b=a+1;b<bodies.size();++b){const auto d=distances(bodies[a],bodies[b]);if(std::min(d[0],d[1])<=1.){out.internal.insert(i);append(i,i,a,b,d,true);}}
        for(std::size_t jj=k+1;jj<chosen.size();++jj){const int j=chosen[jj];for(std::size_t a=0;a<bodies.size();++a)for(std::size_t b=0;b<options[j].bodies.size();++b){const auto d=distances(bodies[a],options[j].bodies[b]);if(std::min(d[0],d[1])<=1.){out.external.insert({std::min(i,j),std::max(i,j)});append(i,j,a,b,d,false);}}}
    }return out;
}
void verifyShared(const Prepared& p,const std::vector<int>& chosen){for(const auto& group:p.groups){const auto id=group["group_id"].as<std::string>();std::map<int,int> parents,sources;bool any=false;for(int i:chosen)if(p.options[i].group==id){any=true;++parents[p.options[i].parent];for(int s:p.options[i].sources)++sources[s];}if(!any)continue;std::map<int,int> expectedParents,expectedSources;for(const auto& item:group["parent_indices"])++expectedParents[item.as<int>()];for(const auto& item:group["source_indices"])++expectedSources[item.as<int>()];if(parents!=expectedParents||sources!=expectedSources)throw std::runtime_error("Spatial solver selected an incomplete shared observation group");}}
YAML::Node sparseNode(const SparseProblem& p){YAML::Node n;n["shape"].push_back(p.rows);n["shape"].push_back(p.columns);for(const auto* key:{"indptr","indices","data","lower","upper","costs"})n[key]=YAML::Node(YAML::NodeType::Sequence);for(int x:p.indptr)n["indptr"].push_back(x);for(int x:p.indices)n["indices"].push_back(x);for(double x:p.data)n["data"].push_back(real(x));for(double x:p.lower)n["lower"].push_back(real(x));for(double x:p.upper)n["upper"].push_back(real(x));for(double x:p.costs)n["costs"].push_back(real(x));return n;}
void atomicJson(const std::filesystem::path& path,const YAML::Node& document){
    const auto bytes=canonicalJson(document);if(!path.parent_path().empty())std::filesystem::create_directories(path.parent_path());const auto temporary=path.string()+"."+std::to_string(getpid())+".partial";
    int fd=open(temporary.c_str(),O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0666);if(fd<0)throw std::runtime_error("Could not exclusively create spatial checkpoint temporary file");
    struct stat owned{};bool identified=fstat(fd,&owned)==0;
    try{
        if(!identified)throw std::runtime_error("Could not identify spatial checkpoint temporary file");
        std::size_t offset=0;
        while(offset<bytes.size()){const auto written=write(fd,bytes.data()+offset,bytes.size()-offset);if(written<0&&errno==EINTR)continue;if(written<=0)throw std::runtime_error("Could not write complete spatial checkpoint");offset+=written;}
        int flushed;do{flushed=fsync(fd);}while(flushed<0&&errno==EINTR);if(flushed)throw std::runtime_error("Could not flush spatial checkpoint");
        // External filesystems may replace a new file's provisional inode at
        // fsync. Retain the flushed identity for close/rename failure cleanup.
        identified=fstat(fd,&owned)==0;
        if(!identified)throw std::runtime_error("Could not identify flushed spatial checkpoint");
        const int closing=fd;fd=-1;if(close(closing))throw std::runtime_error("Could not close spatial checkpoint");
        std::filesystem::rename(temporary,path);
    }catch(...){
        // Compare fresh descriptor/path identities before close can change
        // a provisional inode. Preserve any path no longer owned by this fd.
        if(fd>=0)identified=fstat(fd,&owned)==0;
        struct stat current{};
        if(identified&&lstat(temporary.c_str(),&current)==0&&current.st_dev==owned.st_dev&&current.st_ino==owned.st_ino)unlink(temporary.c_str());
        if(fd>=0){const int closing=fd;fd=-1;close(closing);}
        throw;
    }
}
}
std::array<double,2> containment(const YAML::Node& a,const YAML::Node& b){return distances(body(a),body(b));}
ConflictResult selectedConflicts(const YAML::Node& options,const std::vector<int>& chosen){
    require(options.IsSequence()&&options.size()<=std::size_t(std::numeric_limits<int>::max()),"Invalid conflict option sequence");
    std::vector<Option> selected(options.size());std::set<int> loaded;
    for(int i:chosen){
        require(i>=0&&std::size_t(i)<options.size(),"Invalid selected conflict index");
        if(!loaded.insert(i).second)continue;
        const auto cells=options[i]["cells"];require(cells.IsSequence(),"Cells must be a list");
        for(const auto& cell:cells)selected[i].bodies.push_back(body(cell));
    }
    auto result=conflicts(selected,chosen);
    return {std::move(result.internal),std::move(result.external),std::move(result.details)};
}
YAML::Node constraints(const YAML::Node& parents,const YAML::Node& candidates,const YAML::Node& options){const auto p=prepare(parents,candidates,options);YAML::Node out;out["status"]="constraints";out["base_csc"]=sparseNode(p.base);out["shared_observation_groups"]=immutableCopy(p.groups);return out;}
std::string inputDigest(const YAML::Node& parents,const YAML::Node& candidates,const YAML::Node& options){
    CC_SHA256_CTX context;CC_SHA256_Init(&context);
    const auto update=[&](const std::string& s){std::size_t offset=0;while(offset<s.size()){const auto n=std::min(s.size()-offset,static_cast<std::size_t>(std::numeric_limits<CC_LONG>::max()));CC_SHA256_Update(&context,s.data()+offset,static_cast<CC_LONG>(n));offset+=n;}};
    const auto add=[&](const YAML::Node& n){const auto bytes=canonicalJson(n);update(std::to_string(bytes.size())+":");update(bytes);};add(parents);add(candidates);
    for(const auto& o:options){YAML::Node record;record["hypothesis_id"]=immutableCopy(o["hypothesis_id"]);record["parent_index"]=immutableCopy(o["parent_index"]);record["source_indices"]=immutableCopy(o["source_indices"]);record["cost"]=real(number(o["cost"].IsDefined()?o["cost"]:o["terms"]["total"]));record["cells"]=YAML::Node(YAML::NodeType::Sequence);for(const auto& c:o["cells"]){YAML::Node item;item["center_xyz"]=immutableCopy(c["center_xyz"]);item["shape_matrix"]=immutableCopy(c["shape_matrix"]);record["cells"].push_back(item);}const auto g=o["shared_observation"];if(g.IsDefined()&&!g.IsNull()){record["shared_observation"]["group_id"]=immutableCopy(g["group_id"]);std::vector<int> members;for(const auto& m:g["parent_indices"])members.push_back(m.as<int>());std::sort(members.begin(),members.end());for(int m:members)record["shared_observation"]["parent_indices"].push_back(m);record["shared_observation"]["source_indices"]=immutableCopy(g["source_indices"]);record["shared_observation"]["constraint_policy"]="complete_group_with_exact_native_token_v1";}add(record);}
    unsigned char digest[CC_SHA256_DIGEST_LENGTH];CC_SHA256_Final(digest,&context);std::ostringstream out;out<<std::hex<<std::setfill('0');for(auto b:digest)out<<std::setw(2)<<unsigned(b);return out.str();
}

SolveResult solveOptions(const YAML::Node& parents,const YAML::Node& candidates,const YAML::Node& input,const SolveSettings& settings){
    const auto started=Clock::now();require(std::isfinite(settings.seconds)&&settings.seconds>0,"Spatial solver initial time slice must be finite and positive");
    require(input.IsSequence(),"Expected option sequence");if(!input.size()){require(!parents.size()&&!candidates.size(),"No options for nonempty inputs");YAML::Node report;report["objective"]=real(0);report["status"]="empty";report["iterations"]=YAML::Node(YAML::NodeType::Sequence);return {YAML::Node(YAML::NodeType::Sequence),report};}
    const auto p=prepare(parents,candidates,input);const int n=p.options.size();std::set<int> blocked;std::set<Pair> pairs;YAML::Node iterations(YAML::NodeType::Sequence),timeouts(YAML::NodeType::Sequence);double slice=settings.seconds,prior=0;bool resumed=false;
    const auto fingerprint=settings.checkpoint.empty()?"":inputDigest(parents,candidates,input);
    if(!settings.checkpoint.empty()&&std::filesystem::exists(settings.checkpoint)){
        std::ifstream stream(settings.checkpoint);if(!stream)throw std::runtime_error("Could not read spatial checkpoint");const std::string bytes((std::istreambuf_iterator<char>(stream)),{});const auto saved=parseJson(bytes);
        require(saved["schema"].as<std::string>("")=="spatial_assignment_cuts_v1"&&saved["input_sha256"].as<std::string>("")==fingerprint,"Spatial solver checkpoint does not match its ordered inputs");
        require(saved["blocked"].IsSequence()&&saved["pairs"].IsSequence(),"Invalid checkpoint exclusions");
        for(const auto& item:saved["blocked"]){const int i=index(item,n,"Invalid checkpoint exclusion index");require(conflicts(p.options,{i}).internal.count(i),"Checkpoint excludes an internally valid option");blocked.insert(i);}
        for(const auto& item:saved["pairs"]){require(item.IsSequence()&&item.size()==2,"Invalid checkpoint pair");Pair pair{index(item[0],n,"Invalid checkpoint pair index"),index(item[1],n,"Invalid checkpoint pair index")};require(pair.first<pair.second&&conflicts(p.options,{pair.first,pair.second}).external.count(pair),"Checkpoint contains an invalid spatial pair exclusion");pairs.insert(pair);}
        require(saved["iterations"].IsSequence()&&saved["timeouts"].IsSequence(),"Invalid checkpoint history");iterations.reset(immutableCopy(saved["iterations"]));timeouts.reset(immutableCopy(saved["timeouts"]));slice=std::max(slice,number(saved["next_slice_seconds"]));prior=number(saved["elapsed_seconds"]);require(std::isfinite(slice)&&slice>0&&std::isfinite(prior)&&prior>=0,"Invalid spatial checkpoint timing");resumed=true;
    }
    const auto elapsed=[&](){return prior+std::chrono::duration<double>(Clock::now()-started).count();};
    const auto save=[&](const std::string& status,const YAML::Node& extra=YAML::Node(YAML::NodeType::Map)){
        if(settings.checkpoint.empty())return;YAML::Node doc;doc["schema"]="spatial_assignment_cuts_v1";doc["input_sha256"]=text(fingerprint);doc["status"]=text(status);doc["blocked"]=YAML::Node(YAML::NodeType::Sequence);doc["pairs"]=YAML::Node(YAML::NodeType::Sequence);for(int i:blocked)doc["blocked"].push_back(i);for(const auto& pair:pairs){YAML::Node row;row.push_back(pair.first);row.push_back(pair.second);doc["pairs"].push_back(row);}doc["iterations"]=immutableCopy(iterations);doc["timeouts"]=immutableCopy(timeouts);doc["next_slice_seconds"]=real(slice);doc["elapsed_seconds"]=real(elapsed());for(const auto& entry:extra)doc[entry.first.as<std::string>()]=immutableCopy(entry.second);atomicJson(settings.checkpoint,doc);
    };
    const auto notify=[&](const std::string& status,const std::string& error=""){
        if(settings.cancelled)settings.cancelled();if(!settings.progress)return;YAML::Node event;event["stage"]="spatial_assignment";event["status"]=text(status);event["iterations"]=iterations.size();event["timeouts"]=timeouts.size();event["excluded_internal"]=blocked.size();event["excluded_pairs"]=pairs.size();event["elapsed_seconds"]=real(elapsed());event["time_slice_seconds"]=real(slice);if(!error.empty())event["error"]=text(error);settings.progress(event);
    };
    save("ready");notify(resumed?"resumed":"starting");
    while(true){
        if(settings.cancelled)settings.cancelled();SparseProblem matrix=p.base;matrix.rows+=pairs.size();matrix.lower.insert(matrix.lower.end(),pairs.size(),-std::numeric_limits<double>::infinity());matrix.upper.insert(matrix.upper.end(),pairs.size(),1.);for(int i:blocked)matrix.columnUpper[i]=0;
        std::vector<std::map<int,double>> columns(n);for(int j=0;j<n;++j)for(int k=p.base.indptr[j];k<p.base.indptr[j+1];++k)columns[j][p.base.indices[k]]=p.base.data[k];int row=p.base.rows;for(const auto& pair:pairs){columns[pair.first][row]=1.;columns[pair.second][row]=1.;++row;}columnMatrix(matrix,columns);
        const auto result=settings.solver?settings.solver(matrix,slice):nativeHighs(matrix,slice);
        if(!result.success||!result.hasValues){auto lower=result.message;std::transform(lower.begin(),lower.end(),lower.begin(),[](unsigned char c){return std::tolower(c);});if(result.status==1&&lower.find("time limit")!=std::string::npos){YAML::Node t;t["iterations"]=iterations.size();t["elapsed_seconds"]=real(elapsed());t["slice_seconds"]=real(slice);t["message"]=text(result.message);t["incumbent_accepted"]=false;timeouts.push_back(t);slice=std::min(slice*2.,1e9);save("time_limit_retry");notify("time_limit_retry");continue;}YAML::Node error;error["error"]=text(result.message);save("failed",error);notify("failed",result.message);throw std::runtime_error("Spatial assignment failed after "+std::to_string(iterations.size())+" iterations: "+result.message);}
        if(!std::isfinite(result.gap)||result.gap>1e-10){YAML::Node error;error["error"]="Solver returned an unproven nonzero optimality gap";save("failed",error);throw std::runtime_error("Spatial assignment requires a proven zero-gap optimum");}
        if(result.values.size()!=std::size_t(n))throw std::runtime_error("Spatial solver returned invalid integer decisions");std::vector<int> chosen;for(int i=0;i<n;++i){const double value=result.values[i];if(!std::isfinite(value)||std::min(std::abs(value),std::abs(value-1))>1e-6)throw std::runtime_error("Spatial solver returned invalid integer decisions");if(value>.5)chosen.push_back(i);}
        std::vector<int> parentCounts(parents.size(),0),candidateCounts(candidates.size(),0);for(int i:chosen){const auto& o=p.options[i];if(o.parent>=0)++parentCounts[o.parent];for(int c:o.sources)++candidateCounts[c];}if(std::any_of(parentCounts.begin(),parentCounts.end(),[](int c){return c!=1;})||std::any_of(candidateCounts.begin(),candidateCounts.end(),[](int c){return c!=1;}))throw std::runtime_error("Spatial solver violated exact parent or candidate coverage");verifyShared(p,chosen);
        const auto conflict=conflicts(p.options,chosen);std::set<int> newInternal;std::set<Pair> newExternal;std::set_difference(conflict.internal.begin(),conflict.internal.end(),blocked.begin(),blocked.end(),std::inserter(newInternal,newInternal.end()));std::set_difference(conflict.external.begin(),conflict.external.end(),pairs.begin(),pairs.end(),std::inserter(newExternal,newExternal.end()));
        require(std::isfinite(result.objective),"Nonfinite solver objective");YAML::Node iteration;iteration["objective"]=real(result.objective);iteration["selected"]=YAML::Node(YAML::NodeType::Sequence);for(int i:chosen)iteration["selected"].push_back(immutableCopy((*p.options[i].source)["hypothesis_id"]));iteration["conflicts"]=immutableCopy(conflict.details);iteration["added_internal"]=newInternal.size();iteration["added_external"]=newExternal.size();iteration["elapsed_seconds"]=real(elapsed());iterations.push_back(iteration);
        if(conflict.internal.empty()&&conflict.external.empty()){
            YAML::Node extra;extra["selected"]=YAML::Node(YAML::NodeType::Sequence);for(int i:chosen)extra["selected"].push_back(i);extra["objective"]=real(result.objective);save("complete",extra);notify("complete");YAML::Node output(YAML::NodeType::Sequence);for(int i:chosen)output.push_back(immutableCopy(*p.options[i].source));
            YAML::Node report;report["objective"]=real(result.objective);report["status"]=text(result.message);report["mip_gap"]=real(result.gap);report["iterations"]=immutableCopy(iterations);report["timeouts"]=immutableCopy(timeouts);report["seconds"]=real(elapsed());report["internal_options_excluded"]=blocked.size();report["pair_constraints_added"]=pairs.size();report["every_parent_once"]=true;report["every_candidate_once"]=true;report["shared_group_constraints"]=p.sharedRows;report["shared_observation_groups"]=immutableCopy(p.groups);report["shared_observations_complete"]=true;report["selected_centers_outside_other_ellipsoids"]=true;report["initial_time_slice_seconds"]=real(settings.seconds);report["final_time_slice_seconds"]=real(slice);report["resumed_from_checkpoint"]=resumed;report["checkpoint_path"]=settings.checkpoint.empty()?YAML::Node(YAML::NodeType::Null):text(settings.checkpoint.string());report["budget_policy"]="Adaptive solve slices; retain cuts; never accept a timed-out incumbent; no aggregate deadline";report["geometric_rule"]="Either center lies inside or on the other ellipsoid: exclude coexistence; internal two-body conflict excludes entire option.";return{output,report};
        }
        if(newInternal.empty()&&newExternal.empty())throw std::runtime_error("Previously excluded conflicts selected again");blocked.insert(newInternal.begin(),newInternal.end());pairs.insert(newExternal.begin(),newExternal.end());save("cuts_added");notify("cuts_added");
    }
}
SolveResult solveAssignment(const YAML::Node& parents,const YAML::Node& candidates,const YAML::Node& hypotheses,double birthCost,double disappearanceCost,const SolveSettings& settings){
    YAML::Node options=immutableCopy(hypotheses);
    for(std::size_t i=0;i<parents.size();++i){YAML::Node o;o["parent_index"]=i;o["source_indices"]=YAML::Node(YAML::NodeType::Sequence);o["cells"]=YAML::Node(YAML::NodeType::Sequence);o["kind"]="disappearance";o["hypothesis_id"]=text(parents[i]["cell_id"].as<std::string>()+"_disappearance");o["terms"]["total"]=real(disappearanceCost);options.push_back(o);}
    for(std::size_t i=0;i<candidates.size();++i){YAML::Node o;o["parent_index"]=YAML::Node(YAML::NodeType::Null);o["source_indices"].push_back(i);o["cells"].push_back(immutableCopy(candidates[i]));o["kind"]="birth";o["hypothesis_id"]=text(candidates[i]["cell_id"].as<std::string>()+"_birth");o["terms"]["total"]=real(birthCost);options.push_back(o);}
    auto result=solveOptions(parents,candidates,options,settings);std::set<std::string> chosen;for(const auto& o:result.chosen)chosen.insert(canonicalJson(o["hypothesis_id"]));result.report["options"]=options.size();result.report["constraints"]=parents.size()+candidates.size()+result.report["shared_group_constraints"].as<std::size_t>(0);result.report["alternatives"]=YAML::Node(YAML::NodeType::Sequence);
    for(const auto& o:options){YAML::Node a;for(const auto* key:{"hypothesis_id","parent_index","source_indices","kind"})a[key]=immutableCopy(o[key]);a["cost"]=real(number(o["cost"].IsDefined()?o["cost"]:o["terms"]["total"]));a["selected"]=chosen.count(canonicalJson(o["hypothesis_id"]))!=0;result.report["alternatives"].push_back(a);}return result;
}
}
