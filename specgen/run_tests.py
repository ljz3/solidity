"""Canonical local test command for specgen."""

from __future__ import annotations

import pathlib
import sys
from typing import Sequence


def main(argv: Sequence[str] | None = None) -> int:  # pragma: no cover
    args = list(argv or ())
    root = pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    try:
        import coverage
    except ModuleNotFoundError:
        print("coverage is required; install specgen/requirements-test.txt", file=sys.stderr)
        return 2
    cov = coverage.Coverage(config_file=str(root / ".coveragerc"))
    cov.start()
    import unittest

    suite = unittest.defaultTestLoader.discover(str(root / "test" / "scripts"), pattern="test_specgen*.py")
    result = unittest.TextTestRunner(verbosity=2 if "-v" in args else 1).run(suite)
    cov.stop()
    cov.save()
    total = cov.report(show_missing=True)
    if total < 100:
        return 1
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main(sys.argv[1:]))
