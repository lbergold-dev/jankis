"""Smoke test: the package is installed and importable."""

import agents_brain


def test_package_is_importable() -> None:
    assert agents_brain.__doc__
