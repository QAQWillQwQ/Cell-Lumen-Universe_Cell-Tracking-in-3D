#include "ScenePersistence.hpp"
#include "PythonJson.hpp"
#include <iostream>
#include <new>
#include <stdexcept>

int main() {
    using namespace celluniverse;
    const auto input=assignment::parseJson(R"({"frames":[{"frame":0,"cells":[
        {"cell_id":"left","initialization":"human_reviewed_boundary","center_xyz":[0.0,0.0,0.0],"shape_matrix":[[1.0,0.0,0.0],[0.0,1.0,0.0],[0.0,0.0,1.0]]},
        {"cell_id":"right","initialization":"human_reviewed_boundary","center_xyz":[3.0,0.0,0.0],"shape_matrix":[[1.0,0.0,0.0],[0.0,1.0,0.0],[0.0,0.0,1.0]]}]}],"edges":[]})");
    const auto indices=assignment::parseJson("[0,1]");
    const auto spacing=assignment::parseJson("[1.0,1.0,1.0]");
    const auto parents=input["frames"][0]["cells"];
    const auto before=assignment::canonicalJson(input);
    auto check=[](bool value,const char* why){if(!value)throw std::runtime_error(why);};
    try {
        bool missing=false;
        try {history::historicalBasinSeparation(input,1,parents,indices,spacing,{});}
        catch(const std::invalid_argument&){missing=true;}
        check(missing,"Missing image callback returned success");
        int calls=0;bool propagated=false;
        try {
            history::historicalBasinSeparation(input,1,parents,indices,spacing,
                [&](int,const YAML::Node&,const YAML::Node&)->double{
                    ++calls;throw std::runtime_error("Synthetic image IO failure");
                });
        } catch(const std::runtime_error& error) {
            propagated=std::string(error.what())=="Synthetic image IO failure";
        }
        check(propagated&&calls==1,"Image reader error was swallowed or retried");
        calls=0;bool allocationPropagated=false;
        try {
            history::historicalBasinSeparation(input,1,parents,indices,spacing,
                [&](int,const YAML::Node&,const YAML::Node&)->double{
                    ++calls;throw std::bad_alloc();
                });
        } catch(const std::bad_alloc&) {allocationPropagated=true;}
        check(allocationPropagated&&calls==1,"Allocation failure became missing historical evidence");
        calls=0;
        const auto outcome=history::historicalBasinSeparation(input,1,parents,indices,spacing,
            [&](int frame,const YAML::Node& bodies,const YAML::Node& physicalSpacing){
                ++calls;check(frame==0,"Wrong earlier frame");
                check(assignment::canonicalJson(bodies)==assignment::canonicalJson(parents),"Observed bodies changed");
                check(assignment::canonicalJson(physicalSpacing)==assignment::canonicalJson(spacing),"Spacing changed");
                return 0.;
            });
        check(calls==1&&outcome["complete"].as<bool>()&&!outcome["separated"].as<bool>()
              &&outcome["reviewed_independent_boundary"].as<bool>(),"Reviewed contact identity differs");
        check(assignment::canonicalJson(input)==before,"History mutated caller data");
        std::cout<<"Historical traversal contract passed\n";return 0;
    } catch(const std::exception& error) {std::cerr<<error.what()<<'\n';return 1;}
}
