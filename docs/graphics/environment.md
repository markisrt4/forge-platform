# Environment proposals

Use graphics env --profile hardware --api opengl --minimum 4.3 --json to inspect a proposal. Add --verify to test the proposed Zink override in a child process. Existing conflicting values are rejected, not replaced. The initial rule applies only to an observed EGL Zink renderer and checks the surfaceless path against the same renderer and minimum version. No other driver overrides are proposed. A successful context observation is not native rendering qualification or a guarantee of windowed presentation. No shell files or parent environment are modified.

Utility execution on Linux/Termux now uses a bounded pipe (1 MiB), deadline and process-group termination on timeout or overflow. Windows support requires a separate implementation.
