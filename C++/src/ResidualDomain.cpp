#include "ResidualDomain.hpp"
#include "SceneNumerics.hpp"
#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <limits>
#include <numeric>
#include <regex>
#include <stdexcept>

extern "C" {
void dgesv_(const int*,const int*,double*,const int*,int*,double*,const int*,int*);
void dgetrf_(const int*,const int*,double*,const int*,int*,int*);
void dsyevd_(const char*,const char*,const int*,double*,const int*,double*,double*,const int*,int*,const int*,int*);
}

namespace celluniverse::residual {
namespace {
void require(bool value,const char* message) { if(!value) throw std::invalid_argument(message); }
YAML::Node real(double x) { YAML::Node n(x); n.SetTag("tag:yaml.org,2002:float"); return n; }
YAML::Node text(const std::string& x) { YAML::Node n(x); n.SetTag("tag:yaml.org,2002:str"); return n; }
double number(const YAML::Node& n) {
    require(n.IsScalar(),"Expected numeric scalar");
    if(n.Tag()!="!" && n.Tag()!="tag:yaml.org,2002:str") {
        const auto s=n.Scalar();
        if(s=="true"||s=="True"||s=="TRUE"||s=="yes"||s=="Yes"||s=="YES"||s=="on"||s=="On"||s=="ON") return 1;
        if(s=="false"||s=="False"||s=="FALSE"||s=="no"||s=="No"||s=="NO"||s=="off"||s=="Off"||s=="OFF") return 0;
    }
    try { return n.as<double>(); }
    catch(const YAML::BadConversion&) {
        // yaml-cpp rejects valid subnormal doubles when strtod sets ERANGE.
        // Python/NumPy retain the rounded finite value, including -5e-324.
        const auto s=n.Scalar(); char* end=nullptr;
        const double value=std::strtod(s.c_str(),&end);
        require(end!=s.c_str(),"Invalid numeric scalar");
        while(*end==' '||*end=='\t'||*end=='\r'||*end=='\n'||*end=='\f'||*end=='\v') ++end;
        require(*end=='\0',"Invalid numeric scalar"); return value;
    }
}
YAML::Node metadataClone(const YAML::Node& node) {
    if(node.IsMap()) { YAML::Node out(YAML::NodeType::Map); for(const auto& entry:node) out[metadataClone(entry.first)]=metadataClone(entry.second); return out; }
    if(node.IsSequence()) { YAML::Node out(YAML::NodeType::Sequence); for(const auto& item:node) out.push_back(metadataClone(item)); return out; }
    auto out=YAML::Clone(node);
    if(node.IsScalar()&&(node.Tag()=="!"||node.Tag()=="tag:yaml.org,2002:str")) out.SetTag("tag:yaml.org,2002:str");
    return out;
}
Vec3 vector(const YAML::Node& n) {
    require(n.IsSequence()&&n.size()==3,"Expected XYZ vector");
    return {number(n[0]),number(n[1]),number(n[2])};
}
Mat3 matrix(const YAML::Node& n) {
    require(n.IsSequence()&&n.size()==3,"Expected 3 by 3 matrix"); Mat3 a;
    for(int i=0;i<3;++i) { require(n[i].IsSequence()&&n[i].size()==3,"Expected 3 by 3 matrix"); for(int j=0;j<3;++j) a(i,j)=number(n[i][j]); }
    return a;
}
void checkGeometry(const Cell& c) {
    require(c.center.allFinite()&&c.shape.allFinite(),"Nonfinite geometry");
    for(int i=0;i<3;++i) for(int j=0;j<3;++j)
        require(std::abs(c.shape(i,j)-c.shape(j,i))<=1e-8+1e-5*std::abs(c.shape(j,i)),"Shape matrix must be symmetric positive definite");
    require(scene::symmetricEigenvalues(c.shape).minCoeff()>0,"Shape matrix must be symmetric positive definite");
}
Mat3 inverse(const Mat3& input) {
    Mat3 a=input, b=Mat3::Identity(); int n=3,nrhs=3,info=0,piv[3];
    dgesv_(&n,&nrhs,a.data(),&n,piv,b.data(),&n,&info);
    if(info) throw std::runtime_error("Singular shape matrix");
    return b;
}
double determinant(const Mat3& input) {
    Mat3 a=input; int n=3,info=0,piv[3]; dgetrf_(&n,&n,a.data(),&n,piv,&info);
    if(info<0) throw std::runtime_error("Invalid determinant input");
    if(info>0) return 0;
    double sign=1,logdet=0;
    for(int i=0;i<3;++i) { if(piv[i]!=i+1) sign=-sign; if(a(i,i)<0) sign=-sign; logdet+=std::log(std::abs(a(i,i))); }
    return sign*std::exp(logdet);
}
Mat3 multiply(const Mat3& a,const Mat3& b) {
    // Three terms per result, same noncontracted operation order as the
    // contiguous NumPy matmul path for these small matrices.
    Mat3 c;
    for(int i=0;i<3;++i) for(int j=0;j<3;++j) {
        c(i,j)=a(i,0)*b(0,j)+a(i,1)*b(1,j)+a(i,2)*b(2,j);
    }
    return c;
}
double pairwise(const double* p,std::size_t n) {
    if(n<8) { double r=-0.; for(std::size_t i=0;i<n;++i) r+=p[i]; return r; }
    if(n<=128) {
        double r[8]; for(int i=0;i<8;++i) r[i]=p[i];
        std::size_t i=8; for(;i+7<n;i+=8) for(int j=0;j<8;++j) r[j]+=p[i+j];
        double s=((r[0]+r[1])+(r[2]+r[3]))+((r[4]+r[5])+(r[6]+r[7]));
        for(;i<n;++i) s+=p[i]; return s;
    }
    std::size_t h=(n/2)-(n/2)%8;
    return pairwise(p,h)+pairwise(p+h,n-h);
}
double sum(const std::vector<double>& v) { return pairwise(v.data(),v.size()); }
double percentile(const std::vector<double>& sorted,double q) {
    const double at=(sorted.size()-1)*q;
    const auto low=static_cast<std::size_t>(std::floor(at));
    const auto high=static_cast<std::size_t>(std::ceil(at));
    const double t=at-low,d=sorted[high]-sorted[low];
    return t>=.5 ? sorted[high]-d*(1-t) : sorted[low]+d*t;
}
std::size_t screenCount(const YAML::Node& node,std::size_t maximum) {
    // Match int(settings['screen_voxels']), before min(n, ...). Python
    // truncates numeric floats but does not parse float-looking strings.
    if(scene::isSceneName(node)) {
        auto s=node.as<std::string>();
        const auto first=s.find_first_not_of(" \t\r\n\f\v"),last=s.find_last_not_of(" \t\r\n\f\v");
        require(first!=std::string::npos,"Invalid integer screen voxel count"); s=s.substr(first,last-first+1);
        require(std::regex_match(s,std::regex("[+]?[0-9]+(_[0-9]+)*")),"Screen voxel string must contain an integer");
        std::size_t result=0;
        for(const auto c:s) if(c>='0'&&c<='9') { const auto digit=static_cast<std::size_t>(c-'0'); result=result>maximum/10?maximum:std::min(maximum,result*10+digit); }
        require(result>0,"Screen voxel count must convert to a positive integer"); return result;
    }
    const double value=number(node);
    require(std::isfinite(value)&&value>=1,"Screen voxel count must convert to a positive integer");
    return value>=static_cast<double>(maximum)?maximum:static_cast<std::size_t>(value);
}
}

Cell cellFromNode(const YAML::Node& n) {
    Cell c{n["cell_id"].as<std::string>(),vector(n["center_xyz"]),matrix(n["shape_matrix"]),std::make_shared<const YAML::Node>(YAML::Clone(n))};
    checkGeometry(c); return c;
}
Cells cellsFromNode(const YAML::Node& n) {
    require(n.IsSequence(),"Expected cells sequence"); Cells out; out.reserve(n.size());
    for(const auto& cell:n) out.push_back(cellFromNode(cell)); return out;
}
YAML::Node cellToNode(const Cell& c) {
    YAML::Node n=c.metadata?metadataClone(*c.metadata):YAML::Node(YAML::NodeType::Map);
    n["cell_id"]=text(c.id);
    n["center_xyz"]=YAML::Node(YAML::NodeType::Sequence);
    n["shape_matrix"]=YAML::Node(YAML::NodeType::Sequence);
    for(int i=0;i<3;++i) {
        n["center_xyz"].push_back(real(c.center[i])); YAML::Node row(YAML::NodeType::Sequence);
        for(int j=0;j<3;++j) row.push_back(real(c.shape(i,j)));
        n["shape_matrix"].push_back(row);
    }
    return n;
}
YAML::Node cellsToNode(const Cells& cells) { YAML::Node n(YAML::NodeType::Sequence); for(const auto& c:cells) n.push_back(cellToNode(c)); return n; }
Vec3 spacingFromNode(const YAML::Node& n) { const auto v=vector(n); require(v.allFinite()&&(v.array()>0).all(),"Spacing must be finite and positive"); return v; }
Mat3 physicalShape(const Cell& c,const Vec3& spacing) {
    Mat3 out; for(int i=0;i<3;++i) for(int j=0;j<3;++j) out(i,j)=(spacing[i]*c.shape(i,j))*spacing[j]; return out;
}
double cellRadius(const Cell& c,const Vec3& spacing) {
    const double r=std::pow(determinant(physicalShape(c,spacing)),1./6.);
    require(std::isfinite(r)&&r>0,"Nonfinite or zero physical cell radius"); return r;
}
Cell combine(const Cells& cells,const std::string& id) {
    require(!cells.empty(),"Cannot combine empty cells");
    std::vector<double> weights; weights.reserve(cells.size());
    for(const auto& c:cells) weights.push_back(std::sqrt(determinant(c.shape)));
    const double total=sum(weights); for(auto& w:weights) w/=total;
    Cell out{id,Vec3::Zero(),Mat3::Zero(),nullptr};
    for(std::size_t k=0;k<cells.size();++k) out.center+=weights[k]*cells[k].center;
    for(std::size_t k=0;k<cells.size();++k) { const Vec3 d=cells[k].center-out.center; out.shape+=weights[k]*(cells[k].shape+5.*(d*d.transpose())); }
    checkGeometry(out); return out;
}
Cell perturb(const Cell& source,const std::string& operation,int axis,double amount,const Vec3& spacing,timing::Recorder* recorder) {
    timing::Scope timer(recorder, timing::Stage::PerturbationGeometry);
    require(axis>=0&&axis<3,"Perturbation axis out of range");
    Cell out{source.id,source.center,source.shape,nullptr};
    Mat3 tensor=physicalShape(source,spacing),vectors=tensor; Vec3 vals;
    int n=3,info=0,lwork=-1,liwork=-1,iquery=0; double query=0;
    const char job='V',lower='L';
    dsyevd_(&job,&lower,&n,vectors.data(),&n,vals.data(),&query,&lwork,&iquery,&liwork,&info);
    if(info) throw std::runtime_error("Shape eigenvector workspace failed");
    lwork=static_cast<int>(query); liwork=iquery;
    std::vector<double> work(lwork); std::vector<int> iwork(liwork);
    dsyevd_(&job,&lower,&n,vectors.data(),&n,vals.data(),work.data(),&lwork,iwork.data(),&liwork,&info);
    if(info) throw std::runtime_error("Shape eigenvectors failed");
    if(operation=="translation") out.center[axis]+=amount/spacing[axis];
    else if(operation=="axis_scale") { vals[axis]*=std::exp(2*amount); tensor=multiply(multiply(vectors,vals.asDiagonal()),vectors.transpose()); }
    else if(operation=="rotation") {
        // scipy Rotation.from_rotvec uses a normalized quaternion and the
        // quadratic quaternion formula, including the small-angle series.
        const double angle=std::abs(amount), half=angle/2;
        const double scale=angle<=1e-3 ? .5-angle*angle/48+angle*angle*angle*angle/3840 : std::sin(half)/angle;
        Vec3 q=Vec3::Zero(); q[axis]=amount*scale; const double w=std::cos(half);
        const double x=q[0],y=q[1],z=q[2]; Mat3 r;
        r<<x*x-y*y-z*z+w*w,2*(x*y-z*w),2*(x*z+y*w),
           2*(x*y+z*w),-x*x+y*y-z*z+w*w,2*(y*z-x*w),
           2*(x*z-y*w),2*(y*z+x*w),-x*x-y*y+z*z+w*w;
        tensor=multiply(multiply(r,tensor),r.transpose());
    }
    // The Python function leaves the physical tensor unchanged for an
    // unrecognized operation. Preserve that behavior at this library API.
    for(int i=0;i<3;++i) for(int j=0;j<3;++j) out.shape(i,j)=((1./spacing[i])*tensor(i,j))*(1./spacing[j]);
    checkGeometry(out); return out;
}

struct Domain::Data {
    std::array<std::int64_t,3> lo{},hi{},volumeShape{};
    std::array<std::size_t,3> size{};
    std::vector<double> y;
    std::vector<std::size_t> ids;
    double background=0,amplitude=0,extra=0,motion=0,volume=0,minAxis=0;
    YAML::Node description;
    Data(const scene::Volume& image,const Cell& parent,const Cells& candidates,const YAML::Node& settings,const Vec3& spacing,std::size_t budget,timing::Recorder* recorder) {
        timing::Scope timer(recorder, timing::Stage::DomainInitialization);
        require(spacing.allFinite()&&(spacing.array()>0).all(),"Spacing must be finite and positive");
        // Validate the caller-owned volume before deriving or converting ROI
        // coordinates. A double representation of INT64_MAX rounds to 2^63;
        // malformed dimensions must not reach a floating-to-integer cast.
        std::size_t imageCount=1;
        for(const auto dimension:image.shapeZYX) {
            require(dimension>0&&dimension<=static_cast<std::size_t>(std::numeric_limits<std::int64_t>::max()),"Image dimension outside supported integer range");
            require(imageCount<=std::numeric_limits<std::size_t>::max()/dimension,"Image size overflow");
            imageCount*=dimension;
        }
        require(imageCount==image.values.size(),"Image length differs from dimensions");
        for(int i=0;i<3;++i) volumeShape[i]=static_cast<std::int64_t>(image.shapeZYX[2-i]);
        const double margin=number(settings["roi_extent_multiplier"]);
        require(std::isfinite(margin),"Nonfinite ROI extent");
        Vec3 low=parent.center-margin*parent.shape.diagonal().array().sqrt().matrix();
        Vec3 high=parent.center+margin*parent.shape.diagonal().array().sqrt().matrix();
        for(const auto& c:candidates) { low=low.cwiseMin(c.center-margin*c.shape.diagonal().array().sqrt().matrix()); high=high.cwiseMax(c.center+margin*c.shape.diagonal().array().sqrt().matrix()); }
        std::size_t count=1;
        for(int i=0;i<3;++i) {
            const double l=std::max(std::floor(low[i])-2,0.);
            const double h=std::min(std::ceil(high[i])+3,static_cast<double>(volumeShape[i]));
            require(std::isfinite(l)&&std::isfinite(h)&&h>l,"Empty parent ROI");
            const double integerUpperExclusive=std::ldexp(1.,63);
            require(l>=0.&&h>=0.&&l<integerUpperExclusive&&h<integerUpperExclusive,"ROI endpoint outside supported integer range");
            lo[i]=static_cast<std::int64_t>(l); hi[i]=static_cast<std::int64_t>(h); size[i]=static_cast<std::size_t>(hi[i]-lo[i]);
            require(count<=std::numeric_limits<std::size_t>::max()/size[i],"ROI size overflow"); count*=size[i];
        }
        require(count>=4,"Not enough voxels to fit a local image model");
        if(!budget||count>budget/64) throw std::length_error("Residual ROI exceeds memory budget before allocation");
        y.reserve(count);
        for(auto z=lo[2];z<hi[2];++z) for(auto yy=lo[1];yy<hi[1];++yy) for(auto x=lo[0];x<hi[0];++x) {
            const double v=image.values[(static_cast<std::size_t>(z)*image.shapeZYX[1]+yy)*image.shapeZYX[2]+x];
            require(std::isfinite(v),"Nonfinite image value in residual ROI"); y.push_back(v);
        }
        auto sorted=y; std::sort(sorted.begin(),sorted.end());
        background=count%2? sorted[count/2] : (sorted[count/2-1]+sorted[count/2])/2.;
        amplitude=std::max(percentile(sorted,.995)-background,1.);
        require(std::isfinite(background)&&std::isfinite(amplitude),"Nonfinite residual normalization");
        for(auto& v:y) { v=(v-background)/amplitude; require(std::isfinite(v),"Nonfinite normalized residual image"); }
        const auto screen=screenCount(settings["screen_voxels"],count);
        ids.reserve(screen);
        if(screen==1) ids.push_back(0);
        else { const double step=static_cast<double>(count-1)/(screen-1); for(std::size_t i=0;i<screen;++i) { const auto at=i+1==screen?count-1:static_cast<std::size_t>(i*step); if(ids.empty()||ids.back()!=at) ids.push_back(at); } }
        extra=number(settings["extra_body_penalty"]); motion=number(settings["motion_weight"]); volume=number(settings["volume_weight"]); minAxis=number(settings["minimum_axis"]);
        require(std::isfinite(extra)&&std::isfinite(motion)&&std::isfinite(volume)&&std::isfinite(minAxis),"Nonfinite residual settings");
        description["low_xyz"]=YAML::Node(YAML::NodeType::Sequence); description["high_xyz_exclusive"]=YAML::Node(YAML::NodeType::Sequence);
        for(int i=0;i<3;++i) { description["low_xyz"].push_back(lo[i]); description["high_xyz_exclusive"].push_back(hi[i]); }
        description["full_voxels"]=count; description["screen_voxels"]=ids.size();
        description["sampling"]="deterministic evenly spaced flat indices for search; every finalist exact on full ROI";
        description["background"]=real(background); description["intensity_scale"]=real(amplitude);
        description["neighbor_exclusion"]="none; no GT ownership or GT ROI";
    }
    Vec3 xyz(std::size_t at) const { return {double(lo[0]+at%size[0]),double(lo[1]+(at/size[0])%size[1]),double(lo[2]+at/(size[0]*size[1]))}; }
};
Domain::Domain(const scene::Volume& v,const Cell& p,const Cells& c,const YAML::Node& s,const Vec3& sp,std::size_t budget,timing::Recorder* recorder):Domain(std::make_shared<Data>(v,p,c,s,sp,budget,recorder),p,sp,recorder) {}
Domain::Domain(std::shared_ptr<const Data> d,const Cell& p,const Vec3& sp,timing::Recorder* recorder):spacing(sp),parent(p),description(YAML::Clone(d->description)),data_(std::move(d)),recorder_(recorder) {}

YAML::Node Domain::score(const Cells& cells,bool exact) const {
    timing::Scope timer(recorder_, exact ? timing::Stage::FullResidual : timing::Stage::SampledResidual);
    const auto& d=*data_; const auto n=exact?d.y.size():d.ids.size();
    std::vector<double> y(n); for(std::size_t i=0;i<n;++i) y[i]=d.y[exact?i:d.ids[i]];
    std::vector<unsigned char> mask(n,0);
    for(const auto& cell:cells) {
        const Mat3 inv=inverse(cell.shape);
        for(std::size_t k=0;k<n;++k) {
            const Vec3 delta=d.xyz(exact?k:d.ids[k])-cell.center; double rho=0;
            for(int i=0;i<3;++i) for(int j=0;j<3;++j) rho+=(delta[i]*inv(i,j))*delta[j];
            mask[k]|=rho<=1.;
        }
    }
    const auto inside=static_cast<std::size_t>(std::count(mask.begin(),mask.end(),1));
    const double mean=sum(y)/n;
    std::vector<double> scratch(n); for(std::size_t k=0;k<n;++k) { const double value=y[k]-mean; scratch[k]=value*value; }
    const double variance=sum(scratch)/n;
    double low=mean,high=mean;
    if(inside>0&&inside<n) {
        std::vector<double> inner,outer; inner.reserve(inside); outer.reserve(n-inside);
        for(std::size_t k=0;k<n;++k) (mask[k]?inner:outer).push_back(y[k]);
        low=sum(outer)/outer.size(); high=std::max(low,sum(inner)/inner.size()); if(high==low) low=high=mean;
    }
    std::vector<double> residual(n);
    for(std::size_t k=0;k<n;++k) { residual[k]=y[k]-(mask[k]?high:low); scratch[k]=residual[k]*residual[k]; }
    const double mse=sum(scratch)/n, normalized=mse/std::max(variance,1e-12);
    const double signedDiff=sum(residual)/n;
    for(std::size_t k=0;k<n;++k) scratch[k]=std::abs(residual[k]);
    const double absoluteDiff=sum(scratch)/n;
    const double complexity=d.extra*(cells.size()>1?cells.size()-1:0);
    double motion=0,shape=0;
    if(!cells.empty()) {
        const Cell centroid=combine(cells,"joint"); const Vec3 delta=(centroid.center-parent.center).cwiseProduct(spacing); const Mat3 inv=inverse(physicalShape(parent,spacing));
        Vec3 first;
        for(int j=0;j<3;++j) first[j]=delta[0]*inv(0,j)+delta[1]*inv(1,j)+delta[2]*inv(2,j);
        const double distance=first[0]*delta[0]+first[1]*delta[1]+first[2]*delta[2];
        motion=d.motion*distance;
        const double prevVolume=std::sqrt(determinant(parent.shape)); double newVolume=0;
        for(const auto& c:cells) newVolume+=std::sqrt(determinant(c.shape));
        const double log=std::log(newVolume/prevVolume); shape=d.volume*(log*log);
    }
    const double total=normalized+complexity+motion+shape;
    for(double value:{total,mse,normalized,variance,absoluteDiff,signedDiff,complexity,motion,shape,high,low,d.amplitude})
        require(std::isfinite(value),"Nonfinite residual score");
    YAML::Node result;
    result["residual"]=real(mse); result["normalized_residual"]=real(normalized); result["null_residual"]=real(variance);
    result["absolute_difference"]=real(absoluteDiff); result["signed_difference"]=real(signedDiff);
    result["complexity"]=real(complexity); result["motion"]=real(motion); result["shape"]=real(shape); result["total"]=real(total);
    result["foreground_level"]=real(high); result["background_level"]=real(low); result["intensity_scale"]=real(d.amplitude);
    result["occupied_voxels"]=inside; result["evaluated_voxels"]=n; result["exact_full_roi"]=exact;
    return result;
}
bool Domain::valid(const Cells& cells) const {
    timing::Scope timer(recorder_, timing::Stage::GeometryValidation);
    const auto& d=*data_;
    for(const auto& c:cells) {
        const Vec3 extent=c.shape.diagonal().array().sqrt().matrix();
        for(int i=0;i<3;++i) {
            if(c.center[i]<0||c.center[i]>=d.volumeShape[i]) return false;
            if(c.center[i]-extent[i]<d.lo[i]-1||c.center[i]+extent[i]>d.hi[i]+1) return false;
        }
        if(scene::symmetricEigenvalues(physicalShape(c,spacing)).minCoeff()<d.minAxis*d.minAxis) return false;
    }
    return true;
}
}
