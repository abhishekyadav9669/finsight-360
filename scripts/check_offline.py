"""Run the project tests with the demo's loopback-only Python socket policy."""

import sys
import os
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scripts.offline import enable

    enable()
    os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    import pytest

    raise SystemExit(
        pytest.main(
            [
                "backend/tests",
                "-q",
                "--tb=short",
                "-p",
                "no:cacheprovider",
                *sys.argv[1:],
            ]
        )
    )
