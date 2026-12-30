"""Shared graphics regression data and evidence builders."""

import json

from forge_platform.qualification import STAGES

EGL = """GBM platform:
eglinfo: eglInitialize failed
Surfaceless platform:
EGL API version: 1.5
OpenGL core profile renderer: llvmpipe (LLVM 21.1.8, 128 bits)
OpenGL core profile version: 4.6 (Core Profile) Mesa 26.3.1
Device platform:
Device #0:
Platform Device platform:
EGL API version: 1.5
OpenGL core profile renderer: zink Vulkan 1.4(Adreno (TM) 840 (MESA_TURNIP))
OpenGL core profile version: 4.6 (Core Profile) Mesa 26.3.1
OpenGL ES profile version: OpenGL ES 3.2 Mesa 26.3.1
"""


VULKAN = """Vulkan Instance Version: 1.4.370
GPU0:
 apiVersion = 1.4.363
 deviceType = PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU
 deviceName = Adreno (TM) 840
 driverID = DRIVER_ID_MESA_TURNIP
GPU1:
 deviceType = PHYSICAL_DEVICE_TYPE_CPU
 deviceName = llvmpipe
"""


def evidence(stage="", status="qualified"):
    return {
        "schema_version": 1,
        "api": "opengl",
        "platform": "device",
        "device": 0,
        "observed_device": 0,
        "devices": ["Adreno 840"],
        "device_identity": "Adreno 840",
        "client_extensions": "EGL_EXT_platform_device",
        "requested_version": "3.3",
        "major": 4,
        "minor": 6,
        "version": "4.6 Mesa",
        "vendor": "Mesa",
        "renderer": "zink Vulkan 1.4 (Adreno 840)",
        "glsl": "4.60",
        "passed": list(STAGES[: STAGES.index(stage)] if stage else STAGES),
        "framebuffer": "0x8cd5",
        "pixel": [64, 128, 191, 255],
        "initialization_ms": 12.0,
        "rendering_ms": 1.5,
        "status": status,
        "failure_stage": stage,
        "reason": f"{stage} diagnostic" if stage else "",
    }


def transport(record):
    return {"status": "available", "exit_code": 0}, json.dumps(record)
