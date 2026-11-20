#include "ScenePersistence.hpp"
#include "PythonJson.hpp"
#include "SpatialAssignment.hpp"
#include <cmath>
#include <cstdint>
#include <limits>
#include <map>
#include <set>
#include <tuple>
#include <stdexcept>
#include <vector>

namespace celluniverse::history {
namespace {
using assignment::immutableCopy; using assignment::number;
using assignment::real; using assignment::text;
using Key=std::pair<std::int64_t,std::string>;
using Link=std::tuple<std::int64_t,std::string,std::string>;
YAML::Node get(const YAML::Node& n,const std::string& name) {
    if(!n.IsMap())return YAML::Node(YAML::NodeType::Null);
    auto value=n[name];return value.IsDefined()?value:YAML::Node(YAML::NodeType::Null);
}
std::string str(const YAML::Node& n) {return n.IsScalar()?n.as<std::string>():"";}
int integer(const YAML::Node& n) {
    const double x=number(n);
    if(!std::isfinite(x)||x<std::numeric_limits<int>::min()||x>std::numeric_limits<int>::max())
        throw std::invalid_argument("Historical frame or index is outside integer range");
    return static_cast<int>(x);
}
bool equalNumbers(const YAML::Node& a,const YAML::Node& b) {
    if(a.IsSequence()!=b.IsSequence())return false;
    if(a.IsSequence()) {
        if(a.size()!=b.size())return false;
        for(std::size_t i=0;i<a.size();++i)if(!equalNumbers(a[i],b[i]))return false;
        return true;
    }
    return number(a)==number(b);
}
bool equalGeometry(const YAML::Node& a,const YAML::Node& b) {
    return equalNumbers(a["center_xyz"],b["center_xyz"])
        &&equalNumbers(a["shape_matrix"],b["shape_matrix"]);
}
}

YAML::Node historicalBasinSeparation(const YAML::Node& lineage,int frame,
    const YAML::Node& parents,const YAML::Node& indices,const YAML::Node& spacing,
    const BasinEvidence& basin,bool observedDivisionEndpoints) {
    YAML::Node audit;
    audit["complete"]=true;audit["separated"]=false;audit["reviewed_independent_boundary"]=false;
    audit["frames"]=YAML::Node(YAML::NodeType::Sequence);audit["gt_access"]=false;
    audit["policy"]="Unbroken independent continuations to previously observed 3D basins or explicit distinct identities in the reviewed initial boundary. A reviewed contact does not imply a visible dark valley.";
    audit["observed_division_endpoints_enabled"]=observedDivisionEndpoints;
    audit["observed_division_endpoint_used"]=false;
    audit["birth_endpoint_evidence_scope"]="A complete binary event validates only ledger structure. Distinct daughter bodies and positive raw birth-image basin separation support preserving two observed bodies, but do not certify the old mother-daughter relationship as biological division. The optional path also requires positive per-body current image support in every declared model and validation fold.";
    // Nodes are immutable borrowed references throughout this synchronous call.
    std::map<std::int64_t,std::map<std::string,YAML::Node>> frames;
    for(const auto& record:lineage["frames"]) {
        const int f=integer(record["frame"]);if(f>=frame)continue;
        std::map<std::string,YAML::Node> cells;
        for(const auto& cell:record["cells"])cells.emplace(str(cell["cell_id"]),cell);
        if(frames.count(f)||cells.size()!=record["cells"].size()) {
            audit["complete"]=false;audit["reason"]="Duplicate historical frame or identity";return audit;
        }
        frames.emplace(f,std::move(cells));
    }
    std::vector<Key> keys;std::vector<int> parentIndices;
    for(const auto& index:indices) {
        int i=integer(index);if(i<0)i+=static_cast<int>(parents.size());
        if(i<0||static_cast<std::size_t>(i)>=parents.size())throw std::out_of_range("Historical parent index");
        parentIndices.push_back(i);keys.emplace_back(static_cast<std::int64_t>(frame)-1,str(parents[i]["cell_id"]));
    }
    if(keys.size()!=2||std::set<Key>(keys.begin(),keys.end()).size()!=2||!frames.count(static_cast<std::int64_t>(frame)-1)) {
        audit["reason"]="Missing distinct preceding algorithm observations";return audit;
    }
    const auto savedCell=[&](const Key& key)->YAML::Node {
        const auto f=frames.find(key.first);if(f==frames.end())return YAML::Node(YAML::NodeType::Null);
        const auto c=f->second.find(key.second);return c==f->second.end()?YAML::Node(YAML::NodeType::Null):c->second;
    };
    for(std::size_t i=0;i<keys.size();++i) {
        auto saved=savedCell(keys[i]);
        if(saved.IsNull()||!equalGeometry(saved,parents[parentIndices[i]])) {
            audit["reason"]="History does not match current parent geometry";return audit;
        }
    }
    std::map<Key,Link> incoming;std::map<Key,std::vector<Key>> outgoing;
    for(const auto& edge:lineage["edges"]) {
        Key key{integer(edge["to_frame"]),str(edge["to_cell_id"])};
        if(incoming.count(key)) {
            audit["complete"]=false;audit["reason"]="History contains multiple incoming links";return audit;
        }
        const Key source{integer(edge["from_frame"]),str(edge["from_cell_id"])};
        outgoing[source].push_back(key);
        incoming.emplace(key,Link{source.first,source.second,str(edge["kind"])});
    }
    const auto previous=[&](const Key& key)->std::optional<Link> {
        auto p=incoming.find(key);return p==incoming.end()?std::nullopt:std::optional<Link>(p->second);
    };
    const auto children=[&](const Key& key)->std::vector<Key> {
        auto o=outgoing.find(key);return o==outgoing.end()?std::vector<Key>{}:o->second;
    };
    const auto validEndpoint=[&](const Key& key,const std::optional<Link>& p) {
        if(!p)return false;
        const auto& [pf,pid,kind]=*p;
        if(pf!=key.first-1||savedCell({pf,pid}).IsNull())return false;
        const auto kids=children({pf,pid});
        if(kind=="continuation")return pid==key.second&&kids==std::vector<Key>{key};
        if(kind!="division"||kids.size()!=2||std::set<Key>(kids.begin(),kids.end()).size()!=2)return false;
        for(const auto& child:kids) {
            const auto before=previous(child);
            if(child.first!=key.first||child.second==pid||!before||*before!=Link{pf,pid,"division"}
                    ||str(get(savedCell(child),"parent_id"))!=pid)return false;
        }
        return true;
    };
    int walked=0;
    while(true) {
        const auto left=savedCell(keys[0]),right=savedCell(keys[1]);
        if(left.IsNull()||right.IsNull())break;
        YAML::Node cells(YAML::NodeType::Sequence);cells.push_back(left);cells.push_back(right);
        const std::array<std::optional<Link>,2> priors{previous(keys[0]),previous(keys[1])};
        const bool reviewed=keys[0].first==frames.begin()->first
            &&str(get(left,"initialization"))=="human_reviewed_boundary"
            &&str(get(right,"initialization"))=="human_reviewed_boundary";
        std::set<Key> origins;bool continuation=true,validEndpoints=true,hasDivision=false;
        for(std::size_t i=0;i<keys.size();++i) {
            validEndpoints=validEndpoints&&validEndpoint(keys[i],priors[i]);
            if(!priors[i]){continuation=false;continue;}
            const auto& [pf,pid,kind]=*priors[i];origins.emplace(pf,pid);hasDivision=hasDivision||kind=="division";
            continuation=continuation&&kind=="continuation"&&pf==keys[i].first-1&&pid==keys[i].second
                &&!savedCell({pf,pid}).IsNull()&&children({pf,pid})==std::vector<Key>{keys[i]};
        }
        continuation=continuation&&origins.size()==keys.size();
        const bool divisionEndpoint=walked>0&&validEndpoints&&hasDivision&&origins.size()==keys.size();
        const bool distinct=!equalGeometry(left,right);
        const auto radii=assignment::containment(left,right);
        const bool observedEndpoint=observedDivisionEndpoints&&validEndpoints&&hasDivision&&distinct
            &&std::isfinite(radii[0])&&std::isfinite(radii[1])&&radii[0]>1&&radii[1]>1;
        if(!reviewed&&!continuation&&!divisionEndpoint&&!observedEndpoint) {
            audit["reason"]="History stops at missing link, division, or unreviewed initialization";break;
        }
        if(!basin)throw std::invalid_argument("Historical basin callback is required");
        const int f=keys[0].first;const double saddle=basin(f,cells,spacing);
        if(!std::isfinite(saddle)) {
            audit["complete"]=false;audit["reason"]="Nonfinite historical image evidence";return audit;
        }
        YAML::Node evidence;evidence["frame"]=f;evidence["cell_ids"].push_back(text(keys[0].second));
        evidence["cell_ids"].push_back(text(keys[1].second));evidence["saddle"]=real(saddle);
        evidence["reviewed_boundary"]=reviewed;evidence["division_endpoint"]=divisionEndpoint;
        evidence["observed_division_endpoint"]=observedEndpoint;
        evidence["center_containment_squared_radii"].push_back(real(radii[0]));
        evidence["center_containment_squared_radii"].push_back(real(radii[1]));
        evidence["common_parent"]=bool(priors[0]&&priors[1]&&origins.size()==1);
        audit["frames"].push_back(evidence);
        if(saddle>0) {
            audit["separated"]=true;audit["observed_division_endpoint_used"]=observedEndpoint&&!continuation;
            audit["reason"]=observedEndpoint&&!continuation
                ?"Distinct non-contained daughter bodies have positive basin separation in the actual recorded birth image; complete event structure does not certify biological ancestry and parent geometry was not duplicated"
                :"Distinct basins observed on independent histories";
            return audit;
        }
        if(reviewed&&distinct) {
            audit["reviewed_independent_boundary"]=true;audit["reviewed_independent_initialization"]["frame"]=f;
            audit["reviewed_independent_initialization"]["cell_ids"].push_back(text(keys[0].second));
            audit["reviewed_independent_initialization"]["cell_ids"].push_back(text(keys[1].second));
            audit["reason"]="Distinct identities explicitly supplied in the reviewed initial frame, even though their fluorescence is connected";
            return audit;
        }
        if(divisionEndpoint||observedEndpoint) {
            audit["reason"]="No basin separation at the structurally complete division endpoint; earlier mother identities were not substituted";break;
        }
        if(!continuation)break;
        for(std::size_t i=0;i<keys.size();++i)keys[i]={std::get<0>(*priors[i]),std::get<1>(*priors[i])};
        ++walked;
    }
    if(!audit["reason"].IsDefined())audit["reason"]="No positive historical basin separation";
    return audit;
}
}  // namespace celluniverse::history
