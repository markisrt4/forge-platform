# Candidate selection (draft v1)

Example: forge-platform graphics profile --profile hardware --api opengl --minimum 4.3 --json

Profiles auto, hardware, headless, software, virtual and diagnostic filter observed candidates by API and minimum version. Auto ranks hardware before virtual before explicitly allowed software. Unknown renderers are excluded except for diagnostic. Software is opt-in. Headless requires observed EGL device or surfaceless context; Vulkan enumeration alone cannot establish headless support. Diagnostic returns matching candidates without selection.

A selected candidate is evidence, not a configured or qualified application context. No environment variables are changed or recommended yet. Consumers must create and verify their own contexts. Vulkan records carry device_enumerated rather than context_observed. Exit 3 means no matching candidate, 2 means invalid CLI arguments, 0 means a report with matches. Native qualification and stable contract acceptance remain pending.
