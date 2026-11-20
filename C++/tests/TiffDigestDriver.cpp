#include "SceneImageIO.hpp"
#include <iostream>
#include <fstream>
int main(int argc,char** argv){if(argc!=4)return 2;try{
    const auto data=celluniverse::scene::loadTiffWithDigest(argv[1],std::stoull(argv[3]));
    std::ofstream stream(argv[2],std::ios::binary);stream.write(reinterpret_cast<const char*>(data.image.values.data()),data.image.values.size()*sizeof(double));
    if(!stream)throw std::runtime_error("Output write failed");
    std::cout<<data.dtype<<'\n'<<data.arraySha256<<'\n'<<data.image.shapeZYX[0]<<' '<<data.image.shapeZYX[1]<<' '<<data.image.shapeZYX[2]<<'\n';return 0;
}catch(const std::length_error& e){std::cerr<<e.what()<<'\n';return 3;}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}

