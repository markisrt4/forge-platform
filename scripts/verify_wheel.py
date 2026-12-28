"""Validate the runtime wheel before distribution."""

import argparse
from email.parser import BytesParser
from pathlib import Path
from zipfile import ZipFile


def verify(path: Path) -> None:
    """Reject deployment payloads and incomplete runtime packages."""
    with ZipFile(path) as wheel:
        names = wheel.namelist()
        metadata = [name for name in names if name.endswith(".dist-info/METADATA")]
        if len(metadata) != 1:
            raise ValueError("Expected exactly one distribution metadata file")
        prefix = metadata[0].rsplit("/", 1)[0] + "/"
        for name in names:
            if not name.startswith(("forge_platform/", prefix)):
                raise ValueError(f"Unexpected wheel member: {name}")
        if "forge_platform/performance/__init__.py" not in names:
            raise ValueError("Performance API missing")
        project = BytesParser().parsebytes(wheel.read(metadata[0]))
        if project["Name"] != "forge-platform" or project["Version"] != "0.1.0":
            raise ValueError("Unexpected distribution identity")
        if project.get_all("Requires-Dist"):
            raise ValueError("Unexpected runtime dependencies")
        if sum(item.file_size for item in wheel.infolist()) > 5 * 1024**2:
            raise ValueError("Runtime wheel exceeds 5 MiB unpacked")
        if wheel.testzip() is not None:
            raise ValueError("Wheel integrity check failed")
    print(f"PASS: {path.name} ({path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    verify(parser.parse_args().wheel)
