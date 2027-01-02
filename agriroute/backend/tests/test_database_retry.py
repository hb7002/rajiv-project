from unittest.mock import patch

import psycopg

from app import db


def test_dns_retry():
    failure = psycopg.OperationalError("failed to resolve host")
    with patch.object(db.time, "sleep"), patch.object(db.psycopg, "connect", side_effect=[failure, "ok"]):
        assert db._open_postgres() == "ok"


def test_otp_database_outage(client, monkeypatch):
    monkeypatch.setattr(db.config, "DATABASE_URL", "postgresql://example.invalid")
    failure = psycopg.OperationalError("failed to resolve host private-host")
    with patch.object(db.time, "sleep"), patch.object(db.psycopg, "connect", side_effect=failure) as connect:
        r = client.post("/auth/otp/request", json={"phone":"9876543210","email":"user@example.com"})
        assert r.status_code == 503 and "private-host" not in r.text
        assert connect.call_count == 4
