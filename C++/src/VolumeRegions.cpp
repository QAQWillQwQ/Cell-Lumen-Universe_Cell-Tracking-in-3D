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

/*
Files: *
Copyright: 2009-2022 the scikit-image team
License: BSD-3-Clause

Files: doc/source/themes/scikit-image/layout.html
Copyright: 2007-2010 the Sphinx team
License: BSD-3-Clause

Files: skimage/feature/_canny.py
       skimage/filters/edges.py
       skimage/filters/_rank_order.py
       skimage/morphology/_skeletonize.py
       skimage/morphology/tests/test_watershed.py
       skimage/morphology/watershed.py
       skimage/segmentation/heap_general.pxi
       skimage/segmentation/heap_watershed.pxi
       skimage/segmentation/_watershed.py
       skimage/segmentation/_watershed_cy.pyx
Copyright: 2003-2009 Massachusetts Institute of Technology
           2009-2011 Broad Institute
           2003 Lee Kamentsky
           2003-2005 Peter J. Verveer
License: BSD-3-Clause

Files: skimage/filters/thresholding.py
       skimage/graph/_mcp.pyx
       skimage/graph/heap.pyx
Copyright: 2009-2015 Board of Regents of the University of
           Wisconsin-Madison, Broad Institute of MIT and Harvard,
           and Max Planck Institute of Molecular Cell Biology and
           Genetics
           2009 Zachary Pincus
           2009 Almar Klein
License: BSD-2-Clause

File: skimage/morphology/grayreconstruct.py
      skimage/morphology/tests/test_reconstruction.py
Copyright: 2003-2009 Massachusetts Institute of Technology
           2009-2011 Broad Institute
           2003 Lee Kamentsky
License: BSD-3-Clause

File: skimage/morphology/_grayreconstruct.pyx
Copyright: 2003-2009 Massachusetts Institute of Technology
           2009-2011 Broad Institute
           2003 Lee Kamentsky
           2022 Gregory Lee (added a 64-bit integer variant for large images)
License: BSD-3-Clause

File: skimage/segmentation/_expand_labels.py
Copyright: 2020 Broad Institute
           2020 CellProfiler team
License: BSD-3-Clause

File: skimage/exposure/_adapthist.py
Copyright: 1994 Karel Zuiderveld
License: BSD-3-Clause

Function: skimage/morphology/_skeletonize_cy.pyx:_skeletonize_loop
Copyright: 2003-2009 Massachusetts Institute of Technology
           2009-2011 Broad Institute
           2003 Lee Kamentsky
License: BSD-3-Clause

Function: skimage/_shared/version_requirements.py:_check_version
Copyright: 2013 The IPython Development Team
License: BSD-3-Clause

Function: skimage/_shared/version_requirements.py:is_installed
Copyright: 2009-2011 Pierre Raybaut
License: MIT

File: skimage/feature/_fisher_vector.py
Copyright: 2014 2014 Dan Oneata
License: MIT

File: skimage/_vendored/numpy_lookfor.py
Copyright: 2005-2023, NumPy Developers
License: BSD-3-Clause


License: BSD-2-Clause

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions
are met:
1. Redistributions of source code must retain the above copyright
   notice, this list of conditions and the following disclaimer.
2. Redistributions in binary form must reproduce the above copyright
   notice, this list of conditions and the following disclaimer in the
   documentation and/or other materials provided with the distribution.
.
THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
``AS IS'' AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR
A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE HOLDERS OR
CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL,
EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO,
PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR
PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF
LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING
NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

License: BSD-3-Clause

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions
are met:
1. Redistributions of source code must retain the above copyright
   notice, this list of conditions and the following disclaimer.
2. Redistributions in binary form must reproduce the above copyright
   notice, this list of conditions and the following disclaimer in the
   documentation and/or other materials provided with the distribution.
3. Neither the name of the University nor the names of its contributors
   may be used to endorse or promote products derived from this software
   without specific prior written permission.
.
THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
``AS IS'' AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR
A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE HOLDERS OR
CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL,
EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO,
PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR
PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF
LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING
NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

License: MIT

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
*/
// Gaussian arithmetic follows SciPy 1.13.1. Plateau/heap semantics follow
// scikit-image 0.23.2. Copyright notices retained below and in LICENSE.txt.
#include "VolumeRegions.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <limits>
#include <map>
#include <stdexcept>
#include <utility>
#include <vector>
namespace celluniverse::tracking {
namespace {
using Shape=std::array<std::size_t,3>;
void require(bool valid,const char* message){if(!valid)throw std::invalid_argument(message);}
std::size_t checked(std::size_t a,std::size_t b){if(b&&a>std::numeric_limits<std::size_t>::max()/b)throw std::invalid_argument("Region image shape overflows");return a*b;}
void budget(std::size_t amount,std::size_t maximum){if(amount>maximum)throw std::length_error("Region proposals exceed memory budget");}
Shape coord(std::size_t at,const Shape& s){return {at/(s[1]*s[2]),(at/s[2])%s[1],at%s[2]};}
std::size_t flat(const Shape& p,const Shape& s){return (p[0]*s[1]+p[1])*s[2]+p[2];}
std::size_t reflect(std::int64_t p,std::size_t n){const auto period=std::int64_t(2*n);p%=period;if(p<0)p+=period;if(p>=std::int64_t(n))p=period-1-p;return std::size_t(p);}
double pairwise(const double* data,std::size_t n){
    if(n<8){double sum=-0.;for(std::size_t i=0;i<n;++i)sum+=data[i];return sum;}
    if(n<=128){double r[8];for(int k=0;k<8;++k)r[k]=data[k];std::size_t i=8;for(;i+7<n;i+=8)for(int k=0;k<8;++k)r[k]+=data[i+k];double sum=((r[0]+r[1])+(r[2]+r[3]))+((r[4]+r[5])+(r[6]+r[7]));for(;i<n;++i)sum+=data[i];return sum;}
    const auto half=(n/2)-(n/2)%8;return pairwise(data,half)+pairwise(data+half,n-half);
}
void gaussian(std::vector<float>& input,const Shape& shape,double physicalSigma,const Eigen::Vector3d& spacing,std::size_t maximum){
    std::vector<float> output(input.size());
    for(int axis=0;axis<3;++axis){
        const double sigma=physicalSigma/spacing[2-axis];
        if(sigma<=1e-15)continue;
        const double radiusValue=4.*sigma+.5;
        const auto kernelLimit=(maximum-checked(input.size(),8))/sizeof(double);
        if(!std::isfinite(radiusValue)||kernelLimit<3||radiusValue>double((kernelLimit-1)/2))throw std::length_error("Region Gaussian kernel exceeds memory budget");
        const auto radius=static_cast<std::int64_t>(radiusValue);
        std::vector<double> weights(std::size_t(2*radius+1));const double factor=-.5/(sigma*sigma);
        for(std::int64_t d=-radius;d<=radius;++d)weights[std::size_t(d+radius)]=std::exp(factor*(double(d)*double(d)));
        const double total=pairwise(weights.data(),weights.size());for(auto& w:weights)w/=total;
        for(std::size_t i=0;i<input.size();++i){const auto p=coord(i,shape);double value=double(input[i])*weights[std::size_t(radius)];
            for(std::int64_t d=-radius;d<0;++d){auto a=p,b=p;a[axis]=reflect(std::int64_t(p[axis])+d,shape[axis]);b[axis]=reflect(std::int64_t(p[axis])-d,shape[axis]);
                // ndimage copies each input line to double, accumulates there,
                // then rounds every axis result to the float32 output array.
                value=std::fma(double(input[flat(a,shape)])+double(input[flat(b,shape)]),weights[std::size_t(radius+d)],value);
            }
            output[i]=static_cast<float>(value);require(std::isfinite(output[i]),"Region Gaussian produced nonfinite voxels");
        }
        input.swap(output);
    }
}
struct Offset{int z,y,x;};
std::vector<Offset> neighbors(){std::vector<Offset> out;for(int z=-1;z<=1;++z)for(int y=-1;y<=1;++y)for(int x=-1;x<=1;++x)if(z||y||x)out.push_back({z,y,x});std::stable_sort(out.begin(),out.end(),[](auto a,auto b){return a.z*a.z+a.y*a.y+a.x*a.x<b.z*b.z+b.y*b.y+b.x*b.x;});return out;}
bool neighbor(const Shape& p,const Shape& s,const Offset& d,std::size_t& at){
    const auto z=std::int64_t(p[0])+d.z,y=std::int64_t(p[1])+d.y,x=std::int64_t(p[2])+d.x;
    if(z<0||y<0||x<0||z>=std::int64_t(s[0])||y>=std::int64_t(s[1])||x>=std::int64_t(s[2]))return false;
    at=flat({std::size_t(z),std::size_t(y),std::size_t(x)},s);return true;
}
struct Item{double value;std::int32_t age;std::size_t index;};
bool smaller(const Item& a,const Item& b){return a.value!=b.value?a.value<b.value:a.age<b.age;}
// This heap keeps scikit-image's strict comparisons and root/last swaps.
// Markers all have age zero: changing tie behavior changes basin boundaries.
void push(std::vector<Item>& heap,Item value){auto child=heap.size();heap.push_back(value);while(child){const auto parent=(child+1)/2-1;if(!smaller(heap[child],heap[parent]))break;std::swap(heap[child],heap[parent]);child=parent;}}
Item pop(std::vector<Item>& heap){const auto first=heap.front();std::swap(heap.front(),heap.back());heap.pop_back();std::size_t i=0;while(true){const auto left=i*2+1,right=left+1;auto smallest=i;if(left>=heap.size())break;if(smaller(heap[left],heap[i]))smallest=left;if(right<heap.size()&&smaller(heap[right],heap[smallest]))smallest=right;if(smallest==i)break;std::swap(heap[i],heap[smallest]);i=smallest;}return first;}
double quantile10(std::vector<float> sorted){
    std::sort(sorted.begin(),sorted.end());const double at=(sorted.size()-1)*.1;const auto lower=std::size_t(std::floor(at)),upper=std::size_t(std::ceil(at));const double fraction=at-lower;
    // NumPy subtracts float32 endpoints before promoting interpolation.
    const float difference=sorted[upper]-sorted[lower];
    return fraction>=.5?double(sorted[upper])-double(difference)*(1.-fraction):double(sorted[lower])+double(difference)*fraction;
}
struct Edge{double saddle=-std::numeric_limits<double>::infinity(),area=0.,weighted=0.;};
}
RegionResult regions(const scene::Volume& raw,double sigma,const Eigen::Vector3d& spacing,std::size_t maximum){
    require(std::isfinite(sigma)&&sigma>=0,"Smoothing sigma must be finite and nonnegative");
    require(spacing.allFinite()&&(spacing.array()>0).all(),"Spacing must contain three finite positive XYZ values");
    std::size_t n=1;for(auto d:raw.shapeZYX){require(d>0&&d<std::size_t(std::numeric_limits<std::int64_t>::max()/2),"Regions require nonempty 3D dimensions within integer range");n=checked(n,d);}
    require(n==raw.values.size(),"Region image length differs from shape");
    require(n<std::size_t(std::numeric_limits<std::int32_t>::max()-1),"Region watershed age exceeds int32 range");
    // Conservatively covers two float buffers, labels, plateau queue/flags,
    // complete heap, and sorted quantile copy. Input storage belongs to caller.
    const auto fixed=checked(n,64);budget(fixed,maximum);
    RegionResult result;result.shapeZYX=raw.shapeZYX;result.labels.assign(n,0);
    std::vector<float> signal(n);for(std::size_t i=0;i<n;++i){signal[i]=static_cast<float>(raw.values[i]);require(std::isfinite(signal[i]),"Region image must contain finite float32 voxels");}
    gaussian(signal,raw.shapeZYX,sigma,spacing,maximum);
    const auto offsets=neighbors();std::vector<unsigned char> visited(n,0);std::vector<std::size_t> queue;queue.reserve(n);
    std::vector<std::size_t> peaks;const auto minimum=*std::min_element(signal.begin(),signal.end());
    for(std::size_t i=0;i<n;++i){if(visited[i])continue;visited[i]=1;queue.clear();queue.push_back(i);const float height=signal[i];bool maximumPlateau=height>minimum;
        for(std::size_t head=0;head<queue.size();++head){const auto p=coord(queue[head],raw.shapeZYX);for(const auto& d:offsets){std::size_t at;if(!neighbor(p,raw.shapeZYX,d,at))continue;if(signal[at]>height)maximumPlateau=false;if(signal[at]==height&&!visited[at]){visited[at]=1;queue.push_back(at);}}}
        if(maximumPlateau){peaks.push_back(i);budget(fixed+checked(peaks.size(),1024),maximum);const auto marker=static_cast<std::int32_t>(peaks.size());for(auto at:queue)result.labels[at]=marker;}
    }
    result.graph=YAML::Node(YAML::NodeType::Map);result.graph["regions"]=YAML::Node(YAML::NodeType::Sequence);result.graph["edges"]=YAML::Node(YAML::NodeType::Sequence);
    if(peaks.empty()){result.graph["note"]="No regional maximum in constant image";return result;}
    std::vector<unsigned char>().swap(visited);std::vector<std::size_t>().swap(queue);
    std::vector<Item> heap;heap.reserve(n);
    for(std::size_t i=0;i<n;++i)if(result.labels[i])push(heap,Item{-double(signal[i]),0,i});
    std::int32_t age=1;
    while(!heap.empty()){const auto item=pop(heap);const auto p=coord(item.index,raw.shapeZYX);for(const auto& d:offsets){std::size_t at;if(!neighbor(p,raw.shapeZYX,d,at)||result.labels[at])continue;++age;result.labels[at]=result.labels[item.index];push(heap,Item{-double(signal[at]),age,at});}}
    std::vector<Item>().swap(heap);
    const auto count=peaks.size();std::vector<std::size_t> volumes(count+1,0);std::vector<unsigned char> border(count+1,0);
    for(std::size_t i=0;i<n;++i){const auto label=result.labels[i];require(label>0&&std::size_t(label)<=count,"Incomplete region watershed");++volumes[label];const auto p=coord(i,raw.shapeZYX);for(int axis=0;axis<3;++axis)if(p[axis]==0||p[axis]+1==raw.shapeZYX[axis])border[label]=1;}
    std::vector<double> intensities(count+1,0.);
    for(std::size_t j=0;j<count;++j){const auto p=coord(peaks[j],raw.shapeZYX);bool peakBorder=false;for(int axis=0;axis<3;++axis)peakBorder=peakBorder||p[axis]==0||p[axis]+1==raw.shapeZYX[axis];YAML::Node node;node["id"]=j+1;for(int axis=2;axis>=0;--axis)node["peak_local_xyz"].push_back(p[axis]);node["intensity"]=double(signal[peaks[j]]);node["basin_voxels"]=volumes[j+1];node["basin_touches_roi_boundary"]=bool(border[j+1]);node["peak_on_roi_boundary"]=peakBorder;result.graph["regions"].push_back(node);intensities[j+1]=signal[peaks[j]];}
    std::map<std::pair<std::int32_t,std::int32_t>,Edge> edges;
    for(int axis=0;axis<3;++axis){double area=1.;for(int a=0;a<3;++a)if(a!=axis)area*=spacing[2-a];require(std::isfinite(area)&&area>0,"Invalid region interface face area");
        for(std::size_t i=0;i<n;++i){auto p=coord(i,raw.shapeZYX);if(p[axis]+1==raw.shapeZYX[axis])continue;++p[axis];const auto other=flat(p,raw.shapeZYX);if(result.labels[i]==result.labels[other])continue;const auto pair=std::minmax(result.labels[i],result.labels[other]);auto found=edges.find(pair);if(found==edges.end()){budget(fixed+checked(peaks.size(),1024)+checked(edges.size()+1,1024),maximum);found=edges.emplace(pair,Edge{}).first;}auto& edge=found->second;const double height=std::min(signal[i],signal[other]);edge.saddle=std::max(edge.saddle,height);edge.area+=area;edge.weighted+=height*area;}
    }
    const double background=quantile10(signal);result.graph["background"]=background;
    for(const auto& entry:edges){const auto& e=entry.second;const auto left=entry.first.first,right=entry.first.second;const double weak=std::min(intensities[left],intensities[right]),denominator=weak-background;YAML::Node edge;edge["left"]=left;edge["right"]=right;edge["saddle"]=e.saddle;edge["interface_area"]=e.area;edge["interface_mean_intensity"]=e.weighted/std::max(e.area,1e-30);if(denominator>0)edge["normalized_saddle_drop"]=(weak-e.saddle)/denominator;else edge["normalized_saddle_drop"]=YAML::Node(YAML::NodeType::Null);result.graph["edges"].push_back(edge);}
    result.graph["note"]="All peaks retained. Region count is not cell count. Saddle is for this adjacent pair, not all paths through other basins.";return result;
}
}
