"""Concurrent no-replace publication regression coverage."""

import subprocess
import sys
from pathlib import Path

import pytest

_CHILD = """
import sys
from pathlib import Path
from forge_platform.filesystem.publication import publish_no_replace

source, destination = map(Path, sys.argv[1:])
if sys.stdin.readline() != "go\\n":
    raise SystemExit(3)
try:
    publish_no_replace(source, destination)
except FileExistsError:
    raise SystemExit(1)
"""


@pytest.mark.parametrize("directory", [False, True])
def test_competing_publication(tmp_path: Path, directory: bool) -> None:
    destination = tmp_path / "destination"
    sources = [tmp_path / f"source-{index}" for index in range(4)]
    children: list[subprocess.Popen[str]] = []
    try:
        for index, source in enumerate(sources):
            if directory:
                source.mkdir()
                (source / "payload").write_text(str(index))
            else:
                source.write_text(str(index))
            children.append(
                subprocess.Popen(
                    [sys.executable, "-c", _CHILD, str(source), str(destination)],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                )
            )
        for child in children:
            assert child.stdin is not None
            child.stdin.write("go\n")
            child.stdin.flush()
        for child in children:
            _, errors = child.communicate(timeout=10)
            assert child.returncode in (0, 1), errors
        outcomes = [child.returncode for child in children]
        assert outcomes.count(0) == 1
        assert outcomes.count(1) == 3
        winner = outcomes.index(0)
        payload = destination / "payload" if directory else destination
        assert payload.read_text() == str(winner)
        for index, source in enumerate(sources):
            if index == winner:
                assert not source.exists()
            else:
                payload = source / "payload" if directory else source
                assert payload.read_text() == str(index)
    finally:
        for child in children:
            if child.poll() is None:
                child.kill()
            child.communicate(timeout=10)
