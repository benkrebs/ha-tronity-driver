"""Copy the library into the integration (it ships without a PyPI dependency).

Source of truth is lib/src/tronity_driver. Run after changing the library:
    python scripts/sync_vendor.py          # copy
    python scripts/sync_vendor.py --check  # CI: fail if the copy is outdated
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "lib" / "src" / "tronity_driver"
TARGET = ROOT / "custom_components" / "tronity_driver" / "api"
SKIP = {"__main__.py", "py.typed"}


def files() -> list[Path]:
    """Library modules that are vendored."""
    return sorted(p for p in SOURCE.glob("*.py") if p.name not in SKIP)


def main() -> int:
    """Sync or check."""
    check = "--check" in sys.argv
    expected = {p.name for p in files()}
    present = {p.name for p in TARGET.glob("*.py")} if TARGET.exists() else set()
    stale = sorted(present - expected)
    outdated = [
        p.name
        for p in files()
        if not (TARGET / p.name).exists() or (TARGET / p.name).read_bytes() != p.read_bytes()
    ]
    if check:
        if outdated or stale:
            print(f"vendored library out of date: {outdated + stale} – run scripts/sync_vendor.py")
            return 1
        return 0
    TARGET.mkdir(exist_ok=True)
    for name in stale:
        (TARGET / name).unlink()
    for path in files():
        shutil.copy2(path, TARGET / path.name)
    print(f"copied {len(expected)} modules to {TARGET.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
