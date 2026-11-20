#include "VolumeSanityReview.hpp"
#include <opencv2/core.hpp>
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <limits>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>

namespace celluniverse {
namespace {
using Matrix = cv::Matx33d;
bool present(const YAML::Node& n) { return n.IsDefined() && !n.IsNull(); }
YAML::Node nil() { return YAML::Node(YAML::NodeType::Null); }
YAML::Node seq() { return YAML::Node(YAML::NodeType::Sequence); }
YAML::Node real(double value) {
    YAML::Node n(value);
    // YAML 1.1 readers otherwise interpret exponent-only strings such as
    // 1e+150 as text. Keep numeric type explicit across the native boundary.
    n.SetTag("tag:yaml.org,2002:float");return n;
}
void require(bool valid, const char* message) {
    if (!valid) throw std::invalid_argument(message);
}
bool booleanScalar(const YAML::Node& n) {
    if (!n.IsScalar() || n.Tag() == "!") return false;
    const auto s = n.Scalar();
    return s == "true" || s == "false" || s == "True" || s == "False" ||
           s == "TRUE" || s == "FALSE";
}
double number(const YAML::Node& n) {
    require(n.IsScalar(), "Expected numeric scalar");
    const auto s = n.Scalar();
    // NumPy coerces bool geometry and spacing to 0/1; policy limits explicitly
    // reject bool below. Preserve that difference rather than tighten inputs.
    if (booleanScalar(n)) return s == "true" || s == "True" || s == "TRUE" ? 1. : 0.;
    return n.as<double>();
}
std::array<double,3> vector3(const YAML::Node& n) {
    require(n.IsSequence() && n.size()==3, "Expected XYZ vector");
    return {number(n[0]),number(n[1]),number(n[2])};
}
Matrix shape(const YAML::Node& body) {
    auto n=body["shape_matrix"];
    require(n.IsSequence() && n.size()==3,"Expected 3x3 shape matrix");
    Matrix a;
    for(int i=0;i<3;++i) {
        require(n[i].IsSequence() && n[i].size()==3,"Expected 3x3 shape matrix");
        for(int j=0;j<3;++j) {
            a(i,j)=number(n[i][j]);
            require(std::isfinite(a(i,j)),"Expected finite shape matrix");
        }
    }
    return a;
}
std::array<double,3> eigenvalues(const Matrix& a) {
    // numpy.linalg.eigvalsh defaults to UPLO='L'. Deliberately copy its lower
    // triangle, including the accepted tiny asymmetric serialization tolerance.
    Matrix symmetric=a;
    for(int i=0;i<3;++i) for(int j=i+1;j<3;++j) symmetric(i,j)=a(j,i);
    cv::Vec3d values;
    require(cv::eigen(symmetric,values),"Symmetric eigenvalue calculation failed");
    return {values[2],values[1],values[0]};
}
double logVolume(const YAML::Node& body) {
    Matrix a=shape(body);
    for(int i=0;i<3;++i) for(int j=0;j<3;++j)
        require(std::abs(a(i,j)-a(j,i))<=1e-12+1e-10*std::abs(a(j,i)),"Shape matrix must be symmetric");
    require(eigenvalues(a)[0]>0,"Shape matrix must be positive definite");
    // Partial-pivot LU gives log(abs(det)) without forming an overflowing det.
    double logdet=0.;
    for(int k=0;k<3;++k) {
        int pivot=k;
        for(int i=k+1;i<3;++i) if(std::abs(a(i,k))>std::abs(a(pivot,k))) pivot=i;
        if(pivot!=k) for(int j=0;j<3;++j) std::swap(a(k,j),a(pivot,j));
        require(a(k,k)!=0.,"Singular shape matrix");
        logdet+=std::log(std::abs(a(k,k)));
        for(int i=k+1;i<3;++i) {
            a(i,k)/=a(k,k);
            for(int j=k+1;j<3;++j) a(i,j)-=a(i,k)*a(k,j);
        }
    }
    return .5*logdet;
}
double quantile(std::vector<double> a,double q) {
    require(!a.empty(),"Empty quantile");
    std::sort(a.begin(),a.end());
    const double x=(a.size()-1)*q;
    const auto i=static_cast<std::size_t>(std::floor(x));
    const auto j=std::min(i+1,a.size()-1);
    const double f=x-i;
    // NumPy linear interpolation switches branches at one half.
    return f>=.5 ? a[j]-(a[j]-a[i])*(1.-f) : a[i]+(a[j]-a[i])*f;
}
double median(std::vector<double> a) {
    require(!a.empty(),"Empty median");std::sort(a.begin(),a.end());
    return a.size()%2 ? a[a.size()/2] : (a[a.size()/2-1]+a[a.size()/2])*.5;
}
YAML::Node fences(const std::vector<double>& a,bool spread=false) {
    YAML::Node n;n["count"]=a.size();
    if(a.size()<4) {n["status"]="insufficient_peers";return n;}
    double q1=quantile(a,.25),q3=quantile(a,.75);
    double tol=64*std::numeric_limits<double>::epsilon()*std::max({1.,std::abs(q1),std::abs(q3)});
    n["median"]=real(median(a));
    if(spread && q3-q1<=tol) {n["status"]="degenerate_peer_spread";return n;}
    n["status"]="available";n["lower"]=real(q1-1.5*(q3-q1));n["upper"]=real(q3+1.5*(q3-q1));n["numerical_tolerance"]=real(tol);return n;
}
std::string outside(double x,const YAML::Node& reference) {
    if(reference["status"].as<std::string>()!="available") return {};
    double tol=reference["numerical_tolerance"].as<double>();
    if(x<reference["lower"].as<double>()-tol)return "lower";
    if(x>reference["upper"].as<double>()+tol)return "upper";
    return {};
}
std::string hexDouble(double d) {
    if(d==0) d=0; // Normalize signed zero exactly as geometry_key.
    char s[96];std::snprintf(s,sizeof s,"%.13a",d);
    if(d==0)return "0x0.0p+0";
    return s;
}
YAML::Node geometryKey(const YAML::Node& body) {
    YAML::Node flat=seq();
    for(double d:vector3(body["center_xyz"]))flat.push_back(hexDouble(d));
    auto a=shape(body);for(double d:a.val)flat.push_back(hexDouble(d));
    auto result=seq();result.push_back(flat);return result;
}
YAML::Node axes(const YAML::Node& body,const std::array<double,3>& spacing) {
    Matrix a=shape(body);
    for(int i=0;i<3;++i)for(int j=0;j<3;++j)a(i,j)*=spacing[i]*spacing[j];
    auto values=eigenvalues(a);auto out=seq();
    for(double v:values) out.push_back(real(std::sqrt(v)));return out;
}
struct BodyRecord {YAML::Node option,body,parent;std::size_t index;double logv,previous;bool eligible;};
}

YAML::Node collectVolumeTriggers(const YAML::Node& parents,const YAML::Node& chosen,
                                const YAML::Node& settings,const YAML::Node& spacingNode) {
    YAML::Node result=seq();auto policy=settings["volume_sanity_review"];
    if(!present(policy))return result;
    require(policy.IsMap() && policy["schema"].as<std::string>("")=="volume_sanity_review_v1","Expected explicit volume_sanity_review_v1 policy");
    const std::set<std::string> allowed={"schema","same_frame_volume_ratio","continuation_volume_ratio","calibration_sha256"};
    for(const auto& item:policy)require(allowed.count(item.first.as<std::string>())!=0,"Unknown volume policy field");
    auto hash=policy["calibration_sha256"].as<std::string>("");
    require(hash.size()==64 && hash.find_first_not_of("0123456789abcdef")==std::string::npos,"Expected calibration SHA256");
    auto limits=[&](const char* key){auto v=policy[key];require(v.IsSequence() && v.size()==2,"Expected two volume limits");
        require(!booleanScalar(v[0]) && !booleanScalar(v[1]), "Boolean is not a numeric limit");
        double lo=number(v[0]),hi=number(v[1]);require(std::isfinite(lo)&&std::isfinite(hi)&&0<lo&&lo<1&&1<hi,"Volume limits must straddle one");return std::array<double,2>{lo,hi};};
    auto frameLimits=limits("same_frame_volume_ratio"),growthLimits=limits("continuation_volume_ratio");
    auto spacing=vector3(spacingNode);for(double s:spacing)require(std::isfinite(s)&&s>0,"Expected positive finite spacing");
    require(parents.IsSequence()&&chosen.IsSequence(),"Expected parents and chosen sequences");
    std::vector<BodyRecord> bodies;std::vector<double> logs,temporal;
    for(const auto& option:chosen) {
        auto cells=option["cells"];require(cells.IsSequence(),"Expected option cells");
        YAML::Node parent=nil();double previous=0.;
        if(cells.size() && present(option["parent_index"])) {
            int pi=option["parent_index"].as<int>();if(pi<0)pi+=static_cast<int>(parents.size());
            require(pi>=0 && static_cast<std::size_t>(pi)<parents.size(),"Parent index out of range");
            parent=parents[pi];previous=logVolume(parent);
        }
        auto kind=option["kind"].as<std::string>();
        bool eligible=present(parent)&&cells.size()==1&&option["source_indices"].size()>0&&kind!="division"&&kind!="unobserved_continuation";
        for(std::size_t i=0;i<cells.size();++i) {
            auto body=cells[i];double lv=logVolume(body);
            bodies.push_back({option,body,parent,i,lv,previous,eligible});logs.push_back(lv);
            if(eligible)temporal.push_back(lv-previous);
        }
    }
    if(bodies.empty())return result;
    double offset=*std::max_element(logs.begin(),logs.end());std::vector<double> scaled;
    for(double lv:logs)scaled.push_back(std::exp(lv-offset));
    double scaledMedian=median(scaled);require(scaledMedian>0,"Volume range exceeds supported finite median calculation");
    double medianLog=offset+std::log(scaledMedian),legacyMedian=median(logs);
    auto frameReference=fences(logs),temporalReference=fences(temporal,true);
    std::vector<YAML::Node> legacyFlags;
    for(const auto& b:bodies) {
        auto side=outside(b.logv,frameReference);
        auto temporalSide=b.eligible?outside(b.logv-b.previous,temporalReference):std::string();
        if(side.empty()&&temporalSide.empty())continue;
        YAML::Node f;f["hypothesis_id"]=b.option["hypothesis_id"];f["parent_index"]=b.option["parent_index"];f["body_center"]=b.body["center_xyz"];
        f["ratio_to_frame_median"]=real(std::exp(b.logv-legacyMedian));
        f["ratio_to_previous"]=present(b.parent)?real(std::exp(b.logv-b.previous)):nil();
        double sum=0.;for(const auto& c:b.option["cells"])sum+=std::exp(logVolume(c)-b.previous);
        f["output_group_ratio_to_previous"]=present(b.parent)?real(sum):nil();
        f["rule"]="two-sided Tukey fences of same-frame log volumes and eligible continuation log volume changes";
        f["triggers"]=seq();if(!side.empty())f["triggers"].push_back("same_frame_"+side+"_volume");
        if(!temporalSide.empty())f["triggers"].push_back("continuation_"+std::string(temporalSide=="lower"?"shrink":"growth")+"_outlier");
        f["log_volume"]=real(b.logv);f["log_lower_fence"]=frameReference["lower"]?frameReference["lower"]:nil();
        f["log_upper_fence"]=frameReference["upper"]?frameReference["upper"]:nil();
        f["frame_reference"]=frameReference;f["temporal_reference"]=temporalReference;f["temporal_eligible"]=b.eligible;
        f["temporal_exclusion_reason"]=b.eligible?nil():YAML::Node(!present(b.parent)?"birth has no previous identity":
            b.option["cells"].size()!=1||b.option["kind"].as<std::string>()=="division"?"division or multiple output bodies are not continuation growth peers":"no observed candidate support");
        f["status"]="requires_review";f["reason"]="Size and growth outliers request available image review; they do not establish abnormality, division or disappearance";
        legacyFlags.push_back(f);
    }
    for(const auto& b:bodies) {
        double ratio=std::exp(b.logv-medianLog),growth=std::exp(b.logv-b.previous);
        require(std::isfinite(ratio)&&(!present(b.parent)||std::isfinite(growth)),"Nonfinite measured volume ratio");
        std::set<std::string> triggers;auto refs=seq();
        for(const auto& f:legacyFlags) {
            if(f["hypothesis_id"].as<std::string>()==b.option["hypothesis_id"].as<std::string>()&&vector3(f["body_center"])==vector3(b.body["center_xyz"])) {
                refs.push_back(f);for(const auto& t:f["triggers"])triggers.insert(t.as<std::string>());
            }
        }
        auto trigger=[&](double v,const std::array<double,2>& bound,const std::string& name){if(v<bound[0])triggers.insert(name+"_below_calibrated_limit");if(v>bound[1])triggers.insert(name+"_above_calibrated_limit");};
        trigger(ratio,frameLimits,"frame_median_volume");if(b.eligible)trigger(growth,growthLimits,"continuation_volume");
        if(triggers.empty())continue;
        YAML::Node r;r["hypothesis_id"]=b.option["hypothesis_id"];r["body_index"]=b.index;r["parent_index"]=b.option["parent_index"];
        r["body_center"]=b.body["center_xyz"];r["body_geometry_key"]=geometryKey(b.body);r["status"]="requires_review";
        r["rule"]="Empirical median volume and continuation growth limits OR existing two-sided log-volume Tukey fences";
        r["reason"]="Size requests image and available geometry review; size alone never establishes a split, disappearance or biological category.";
        r["triggers"]=seq();for(const auto& t:triggers)r["triggers"].push_back(t);
        r["ratio_to_frame_median"]=real(ratio);r["ratio_to_previous"]=present(b.parent)?real(growth):nil();r["continuation_ratio_eligible"]=b.eligible;
        r["median_definition"]="np.median(V); even N uses arithmetic mean of central two volumes";
        r["frame_body_count"]=bodies.size();r["peer_reference_status"]=bodies.size()>=4?"available":"insufficient_peers";
        r["frame_reference_scope"]="all inferred bodies; no GT or manual class labels";r["log_frame_median_volume_without_constant"]=real(medianLog);
        auto a=axes(b.body,spacing);r["physical_semiaxes"]=a;r["physical_axis_ratio"]=real(a[2].as<double>()/a[0].as<double>());
        r["longest_axis_ratio_to_previous"]=present(b.parent)?real(a[2].as<double>()/axes(b.parent,spacing)[2].as<double>()):nil();
        r["elongation_scope"]="reported only; no calibrated axis threshold applied";r["tukey_reference_records"]=refs;result.push_back(r);
    }
    return result;
}
}
