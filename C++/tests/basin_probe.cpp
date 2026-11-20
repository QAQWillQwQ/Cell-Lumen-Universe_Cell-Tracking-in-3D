#include "BasinEvidence.hpp"
#include <yaml-cpp/yaml.h>
#include <fstream>
#include <iostream>
#include <stdexcept>
int main(int argc,char**argv) {
 try {
    if(argc!=2)throw std::invalid_argument("one YAML request required");
    const auto request=YAML::LoadFile(argv[1]);
    celluniverse::scene::Volume volume;
    const auto shape=request["image"]["shape_zyx"];
    std::size_t count=1;
    for(int i=0;i<3;++i) {
      volume.shapeZYX[i]=shape[i].as<std::size_t>();
      if(!volume.shapeZYX[i]||count>64*1024*1024/volume.shapeZYX[i])
          throw std::length_error("probe image budget exceeded");
      count*=volume.shapeZYX[i];
    }
    volume.values.resize(count);
    std::ifstream input(request["image"]["raw_f64"].as<std::string>(),std::ios::binary);
    input.read(reinterpret_cast<char*>(volume.values.data()),count*sizeof(double));
    if(!input||input.peek()!=std::ifstream::traits_type::eof())throw std::runtime_error("raw file size mismatch");
    YAML::Node result;
    result["saddle"]=celluniverse::history::basinSeparation(volume,request["cells"],request["spacing"]);
    result["positive"]=result["saddle"].as<double>()>0;
    std::cout << YAML::Dump(result) << "\n";
    if(!std::cout)throw std::runtime_error("stdout failure");
    return 0;
 } catch(const std::exception& error) {std::cerr<<error.what()<<"\n";return 1;}
}

