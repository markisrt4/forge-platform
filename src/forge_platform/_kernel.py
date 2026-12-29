"""! @brief Best-effort kernel file readers."""

from pathlib import Path


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None


def _nonnegative(value: str) -> int | None:
    try:
        number = int(value)
    except ValueError:
        return None
    return number if number >= 0 else None


def number(path: Path) -> int | None:
    """! @brief Read a nonnegative numeric kernel counter.
    @param path Path to the kernel counter.
    @return Parsed counter or None.
    """
    return _nonnegative(_read(path) or "")


def cpu_list(text: str | None) -> tuple[int, ...] | None:
    """! @brief Parse kernel CPU identifiers.
    @param text Kernel textual representation.
    @return Parsed CPU identifiers or None.
    """
    ids: set[int] = set()
    for token in (text or "").replace(",", " ").split():
        first, dash, last = token.partition("-")
        low = _nonnegative(first)
        high = _nonnegative(last) if dash else low
        if low is None or high is None or not low <= high < 1048576:
            return None
        ids.update(range(low, high + 1))
    return tuple(sorted(ids)) or None
