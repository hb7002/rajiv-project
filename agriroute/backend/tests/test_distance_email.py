import io
import json
import subprocess

from app import config
from app.services import markets
from scripts.fetch_mandis import sample_records
from tests.test_accounts import USER, signup

URL = "/mandi-distances?state=Maharashtra"


def fake_ors(request, timeout=None):
    if "search" in request.full_url:
        reply = {"features": [{"geometry": {"coordinates": [74.1, 20.1]},
                               "properties": {"layer": "locality", "label": "Niphad",
                                              "region": "Maharashtra"}}]}
    else:
        n = len(json.loads(request.data)["destinations"])
        reply = {"distances": [[12.34] * n]}
    return io.BytesIO(json.dumps(reply).encode())


def test_distances(client, monkeypatch):
    markets.save(sample_records(), is_sample=True)
    auth = signup(client)
    assert client.get(URL).status_code == 401
    assert client.get(URL, headers=auth).json()["configured"] is False
    monkeypatch.setattr(config, "ORS_API_KEY", "fake")
    monkeypatch.setattr("urllib.request.urlopen", fake_ors)
    data = client.get(URL, headers=auth).json()
    assert len(data["distances"]) == 4 and data["from"] == "Niphad"
    assert all(d["km"] == 12.3 for d in data["distances"].values())

    def offline(*a, **k):
        raise OSError("no network")
    monkeypatch.setattr("urllib.request.urlopen", offline)
    assert len(client.get(URL, headers=auth).json()["distances"]) == 4  # saved copy


def test_email_otp(client, monkeypatch):
    sent = []
    monkeypatch.setattr(config, "OTP_MODE", "email")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: sent.append(json.loads(k["input"])))
    phone = {"phone": USER["phone"]}
    assert client.post("/auth/otp/request", json=phone).status_code == 422  # no email
    r = client.post("/auth/otp/request", json={**phone, "email": "r@example.com"})
    assert "test_otp" not in r.json() and sent[0]["to"] == "r@example.com"
    body = {**USER, "otp": sent[0]["code"], "email": "other@example.com"}
    assert client.post("/auth/signup", json=body).status_code == 400
    body["email"] = "r@example.com"
    assert client.post("/auth/signup", json=body).status_code == 201
