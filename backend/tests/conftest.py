"""Shared pytest fixtures ensuring tests always use an isolated temp SQLite DB."""

from __future__ import annotations

import pytest

from app.db.migrations import init_db
from app.db.session import get_engine, reset_engine


@pytest.fixture(autouse=True, scope="function")
def _isolated_test_database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_veritas.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    reset_engine()
    init_db(get_engine())
    yield
    reset_engine()
