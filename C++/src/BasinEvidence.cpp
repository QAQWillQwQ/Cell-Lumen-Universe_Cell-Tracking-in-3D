/* Copyright (C) 2003-2005 Peter J. Verveer
 *
 * Redistribution and use in source and binary forms, with or without
 * modification, are permitted provided that the following conditions
 * are met:
 *
 * 1. Redistributions of source code must retain the above copyright
 *    notice, this list of conditions and the following disclaimer.
 *
 * 2. Redistributions in binary form must reproduce the above
 *    copyright notice, this list of conditions and the following
 *    disclaimer in the documentation and/or other materials provided
 *    with the distribution.
 *
 * 3. The name of the author may not be used to endorse or promote
 *    products derived from this software without specific prior
 *    written permission.
 *
 * THIS SOFTWARE IS PROVIDED BY THE AUTHOR ``AS IS'' AND ANY EXPRESS
 * OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED
 * WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
 * ARE DISCLAIMED. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR ANY
 * DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
 * DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE
 * GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
 * INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY,
 * WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING
 * NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
 * SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
 */
// Gaussian operation order follows SciPy 1.13.1 ndimage. Other basin logic
// follows CellUniverse hayes_joint.physical_evidence, without changing thresholds.
#include "BasinEvidence.hpp"
#include <Eigen/Core>
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <limits>
#include <stdexcept>
#include <vector>

extern "C" void dgetrf_(const int*,const int*,double*,const int*,int*,int*);
namespace celluniverse::history {
namespace {
using Vec = std::array<double,3>;
using Shape = std::array<std::size_t,3>;
constexpr std::size_t budget = 512ULL*1024*1024;
void require(bool ok,const char* reason) { if(!ok) throw std::invalid_argument(reason); }
double number(const YAML::Node& v) {
    require(v.IsScalar() && !scene::isSceneName(v),"Basin geometry must be numeric");
    const auto s=v.Scalar();
    if(s=="true"||s=="True"||s=="TRUE"||s=="yes"||s=="Yes"||s=="YES"||s=="on"||s=="On"||s=="ON")return 1.;
    if(s=="false"||s=="False"||s=="FALSE"||s=="no"||s=="No"||s=="NO"||s=="off"||s=="Off"||s=="OFF")return 0.;
    double d;
    try {d=v.as<double>();}
    catch(const YAML::BadConversion&) {
        char* end=nullptr;d=std::strtod(s.c_str(),&end);
        require(end==s.c_str()+s.size(),"Invalid basin numeric scalar");
    }
    require(std::isfinite(d),"Nonfinite basin geometry");return d;
}
double determinant(Eigen::Matrix3d matrix) {
    int n=3,info=0,piv[3]; dgetrf_(&n,&n,matrix.data(),&n,piv,&info);
    if(info<0) throw std::runtime_error("Invalid basin determinant input");
    if(info>0) return 0.;
    double sign=1.,logdet=0.;
    for(int i=0;i<3;++i) {
        if(piv[i]!=i+1)sign=-sign;
        if(matrix(i,i)<0)sign=-sign;
        logdet+=std::log(std::abs(matrix(i,i)));
    }
    return sign*std::exp(logdet);
}
double pairwise(const double* a,std::size_t n) {
    if(n<8){double result=-0.;for(std::size_t i=0;i<n;++i)result+=a[i];return result;}
    if(n<=128){
        double r[8];for(int i=0;i<8;++i)r[i]=a[i];
        std::size_t i=8;
        for(;i+7<n;i+=8)for(int j=0;j<8;++j)r[j]+=a[i+j];
        double result=((r[0]+r[1])+(r[2]+r[3]))+((r[4]+r[5])+(r[6]+r[7]));
        for(;i<n;++i)result+=a[i];return result;
    }
    const auto half=(n/2)-(n/2)%8;
    return pairwise(a,half)+pairwise(a+half,n-half);
}
double quantile(const std::vector<double>& sorted,double q) {
    const double t=(sorted.size()-1)*q;
    const auto lo=static_cast<std::size_t>(std::floor(t));
    const auto hi=static_cast<std::size_t>(std::ceil(t));
    const double weight=t-lo,diff=sorted[hi]-sorted[lo];
    return weight>=.5?sorted[hi]-diff*(1.-weight):sorted[lo]+diff*weight;
}
double median(std::vector<double> a) {
    std::sort(a.begin(),a.end()); const auto n=a.size();
    return n%2?a[n/2]:(a[n/2-1]+a[n/2])/2.;
}
std::size_t flat(const Shape& p,const Shape& shape) {
    return (p[0]*shape[1]+p[1])*shape[2]+p[2];
}
Shape coord(std::size_t i,const Shape& s) {
    return {i/(s[1]*s[2]),(i/s[2])%s[1],i%s[2]};
}
std::size_t reflected(std::int64_t p,std::size_t n) {
    const auto cycle=static_cast<std::int64_t>(2*n);
    p%=cycle;if(p<0)p+=cycle;
    if(p>=static_cast<std::int64_t>(n))p=cycle-1-p;
    return static_cast<std::size_t>(p);
}
double evenRound(double x) {
    const double lo=std::floor(x),delta=x-lo;
    if(delta<.5)return lo;if(delta>.5)return lo+1.;
    return std::fmod(lo,2.)==0.?lo:lo+1.;
}
void gaussian(std::vector<double>& input,const Shape& shape,const Vec& sigmaZYX) {
    std::vector<double> output(input.size());
    for(int axis=0;axis<3;++axis) {
        const double sigma=sigmaZYX[axis];
        if(sigma<=1e-15)continue;
        const double radiusValue=4.*sigma+.5;
        const auto kernelBudget=(budget-input.size()*sizeof(double)*2)/sizeof(double);
        if(!std::isfinite(radiusValue)||radiusValue>double(kernelBudget/2-1))
            throw std::length_error("Basin Gaussian kernel exceeds memory budget");
        const auto radius=static_cast<std::int64_t>(radiusValue);
        std::vector<double> weights(static_cast<std::size_t>(2*radius+1));
        const double factor=-.5/(sigma*sigma);
        for(std::int64_t x=-radius;x<=radius;++x)
            weights[static_cast<std::size_t>(x+radius)]=std::exp(factor*double(x*x));
        const double total=pairwise(weights.data(),weights.size());
        for(double& w:weights)w/=total;
        // SciPy 1.13.1 NI_Correlate1D symmetric branch: center first, then
        // paired samples from the farthest radius toward the center.
        for(std::size_t i=0;i<input.size();++i) {
            const auto p=coord(i,shape);
            double v=input[i]*weights[static_cast<std::size_t>(radius)];
            for(std::int64_t d=-radius;d<0;++d) {
                auto a=p,b=p;
                a[axis]=reflected(static_cast<std::int64_t>(p[axis])+d,shape[axis]);
                b[axis]=reflected(static_cast<std::int64_t>(p[axis])-d,shape[axis]);
                // The installed SciPy ARM64 correlate loop contracts this
                // multiply-add. Explicit fma preserves that single rounding
                // without enabling contraction in other algorithm formulas.
                v=std::fma(input[flat(a,shape)]+input[flat(b,shape)],
                           weights[static_cast<std::size_t>(radius+d)],v);
            }
            require(std::isfinite(v),"Nonfinite Gaussian basin voxel");output[i]=v;
        }
        input.swap(output);
    }
}
std::size_t peakAt(const std::vector<double>& image,const Shape& shape,Shape p) {
    while(true) {
        Shape start{},stop{};
        for(int j=0;j<3;++j){start[j]=p[j]?p[j]-1:0;stop[j]=std::min(shape[j],p[j]+2);}
        auto best=flat(start,shape);
        // Strict > preserves the first C-order voxel chosen by np.argmax.
        for(std::size_t z=start[0];z<stop[0];++z)
            for(std::size_t y=start[1];y<stop[1];++y)
                for(std::size_t x=start[2];x<stop[2];++x) {
                    const auto at=flat({z,y,x},shape);
                    if(image[at]>image[best])best=at;
                }
        if(image[best]<=image[flat(p,shape)])return flat(p,shape);
        p=coord(best,shape);
    }
}
bool connected(const std::vector<double>& image,const Shape& shape,
               const std::vector<std::size_t>& peaks,double level,
               std::vector<unsigned char>& seen,std::vector<std::size_t>& queue) {
    std::fill(seen.begin(),seen.end(),0);queue.clear();
    queue.push_back(peaks[0]);seen[peaks[0]]=1;
    for(std::size_t head=0;head<queue.size();++head) {
        const auto p=coord(queue[head],shape);
        for(int dz=-1;dz<=1;++dz)for(int dy=-1;dy<=1;++dy)for(int dx=-1;dx<=1;++dx) {
            const std::int64_t z=static_cast<std::int64_t>(p[0])+dz;
            const std::int64_t y=static_cast<std::int64_t>(p[1])+dy;
            const std::int64_t x=static_cast<std::int64_t>(p[2])+dx;
            if(z<0||y<0||x<0||z>=static_cast<std::int64_t>(shape[0])||
               y>=static_cast<std::int64_t>(shape[1])||x>=static_cast<std::int64_t>(shape[2]))continue;
            const auto at=flat({static_cast<std::size_t>(z),static_cast<std::size_t>(y),static_cast<std::size_t>(x)},shape);
            if(!seen[at]&&image[at]>=level){seen[at]=1;queue.push_back(at);}
        }
    }
    return std::all_of(peaks.begin(),peaks.end(),[&](std::size_t p){return seen[p]!=0;});
}
}
double basinSeparation(const scene::Volume& image,const YAML::Node& cells,const YAML::Node& spacing) {
    require(cells.IsSequence()&&cells.size()>0,"Basin needs at least one cell");
    require(spacing.IsSequence()&&spacing.size()==3,"Basin spacing must have three entries");
    std::size_t expected=1;
    for(auto n:image.shapeZYX) {
        require(n>0&&n<=static_cast<std::size_t>(std::numeric_limits<std::int64_t>::max()/2),"Invalid basin image shape");
        require(expected<=std::numeric_limits<std::size_t>::max()/n,"Basin image shape overflow");expected*=n;
    }
    require(expected==image.values.size(),"Basin image shape does not match values");
    Vec physical{};
    for(int j=0;j<3;++j){physical[j]=number(spacing[j]);require(physical[j]>0,"Basin spacing must be positive");}
    const double product=(physical[0]*physical[1])*physical[2];
    const double square=product*product;
    require(std::isfinite(square)&&square>0,"Invalid basin physical spacing product");
    Vec lo{INFINITY,INFINITY,INFINITY},hi{-INFINITY,-INFINITY,-INFINITY};
    std::vector<Vec> centers;std::vector<double> radii;
    for(const auto& cell:cells) {
        const auto c=cell["center_xyz"],q=cell["shape_matrix"];
        require(c.IsSequence()&&c.size()==3&&q.IsSequence()&&q.size()==3,"Invalid basin cell geometry");
        Vec center{};Eigen::Matrix3d matrix;
        for(int j=0;j<3;++j) {
            center[j]=number(c[j]);require(q[j].IsSequence()&&q[j].size()==3,"Invalid basin matrix");
            for(int k=0;k<3;++k)matrix(j,k)=number(q[j][k]);
        }
        for(int j=0;j<3;++j) {
            require(matrix(j,j)>0,"Basin shape diagonal must be positive");
            const double width=std::sqrt(matrix(j,j));
            lo[j]=std::min(lo[j],center[j]-2.*width);
            hi[j]=std::max(hi[j],center[j]+2.*width);
        }
        const double det=determinant(matrix);
        require(det>0&&std::isfinite(det),"Basin shape determinant must be positive");
        const double r=std::pow(det*square,1./6.);
        require(r>0&&std::isfinite(r),"Invalid basin smoothing radius");
        centers.push_back(center);radii.push_back(r);
    }
    Shape lowerXYZ{},upperXYZ{},shape{};
    for(int j=0;j<3;++j) {
        const double lower=std::max(std::floor(lo[j]),0.);
        const double upper=std::min(std::ceil(hi[j])+1.,double(image.shapeZYX[2-j]));
        require(std::isfinite(lower)&&std::isfinite(upper)&&upper>lower,"Basin ROI is outside image");
        lowerXYZ[j]=static_cast<std::size_t>(lower);upperXYZ[j]=static_cast<std::size_t>(upper);
        shape[2-j]=upperXYZ[j]-lowerXYZ[j];
    }
    std::size_t count=1;
    for(auto n:shape) {
        if(count>budget/40/n)throw std::length_error("Basin ROI exceeds memory budget");
        count*=n;
    }
    std::vector<double> smooth; smooth.reserve(count);
    for(auto z=lowerXYZ[2];z<upperXYZ[2];++z)
        for(auto y=lowerXYZ[1];y<upperXYZ[1];++y)
            for(auto x=lowerXYZ[0];x<upperXYZ[0];++x) {
                const double value=image.values[flat({z,y,x},image.shapeZYX)];
                require(std::isfinite(value),"Nonfinite basin ROI voxel");smooth.push_back(value);
            }
    const double radius=median(radii);Vec sigma{};
    for(int j=0;j<3;++j)sigma[2-j]=radius/(std::sqrt(5.)*physical[j]);
    gaussian(smooth,shape,sigma);
    std::vector<std::size_t> peaks;
    for(const auto& c:centers) {
        Shape p{};
        for(int j=0;j<3;++j) {
            const double at=std::clamp(evenRound(c[j]-double(lowerXYZ[j])),0.,double(shape[2-j]-1));
            p[2-j]=static_cast<std::size_t>(at);
        }
        peaks.push_back(peakAt(smooth,shape,p));
    }
    double minimum=INFINITY;for(auto p:peaks)minimum=std::min(minimum,smooth[p]);
    auto sorted=smooth;std::sort(sorted.begin(),sorted.end());
    const double background=quantile(sorted,.2);
    sorted.erase(std::upper_bound(sorted.begin(),sorted.end(),minimum),sorted.end());
    sorted.erase(std::unique(sorted.begin(),sorted.end()),sorted.end());
    require(!sorted.empty(),"Basin has no connectivity level");
    std::size_t low=0,high=sorted.size();
    std::vector<unsigned char> seen(count);std::vector<std::size_t> queue;queue.reserve(count);
    while(low+1<high) {
        const auto mid=(low+high)/2;
        if(connected(smooth,shape,peaks,sorted[mid],seen,queue))low=mid;else high=mid;
    }
    return std::clamp((minimum-sorted[low])/std::max(minimum-background,std::numeric_limits<double>::epsilon()),0.,1.);
}
}

