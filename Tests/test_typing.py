from __future__ import annotations

import importlib


def test_import() -> None:
    importlib.import_module("PIL._typing")
