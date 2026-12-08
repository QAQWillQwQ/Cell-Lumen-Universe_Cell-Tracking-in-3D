#include "StudioCsv.hpp"
#include "PythonJson.hpp"
#include <algorithm>
#include <cmath>
#include <cctype>
#include <limits>
#include <map>
#include <regex>
#include <set>
#include <stdexcept>
#include <tuple>
namespace celluniverse::pipeline {
namespace {
using namespace assignment;
using Row=std::map<std::string,std::string>;
using Edge=std::tuple<int,std::string,int,std::string,std::string>;
void need(bool ok,const std::string& why){if(!ok)throw std::invalid_argument(why);}
std::string value(const YAML::Node& n){return !n.IsDefined()||n.IsNull()?"":n.as<std::string>();}
std::vector<Row> maps(const CsvTable& table){
    std::vector<Row> rows;
    for(const auto& values:table.rows){need(values.size()==table.fields.size(),"Invalid CSV row width");Row r;
        for(std::size_t i=0;i<table.fields.size();++i)r[table.fields[i]]=values[i];rows.push_back(std::move(r));}
    return rows;
}
int frameOf(const Row& row){
    const Path p(row.at("file"));std::string ext=p.extension().string();for(char& c:ext)c=std::tolower(static_cast<unsigned char>(c));
    std::smatch match;const auto stem=p.stem().string();
    need((ext==".tif"||ext==".tiff")&&p.filename().string().rfind("._",0)!=0&&
         std::regex_match(stem,match,std::regex("(?:t|frame|.+_(?:t|frame))([0-9]+)",std::regex::icase)),"Unknown annotation frame");
    std::size_t used=0;const auto n=std::stoll(match[1].str(),&used);need(n>0&&n<=std::numeric_limits<int>::max(),"Invalid annotation frame");return static_cast<int>(n);
}
Row rowNode(const YAML::Node& node){
    need(node.IsMap(),"Missing reviewed identity row");Row row;
    for(const auto& entry:node)row.emplace(entry.first.as<std::string>(),value(entry.second));return row;
}
std::string orValue(const Row& row,const std::string& key,const std::string& fallback){
    auto it=row.find(key);return it==row.end()||it->second.empty()?fallback:it->second;
}
}
YAML::Node exportReviewedExtension(const Path& source,const Path& manifest,const Path& boundary,const Path& gt,
                                  const Path& target,const std::string& dataset,const IOOptions& options,const YAML::Node& volumeAudit){
    const auto seedPath=boundary/"seed.json",mappingPath=boundary/"export_identity_mapping.json";
    const std::map<Path,std::string> bindings{{source,shaFile(source,options)},{manifest,shaFile(manifest,options)},
        {gt,shaFile(gt,options)},{seedPath,shaFile(seedPath,options)},{mappingPath,shaFile(mappingPath,options)}};
    const auto seed=readJson(seedPath,options),identities=readJson(mappingPath,options),final=readJson(source,options);
    const int anchor=seed["frame"].as<int>();need(anchor>0&&final["frames"].IsSequence()&&final["frames"].size(),"Invalid reviewed boundary");
    int wanted=anchor;
    for(const auto& f:final["frames"])need(f["frame"].as<int>()==wanted++,"Prediction frame range does not start at reviewed boundary");
    need(canonicalJson(final["frames"][0]["cells"])==canonicalJson(seed["cells"]),"Prediction changed reviewed boundary cells");
    need(seed["source_csv_sha256"].as<std::string>()==bindings.at(gt),"Reviewed prefix changed since initialization");
    auto receiptPath=target;receiptPath.replace_extension(".review.json");
    need(!std::filesystem::exists(target)&&!std::filesystem::is_symlink(target)&&!std::filesystem::exists(receiptPath)&&!std::filesystem::is_symlink(receiptPath),"Use a new reviewed CSV output name");
    const auto gtTable = readCsv(gt);
    std::vector<Row> prefix;
    const auto folder = datasetTiffFolder(readJson(manifest, options));
    const auto bindDataset = [&](Row& row) {
        const auto name = orValue(row, "datasetName", "");
        const auto savedFolder = orValue(row, "datasetTiffFolder", "");
        need(!dataset.empty() && (name.empty() || name == dataset), "CSV dataset name conflicts with the requested dataset");
        need(savedFolder.empty() || std::filesystem::weakly_canonical(std::filesystem::absolute(savedFolder)) == folder,
             "CSV TIFF folder conflicts with the requested dataset");
        row["datasetName"] = dataset;
        row["datasetTiffFolder"] = folder.string();
    };
    for(auto row:maps(gtTable))if(frameOf(row)<=anchor){bindDataset(row);prefix.push_back(std::move(row));}
    need(!prefix.empty(),"Reviewed prefix is empty");
    const auto tmp=target.parent_path()/(target.stem().string()+"_prediction_only.csv");
    auto tmpReceipt=tmp;tmpReceipt.replace_extension(".review.json");
    if(!std::filesystem::exists(tmp))exportStudioCsv(source,manifest,gt,tmp,dataset,{},options,volumeAudit);
    const auto pr=readJson(tmpReceipt,options);
    need(pr["source_sha256"].as<std::string>()==bindings.at(source)&&pr["csv_sha256"].as<std::string>()==shaFile(tmp,options)&&
         pr["manifest_sha256"].as<std::string>()==bindings.at(manifest)&&pr["schema_template_sha256"].as<std::string>()==bindings.at(gt),"Old prediction CSV binding mismatch");
    need(pr["schema"].as<std::string>()=="native_studio_prediction_export_v1","Unverified prediction CSV");
    if(volumeAudit.IsDefined()&&!volumeAudit.IsNull())
        need(value(pr["final_volume_audit"]["sha256"])==value(volumeAudit["sha256"])&&value(pr["final_volume_audit"]["path"])==value(volumeAudit["path"])&&
            shaFile(volumeAudit["path"].as<std::string>(),options)==volumeAudit["sha256"].as<std::string>(),"Prediction CSV has different final volume audit");
    else need(!pr["final_volume_audit"].IsDefined()||pr["final_volume_audit"].IsNull(),"Unexpected final volume audit");
    const auto predTable = readCsv(tmp);
    CsvTable combined;combined.fields=gtTable.fields;for(const auto& f:predTable.fields)if(std::find(combined.fields.begin(),combined.fields.end(),f)==combined.fields.end())combined.fields.push_back(f);
    for(const auto* field : {"datasetName", "datasetTiffFolder"})
        if(std::find(combined.fields.begin(),combined.fields.end(),field)==combined.fields.end())combined.fields.emplace_back(field);
    std::string lower=dataset;for(char& c:lower)c=std::tolower(static_cast<unsigned char>(c));const auto pre=lower+"_prediction_";
    std::map<std::string,std::string> names;std::map<std::string,Row> original,seedroot;
    for(const auto& entry:identities){const auto id=entry.first.as<std::string>();auto row=rowNode(entry.second["row"]);const auto name=orValue(row,"nodeId",entry.second["identity"].as<std::string>());
        need(!name.empty()&&names.emplace(pre+id,name).second&&original.emplace(name,row).second,"Repeated reviewed export identity");
        seedroot.emplace(pre+id,std::move(row));}
    need(identities.size()==seed["cells"].size(),"Reviewed identity mapping coverage changed");
    for(const auto& c:seed["cells"])need(names.count(pre+c["cell_id"].as<std::string>()),"Reviewed identity mapping misses seed");
    std::set<std::string> occupied;for(const auto& row:prefix)occupied.insert(orValue(row,"nodeId",row.at("name")));
    auto pred=maps(predTable);
    for(const auto& row:pred){const auto& cid=row.at("nodeId");if(names.count(cid))continue;
        need(cid.rfind(pre,0)==0,"Prediction CSV identity prefix changed");
        const auto base=lower+"_extension_"+bindings.at(source).substr(0,12)+"_"+cid.substr(pre.size());auto name=base;std::size_t suffix=1;
        while(occupied.count(name))name=base+"_future_"+std::to_string(suffix++);
        occupied.insert(name);names.emplace(cid,name);}
    std::vector<Row> future;
    for(auto row:pred){const int f=frameOf(row);if(f<=anchor)continue;
        bindDataset(row);
        const auto oldid=row.at("nodeId"),oldparent=row.at("parentId"),oldroot=row.at("lineageRoot");
        row["nodeId"]=row["name"]=names.at(oldid);row["parentId"]=names.count(oldparent)?names.at(oldparent):"";
        const auto ancestor=seedroot.find(oldroot);
        if(ancestor!=seedroot.end()){
            const auto& ar=ancestor->second;row["lineageRoot"]=orValue(ar,"lineageRoot",orValue(ar,"nodeId",ar.at("name")));
            row["lineageColor"]=orValue(ar,"lineageColor",row["lineageColor"]);
            need(std::regex_match(row["lineageColor"],std::regex("#[0-9a-fA-F]{6}")),"Invalid reviewed family color");
        }else row["lineageRoot"]=names.at(oldroot);
        const auto old=original.find(row["nodeId"]);
        if(old!=original.end()){
            row["parentId"]=orValue(old->second,"parentId","");
            const auto ageText=orValue(old->second,"cellAge","1");std::size_t used=0;const auto age=std::stod(ageText,&used);
            need(used==ageText.size()&&std::isfinite(age)&&age>=0&&age<std::numeric_limits<int>::max(),"Invalid reviewed cell age");
            row["cellAge"]=std::to_string(static_cast<std::int64_t>(age)+f-anchor);
            if(!orValue(old->second,"cellLabels","").empty())row["cellLabels"]=old->second.at("cellLabels");
        }
        row["lineageColorMode"]="family";row["notes"]="Prediction after reviewed frame "+std::to_string(anchor)+"; not human GT.";
        auto ev=parseJson(row.at("autoLineageEvidence"));ev["reviewed_boundary"]=anchor;ev["csv_identity"]=text(row["nodeId"]);row["autoLineageEvidence"]=canonicalJson(ev);future.push_back(std::move(row));
    }
    std::set<FrameIdentity> nodes;std::set<int> frames;std::set<Edge> actual,expected;
    const auto append=[&](const Row& row,bool predicted){
        const int f=frameOf(row);const auto id=orValue(row,"nodeId",row.at("name"));need(nodes.emplace(f,id).second,"Repeated exported frame identity");frames.insert(f);
        if(predicted){
            need(row.at("manualLineageLinked")=="0","Future row falsely confirmed");
            if(nodes.count({f-1,id}))actual.emplace(f-1,id,f,id,"continuation");
            else if(!row.at("parentId").empty()){need(nodes.count({f-1,row.at("parentId")}),"Exported daughter lacks previous parent");actual.emplace(f-1,row.at("parentId"),f,id,"division");}
        }
        std::vector<std::string> values;for(const auto& field:combined.fields){auto it=row.find(field);values.push_back(it==row.end()?"":it->second);}combined.rows.push_back(std::move(values));
    };
    for(const auto& row:prefix)append(row,false);for(const auto& row:future)append(row,true);
    need(frames.size()==static_cast<std::size_t>(wanted-1)&&*frames.begin()==1&&*frames.rbegin()==wanted-1,"Reviewed CSV frame range incomplete");
    for(const auto& edge:final["edges"])expected.emplace(edge["from_frame"].as<int>(),names.at(pre+edge["from_cell_id"].as<std::string>()),
        edge["to_frame"].as<int>(),names.at(pre+edge["to_cell_id"].as<std::string>()),edge["kind"].as<std::string>());
    need(actual==expected,"Export changed predicted connections across reviewed boundary");
    for(const auto& b:bindings)need(shaFile(b.first,options)==b.second,"Reviewed export input changed");
    writeNewBytes(target,encodeCsv(combined),options);const auto round=readCsv(target);need(round.fields==combined.fields&&round.rows==combined.rows,"Reviewed CSV round trip changed values");
    for(std::size_t i=0;i<prefix.size();++i)for(std::size_t j=0;j<gtTable.fields.size();++j)need(round.rows[i][j]==prefix[i].at(gtTable.fields[j]),"Original reviewed row values changed");
    YAML::Node receipt;receipt["schema"]="native_reviewed_extension_export_v1";receipt["csv"]=text(target.string());receipt["csv_sha256"]=text(shaFile(target,options));
    receipt["gt"]=text(gt.string());receipt["gt_sha256"]=text(bindings.at(gt));receipt["source"]=text(source.string());receipt["source_sha256"]=text(bindings.at(source));
    receipt["reviewed_prefix_end"]=anchor;receipt["prefix_rows_preserved"]=prefix.size();receipt["future_rows"]=future.size();receipt["future_edges_preserved"]=actual.size();
    receipt["manual_initialization"]=true;receipt["future_gt_reads"]=0;receipt["future_status"]="needs_review";receipt["original_gt_not_modified"]=true;receipt["replay_generated"]=false;
    receipt["validation_scope"]="Exact original prefix fields and native prediction geometry verified before identity mapping; installed Studio reader verified by regression";
    if(volumeAudit.IsDefined()&&!volumeAudit.IsNull())receipt["final_volume_audit"]=immutableCopy(pr["final_volume_audit"]);
    for(const auto& b:bindings)need(shaFile(b.first,options)==b.second,"Reviewed export input changed while publishing");
    writeNewBytes(receiptPath,canonicalJson(receipt)+"\n",options);return receipt;
}
}

