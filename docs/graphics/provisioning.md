# Graphics dependencies on Debian, Ubuntu and Termux

Planning is explicit and defaults to the runtime group. It reads the local
dpkg database and APT metadata. It does not refresh repositories. Select
each additional group explicitly.

| Group | Debian and Ubuntu | Android with Termux |
| --- | --- | --- |
| runtime | libegl1, libgl1, libgles2 | mesa |
| development | libegl-dev, libgles-dev, g++, make | mesa, clang, make |
| diagnostic | mesa-utils, vulkan-tools | mesa-demos, vulkan-tools |

```bash
forge-platform graphics provision --dry-run --group runtime --group development --group diagnostic --json
```

Review `installed`, `missing`, `unavailable`, `transaction` and `reason`.
The transaction includes required dependencies identified by APT.
Omit `--json` for labelled output. With installation privileges already
available, explicitly authorize just the intended groups, for example

```bash
forge-platform graphics provision --group runtime --group development --install
```

The Python equivalent is `provision_graphics(("runtime", "development"))`.
Only `install=True` authorizes changes. Each call plans from current state.
The installer rechecks package status after APT exits. A repeat with
satisfied dependencies does not call APT. It never invokes sudo, changes
repositories, installs recommended packages or requests a desktop session.
It rejects simulated removals, upgrades, unrelated configuration and
recognized desktop, kernel and driver packages. Do not change the package
database or repositories concurrently between simulation and execution.

| CLI exit | State |
| --- | --- |
| 0 | planned, satisfied or installed |
| 2 | invalid arguments |
| 3 | unsupported platform or unavailable dependency |
| 4 | tool error, rejected transaction or installation failure |

Package availability varies by distribution, architecture and configured
Termux repositories. If libraries exist outside the Termux mesa package,
the planner refuses to overlay them. Custom drivers, non-APT installations
and external header trees require maintainer review. The plan covers package
presence only. Build the [optional executable](qualification.md) separately.
No GLX display, working ICD or specific rendering outcome is implied.
