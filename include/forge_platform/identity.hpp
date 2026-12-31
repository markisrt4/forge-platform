#pragma once
#include <string>
#include <vector>

namespace forge::platform::cpu {
enum class IdentityState { complete, partial, unavailable };

/// Raw cpuinfo fields. Empty strings and negative indices indicate missing data.
struct CpuIdentity {
    int cpu{-1};
    std::string vendor, family, model_id, stepping;
    std::string implementer, architecture, variant, part, revision;
};

struct CpuCore {
    int cpu{-1}, package_id{-1}, core_id{-1}, cluster_id{-1}, capacity{-1};
    std::vector<int> thread_siblings;
};

/// Hardware evidence only. No execution authorization.
struct CpuInventory {
    std::string architecture;
    bool guest{};
    std::vector<CpuIdentity> processors;
    std::vector<int> present;
    std::vector<CpuCore> cores;
};

/// Read procfs and sysfs. An empty machine selects the kernel machine name.
[[nodiscard]] CpuInventory discover_identity(const std::string& proc = "/proc",
                                            const std::string& sys = "/sys",
                                            std::string machine = {});

struct DeploymentIdentity {
    IdentityState state;
    std::string fingerprint; ///< Empty unless complete.
};

[[nodiscard]] DeploymentIdentity deployment_identity(const CpuInventory& inventory);
} // namespace forge::platform::cpu
