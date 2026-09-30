#pragma once
#include <cerrno>
#include <chrono>
#include <csignal>
#include <fcntl.h>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>
#if defined(__APPLE__) || defined(__linux__)
#include <spawn.h>
#include <sys/wait.h>
#include <unistd.h>
extern char **environ;
#endif
namespace NeuralControllerProcess {
inline void run(const std::vector<std::string> &arguments, int timeoutSeconds) {
#if defined(__APPLE__) || defined(__linux__)
    if (timeoutSeconds <= 0) throw std::runtime_error("Invalid neural timeout");
    std::vector<char *> argv; for (const auto &argument : arguments) argv.push_back(const_cast<char *>(argument.c_str())); argv.push_back(nullptr);
    posix_spawn_file_actions_t actions; posix_spawn_file_actions_init(&actions);
    posix_spawn_file_actions_addopen(&actions, STDOUT_FILENO, "/dev/null", O_WRONLY, 0);
    posix_spawn_file_actions_addopen(&actions, STDERR_FILENO, "/dev/null", O_WRONLY, 0);
    posix_spawnattr_t attributes; posix_spawnattr_init(&attributes);
    posix_spawnattr_setflags(&attributes, POSIX_SPAWN_SETPGROUP); posix_spawnattr_setpgroup(&attributes, 0);
    pid_t pid = 0; const int error = posix_spawn(&pid, argv[0], &actions, &attributes, argv.data(), environ);
    posix_spawn_file_actions_destroy(&actions); posix_spawnattr_destroy(&attributes);
    if (error) throw std::runtime_error("Cannot start configured Python, errno=" + std::to_string(error));
    const auto start = std::chrono::steady_clock::now(); int status = 0;
    while (true) {
        const auto waited = waitpid(pid, &status, WNOHANG);
        if (waited == pid) break;
        if (waited < 0 && errno != EINTR) throw std::runtime_error("waitpid failed");
        if (std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count() > timeoutSeconds) {
            kill(-pid, SIGKILL); while (waitpid(pid, &status, 0) < 0 && errno == EINTR) {}
            throw std::runtime_error("Neural runtime timed out; original baseline preserved");
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(50));
    }
    if (!WIFEXITED(status) || WEXITSTATUS(status) != 0) throw std::runtime_error("Neural runtime failed; inspect response.json");
#else
    throw std::runtime_error("Neural bridge requires POSIX structured process execution");
#endif
}

}
