# Initial graphics verification

Run forge-platform graphics verify --json. This is a separate v1 report from detect. It invokes eglinfo -B, vulkaninfo --summary and (with DISPLAY) glxinfo -B, each with a 20 second timeout. The runner stops the process group if merged output exceeds 1 MiB. No environment overrides or installations.

EGL preserves platform-specific successes despite a nonzero exit. Vulkan enumerates devices, not rendering success. Renderer classes are heuristic descriptions, not performance or hardware qualification. GLX without DISPLAY is unavailable. The command exit code currently indicates report generation, not qualification success. Qualification remains not_tested. The separate [native qualification command](qualification.md) checks offscreen rendering. Presentation remains untested.
