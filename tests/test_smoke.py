"""Placeholder test so CI has something to run until Stage 1 adds real tests."""

import importlib

import pytest

PACKAGES = ["ingest", "db", "extract", "retrieval", "matcher", "agent", "api"]


@pytest.mark.parametrize("name", PACKAGES)
def test_package_imports(name: str) -> None:
    assert importlib.import_module(name) is not None
