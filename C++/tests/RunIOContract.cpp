#include "NativeRunIO.hpp"
#include "PythonJson.hpp"
#include <cerrno>
#include <iostream>
#include <stdexcept>
#include <system_error>
#include <vector>
int main() {
    using namespace celluniverse::pipeline;
    IOOptions options; options.retrySeconds = {0, 0};
    int calls = 0, events = 0; options.progress = [&](const YAML::Node&) { ++events; };
    retryIO([&] { if (++calls < 3) throw std::system_error(EIO, std::generic_category()); }, options);
    if (calls != 3 || events != 2) throw std::runtime_error("Transient retries changed");
    for (int code : {ENOSPC, EACCES, EINVAL}) {
        calls = 0;
        try { retryIO([&] { ++calls; throw std::system_error(code, std::generic_category()); }, options); throw std::runtime_error("Accepted failure"); }
        catch (const std::system_error&) { if (calls != 1) throw std::runtime_error("Retried permanent error"); }
    }
    calls = 0;
    try { retryIO([&] { ++calls; throw std::system_error(ENOENT, std::generic_category()); }, options, false); throw std::runtime_error("Accepted missing file"); }
    catch (const std::system_error&) { if (calls != 1) throw std::runtime_error("Retried optional missing file"); }
    try { retryIO([] { throw std::bad_alloc(); }, options); throw std::runtime_error("Swallowed allocation error"); }
    catch (const std::bad_alloc&) {}
    try { checkMount("/Volumes/CellUniverse_Unmounted_Test_5f88/out.json"); throw std::runtime_error("Accepted absent mount"); }
    catch (const std::system_error&) {}
    std::cout << "Native run IO retry and resource contracts passed\n";
}
