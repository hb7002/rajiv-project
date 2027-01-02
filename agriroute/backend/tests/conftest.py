import os
import uuid

import psycopg
import pytest
from fastapi.testclient import TestClient

from app import config, security
from app.main import app
from app.services import data_loader
from scripts.make_sample_data import main as make_data


@pytest.fixture
def database_url(request):
    url = os.getenv("TEST_POSTGRES_URL")
    if not url or request.node.name == "test_legacy_migration":
        yield ""
        return
    schema = "test_" + uuid.uuid4().hex
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(f"CREATE SCHEMA {schema}")
        try:
            yield psycopg.conninfo.make_conninfo(url, options=f"-c search_path={schema}")
        finally:
            conn.execute(f"DROP SCHEMA {schema} CASCADE")


@pytest.fixture
def client(tmp_path, monkeypatch, database_url):
    monkeypatch.setattr(config, "DATABASE_URL", database_url)
    monkeypatch.setattr(config, "ENV", "development")
    make_data(tmp_path)  # tests use their own data, never your real files
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    data_loader.clear_cache()
    monkeypatch.setattr(config, "OTP_MODE", "test")
    monkeypatch.setattr(config, "ORS_API_KEY", "")  # tests never use your real keys
    monkeypatch.setattr(config, "PRICE_RETENTION_DAYS", 90)
    security.reset_limits()
    with TestClient(app) as c:
        yield c
    data_loader.clear_cache()
