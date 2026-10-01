#include "NeuralControllerContract.hpp"
#include "NeuralSelectionContract.hpp"
#include "NeuralDomainProbe.hpp"
#include "NeuralControllerProcess.hpp"
#include <fstream>
#include <iostream>
#include <iterator>

using NeuralControllerContract::require;
using Cell = CellLumen::DetectedCell;

namespace {
YAML::Node response() {
    return YAML::Load(R"({"schema":1,"status":"completed","baseline_count":2,"internal_z_scale":7,"physical_z_scale":4,"rows":[
      {"output_row":1,"kind":"merged","saved_original_row":1,"original_rows":[1,2],"shape_fitted":true,"name":"one","x":10,"y":20,"z":3,"majorRadius":8,"bRadius":5,"minorRadius":4,"theta_x":0,"theta_y":0,"theta_z":0},
      {"output_row":2,"kind":"rescue","saved_original_row":0,"original_rows":[],"shape_fitted":false,"name":"new","x":22,"y":23,"z":4,"majorRadius":3,"bRadius":2,"minorRadius":1,"theta_x":0,"theta_y":0,"theta_z":0}]})");
}
}

int main(int argc, char **argv) {
    // Child modes exercise argv preservation, nonzero exit, and timeout without
    // requiring a Python installation or running a model.
    if (argc == 4 && std::string(argv[1]) == "--echo-argument") {
        std::ofstream out(argv[2]);
        out << argv[3];
        return out ? 0 : 1;
    }
    if (argc == 2 && std::string(argv[1]) == "--fail") return 2;
    if (argc == 2 && std::string(argv[1]) == "--sleep") {
        std::this_thread::sleep_for(std::chrono::seconds(3));
        return 0;
    }
    try {
        if (argc==3 && std::string(argv[1])=="--selection-fixtures") {
            const auto manifest=YAML::LoadFile(argv[2]);size_t views=0,total=0;
            for(const auto &entry:manifest["reports"]) {
                const auto fixture=YAML::LoadFile(entry["path"].as<std::string>());
                std::vector<Cell> base;
                for(const auto &point:fixture["test_baseline_centers"]) {
                    Cell cell{};cell.centerScaled=cv::Point3f(point[0].as<float>(),point[1].as<float>(),point[2].as<float>()*7);cell.zForCsv=point[2].as<float>();base.push_back(cell);
                }
                const auto dims=fixture["test_dimensions_xyz"];
                total+=NeuralSelectionContract::validate(fixture,base,dims[0].as<int>(),dims[1].as<int>(),dims[2].as<int>(),7,4).size();++views;
            }
            require(views==manifest["reports"].size() && views>0,"no selection fixtures tested");
            std::cout << "Selection fixtures passed: " << views << " views, " << total << " outputs\n";return 0;
        }
        // Explicit rejection and changed group centers are legal only in schema 2.
        std::vector<Cell> selectionBaseline(2);
        selectionBaseline[0].centerScaled=cv::Point3f(10,20,21);selectionBaseline[0].zForCsv=3;
        auto selection=YAML::Load(R"({"schema":2,"status":"completed","baseline_count":2,"internal_z_scale":7,"physical_z_scale":4,"rows":[{"output_row":1,"kind":"selected_group","name":"group","original_rows":[1],"candidate_ids":[10,11],"candidate_original_rows":[1,0],"candidate_centers":[[10,20,3],[12,20,5]],"x":11,"y":20,"z":4,"majorRadius":4,"bRadius":3,"minorRadius":2,"theta_x":0,"theta_y":0,"theta_z":0,"shape_fitted":true}],"rejected_originals":[{"original_row":2,"candidate_id":12,"selection_logit":-1,"reason":"selection_nonpositive"}]})");
        const auto selected=NeuralSelectionContract::validate(selection,selectionBaseline,50,50,20,7,4);
        require(selected.size()==1 && selected[0].centerScaled.z==28 && selected[0].zForCsv==4,"selection centroid/unit conversion");
        int rejectedMutations=0;
        for(int mutation=0;mutation<10;++mutation) {
            auto bad=YAML::Clone(selection);
            if(mutation==0) bad["rejected_originals"]=YAML::Node(YAML::NodeType::Sequence);
            if(mutation==1) bad["rejected_originals"][0]["original_row"]=1;
            if(mutation==2) bad["rows"][0]["candidate_ids"][1]=10;
            if(mutation==3) bad["rows"][0]["x"]=12;
            if(mutation==4) bad["rows"][0]["candidate_centers"][1][0]=500;
            if(mutation==5) bad["rejected_originals"][0]["selection_logit"]=1;
            if(mutation==6) bad["rows"][0]["candidate_original_rows"][0]=0;
            if(mutation==7) bad["rows"][0]["majorRadius"]=-1;
            if(mutation==8) bad["physical_z_scale"]=7;
            if(mutation==9) bad["rows"][0]["candidate_centers"][0][0]=9;
            try { NeuralSelectionContract::validate(bad,selectionBaseline,50,50,20,7,4); }
            catch(const std::exception &) { ++rejectedMutations; }
        }
        require(rejectedMutations==10,"selection malformed response accepted");
        int schemaFailures=0;
        try { NeuralSelectionContract::validateConfigured(1,selection,selectionBaseline,50,50,20,7,4); }
        catch(const std::exception &) { ++schemaFailures; }
        try { NeuralSelectionContract::validateConfigured(3,selection,selectionBaseline,50,50,20,7,4); }
        catch(const std::exception &) { ++schemaFailures; }
        require(schemaFailures==2,"unapproved selection schema accepted");
        require(NeuralSelectionContract::validateConfigured(2,selection,selectionBaseline,50,50,20,7,4).size()==1,"explicit schema2 rejected");
        // A probe permits feature extraction only; exact ambiguity and ties
        // must never be converted into authorization for the model.
        StandaloneRuntimeProfileSelection probe;
        probe.reason="soft_evidence_margin_ambiguous";
        probe.softProfileScores={{"Pavac",0.9},{"Other",0.89}};
        auto mayProbe=[&](const auto &value) {
            return NeuralDomainProbe::eligible(true,2,true,true,false,value,"Pavac","Pavac");
        };
        require(mayProbe(probe),"valid domain probe rejected");
        require(!NeuralDomainProbe::eligible(true,1,true,true,false,probe,"Pavac","Pavac"),"schema1 probe allowed");
        require(!NeuralDomainProbe::eligible(true,2,false,true,false,probe,"Pavac","Pavac"),"probe without opt-in");
        require(!NeuralDomainProbe::eligible(true,2,true,true,false,probe,"Other","Pavac"),"other active profile probe");
        require(!NeuralDomainProbe::eligible(true,2,true,true,true,probe,"Pavac","Pavac"),"pilot-dependent probe");
        for(int mutation=0;mutation<7;++mutation) {
            auto bad=probe;
            if(mutation==0) bad.softProfileScores["Other"]=0.9;
            if(mutation==1) bad.softProfileScores["Other"]=0.91;
            if(mutation==2) bad.reason="multiple_exact_evidence_matches";
            if(mutation==3) bad.matchingProfiles.push_back("Other");
            if(mutation==4) bad.selectedProfile="Other";
            if(mutation==5) bad.softProfileScores["Other"]=std::nan("");
            if(mutation==6) bad.ambiguous=false;
            require(!mayProbe(bad),"invalid domain probe accepted");
        }
        BaseConfig cfg;
        require(!cfg.cellLumen.neuralController.enabled, "default must be off");
        require(!cfg.cellLumen.neuralController.allowAmbiguousDomainProbe,"probe default must be off");
        require(cfg.cellLumen.neuralController.responseSchema==1,"legacy schema default changed");
        BaseConfig selectionCfg;
        selectionCfg.cellLumen.explodeConfig(YAML::Load("neuralController: {responseSchema: 2, allowAmbiguousDomainProbe: true}"));
        require(selectionCfg.cellLumen.neuralController.responseSchema==2 && selectionCfg.cellLumen.neuralController.allowAmbiguousDomainProbe,"schema/probe opt-in not parsed");
        bool invalidSchemaRejected=false;
        try { selectionCfg.cellLumen.explodeConfig(YAML::Load("neuralController: {responseSchema: 3}")); }
        catch(const std::exception &) { invalidSchemaRejected=true; }
        require(invalidSchemaRejected && selectionCfg.cellLumen.neuralController.responseSchema==2,"invalid config mutated schema");

        require(cfg.cellLumen.output.previewImagesEnabled && !cfg.cellLumen.output.ellipsoidOnly,
                "legacy export defaults changed");
        cfg.cellLumen.explodeConfig(YAML::Load(
            "neuralController: {enabled: false, pythonPath: '/missing path/python', trainingDomainPath: '/missing/domain'}\n"
            "output: {previewImagesEnabled: false, ellipsoidOnly: true}"));
        require(!cfg.cellLumen.neuralController.enabled &&
                cfg.cellLumen.neuralController.pythonPath == "/missing path/python" &&
                cfg.cellLumen.neuralController.trainingDomainPath == "/missing/domain" &&
                !cfg.cellLumen.output.previewImagesEnabled && cfg.cellLumen.output.ellipsoidOnly,
                "explicit config parsing failed or attempted runtime IO");

        // Missing files are deliberate: YAML parsing must not touch runtime
        // assets, and inherited paths must retain their own declaration base.
        const auto configDirectory=fs::temp_directory_path() /
            ("cell_lumen_neural_config_" + std::to_string(
                std::chrono::steady_clock::now().time_since_epoch().count()));
        fs::create_directories(configDirectory / "base");
        {
            std::ofstream base(configDirectory / "base/base.yaml");
            base << "cell_lumen:\n  neuralController:\n    enabled: false\n"
                    "    runtimePath: ./assets/native_runtime.py\n"
                    "    checkpointPath: weights.pt\n"
                    "    pythonPath: /missing/python\n"
                    "otherPath: unchanged/relative\n"
                    "profiles:\n  P:\n    expanded_config:\n      cell_lumen:\n"
                    "        neuralController:\n          ledgerPath: ../ledger\n";
            std::ofstream child(configDirectory / "child.yaml");
            child << "base_config: base/base.yaml\ncell_lumen:\n  neuralController:\n"
                     "    checkpointPath: replacement.pt\n";
        }
        const auto loaded=CellUniverseConfig::loadConfigYamlNode((configDirectory / "child.yaml").string());
        const auto paths=loaded["cell_lumen"]["neuralController"];
        require(paths["runtimePath"].as<std::string>()==(configDirectory / "base/assets/native_runtime.py").string(),
                "inherited neural runtime path changed its declaration base");
        require(paths["checkpointPath"].as<std::string>()==(configDirectory / "replacement.pt").string(),
                "child neural path resolved against base config");
        require(paths["pythonPath"].as<std::string>()=="/missing/python" &&
                loaded["otherPath"].as<std::string>()=="unchanged/relative",
                "absolute or unrelated path changed");
        require(loaded["profiles"]["P"]["expanded_config"]["cell_lumen"]["neuralController"]["ledgerPath"].as<std::string>()==
                (configDirectory / "ledger").string(), "profile neural path was not resolved");
        fs::remove_all(configDirectory);

        using NeuralControllerContract::eligible;
        require(eligible(true,true,false,false,"unique_exact_evidence_match","P","P","P"), "exact selection rejected");
        require(eligible(true,true,false,false,"unique_soft_evidence_match","P","P","P"), "soft selection rejected");
        require(!eligible(false,true,false,false,"unique_exact_evidence_match","P","P","P"), "disabled eligibility");
        require(!eligible(true,false,false,false,"unique_exact_evidence_match","P","P","P"), "disabled selector eligibility");
        require(!eligible(true,true,true,false,"unique_exact_evidence_match","P","P","P"), "pilot eligibility");
        require(!eligible(true,true,false,true,"unique_exact_evidence_match","P","P","P"), "ambiguous eligibility");
        require(!eligible(true,true,false,false,"default","P","P","P"), "fallback eligibility");
        require(!eligible(true,true,false,false,"unique_exact_evidence_match","P","OLD","P"), "stale profile eligibility");
        require(!eligible(true,true,false,false,"unique_exact_evidence_match","OTHER","OTHER","P"), "other profile eligibility");

        std::vector<Cell> baseline(2);
        baseline[0].name="one"; baseline[1].name="two";
        for (auto &c : baseline) {
            c.centerScaled={10,20,21}; c.zForCsv=3;
            c.majorRadius=6; c.bRadius=5; c.minorRadius=4;
            c.meanIntensity=91; c.voxelCount=77; c.distinctPeakPairId=55;
        }
        const auto parsed=NeuralControllerContract::validate(response(),baseline,60,60,10,7,4);
        require(parsed.size()==2 && parsed[0].meanIntensity==91 && parsed[0].voxelCount==77 && parsed[0].distinctPeakPairId==55,
                "anchor metadata changed");
        require(parsed[1].centerScaled.z==28 && parsed[1].zForCsv==4 && parsed[1].majorRadius==3,
                "raw/internal/physical conversion failed");
        require(parsed[1].voxelCount==0 && parsed[1].distinctPeakPairId==-1 && !parsed[1].irregularSupportMask,
                "rescue borrowed stale metadata");
        baseline[0].finalImageShapeFitted=true;
        auto fallback=response(); fallback["rows"][0]["shape_fitted"]=false; fallback["rows"][0]["majorRadius"]=6;
        const auto preserved=NeuralControllerContract::validate(fallback,baseline,60,60,10,7,4);
        require(preserved[0].finalImageShapeFitted, "fallback reset original shape metadata");

        int rejections=0;
        for (int variant=0; variant<8; ++variant) {
            auto r=response();
            if(variant==0) r["rows"][0]["original_rows"]=YAML::Load("[1,1]");
            if(variant==1) r["rows"][0]["original_rows"]=YAML::Load("[1]");
            if(variant==2) r["rows"][1]["original_rows"]=YAML::Load("[2]");
            if(variant==3) r["rows"][0]["x"]=11;
            if(variant==4) r["rows"][1]["majorRadius"]=-1;
            if(variant==5) r["rows"][1]["x"]=100;
            if(variant==6) r["rows"][1]["z"]=std::numeric_limits<double>::quiet_NaN();
            if(variant==7) r["physical_z_scale"]=7;
            try { (void)NeuralControllerContract::validate(r,baseline,60,60,10,7,4); }
            catch (const std::exception &) { ++rejections; }
        }
        require(rejections==8, "malformed mapping or geometry accepted");
        require(baseline[0].name=="one" && baseline[0].majorRadius==6 && baseline[0].meanIntensity==91,
                "failure mutated baseline");

#if defined(__APPLE__) || defined(__linux__)
        const auto temporary=fs::temp_directory_path() /
            ("cell_lumen_neural_contract_" + std::to_string(getpid()) + ".txt");
        const std::string literal="spaces ' ; $(echo no) Unicode 🧬";
        const std::string executable=fs::absolute(argv[0]).string();
        NeuralControllerProcess::run({executable,"--echo-argument",temporary.string(),literal},5);
        std::ifstream in(temporary);
        const std::string actual((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
        fs::remove(temporary);
        require(actual==literal, "structured arguments changed");
        int failures=0;
        try { NeuralControllerProcess::run({executable,"--fail"},5); }
        catch (const std::exception &) { ++failures; }
        try { NeuralControllerProcess::run({executable,"--sleep"},1); }
        catch (const std::exception &) { ++failures; }
        require(failures==2 && baseline[0].meanIntensity==91 && baseline.size()==2,
                "failed subprocess changed baseline");
#endif
        std::cout << "Neural contract passed: defaults, selector bypasses, 8 invalid responses, metadata, units, subprocess failure/timeout\n";
        return 0;
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
