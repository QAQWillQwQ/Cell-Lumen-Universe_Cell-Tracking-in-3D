#include "SceneTracking.hpp"
#include "PythonJson.hpp"
#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>

extern "C" {
void dpotrf_(const char*,const int*,double*,const int*,int*);
void dgesv_(const int*,const int*,double*,const int*,int*,double*,const int*,int*);
void dsyevd_(const char*,const char*,const int*,double*,const int*,double*,double*,const int*,int*,const int*,int*);
}
namespace celluniverse::tracking {
namespace {
using residual::Mat3;using residual::Vec3;using assignment::number;using assignment::real;
struct Geometry {Vec3 center;Mat3 shape,factor;};
Geometry geometry(const YAML::Node& n){
    if(!n["center_xyz"].IsSequence()||n["center_xyz"].size()!=3||!n["shape_matrix"].IsSequence()||n["shape_matrix"].size()!=3)throw std::invalid_argument("Expected a 3D center and 3 by 3 shape matrix");
    Geometry g;
    for(int i=0;i<3;++i){g.center[i]=number(n["center_xyz"][i]);if(!n["shape_matrix"][i].IsSequence()||n["shape_matrix"][i].size()!=3)throw std::invalid_argument("Expected a 3 by 3 shape matrix");for(int j=0;j<3;++j)g.shape(i,j)=number(n["shape_matrix"][i][j]);}
    if(!g.center.allFinite()||!g.shape.allFinite())throw std::invalid_argument("Ellipsoid geometry must be finite");
    const double scale=g.shape.cwiseAbs().maxCoeff();
    if(scale==0||(g.shape-g.shape.transpose()).cwiseAbs().maxCoeff()>128*std::numeric_limits<double>::epsilon()*scale)throw std::invalid_argument("Shape matrix must be symmetric");
    g.shape=((g.shape+g.shape.transpose()).eval()*.5).eval();g.factor=g.shape;
    const char lower='L';int n3=3,info=0;dpotrf_(&lower,&n3,g.factor.data(),&n3,&info);
    if(info)throw std::invalid_argument("Shape matrix must be positive definite");
    for(int i=0;i<3;++i)for(int j=i+1;j<3;++j)g.factor(i,j)=0;
    return g;
}
Eigen::MatrixXd solve(const Mat3& a,const Eigen::MatrixXd& rhs){
    Mat3 factor=a;Eigen::MatrixXd out=rhs;int n=3,k=static_cast<int>(rhs.cols()),info=0,piv[3];
    dgesv_(&n,&k,factor.data(),&n,piv,out.data(),&n,&info);
    if(info||!out.allFinite())throw std::runtime_error("Contact geometry solve failed");return out;
}
double sum3(const Vec3& v){return (v[0]+v[1])+v[2];}
double dot(const Vec3& a,const Vec3& b){return (a[0]*b[0]+a[1]*b[1])+a[2]*b[2];}
Vec3 leftMultiply(const Vec3& a,const Mat3& b){Vec3 out;for(int j=0;j<3;++j)out[j]=(a[0]*b(0,j)+a[1]*b(1,j))+a[2]*b(2,j);return out;}
YAML::Node vector(const Vec3& v){YAML::Node out(YAML::NodeType::Sequence);for(int i=0;i<3;++i)out.push_back(real(v[i]));return out;}
}
YAML::Node ellipsoidContact(const YAML::Node& left,const YAML::Node& right,double rtol,int maxIterations){
    const double eps=std::numeric_limits<double>::epsilon();
    if(!std::isfinite(rtol)||rtol<64*eps)throw std::invalid_argument("rtol must be finite and at least 64 machine epsilons");
    if(maxIterations<1)throw std::invalid_argument("max_iterations must be a positive integer");
    const auto a=geometry(left),b=geometry(right);const Vec3 delta=b.center-a.center;YAML::Node out;
    if((delta.array()==0).all()){
        for(const auto* key:{"contact_value","lower_bound","upper_bound","tolerance"})out[key]=real(0.);
        out["relation"]="intersecting";out["lambda"]=real(.5);out["iterations"]=0;
        for(const auto* key:{"normal_xyz","plane_offset","projection_gap","left_support","right_support"})out[key]=YAML::Node(YAML::NodeType::Null);
        return out;
    }
    Mat3 whitened=solve(a.factor,b.shape);whitened=solve(a.factor,whitened.transpose().eval()).transpose().eval();
    Mat3 eigenvectors=((whitened+whitened.transpose()).eval()*.5).eval();Vec3 eigenvalues;
    const char job='V',lower='L';int n=3,info=0,lwork=-1,liwork=-1,iquery=0;double query=0;
    dsyevd_(&job,&lower,&n,eigenvectors.data(),&n,eigenvalues.data(),&query,&lwork,&iquery,&liwork,&info);
    if(info)throw std::runtime_error("Contact eigenvector workspace failed");
    lwork=static_cast<int>(query);liwork=iquery;std::vector<double> work(lwork);std::vector<int> iwork(liwork);
    dsyevd_(&job,&lower,&n,eigenvectors.data(),&n,eigenvalues.data(),work.data(),&lwork,iwork.data(),&liwork,&info);
    if(info||!eigenvalues.allFinite()||eigenvalues.minCoeff()<=0)throw std::invalid_argument("Ill-conditioned shape matrices in contact calculation");
    const Vec3 solved=solve(a.factor,delta);Vec3 z2;
    for(int i=0;i<3;++i){const double x=dot(eigenvectors.col(i),solved);z2[i]=x*x;}
    const auto evaluate=[&](double t){Vec3 value,derivative;for(int i=0;i<3;++i){const double k=eigenvalues[i]-1.,den=(1.-t)+t*eigenvalues[i];value[i]=((z2[i]*t)*(1.-t))/den;derivative[i]=z2[i]*(1.-2.*t-((k*t)*t))/(den*den);}return std::pair<double,double>{sum3(value),sum3(derivative)};};
    double lo=0.,hi=1.;auto [flo,glo]=evaluate(lo);auto [fhi,ghi]=evaluate(hi);double best=0.,bestT=.5,upper=0,tolerance=0;int iteration=0;
    for(iteration=1;iteration<=maxIterations;++iteration){
        const double middle=(lo+hi)*.5;const auto [value,derivative]=evaluate(middle);
        if(value>best){best=value;bestT=middle;}
        if(derivative>=0){lo=middle;flo=value;glo=derivative;}else{hi=middle;fhi=value;ghi=derivative;}
        double crossing=(fhi-flo+glo*lo-ghi*hi)/(glo-ghi);crossing=std::max(lo,std::min(hi,crossing));
        upper=std::max(best,std::min(flo+glo*(crossing-lo),fhi+ghi*(crossing-hi)));
        tolerance=std::max(rtol,128*eps)*std::max(1.,std::abs(upper));
        if(upper-best<=tolerance)break;
    }
    if(iteration>maxIterations)throw std::runtime_error("Ellipsoid contact search did not reach numerical tolerance");
    const double lowerBound=std::max(0.,best-tolerance);upper+=tolerance;
    const std::string relation=upper<1.?"intersecting":lowerBound>1.?"separated":"contact_within_numerical_tolerance";
    Vec3 normal=solve(((1.-bestT)*a.shape+bestT*b.shape).eval(),delta);normal/=std::sqrt(dot(normal,normal));
    const double leftSupport=dot(normal,a.center)+std::sqrt(dot(leftMultiply(normal,a.shape),normal));
    const double rightSupport=dot(normal,b.center)-std::sqrt(dot(leftMultiply(normal,b.shape),normal));
    out["contact_value"]=real(best);out["lower_bound"]=real(lowerBound);out["upper_bound"]=real(upper);out["relation"]=relation;out["lambda"]=real(bestT);out["iterations"]=iteration;out["tolerance"]=real(tolerance);out["normal_xyz"]=vector(normal);out["plane_offset"]=real((leftSupport+rightSupport)*.5);out["projection_gap"]=real(rightSupport-leftSupport);out["left_support"]=real(leftSupport);out["right_support"]=real(rightSupport);
    // The Python JSON boundary rejects nonfinite derived values as well.
    (void)assignment::canonicalJson(out);return out;
}
}
