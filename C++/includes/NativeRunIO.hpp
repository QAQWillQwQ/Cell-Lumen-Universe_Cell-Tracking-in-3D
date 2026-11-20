#pragma once
#include <yaml-cpp/yaml.h>
#include <chrono>
#include <filesystem>
#include <functional>
#include <map>
#include <string>
#include <vector>

namespace celluniverse::pipeline {
using Path = std::filesystem::path;
using Progress = std::function<void(const YAML::Node&)>;
struct IOOptions {
    std::vector<unsigned> retrySeconds{1, 2, 4, 8, 15, 20, 30};
    std::size_t jsonLimitBytes = 512ULL * 1024 * 1024;
    Progress progress;
};
// Retry transient failures at the same path. Disk full, permissions, bad data
// and failed hashes are never interpreted as incomplete biological evidence.
void retryIO(const std::function<void()>& operation, const IOOptions& = {}, bool retryMissing = true);
void checkMount(const Path&);
std::string shaFile(const Path&, const IOOptions& = {});
YAML::Node readJson(const Path&, const IOOptions& = {}, bool retryMissing = true);
void writeJson(const Path&, const YAML::Node&, const IOOptions& = {});
// Publish complete bytes without replacing an existing name. On external
// filesystems without exclusive rename, the final path can be a relative link
// to an immutable hidden .data file. Keep both, or copy with dereferencing.
void writeNewBytes(const Path&, const std::string&, const IOOptions& = {});

class StageStore {
public:
    StageStore(Path output, const YAML::Node& stamp, IOOptions = {});
    YAML::Node get(const std::string& name, const std::function<YAML::Node()>& compute);
    const std::map<std::string, std::string>& outputs() const noexcept { return outputs_; }
private:
    Path output_;
    YAML::Node stamp_;
    IOOptions options_;
    std::map<std::string, std::string> outputs_;
};
}
