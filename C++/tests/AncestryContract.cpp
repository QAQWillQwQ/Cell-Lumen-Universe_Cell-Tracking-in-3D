#include "SceneAncestry.hpp"
#include "PythonJson.hpp"
#include <iostream>
#include <new>
#include <stdexcept>

int main() {
    using namespace celluniverse;
    const auto lineage = assignment::parseJson(R"({"frames":[
      {"frame":1,"cells":[
        {"cell_id":"A","center_xyz":[5,5,5],"shape_matrix":[[1,0,0],[0,1,0],[0,0,1]],"parent_id":null},
        {"cell_id":"P","center_xyz":[15,5,5],"shape_matrix":[[1,0,0],[0,1,0],[0,0,1]],"parent_id":null}]},
      {"frame":2,"cells":[
        {"cell_id":"A","center_xyz":[5,5,5],"shape_matrix":[[1,0,0],[0,1,0],[0,0,1]],"parent_id":null},
        {"cell_id":"B","center_xyz":[14,5,5],"shape_matrix":[[1,0,0],[0,1,0],[0,0,1]],"parent_id":"P"},
        {"cell_id":"C","center_xyz":[16,5,5],"shape_matrix":[[1,0,0],[0,1,0],[0,0,1]],"parent_id":"P"}]}],
      "edges":[
        {"from_frame":1,"from_cell_id":"A","to_frame":2,"to_cell_id":"A","kind":"continuation"},
        {"from_frame":1,"from_cell_id":"P","to_frame":2,"to_cell_id":"B","kind":"division"},
        {"from_frame":1,"from_cell_id":"P","to_frame":2,"to_cell_id":"C","kind":"division"}]})");
    const auto parents = lineage["frames"][1]["cells"];
    const auto indices = assignment::parseJson("[0,1]");
    const auto spacing = assignment::parseJson("[1.0,2.0,3.0]");
    const auto before = assignment::canonicalJson(lineage);
    auto check=[](bool value,const char* why){if(!value)throw std::runtime_error(why);};
    try {
        bool missing=false;
        try {history::ancestralBasinSeparation(lineage,3,parents,indices,spacing,{});}
        catch(const std::invalid_argument&){missing=true;}
        check(missing,"Missing ancestry image callback returned success");
        int calls=0;bool io=false;
        try {history::ancestralBasinSeparation(lineage,3,parents,indices,spacing,
            [&](int,const YAML::Node&,const YAML::Node&)->double{++calls;throw std::runtime_error("Synthetic ancestry image IO failure");});}
        catch(const std::runtime_error& e){io=std::string(e.what())=="Synthetic ancestry image IO failure";}
        check(io&&calls==1,"Ancestry IO exception was swallowed or retried");
        calls=0;bool allocation=false;
        try {history::ancestralBasinSeparation(lineage,3,parents,indices,spacing,
            [&](int,const YAML::Node&,const YAML::Node&)->double{++calls;throw std::bad_alloc();});}
        catch(const std::bad_alloc&){allocation=true;}
        check(allocation&&calls==1,"Allocation failure became negative ancestry evidence");
        calls=0;bool budget=false;
        try {history::ancestralBasinSeparation(lineage,3,parents,indices,spacing,
            [&](int,const YAML::Node&,const YAML::Node&)->double{++calls;throw std::length_error("Synthetic ancestry image budget");});}
        catch(const std::length_error&){budget=true;}
        check(budget&&calls==1,"Image budget failure became negative ancestry evidence");
        calls=0;
        const auto common=history::ancestralBasinSeparation(lineage,3,parents,
            assignment::parseJson("[1,2]"),spacing,
            [&](int,const YAML::Node&,const YAML::Node&){++calls;return 1.;});
        check(calls==0&&common["complete"].as<bool>()&&!common["separated"].as<bool>(),
              "Common mother was supplied as two image targets");
        const auto outcome=history::ancestralBasinSeparation(lineage,3,parents,indices,spacing,
            [&](int frame,const YAML::Node& cells,const YAML::Node& actualSpacing){
                ++calls;check(frame==1,"Wrong ancestral frame");
                check(assignment::canonicalJson(cells)==assignment::canonicalJson(lineage["frames"][0]["cells"]),
                      "Actual ancestor geometry was replaced by daughter geometry");
                check(assignment::canonicalJson(actualSpacing)==assignment::canonicalJson(spacing),"Spacing changed");
                return 0.;
            });
        check(calls==1&&outcome["complete"].as<bool>()&&!outcome["separated"].as<bool>(),
              "Zero valley was treated as separation");
        check(assignment::canonicalJson(lineage)==before,"Ancestry mutated caller evidence");
        std::cout<<"Ancestral traversal contract passed\n";
        return 0;
    } catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
}
