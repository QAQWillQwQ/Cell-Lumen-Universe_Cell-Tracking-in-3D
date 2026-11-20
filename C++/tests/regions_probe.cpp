#include "VolumeRegions.hpp"
#include <fstream>
#include <iostream>
#include <filesystem>
#include <limits>
int main(int argc,char** argv){
    try{
        if(argc!=2)throw std::invalid_argument("Provide one region fixture YAML");
        const auto request=YAML::LoadFile(argv[1]);celluniverse::scene::Volume image;std::size_t n=1;
        const auto shape=request["shape_zyx"];if(!shape.IsSequence()||shape.size()!=3)throw std::invalid_argument("Expected ZYX shape");
        for(int axis=0;axis<3;++axis){const auto d=shape[axis].as<std::int64_t>();if(d<=0||std::size_t(d)>std::numeric_limits<std::size_t>::max()/n)throw std::invalid_argument("Invalid shape");image.shapeZYX[axis]=std::size_t(d);n*=std::size_t(d);}
        const auto file=request["raw_f64"].as<std::string>();if(n>64ULL*1024*1024||std::filesystem::file_size(file)!=n*sizeof(double))throw std::invalid_argument("Fixture size mismatch");image.values.resize(n);std::ifstream in(file,std::ios::binary);if(!in.read(reinterpret_cast<char*>(image.values.data()),n*sizeof(double)))throw std::runtime_error("Incomplete raw fixture");
        Eigen::Vector3d spacing;for(int axis=0;axis<3;++axis)spacing[axis]=request["spacing"][axis].as<double>();
        const auto result=celluniverse::tracking::regions(image,request["sigma"].as<double>(),spacing,request["memory_budget_bytes"].as<std::size_t>(512ULL*1024*1024));
        YAML::Node output;output["status"]="complete";output["graph"]=result.graph;for(auto value:result.labels)output["labels"].push_back(value);
        YAML::Emitter emitter;emitter.SetDoublePrecision(17);emitter<<output;if(!emitter.good())throw std::runtime_error("Could not serialize regions");std::cout<<emitter.c_str()<<'\n';std::cout.flush();if(!std::cout)throw std::runtime_error("Could not write complete region report");return 0;
    }catch(const std::length_error& error){std::cerr<<"resource_limit: "<<error.what()<<'\n';return 1;}
    catch(const std::bad_alloc&){std::cerr<<"resource_limit: allocation failed\n";return 1;}
    catch(const std::exception& error){std::cerr<<"invalid_input: "<<error.what()<<'\n';return 1;}
}
