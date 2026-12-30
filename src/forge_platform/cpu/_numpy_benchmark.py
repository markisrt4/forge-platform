"""! @brief Optional isolated NumPy comparison with preallocated outputs."""

import importlib
import os
import sys
import time


def main() -> int:
    """! @brief Run one validated NumPy trial using the native helper protocol.
    @return Zero for a checked result, three for missing NumPy, five for mismatch.
    """
    abi, op, variant, size, count, warm = sys.argv[1:7]
    cpu = int(sys.argv[7]) if len(sys.argv) == 8 else None
    if cpu is not None:
        try:
            if cpu not in os.sched_getaffinity(0):
                return 7
            os.sched_setaffinity(0, {cpu})
        except (AttributeError, OSError):
            return 7

    def pinned() -> bool:
        try:
            return cpu is None or os.sched_getaffinity(0) == {cpu}
        except OSError:
            return False

    n, passes, warmups = int(size), int(count), int(warm)
    if not (8 <= n <= 8388608 and n % 8 == 0 and 1 <= passes <= 256 and 1 <= warmups <= 16):
        return 2
    if op not in ("r", "c", "m") or variant != "numpy":
        return 2
    try:
        np = importlib.import_module("numpy")
    except ModuleNotFoundError as error:
        return 3 if error.name == "numpy" else 4
    indices = np.arange(n, dtype=np.int32)
    x = indices % 31 - 15
    y = indices % 23 - 11
    a = x.astype(np.float32) / np.float32(4)
    b = y.astype(np.float32) / np.float32(4)
    out = np.empty_like(a)
    if op == "c":
        expected = np.empty_like(a)
        expected[::2] = (x[::2] * y[::2] - x[1::2] * y[1::2]) / 16
        expected[1::2] = (x[::2] * y[1::2] + x[1::2] * y[::2]) / 16
        a, b, out = (v.view(np.complex64) for v in (a, b, out))
    elif op == "r":
        expected = (x * (y + 4)).astype(np.float32) / np.float32(16)
    else:
        expected = a.copy()

    def run(repeats: int) -> None:
        for _ in range(repeats):
            if op == "m":
                np.copyto(out, a)
            else:
                np.multiply(a, b, out=out)
                if op == "r":
                    np.add(out, a, out=out)

    if not pinned():
        return 7
    run(warmups)
    if not np.array_equal(expected, out.view(np.float32)):
        return 5
    out.fill(np.nan)
    if not pinned():
        return 7
    start = time.monotonic_ns()
    run(passes)
    elapsed = time.monotonic_ns() - start
    if not np.array_equal(expected, out.view(np.float32)):
        return 5
    if not pinned():
        return 7
    suffix = f" cpu={cpu}" if cpu is not None else ""
    print(f"forge-bench-v1 {abi} {op} numpy {n} {passes} {warmups} pass {elapsed}{suffix}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
