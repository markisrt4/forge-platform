"""! @brief Child-only numerical package metadata queries. No numerical workloads."""

import importlib
import json
import os
import re
import sys
from contextlib import suppress
from typing import Any, TypedDict


class _PoolDetails(TypedDict, total=False):
    source: str
    configuration: str | None
    library: str


class ThreadPool(_PoolDetails):
    """! @brief Loaded native runtime and read-only thread settings."""

    api: str | None
    backend: str | None
    version: str | None
    architecture: str | None
    threading_layer: str | None
    threads: int | None


class _FFTDetails(TypedDict, total=False):
    fft_frontend: str | None
    fft_backend: str | None
    fft_backend_source: str | None


class LibraryEvidence(_FFTDetails):
    """! @brief Versioned transport payload for one interpreter and package."""

    schema_version: int
    name: str
    version: str | None
    blas_build: str | None
    lapack_build: str | None
    blas_provider: str | None
    fft_module: str | None
    fft_workers: int | None
    baseline: list[str] | None
    dispatch: list[str] | None
    cpu_features: dict[str, bool] | None
    selected: dict[str, str] | None
    pools: list[ThreadPool] | None
    loaded: list[str] | None


def _text(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


def _count(value: object) -> int | None:
    return value if type(value) is int and value > 0 else None


def _build(config: Any, key: str) -> str | None:
    # NumPy 2 and Meson SciPy use CONFIG. Older NumPy uses get_info.
    dependencies = getattr(config, "CONFIG", {}).get("Build Dependencies", {})
    entry = dependencies.get(key) or {}
    if entry.get("name") and entry.get("found") is not False:
        return _text(entry["name"])
    lookup = getattr(config, "get_info", None)
    if lookup:
        for suffix in ("_opt_info", "_ilp64_opt_info", "_info"):
            names = lookup(key + suffix).get("libraries")
            if names:
                return ",".join(sorted(set(map(str, names))))
    return None


def _pools() -> list[ThreadPool]:
    pools = []
    for entry in importlib.import_module("threadpoolctl").threadpool_info():
        pools.append(
            ThreadPool(
                source="threadpoolctl",
                api=_text(entry.get("user_api")),
                backend=_text(entry.get("internal_api")),
                version=_text(entry.get("version")),
                architecture=_text(entry.get("architecture")),
                threading_layer=_text(entry.get("threading_layer")),
                threads=_count(entry.get("num_threads")),
            )
        )
    return sorted(pools, key=lambda row: json.dumps(row, sort_keys=True))


def _loaded() -> list[str]:
    names = set()
    with open("/proc/self/maps", encoding="utf-8", errors="replace") as maps:
        for line in maps:
            name = line.rstrip().rsplit("/", 1)[-1]
            if ".so" in name and any(
                token in name.lower()
                for token in (
                    "blas",
                    "lapack",
                    "mkl",
                    "fftw",
                    "pocketfft",
                    "libomp",
                    "libgomp",
                    "libiomp",
                    "blis",
                )
            ):
                names.add(name)
    return sorted(names)


def _openblas_paths() -> list[str]:
    """! @brief Select only executable file mappings of OpenBLAS shared objects."""
    paths = set()
    with open("/proc/self/maps", encoding="utf-8", errors="replace") as maps:
        for line in maps:
            fields = line.rstrip().split(maxsplit=5)
            if len(fields) != 6 or "x" not in fields[1] or not fields[5].startswith("/"):
                continue
            if re.fullmatch(
                r"lib(?:scipy_)?openblas[\w.-]*\.so(?:\.\d+)*", os.path.basename(fields[5])
            ):
                paths.add(fields[5])
    return sorted(paths)


def _openblas() -> list[ThreadPool]:
    """! @brief Read only OpenBLAS getters in the isolated package process.
    @return Pool observations from already loaded objects. No library search,
    new loads, environment updates or thread setters are permitted.
    """
    import ctypes

    no_load = getattr(os, "RTLD_NOLOAD", 0)
    if not no_load:
        return []
    pools = []
    for path in _openblas_paths():
        try:
            handle = ctypes.CDLL(path, mode=no_load | os.RTLD_LOCAL | os.RTLD_NOW)
        except OSError:
            continue
        for prefix in ("openblas_", "scipy_openblas_"):
            for suffix in ("", "64_", "_64_"):
                config = None
                count = None
                with suppress(AttributeError, OSError, ValueError):
                    getter = getattr(handle, prefix + "get_config" + suffix)
                    getter.argtypes = []
                    getter.restype = ctypes.c_char_p
                    value = getter()
                    if value:
                        config = _text(value[:512].decode("ascii", errors="replace").strip())
                with suppress(AttributeError, OSError, ValueError):
                    threads = getattr(handle, prefix + "get_num_threads" + suffix)
                    threads.argtypes = []
                    threads.restype = ctypes.c_int
                    count = _count(threads())
                if config is not None or count is not None:
                    pools.append(
                        ThreadPool(
                            api="blas",
                            backend="openblas",
                            version=None,
                            architecture=None,
                            threading_layer=None,
                            threads=count,
                            source="openblas_getters",
                            configuration=config,
                            library=os.path.basename(path),
                        )
                    )
                    break
            else:
                continue
            break
    return pools


def _numpy(result: LibraryEvidence) -> None:
    for path in ("numpy._core._multiarray_umath", "numpy.core._multiarray_umath"):
        try:
            core = importlib.import_module(path)
        except ImportError:
            continue
        baseline = getattr(core, "__cpu_baseline__", None)
        dispatch = getattr(core, "__cpu_dispatch__", None)
        flags = getattr(core, "__cpu_features__", None)
        if baseline is not None:
            result["baseline"] = sorted(map(str, baseline))
        if dispatch is not None:
            result["dispatch"] = sorted(map(str, dispatch))
        if isinstance(flags, dict):
            result["cpu_features"] = {str(k): v for k, v in flags.items() if type(v) is bool}
        break


def _selected(result: LibraryEvidence) -> None:
    """! @brief Capture the current SIMD target for every reported signature."""
    introspect = importlib.import_module("numpy.lib.introspect")
    choices = introspect.opt_func_info()
    result["selected"] = {
        f"{func}/{signature}": str(data["current"])
        for func, types in choices.items()
        for signature, data in types.items()
        if _text(data.get("current"))
    }


def _fft(name: str, result: LibraryEvidence) -> None:
    if name == "pyfftw":
        result["fft_frontend"] = "pyfftw"
        result["fft_backend"] = "fftw"
        result["fft_backend_source"] = "pyfftw"
        result["fft_module"] = "pyfftw"
        config = getattr(sys.modules.get(name), "config", None)
        result["fft_workers"] = _count(getattr(config, "NUM_THREADS", None))
        return
    fft = importlib.import_module(name + ".fft")
    result["fft_frontend"] = name + ".fft"
    workers = getattr(fft, "get_workers", None)
    if workers:
        result["fft_workers"] = _count(workers())
    # A loaded provider is evidence of availability, not active dispatch.
    providers = sorted(
        key
        for key, module in sys.modules.copy().items()
        if module is not None and key.startswith(name + ".fft._pocketfft")
    )
    result["fft_module"] = (
        providers[0] if providers else _text(getattr(fft.fft, "__module__", None))
    )
    # SciPy may defer loading its default backend. Check only the package's
    # own implementation, never a transitive NumPy module in the same child.
    provider = name + ".fft._pocketfft"
    if providers:
        result["fft_backend_source"] = providers[0]
    else:
        importlib.import_module(provider)
        result["fft_backend_source"] = provider
    result["fft_backend"] = "pocketfft"


def inspect_package(name: str) -> LibraryEvidence:
    """! @brief Collect independent optional metadata in this short-lived child.
    @param name One allowed top-level package.
    @return JSON-safe evidence with null for inaccessible facilities.
    """
    module = importlib.import_module(name)
    result = LibraryEvidence(
        schema_version=1,
        name=name,
        version=_text(getattr(module, "__version__", None)),
        blas_build=None,
        lapack_build=None,
        blas_provider=None,
        fft_module=None,
        fft_frontend=None,
        fft_backend=None,
        fft_backend_source=None,
        fft_workers=None,
        baseline=None,
        dispatch=None,
        cpu_features=None,
        selected=None,
        pools=None,
        loaded=None,
    )
    # Package metadata interfaces vary by version. Keep independent observations.

    with suppress(Exception):
        config = importlib.import_module(name + ".__config__")
        result["blas_build"] = _build(config, "blas")
        result["lapack_build"] = _build(config, "lapack")
    with suppress(Exception):
        if name == "numpy":
            _numpy(result)
        if name == "scipy":
            blas = importlib.import_module("scipy.linalg.blas")
            result["blas_provider"] = _text(blas.get_blas_funcs("gemm", dtype="d").module_name)
    if name == "numpy":
        with suppress(Exception):
            _selected(result)
    with suppress(Exception):
        _fft(name, result)
    with suppress(Exception):
        result["pools"] = _pools()
    if not any(pool["backend"] == "openblas" for pool in result["pools"] or ()):
        with suppress(Exception):
            fallback = _openblas()
            if fallback:
                result["pools"] = [*(result["pools"] or []), *fallback]
    with suppress(Exception):
        result["loaded"] = _loaded()
    return result


if __name__ == "__main__":
    package = sys.argv[1]
    if package not in ("numpy", "scipy", "pyfftw"):
        sys.exit(2)
    try:
        print(json.dumps(inspect_package(package), sort_keys=True))
    except ModuleNotFoundError as error:
        sys.exit(3 if error.name == package else 4)
    except Exception:
        sys.exit(4)
