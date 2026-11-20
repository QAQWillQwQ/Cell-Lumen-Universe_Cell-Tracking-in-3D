#include "PythonJson.hpp"
#include "SceneEvidence.hpp"
#include <CommonCrypto/CommonDigest.h>
#include <algorithm>
#include <charconv>
#include <cmath>
#include <cstdlib>
#include <iomanip>
#include <limits>
#include <map>
#include <memory>
#include <regex>
#include <sstream>
#include <stdexcept>

namespace celluniverse::assignment {
YAML::Node real(double x) { YAML::Node n(x); n.SetTag("tag:yaml.org,2002:float"); return n; }
YAML::Node text(const std::string& s) { YAML::Node n(s); n.SetTag("tag:yaml.org,2002:str"); return n; }
namespace {
bool boolean(const YAML::Node& n,bool& out) {
    if(!n.IsScalar()||n.Tag()=="!"||n.Tag()=="tag:yaml.org,2002:str") return false;
    const auto s=n.Scalar();
    for(const char* v:{"true","True","TRUE","yes","Yes","YES","on","On","ON"}) if(s==v) { out=true; return true; }
    for(const char* v:{"false","False","FALSE","no","No","NO","off","Off","OFF"}) if(s==v) { out=false; return true; }
    return false;
}
std::string integer(const YAML::Node& n) {
    auto s=n.Scalar(); s.erase(std::remove(s.begin(),s.end(),'_'),s.end());
    bool negative=false; if(!s.empty()&&(s[0]=='-'||s[0]=='+')) { negative=s[0]=='-'; s.erase(0,1); }
    int base=10; std::size_t start=0;
    if(s.size()>2&&s[0]=='0'&&(s[1]=='x'||s[1]=='b')) { base=s[1]=='x'?16:2; start=2; }
    else if(n.Tag()!="tag:yaml.org,2002:int"&&s.size()>1&&s[0]=='0') base=8;
    if(base!=10) {
        const auto value=std::stoull(s.substr(start),nullptr,base); s=std::to_string(value);
    }
    const auto first=s.find_first_not_of('0'); s=first==std::string::npos?"0":s.substr(first);
    return negative&&s!="0"?"-"+s:s;
}
std::string floating(double x) {
    if(!std::isfinite(x)) throw std::invalid_argument("Out of range float values are not JSON compliant");
    char buffer[128]; const auto written=std::to_chars(buffer,buffer+sizeof(buffer),x,std::chars_format::scientific);
    if(written.ec!=std::errc()) throw std::runtime_error("Could not format checkpoint number");
    std::string s(buffer,written.ptr); const auto e=s.find('e'); const int exponent=std::stoi(s.substr(e+1));
    std::string digits=s.substr(0,e),sign;
    if(digits[0]=='-') { sign="-"; digits.erase(0,1); }
    digits.erase(std::remove(digits.begin(),digits.end(),'.'),digits.end());
    if(exponent>=-4&&exponent<16) {
        const int position=exponent+1;
        if(position<=0) return sign+"0."+std::string(-position,'0')+digits;
        if(position>=static_cast<int>(digits.size())) return sign+digits+std::string(position-digits.size(),'0')+".0";
        return sign+digits.substr(0,position)+"."+digits.substr(position);
    }
    std::string mantissa=digits.substr(0,1); if(digits.size()>1) mantissa+="."+digits.substr(1);
    auto power=std::to_string(std::abs(exponent)); if(power.size()<2) power="0"+power;
    return sign+mantissa+"e"+(exponent<0?"-":"+")+power;
}
void utf8(std::string& s,unsigned code) {
    if(code<=0x7f) s.push_back(static_cast<char>(code));
    else if(code<=0x7ff) { s.push_back(0xc0|(code>>6)); s.push_back(0x80|(code&63)); }
    else if(code<=0xffff) { s.push_back(0xe0|(code>>12)); s.push_back(0x80|((code>>6)&63)); s.push_back(0x80|(code&63)); }
    else { s.push_back(0xf0|(code>>18)); s.push_back(0x80|((code>>12)&63)); s.push_back(0x80|((code>>6)&63)); s.push_back(0x80|(code&63)); }
}
void escaped(std::string& out,unsigned code) {
    static const char hex[]="0123456789abcdef"; out+="\\u";
    for(int shift=12;shift>=0;shift-=4) out.push_back(hex[(code>>shift)&15]);
}
std::string quoted(const std::string& s) {
    std::string out="\"";
    for(std::size_t i=0;i<s.size();) {
        unsigned c=static_cast<unsigned char>(s[i++]);
        if(c<128) {
            switch(c) { case '"':out+="\\\"";break;case '\\':out+="\\\\";break;case '\b':out+="\\b";break;case '\f':out+="\\f";break;case '\n':out+="\\n";break;case '\r':out+="\\r";break;case '\t':out+="\\t";break;default:if(c<32||c==127) escaped(out,c);else out.push_back(c); }
        } else {
            unsigned value=0,count=0;
            if((c&0xe0)==0xc0) { value=c&31;count=1; }
            else if((c&0xf0)==0xe0) { value=c&15;count=2; }
            else if((c&0xf8)==0xf0) { value=c&7;count=3; }
            else throw std::invalid_argument("Invalid UTF8 checkpoint string");
            for(unsigned k=0;k<count;++k) { if(i==s.size()) throw std::invalid_argument("Truncated UTF8 string"); c=static_cast<unsigned char>(s[i++]); if((c&0xc0)!=0x80) throw std::invalid_argument("Invalid UTF8 continuation"); value=(value<<6)|(c&63); }
            if(value<=0xffff) escaped(out,value);
            else if(value<=0x10ffff) { value-=0x10000; escaped(out,0xd800+(value>>10)); escaped(out,0xdc00+(value&1023)); }
            else throw std::invalid_argument("Invalid Unicode codepoint");
        }
    }
    return out+'"';
}
std::string encode(const YAML::Node& n,unsigned depth=0) {
    if(depth>256) throw std::invalid_argument("Checkpoint JSON nesting too deep");
    if(!n.IsDefined()||n.IsNull()) return "null";
    if(n.IsSequence()) { std::string out="["; bool first=true; for(const auto& v:n) { if(!first) out+=','; first=false;out+=encode(v,depth+1); } return out+"]"; }
    if(n.IsMap()) {
        std::map<std::string,std::shared_ptr<const YAML::Node>> values;
        for(const auto& item:n) { if(!item.first.IsScalar()) throw std::invalid_argument("JSON object keys must be strings"); values.emplace(item.first.as<std::string>(),std::make_shared<const YAML::Node>(item.second)); }
        std::string out="{"; bool first=true; for(const auto& item:values) { if(!first) out+=',';first=false;out+=quoted(item.first)+":"+encode(*item.second,depth+1); } return out+"}";
    }
    if(n.Tag()=="!"||n.Tag()=="tag:yaml.org,2002:str") return quoted(n.Scalar());
    bool b=false; if(boolean(n,b)) return b?"true":"false";
    if(integerNode(n)) return integer(n);
    if(n.Tag()=="tag:yaml.org,2002:float"||!scene::isSceneName(n)) return floating(number(n));
    return quoted(n.Scalar());
}
class Parser {
    const std::string& s; std::size_t p=0;
    void ws() { while(p<s.size()&&(s[p]==' '||s[p]=='\n'||s[p]=='\r'||s[p]=='\t')) ++p; }
    void expect(char c) { ws();if(p==s.size()||s[p++]!=c) throw std::invalid_argument("Malformed JSON input"); }
    unsigned hex() { if(p+4>s.size()) throw std::invalid_argument("Short JSON Unicode escape"); unsigned x=0;for(int i=0;i<4;++i) { const char c=s[p++];x<<=4;if(c>='0'&&c<='9')x+=c-'0';else if(c>='a'&&c<='f')x+=c-'a'+10;else if(c>='A'&&c<='F')x+=c-'A'+10;else throw std::invalid_argument("Invalid JSON Unicode escape"); } return x; }
    std::string string() {
        expect('"');std::string out;
        while(p<s.size()) { unsigned char c=s[p++];if(c=='"')return out;if(c<32)throw std::invalid_argument("JSON string contains control character");if(c!='\\'){out.push_back(c);continue;}if(p==s.size())break;c=s[p++];switch(c){case '"':out+='"';break;case '\\':out+='\\';break;case '/':out+='/';break;case 'b':out+='\b';break;case 'f':out+='\f';break;case 'n':out+='\n';break;case 'r':out+='\r';break;case 't':out+='\t';break;case 'u':{unsigned v=hex();if(v>=0xd800&&v<=0xdbff){if(p+2>s.size()||s[p++]!='\\'||s[p++]!='u')throw std::invalid_argument("Missing JSON surrogate pair");unsigned w=hex();if(w<0xdc00||w>0xdfff)throw std::invalid_argument("Invalid JSON surrogate pair");v=0x10000+((v-0xd800)<<10)+(w-0xdc00);}else if(v>=0xdc00&&v<=0xdfff)throw std::invalid_argument("Unpaired JSON low surrogate");utf8(out,v);break;}default:throw std::invalid_argument("Invalid JSON string escape");} }
        throw std::invalid_argument("Unterminated JSON string");
    }
    YAML::Node value(unsigned depth) {
        if(depth>256)throw std::invalid_argument("JSON nesting too deep");ws();if(p==s.size())throw std::invalid_argument("Missing JSON value");
        if(s[p]=='"')return text(string());
        if(s[p]=='{'){++p;YAML::Node out(YAML::NodeType::Map);ws();if(p<s.size()&&s[p]=='}'){++p;return out;}while(true){const auto key=string();expect(':');out[key]=value(depth+1);ws();if(p<s.size()&&s[p]=='}'){++p;return out;}expect(',');}}
        if(s[p]=='['){++p;YAML::Node out(YAML::NodeType::Sequence);ws();if(p<s.size()&&s[p]==']'){++p;return out;}while(true){out.push_back(value(depth+1));ws();if(p<s.size()&&s[p]==']'){++p;return out;}expect(',');}}
        for(const auto& literal: {std::string("true"),std::string("false"),std::string("null")})if(s.compare(p,literal.size(),literal)==0){p+=literal.size();return literal=="null"?YAML::Node(YAML::NodeType::Null):YAML::Node(literal=="true");}
        const auto start=p;if(s[p]=='-')++p;while(p<s.size()&&s[p]>='0'&&s[p]<='9')++p;
        bool floating=false;if(p<s.size()&&s[p]=='.'){floating=true;++p;while(p<s.size()&&s[p]>='0'&&s[p]<='9')++p;}if(p<s.size()&&(s[p]=='e'||s[p]=='E')){floating=true;++p;if(p<s.size()&&(s[p]=='+'||s[p]=='-'))++p;while(p<s.size()&&s[p]>='0'&&s[p]<='9')++p;}
        const auto token=s.substr(start,p-start);static const std::regex numeric("-?(0|[1-9][0-9]*)([.][0-9]+)?([eE][+-]?[0-9]+)?");if(!std::regex_match(token,numeric))throw std::invalid_argument("Invalid JSON number");YAML::Node out(token);out.SetTag(floating?"tag:yaml.org,2002:float":"tag:yaml.org,2002:int");return out;
    }
public:explicit Parser(const std::string& input):s(input){} YAML::Node parse(){auto out=value(0);ws();if(p!=s.size())throw std::invalid_argument("Trailing JSON content");return out;}
};
}
bool integerNode(const YAML::Node& n) {
    if(!n.IsScalar()||n.Tag()=="!"||n.Tag()=="tag:yaml.org,2002:str"||n.Tag()=="tag:yaml.org,2002:float") return false;
    bool b;if(boolean(n,b))return false;
    if(n.Tag()=="tag:yaml.org,2002:int")return true;
    static const std::regex pattern("[+-]?(0b[01_]+|0x[0-9a-fA-F_]+|[0-9][0-9_]*)");return std::regex_match(n.Scalar(),pattern);
}
double number(const YAML::Node& n) { bool b;if(boolean(n,b))return b?1:0;try{return n.as<double>();}catch(const YAML::BadConversion&){const auto s=n.Scalar();char* end=nullptr;const double out=std::strtod(s.c_str(),&end);if(end==s.c_str()||*end)throw std::invalid_argument("Invalid numeric value");return out;} }
std::string canonicalJson(const YAML::Node& n) { return encode(n); }
YAML::Node parseJson(const std::string& s) { return Parser(s).parse(); }
YAML::Node immutableCopy(const YAML::Node& n) { return parseJson(canonicalJson(n)); }
std::string sha256(const std::string& bytes) {
    CC_SHA256_CTX context;CC_SHA256_Init(&context);std::size_t offset=0;
    while(offset<bytes.size()){const auto count=std::min(bytes.size()-offset,static_cast<std::size_t>(std::numeric_limits<CC_LONG>::max()));CC_SHA256_Update(&context,bytes.data()+offset,static_cast<CC_LONG>(count));offset+=count;}
    unsigned char hash[CC_SHA256_DIGEST_LENGTH];CC_SHA256_Final(hash,&context);std::ostringstream out;out<<std::hex<<std::setfill('0');for(auto c:hash)out<<std::setw(2)<<unsigned(c);return out.str();
}
}
