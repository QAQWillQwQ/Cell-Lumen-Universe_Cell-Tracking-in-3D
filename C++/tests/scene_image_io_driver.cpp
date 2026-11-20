#include "SceneImageIO.hpp"
#include <fstream>
#include <iostream>
int main(int argc,char** argv) {if(argc!=4)return 2;try {auto v=celluniverse::scene::loadTiff(argv[1],std::stoull(argv[3]));std::ofstream f(argv[2],std::ios::binary);f.write(reinterpret_cast<const char*>(v.values.data()),v.values.size()*sizeof(double));if(!f)throw std::runtime_error("Output write failed");std::cout<<v.shapeZYX[0]<<" "<<v.shapeZYX[1]<<" "<<v.shapeZYX[2]<<"\n";return 0;}catch(const std::length_error& e){std::cerr<<"resource_limit: "<<e.what()<<"\n";return 3;}catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
