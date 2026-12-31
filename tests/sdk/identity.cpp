//! Shared synthetic procfs/sysfs vectors. CTest runs in the SDK build tree.
#include <forge_platform/identity.hpp>
#include <algorithm>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <sstream>

namespace fs = std::filesystem;
using namespace forge::platform::cpu;

int main(int argc, char** argv) {
    if (argc != 2) return 1;
    std::ifstream vectors(argv[1]);
    std::string name, machine, expected;
    fs::path root;
    fs::path fixtures;
    for (unsigned i = 0; ; ++i) {
        fixtures = "identity-fixtures-" + std::to_string(i);
        if (fs::create_directory(fixtures)) break;
    }
    auto check = [&] {
        auto inventory = discover_identity(root.string(), root.string(), machine);
        auto id = deployment_identity(inventory);
        auto state = expected == "unavailable" ? IdentityState::unavailable :
                     expected == "partial" ? IdentityState::partial : IdentityState::complete;
        if (id.state != state ||
            id.fingerprint != (state == IdentityState::complete ? expected : "")) {
            std::cerr << name << " expected " << expected << " got " << id.fingerprint << '\n';
            return false;
        }
        return true;
    };
    for (std::string line; std::getline(vectors, line);) {
        if (line.empty()) continue;
        if (line.front() == '@') {
            if (!name.empty() && !check()) return 1;
            std::istringstream header(line.substr(1));
            if (!(header >> name >> machine >> expected)) return 1;
            root = fixtures / name;
            continue;
        }
        auto sep = line.find(' ');
        auto path = root / line.substr(0, sep);
        fs::create_directories(path.parent_path());
        auto text = line.substr(sep + 1);
        std::replace(text.begin(), text.end(), '|', '\n');
        std::ofstream file(path);
        if (!(file << text << std::endl)) return 1;
    }
    return !name.empty() && vectors.eof() && check() ? 0 : 1;
}
