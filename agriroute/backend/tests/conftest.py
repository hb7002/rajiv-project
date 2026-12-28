import pytest
from fastapi.testclient import TestClient

from app import config, security
from app.main import app
from app.services import data_loader
from scripts.make_sample_data import main as make_data


@pytest.fixture
def client(tmp_path, monkeypatch):
    make_data(tmp_path)  # tests use their own data, never your real files
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    data_loader.clear_cache()
    monkeypatch.setattr(config, "OTP_MODE", "test")
    monkeypatch.setattr(config, "ORS_API_KEY", "")  # tests never use your real keys
    monkeypatch.setattr(config, "DATA_GOV_API_KEY", "")
    security.reset_limits()
    with TestClient(app) as c:
        yield c
    data_loader.clear_cache()
