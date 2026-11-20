#include "VolumeSanityReview.hpp"
#include <fstream>
#include <iostream>

int main(int argc,char** argv) {
    if(argc!=2) {std::cerr<<"Usage: volume_sanity_review INPUT.yaml\n";return 2;}
    try {
        auto input=YAML::LoadFile(argv[1]);
        auto result=celluniverse::collectVolumeTriggers(input["parents"],input["chosen"],input["settings"],input["spacing"]);
        YAML::Emitter output;output.SetDoublePrecision(17);output<<result;
        if(!output.good())throw std::runtime_error(output.GetLastError());
        std::cout<<output.c_str()<<'\n';return 0;
    } catch(const std::exception& error) {std::cerr<<error.what()<<'\n';return 1;}
}
