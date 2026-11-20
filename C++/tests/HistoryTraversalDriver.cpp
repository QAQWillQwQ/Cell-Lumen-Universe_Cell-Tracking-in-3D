// Test-only traversal driver. Recorded callback values never enter HistoryMain.
#include "ScenePersistence.hpp"
#include "PythonJson.hpp"
#include <fstream>
#include <iostream>
#include <iterator>
#include <stdexcept>

int main(int argc,char** argv) {
    if(argc!=2) {std::cerr<<"Usage: history_traversal_fixture INPUT\n";return 2;}
    using namespace celluniverse;
    try {
        std::ifstream file(argv[1]);
        if(!file)throw std::runtime_error("Could not open traversal fixture");
        const std::string bytes((std::istreambuf_iterator<char>(file)),{});
        const auto first=bytes.find_first_not_of(" \r\n\t");
        const auto request=first!=std::string::npos&&bytes[first]=='{'
            ?assignment::parseJson(bytes):YAML::Load(bytes);
        if(request["operation"].as<std::string>()!="traversal_test")
            throw std::invalid_argument("Only isolated traversal fixtures are accepted");
        const auto flag=assignment::canonicalJson(request["observed_division_endpoints"]);
        if(flag!="true"&&flag!="false")throw std::invalid_argument("Observed endpoint setting must be boolean");
        const auto witnesses=request["test_callback_witnesses"];
        if(!witnesses.IsSequence())throw std::invalid_argument("Missing test callback sequence");
        // A test callback may deliberately return NaN. Preserve it for the
        // traversal's incomplete-evidence path, while still checking mutation.
        const auto original=YAML::Dump(request);
        std::size_t index=0;
        YAML::Node calls(YAML::NodeType::Sequence);
        const auto callback=[&](int frame,const YAML::Node& cells,const YAML::Node& spacing) {
            if(index>=witnesses.size())throw std::runtime_error("Traversal requested an unexpected image");
            const auto expected=witnesses[index++];
            if(frame!=expected["frame"].as<int>()
               ||assignment::canonicalJson(cells)!=assignment::canonicalJson(expected["cells"])
               ||assignment::canonicalJson(spacing)!=assignment::canonicalJson(expected["spacing"]))
                throw std::runtime_error("Traversal changed frame, observed bodies, geometry or spacing");
            YAML::Node record;record["frame"]=frame;
            record["cells"]=assignment::immutableCopy(cells);
            record["spacing"]=assignment::immutableCopy(spacing);calls.push_back(record);
            return assignment::number(expected["value"]);
        };
        const auto audit=history::historicalBasinSeparation(request["lineage"],request["frame"].as<int>(),
            request["parents"],request["indices"],request["spacing"],callback,flag=="true");
        if(index!=witnesses.size())throw std::runtime_error("Traversal skipped a required earlier image");
        if(YAML::Dump(request)!=original)throw std::runtime_error("Traversal mutated input evidence");
        YAML::Node result;result["status"]="evaluated";result["audit"]=audit;result["calls"]=calls;
        YAML::Emitter out;out.SetDoublePrecision(17);out<<result;
        if(!out.good())throw std::runtime_error(out.GetLastError());
        std::cout<<out.c_str()<<'\n';std::cout.flush();
        if(!std::cout)throw std::runtime_error("Could not write complete traversal test output");
        return 0;
    } catch(const std::exception& error) {
        YAML::Node result;result["status"]="test_failed";result["reason"]=error.what();
        std::cout<<result<<'\n';return 1;
    }
}
