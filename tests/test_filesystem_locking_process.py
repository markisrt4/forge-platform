"""Cross-process advisory lock qualification."""

import subprocess
import sys
from pathlib import Path

import pytest

from forge_platform.filesystem.locking import advisory_lock

_CHILD = """
import sys
from pathlib import Path
from forge_platform.filesystem.locking import advisory_lock

with advisory_lock(Path(sys.argv[1]), directory=sys.argv[2] == "True", timeout=0.2):
    print("locked", flush=True)
    sys.stdin.readline()
"""


@pytest.mark.parametrize("directory", [False, True])
def test_child_contention(tmp_path: Path, directory: bool) -> None:
    path = tmp_path if directory else tmp_path / "lock"
    if not directory:
        path.touch()
    with advisory_lock(path, directory=directory):
        result = subprocess.run(
            [sys.executable, "-c", _CHILD, str(path), str(directory)],
            input="",
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        assert result.returncode != 0
        assert "TimeoutError" in result.stderr
        assert not result.stdout
    result = subprocess.run(
        [sys.executable, "-c", _CHILD, str(path), str(directory)],
        input="",
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
    )
    assert result.stdout.strip() == "locked"


@pytest.mark.parametrize("directory", [False, True])
def test_termination_recovery(tmp_path: Path, directory: bool) -> None:
    path = tmp_path if directory else tmp_path / "lock"
    if not directory:
        path.touch()
    child = subprocess.Popen(
        [sys.executable, "-c", _CHILD, str(path), str(directory)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        import select

        assert child.stdout is not None
        ready, _, _ = select.select([child.stdout], [], [], 10)
        assert ready, "Child did not acquire lock"
        assert child.stdout.readline().strip() == "locked"
        with pytest.raises(TimeoutError), advisory_lock(path, directory=directory, timeout=0):
            pytest.fail("Parent acquired conflicting lock")
    finally:
        child.kill()
        child.communicate(timeout=10)
    with advisory_lock(path, directory=directory, timeout=0):
        pass
