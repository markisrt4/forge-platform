# Initial graphics verification

Run forge-platform graphics verify --json. This is a separate draft v1 report from detect. It invokes eglinfo -B, vulkaninfo --summary and (with DISPLAY) glxinfo -B, each with a 20 second timeout. Output parsing is limited to 1 MiB per command; temporary output is not yet hard size-limited during execution. No environment overrides or installations.

EGL preserves platform-specific successes despite a nonzero exit. Vulkan enumerates devices, not rendering success. Renderer classes are heuristic descriptions, not performance or hardware qualification. GLX without DISPLAY is unavailable. The command exit code currently indicates report generation, not qualification success. Qualification remains not_tested. Native shader, framebuffer and presentation tests are pending.
