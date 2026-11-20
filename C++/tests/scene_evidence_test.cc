#include "SceneEvidence.hpp"
#include <cmath>
#include <iostream>
#include <stdexcept>

extern "C" void openblas_set_num_threads(int);
namespace {
void check(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}
YAML::Node cell(const char* name, double x, double rx) {
    YAML::Node c;
    c["cell_id"] = name;
    c["center_xyz"] = std::vector<double>{x, 14., 6.};
    c["shape_matrix"] = std::vector<std::vector<double>>{{rx*rx,0,0},{0,25.,0},{0,0,6.25}};
    return c;
}
YAML::Node list(const YAML::Node& a) {
    YAML::Node out(YAML::NodeType::Sequence); out.push_back(a); return out;
}
}
int main() {
    openblas_set_num_threads(1);
    try {
        using namespace celluniverse::scene;
        Volume image;
        image.shapeZYX = {13, 30, 44}; image.values.resize(13*30*44);
        auto peak = [](double x, double y, double z, double center) {
            double r = (x-center)*(x-center)/25. + (y-14)*(y-14)/25. + (z-6)*(z-6)/6.25;
            return r <= 4 ? std::exp(-2*r) : 0.;
        };
        for (std::size_t z=0;z<13;++z) for(std::size_t y=0;y<30;++y) for(std::size_t x=0;x<44;++x)
            image.values[(z*30+y)*44+x] = 20+.02*x+.03*y+120*peak(x,y,z,12)+100*peak(x,y,z,31)+.03*std::sin(.7*x+.3*y+1.1*z);
        const auto left = cell("left",12,5), right=cell("right",31,5), merged=cell("merged",21.5,15);
        YAML::Node plans;
        plans["one"] = list(merged); plans["two"] = list(left); plans["two"].push_back(right);
        const auto neighbors=YAML::Load("[]"), spacing=YAML::Load("[1,1,2]");
        auto options=YAML::Load("{selected_name: one}");
        const auto beforePlans=YAML::Dump(plans), beforeOptions=YAML::Dump(options);
        std::vector<ModelTiming> timings;
        auto result=compareScenes(image,plans,neighbors,spacing,options,&timings);
        if(result["status"].as<std::string>()!="selected") std::cerr << YAML::Dump(result) << '\n';
        check(result["status"].as<std::string>()=="selected" && result["selected_name"].as<std::string>()=="two" && result["changed"].as<bool>(),
              "Independent bright bodies must win this separated synthetic scene");
        check(result["model_reports"].size()==6,"Accepted scene requires all six models");
        check(timings.size()==6,"Accepted comparison must record each completed model duration");
        for(const auto& t:timings) check(t.status=="scored" && std::isfinite(t.seconds) && t.seconds>=0.,"Invalid model timing");
        check(YAML::Dump(plans)==beforePlans && YAML::Dump(options)==beforeOptions,"Comparison mutated caller input");

        options["memory_budget_bytes"]=1;
        auto limited=compareScenes(image,plans,neighbors,spacing,options);
        check(limited["status"].as<std::string>()=="resource_limit" && !limited["changed"].as<bool>(),"Incomplete image evidence must never change a choice");
        options.remove("memory_budget_bytes");
        options["required_dominance"]=std::vector<std::string>{"one","two"};
        auto rejected=compareScenes(image,plans,neighbors,spacing,options);
        check(rejected["status"].as<std::string>()=="ruled_out" && !rejected["changed"].as<bool>(),"Counterexample should reject, never choose a replacement");
        check(validateDominanceRejection(rejected),"Saved rejection proof failed validation");
        auto corrupted=YAML::Clone(rejected);
        corrupted["rejection_proof"]["cv_improvement"]=0.;
        bool rejectedCorruption=false;
        try { validateDominanceRejection(corrupted); } catch(const std::exception&) { rejectedCorruption=true; }
        check(rejectedCorruption,"Tampered rejection proof was accepted");

        YAML::Node same;
        same["left"]=list(left);same["right"]=list(left);
        auto sameOptions=YAML::Load("{selected_name: right}");
        auto ambiguous=compareScenes(image,same,neighbors,spacing,sameOptions);
        check(ambiguous["status"].as<std::string>()=="needs_review" && !ambiguous["changed"].as<bool>(),"Equal geometry cannot establish identity");
        sameOptions["motion_priors"]=YAML::Load("{left: 0.1, right: 0.2}");
        auto prior=compareScenes(image,same,neighbors,spacing,sameOptions);
        check(prior["status"].as<std::string>()=="selected" && prior["selected_name"].as<std::string>()=="left" && prior["changed"].as<bool>(),"Caller motion prior tie resolution changed");
        check(sameOptions["selected_name"].as<std::string>()=="right","Result changed the caller's selected identity");

        // The same YAML geometry is deliberately shared across two plans and
        // nuisance bodies. Sorting and overwriting pooled bases must not assign
        // through a YAML alias and replace a caller's body with another one.
        YAML::Node sharedPlans;
        sharedPlans["a"]=list(left); sharedPlans["b"]=list(right); sharedPlans["b"].push_back(left);
        auto reverseNeighbors=list(right); reverseNeighbors.push_back(left);
        const auto snapshotPlans=YAML::Dump(sharedPlans), snapshotNeighbors=YAML::Dump(reverseNeighbors);
        for(const char* background:{"constant","affine","quadratic"}) for(const char* shape:{"mask","smooth"}) {
            YAML::Node settings; settings["background"]=background; settings["template"]=shape;
            auto scored=scoreScenes(image,sharedPlans,reverseNeighbors,spacing,settings);
            check(scored["status"].as<std::string>()=="scored","Shared geometry regression did not score");
            check(YAML::Dump(sharedPlans)==snapshotPlans && YAML::Dump(reverseNeighbors)==snapshotNeighbors,"Sorting or pooled geometry mutated caller input");
        }
        std::cout << "Native scene evidence contract checks passed\n";
        return 0;
    } catch(const std::exception& error) {
        std::cerr << error.what() << '\n'; return 1;
    }
}
