"""Tests for Stage 11 production database compatibility and request ID safety."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.db.session import (
    CLOUD_POOL_RECYCLE_SECONDS,
    DEFAULT_SQLITE_PATH,
    create_sqlite_engine,
    resolve_database_url,
)
from app.main import app, normalize_request_id

client = TestClient(app)


class TestDatabaseUrlHandling:
    def test_preserves_default_local_sqlite_path(self, monkeypatch) -> None:
        expected = f"sqlite:///{DEFAULT_SQLITE_PATH.as_posix()}"
        monkeypatch.setenv("DATABASE_URL", "")
        assert resolve_database_url("") == expected
        assert resolve_database_url("sqlite:///./backend/veritas_ai.db") == expected

    def test_preserves_in_memory_and_resolves_relative_sqlite_urls(self) -> None:
        assert resolve_database_url("sqlite:///:memory:") == "sqlite:///:memory:"
        resolved = resolve_database_url("sqlite:///./data/custom_check.db")
        assert resolved.startswith("sqlite:///")
        assert resolved.endswith("/backend/data/custom_check.db")

    def test_normalizes_postgres_schemes_to_psycopg3_preserving_query_and_encoding(self) -> None:
        # Synthetic placeholder URI only — never a real credential or host.
        legacy = "postgres://demo_user:p%40ss%2Fword@db.example.invalid:5432/postgres?sslmode=require&connect_timeout=10"
        standard = "postgresql://demo_user:p%40ss%2Fword@db.example.invalid:5432/postgres?sslmode=require&connect_timeout=10"
        psycopg2 = "postgresql+psycopg2://demo_user:p%40ss%2Fword@db.example.invalid:5432/postgres?sslmode=require&connect_timeout=10"
        psycopg3 = "postgresql+psycopg://demo_user:p%40ss%2Fword@db.example.invalid:5432/postgres?sslmode=require&connect_timeout=10"

        assert resolve_database_url(legacy) == psycopg3
        assert resolve_database_url(standard) == psycopg3
        assert resolve_database_url(psycopg2) == psycopg3
        assert resolve_database_url(psycopg3) == psycopg3

    def test_postgres_engine_uses_pool_recycle_and_skips_sqlite_pragmas(self) -> None:
        fake_engine = MagicMock()
        pg_url = "postgres://demo_user:demo_pass@pooler.example.invalid:5432/postgres?sslmode=require"

        with (
            patch("app.db.session.create_engine", return_value=fake_engine) as mock_create,
            patch("app.db.session.event.listens_for") as mock_listen,
        ):
            engine = create_sqlite_engine(pg_url)

        assert engine is fake_engine
        mock_create.assert_called_once()
        called_url = mock_create.call_args.args[0]
        called_kwargs = mock_create.call_args.kwargs
        assert called_url == (
            "postgresql+psycopg://demo_user:demo_pass@pooler.example.invalid:5432/postgres?sslmode=require"
        )
        assert called_kwargs["connect_args"] == {}
        assert called_kwargs["pool_pre_ping"] is True
        assert called_kwargs["pool_recycle"] == CLOUD_POOL_RECYCLE_SECONDS
        assert called_kwargs["future"] is True
        mock_listen.assert_not_called()

    def test_sqlite_engine_keeps_connect_args_and_pragma_listener(self) -> None:
        fake_engine = MagicMock()

        with (
            patch("app.db.session.create_engine", return_value=fake_engine) as mock_create,
            patch("app.db.session.event.listens_for") as mock_listen,
        ):
            create_sqlite_engine("sqlite:///:memory:")

        mock_create.assert_called_once()
        called_kwargs = mock_create.call_args.kwargs
        assert called_kwargs["connect_args"] == {"check_same_thread": False, "timeout": 10}
        assert called_kwargs["pool_pre_ping"] is True
        assert "pool_recycle" not in called_kwargs
        mock_listen.assert_called_once_with(fake_engine, "connect")

    def test_requirements_pins_psycopg3_binary_driver(self) -> None:
        req_path = Path(__file__).resolve().parents[1] / "requirements.txt"
        lines = [line.strip() for line in req_path.read_text(encoding="utf-8").splitlines()]
        assert any(line.startswith("psycopg[binary]==") for line in lines)


class TestRequestIdSafety:
    def test_generates_uuid_when_missing_or_blank(self) -> None:
        for val in (None, "", "   "):
            rid = normalize_request_id(val)
            assert len(rid) == 32
            assert rid.isalnum()

    def test_preserves_normal_client_request_id(self) -> None:
        rid = "req-stage11_test.01:alpha"
        resp = client.get("/health", headers={"X-Request-ID": rid})
        assert resp.status_code == 200
        assert resp.headers["X-Request-ID"] == rid

    def test_truncates_oversized_request_id_to_128_chars(self) -> None:
        oversized = "r" * 250
        resp = client.get("/health", headers={"X-Request-ID": oversized})
        assert resp.status_code == 200
        returned = resp.headers["X-Request-ID"]
        assert len(returned) == 128
        assert returned == "r" * 128

    def test_replaces_unsafe_request_id_characters(self) -> None:
        resp = client.get("/health", headers={"X-Request-ID": "<script>alert(1)</script>"})
        assert resp.status_code == 200
        returned = resp.headers["X-Request-ID"]
        assert len(returned) == 32
        assert "<" not in returned and ">" not in returned
