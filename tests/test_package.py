"""Smoke test: the package is installed and importable."""

import jankis


def test_package_is_importable() -> None:
    assert jankis.__doc__
