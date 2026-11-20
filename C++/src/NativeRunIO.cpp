#include "NativeRunIO.hpp"
#include "PythonJson.hpp"
#include <CommonCrypto/CommonDigest.h>
#include <array>
#include <atomic>
#include <cerrno>
#include <fcntl.h>
#include <iomanip>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <system_error>
#include <thread>
#include <sys/stat.h>
#include <unistd.h>
#ifdef __APPLE__
#include <sys/mount.h>
#include <sys/stdio.h>
#endif

namespace celluniverse::pipeline {
namespace {
using namespace assignment;
[[noreturn]] void ioError(const std::string& message) {
    throw std::system_error(errno, std::generic_category(), message);
}
struct Descriptor {
    int value = -1;
    explicit Descriptor(int fd) : value(fd) {}
    ~Descriptor() { if (value >= 0) close(value); }
    Descriptor(const Descriptor&) = delete;
    Descriptor& operator=(const Descriptor&) = delete;
    void finish() {
        const int closing = value; value = -1;
        if (close(closing)) ioError("Could not close file");
    }
};
std::string readBytes(const Path& path, std::size_t limit) {
    Descriptor fd(open(path.c_str(), O_RDONLY));
    if (fd.value < 0) ioError("Could not open " + path.string());
    struct stat status{};
    if (fstat(fd.value, &status)) ioError("Could not inspect " + path.string());
    if (!S_ISREG(status.st_mode)) throw std::invalid_argument("Expected regular file: " + path.string());
    if (status.st_size < 0 || static_cast<std::uint64_t>(status.st_size) > limit)
        throw std::length_error("JSON exceeds explicit input budget: " + path.string());
    std::string data;
    data.reserve(static_cast<std::size_t>(status.st_size));
    std::array<char, 65536> buffer{};
    for (;;) {
        const auto count = read(fd.value, buffer.data(), buffer.size());
        if (count < 0 && errno == EINTR) continue;
        if (count < 0) ioError("Could not read " + path.string());
        if (!count) break;
        const auto amount = static_cast<std::size_t>(count);
        if (amount > limit - data.size()) throw std::length_error("JSON grew beyond explicit input budget");
        data.append(buffer.data(), amount);
    }
    fd.finish();
    return data;
}
void progress(const IOOptions& options, const YAML::Node& row) {
    if (options.progress) options.progress(row);
}
bool transient(int code, bool retryMissing) {
    return (retryMissing && code == ENOENT) || code == EIO || code == ENODEV ||
           code == ENXIO || code == ESTALE || code == ETIMEDOUT;
}
void atomicBytes(const Path& path, const std::string& bytes, bool exclusive = false) {
    static std::atomic<unsigned long long> sequence{0};
    std::filesystem::create_directories(path.parent_path());
    const Path temp = path.parent_path() / ("." + path.filename().string() + "." +
        std::to_string(getpid()) + "." + std::to_string(sequence.fetch_add(1)) +
        (exclusive ? ".data" + path.extension().string() : ".partial"));
    Descriptor fd(open(temp.c_str(), O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW, 0600));
    if (fd.value < 0) ioError("Could not create stage temporary file");
    struct stat owned{};
    bool identified = fstat(fd.value, &owned) == 0;
    bool published = false;
    try {
        if (!identified) ioError("Could not identify stage temporary file");
        std::size_t offset = 0;
        while (offset < bytes.size()) {
            const auto n = write(fd.value, bytes.data() + offset, bytes.size() - offset);
            if (n < 0 && errno == EINTR) continue;
            if (n < 0) ioError("Could not write stage record");
            if (!n) throw std::runtime_error("Zero length write to stage record");
            offset += static_cast<std::size_t>(n);
        }
        int result;
        do { result = fsync(fd.value); } while (result < 0 && errno == EINTR);
        if (result) ioError("Could not sync stage record");
        if (fstat(fd.value, &owned)) ioError("Could not identify flushed stage record");
        fd.finish();
        if (exclusive) {
#ifdef __APPLE__
            const int publication = renamex_np(temp.c_str(), path.c_str(), RENAME_EXCL);
#else
            const int publication = link(temp.c_str(), path.c_str());
#endif
            if (publication == 0) {
                published = true;
#ifndef __APPLE__
                if (unlink(temp.c_str())) ioError("Could not remove published temporary name");
#endif
            } else {
                const int error = errno;
                if (error != ENOTSUP && error != EOPNOTSUPP && error != ENOSYS) ioError("Could not publish without replacing existing output");
                if (symlink(temp.filename().c_str(), path.c_str())) ioError("Could not publish complete output link");
            }
        } else if (rename(temp.c_str(), path.c_str())) ioError("Could not publish stage record");
        published = true;
        if (readBytes(path, bytes.size()) != bytes)
            throw std::runtime_error("Written stage content failed byte verification");
    } catch (...) {
        // The durable inode may be assigned only when an external disk flushes.
        // Compare while the open descriptor is still valid on failed writes.
        if (fd.value >= 0) identified = fstat(fd.value, &owned) == 0;
        struct stat current{};
        if (!published && identified && lstat(temp.c_str(), &current) == 0 &&
                current.st_dev == owned.st_dev && current.st_ino == owned.st_ino)
            unlink(temp.c_str());
        throw;
    }
}
}

void retryIO(const std::function<void()>& operation, const IOOptions& options, bool retryMissing) {
    for (std::size_t attempt = 0;; ++attempt) {
        try { operation(); return; }
        catch (const std::system_error& e) {
            if (!transient(e.code().value(), retryMissing) || attempt == options.retrySeconds.size()) throw;
            YAML::Node report; report["stage"] = "storage_retry";
            report["attempt"] = static_cast<unsigned long long>(attempt + 1);
            report["wait_seconds"] = options.retrySeconds[attempt];
            report["reason"] = text(e.what()); progress(options, report);
            std::this_thread::sleep_for(std::chrono::seconds(options.retrySeconds[attempt]));
        }
    }
}

void checkMount(const Path& path) {
    const auto normalized = std::filesystem::absolute(path).lexically_normal();
    auto it = normalized.begin();
    if (it == normalized.end() || *it++ != "/" || it == normalized.end() || *it++ != "Volumes" || it == normalized.end()) return;
    const Path mount = Path("/Volumes") / *it;
#ifdef __APPLE__
    struct statfs status{};
    if (statfs(mount.c_str(), &status)) ioError("External volume is unavailable");
    if (Path(status.f_mntonname).lexically_normal() != mount)
        throw std::system_error(ENODEV, std::generic_category(), "External volume is unavailable: " + mount.string());
#else
    struct stat current{}, parent{};
    if (stat(mount.c_str(), &current) || stat(mount.parent_path().c_str(), &parent)) ioError("External volume is unavailable");
    if (current.st_dev == parent.st_dev)
        throw std::system_error(ENODEV, std::generic_category(), "External volume is unavailable: " + mount.string());
#endif
}

std::string shaFile(const Path& path, const IOOptions& options) {
    std::string digest;
    retryIO([&] {
        checkMount(path);
        Descriptor fd(open(path.c_str(), O_RDONLY));
        if (fd.value < 0) ioError("Could not open file for hashing: " + path.string());
        CC_SHA256_CTX context; CC_SHA256_Init(&context);
        std::array<char, 65536> buffer{};
        for (;;) {
            const auto n = read(fd.value, buffer.data(), buffer.size());
            if (n < 0 && errno == EINTR) continue;
            if (n < 0) ioError("Could not hash complete file: " + path.string());
            if (!n) break;
            CC_SHA256_Update(&context, buffer.data(), static_cast<CC_LONG>(n));
        }
        fd.finish();
        unsigned char hash[CC_SHA256_DIGEST_LENGTH]; CC_SHA256_Final(hash, &context);
        std::ostringstream out; out << std::hex << std::setfill('0');
        for (unsigned char byte : hash) out << std::setw(2) << static_cast<unsigned>(byte);
        digest = out.str();
    }, options);
    return digest;
}

YAML::Node readJson(const Path& path, const IOOptions& options, bool retryMissing) {
    std::string data;
    retryIO([&] { checkMount(path); data = readBytes(path, options.jsonLimitBytes); }, options, retryMissing);
    return parseJson(data);
}
void writeJson(const Path& path, const YAML::Node& value, const IOOptions& options) {
    const auto absolute = std::filesystem::absolute(path).lexically_normal();
    const std::string data = canonicalJson(value) + '\n';
    if (data.size() > options.jsonLimitBytes) throw std::length_error("Stage JSON exceeds explicit output budget");
    retryIO([&] { checkMount(absolute); atomicBytes(absolute, data); }, options);
}
void writeNewBytes(const Path& path, const std::string& bytes, const IOOptions& options) {
    const auto absolute = std::filesystem::absolute(path).lexically_normal();
    // A successful publication followed by a read failure is intentionally not
    // retried as another publication: callers must verify the existing bytes.
    checkMount(absolute);
    struct stat existing{};
    if (lstat(absolute.c_str(), &existing) == 0) throw std::system_error(EEXIST, std::generic_category(), "Output already exists");
    if (errno != ENOENT) ioError("Could not inspect output");
    if (bytes.size() > options.jsonLimitBytes) throw std::length_error("Output exceeds explicit byte budget");
    atomicBytes(absolute, bytes, true);
}

StageStore::StageStore(Path output, const YAML::Node& stamp, IOOptions options)
    : output_(std::filesystem::absolute(output).lexically_normal()), stamp_(immutableCopy(stamp)), options_(std::move(options)) {}
YAML::Node StageStore::get(const std::string& name, const std::function<YAML::Node()>& compute) {
    const Path relative(name);
    if (relative.empty() || relative.is_absolute()) throw std::invalid_argument("Stage name must be a relative file path");
    for (const auto& component : relative) if (component == "..") throw std::invalid_argument("Unsafe stage name");
    const auto path = output_ / relative;
    YAML::Node saved, result;
    bool present = true;
    try { saved = readJson(path, options_, false); }
    catch (const std::system_error& e) { if (e.code().value() != ENOENT) throw; present = false; }
    if (present) {
        if (canonicalJson(saved["stamp"]) != canonicalJson(stamp_))
            throw std::invalid_argument("Source or input changed; use a new output directory: " + path.string());
        if (sha256(canonicalJson(saved["result"])) != saved["result_sha256"].as<std::string>())
            throw std::invalid_argument("Stage content failed verification: " + path.string());
        result = immutableCopy(saved["result"]);
        YAML::Node report; report["stage"] = "stage_reused"; report["path"] = text(name); progress(options_, report);
    } else {
        const auto started = std::chrono::steady_clock::now();
        result = compute();
        const auto elapsed = std::chrono::duration<double>(std::chrono::steady_clock::now() - started).count();
        YAML::Node record; record["stamp"] = immutableCopy(stamp_); record["result"] = immutableCopy(result);
        record["result_sha256"] = text(sha256(canonicalJson(result))); record["elapsed_seconds"] = real(elapsed);
        writeJson(path, record, options_);
        YAML::Node report; report["stage"] = "stage_complete"; report["path"] = text(name); report["seconds"] = real(elapsed); progress(options_, report);
    }
    outputs_[name] = shaFile(path, options_);
    return result;
}
}
