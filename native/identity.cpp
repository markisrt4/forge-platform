#include <forge_platform/identity.hpp>
#include <algorithm>
#include <charconv>
#include <fstream>
#include <map>
#include <set>
#include <sstream>
#ifdef __linux__
#include <sys/utsname.h>
#endif

namespace forge::platform::cpu {
namespace {
std::string trim(const std::string& s) {
    auto start = s.find_first_not_of(" \t\r\n");
    return start == s.npos ? "" : s.substr(start, s.find_last_not_of(" \t\r\n") - start + 1);
}

std::string read_text(const std::string& path) {
    std::ifstream input(path);
    std::ostringstream out;
    out << input.rdbuf();
    return trim(out.str());
}

int number(const std::string& s) {
    int n{};
    auto end = s.data() + s.size();
    auto result = std::from_chars(s.data(), end, n);
    return result.ec == std::errc{} && result.ptr == end && n >= 0 ? n : -1;
}

std::vector<int> cpu_list(std::string text) {
    std::replace(text.begin(), text.end(), ',', ' ');
    std::istringstream input(text);
    std::set<int> ids;
    for (std::string token; input >> token;) {
        auto dash = token.find('-');
        int low = number(token.substr(0, dash));
        int high = dash == token.npos ? low : number(token.substr(dash + 1));
        if (low < 0 || high < low || high >= 1048576) return {};
        for (int i = low; i <= high; ++i) ids.insert(i);
    }
    return {ids.begin(), ids.end()};
}

void processors(CpuInventory& result, std::istream& input) {
    std::map<std::string, std::string> row;
    auto flush = [&] {
        if (row.count("Hypervisor vendor")) result.guest = true;
        std::istringstream flags(row["flags"]);
        for (std::string flag; flags >> flag;)
            if (flag == "hypervisor") result.guest = true;
        if (row.count("processor") || row.count("Processor") || row.count("model name") ||
            row.count("vendor_id") || row.count("CPU implementer") || row.count("CPU part")) {
            result.processors.push_back({
                number(row["processor"]), row["vendor_id"], row["cpu family"], row["model"],
                row["stepping"], row["CPU implementer"], row["CPU architecture"],
                row["CPU variant"], row["CPU part"], row["CPU revision"]});
        }
        row.clear();
    };
    for (std::string line; std::getline(input, line);) {
        if (trim(line).empty()) {
            flush();
            continue;
        }
        auto sep = line.find(':');
        if (sep == line.npos) continue;
        auto value = trim(line.substr(sep + 1));
        if (!value.empty()) row[trim(line.substr(0, sep))] = value;
    }
    flush();
    std::sort(result.processors.begin(), result.processors.end(),
              [](const auto& a, const auto& b) { return a.cpu < b.cpu; });
}
} // namespace

CpuInventory discover_identity(const std::string& proc, const std::string& sys,
                               std::string machine) {
#ifdef __linux__
    struct utsname info{};
    if (machine.empty() && uname(&info) == 0) machine = info.machine;
#endif
    CpuInventory result;
    result.architecture = machine;
    std::ifstream input(proc + "/cpuinfo");
    processors(result, input);
    if (!read_text(sys + "/hypervisor/type").empty()) result.guest = true;
    const auto root = sys + "/devices/system/cpu/";
    result.present = cpu_list(read_text(root + "present"));
    auto ids = result.present;
    if (ids.empty()) ids = cpu_list(read_text(root + "online"));
    if (ids.empty()) ids = cpu_list(read_text(root + "possible"));
    for (int cpu : ids) {
        auto base = root + "cpu" + std::to_string(cpu) + "/";
        auto path = base + "topology/";
        auto siblings = cpu_list(read_text(path + "thread_siblings_list"));
        if (siblings.empty()) siblings = cpu_list(read_text(path + "core_cpus_list"));
        result.cores.push_back({cpu, number(read_text(path + "physical_package_id")),
                                number(read_text(path + "core_id")),
                                number(read_text(path + "cluster_id")),
                                number(read_text(base + "cpu_capacity")), siblings});
    }
    return result;
}

namespace {
std::string processor_key(const CpuIdentity& row, const std::string& arch) {
    std::string key;
    std::vector<std::string> fields;
    if (arch == "x86_64") {
        if (row.vendor.empty() || row.vendor.find_first_not_of(
                "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-") !=
                std::string::npos) return {};
        key = row.vendor;
        fields = {row.family, row.model_id, row.stepping};
    } else if (arch == "aarch64" || arch == "arm" || arch == "armv7l" || arch == "armv8l") {
        fields = {row.implementer, row.architecture, row.part, row.variant, row.revision};
    } else return {};

    for (const auto& field : fields) {
        bool hex = field.rfind("0x", 0) == 0 || field.rfind("0X", 0) == 0;
        auto begin = field.data() + (hex ? 2 : 0);
        auto end = field.data() + field.size();
        unsigned value{};
        auto parsed = std::from_chars(begin, end, value, hex ? 16 : 10);
        if (parsed.ec != std::errc{} || parsed.ptr != end || value > 2147483647) return {};
        if (!key.empty()) key += '.';
        key += std::to_string(value);
    }
    return key;
}

using Keys = std::vector<std::string>;
std::string group(Keys children) {
    std::sort(children.begin(), children.end());
    std::string result = "[";
    for (const auto& child : children) {
        if (result.size() > 1) result += ',';
        result += child;
    }
    return result + "]";
}
} // namespace

DeploymentIdentity deployment_identity(const CpuInventory& inventory) {
    if (inventory.processors.empty()) return {IdentityState::unavailable, {}};
    const DeploymentIdentity partial{IdentityState::partial, {}};
    std::set<int> present(inventory.present.begin(), inventory.present.end());
    if (present.size() != inventory.processors.size() || present.size() != inventory.cores.size())
        return partial;

    std::map<int, std::string> keys;
    for (const auto& row : inventory.processors) {
        auto key = processor_key(row, inventory.architecture);
        if (row.cpu < 0 || !present.count(row.cpu) || key.empty() ||
            !keys.emplace(row.cpu, key).second) return partial;
    }

    using Threads = std::map<int, std::set<int>>;
    std::map<int, std::map<int, Threads>> packages;
    bool clustered = inventory.cores.front().cluster_id >= 0;
    for (const auto& c : inventory.cores) {
        if (!present.erase(c.cpu) || c.package_id < 0 || c.core_id < 0 ||
            c.cluster_id < -1 || clustered != (c.cluster_id >= 0)) return partial;
        packages[c.package_id][c.cluster_id][c.core_id].insert(c.cpu);
    }
    for (const auto& c : inventory.cores) {
        std::set<int> siblings(c.thread_siblings.begin(), c.thread_siblings.end());
        if (siblings != packages[c.package_id][c.cluster_id][c.core_id]) return partial;
    }

    Keys sockets;
    for (const auto& package : packages) {
        Keys clusters;
        for (const auto& cluster : package.second) {
            Keys cores;
            for (const auto& core : cluster.second) {
                Keys threads;
                for (int cpu : core.second) threads.push_back(keys.at(cpu));
                cores.push_back(group(threads));
            }
            clusters.push_back((clustered ? "" : "?") + group(cores));
        }
        sockets.push_back(group(clusters));
    }
    auto scope = inventory.guest ? "/guest/" : "/physical/";
    return {IdentityState::complete, "cpu-v1/" + inventory.architecture + scope + group(sockets)};
}
} // namespace forge::platform::cpu
