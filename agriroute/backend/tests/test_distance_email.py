import io
import json
import httpx
import re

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
    monkeypatch.setattr(config, "BREVO_API_KEY", "dummy")
    monkeypatch.setattr(config, "BREVO_SENDER_EMAIL", "sender@example.com")

    def deliver(url, **kwargs):
        assert url == "https://api.brevo.com/v3/smtp/email"
        assert kwargs["headers"]["api-key"] == "dummy"
        assert kwargs["json"]["sender"]["email"] == "sender@example.com"
        sent.append(kwargs["json"])
        return httpx.Response(201, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", deliver)
    phone = {"phone": USER["phone"]}
    assert client.post("/auth/otp/request", json=phone).status_code == 422  # no email
    r = client.post("/auth/otp/request", json={**phone, "email": "r@example.com"})
    assert r.status_code == 200 and "test_otp" not in r.json()
    assert sent[0]["to"] == [{"email": "r@example.com"}]
    code = re.search(r"[0-9]{6}", sent[0]["textContent"]).group()
    body = {**USER, "otp": code, "email": "other@example.com"}
    assert client.post("/auth/signup", json=body).status_code == 400
    body["email"] = "r@example.com"
    assert client.post("/auth/signup", json=body).status_code == 201


def test_brevo_errors(client, monkeypatch):
    monkeypatch.setattr(config, "OTP_MODE", "email")
    monkeypatch.setattr(config, "BREVO_API_KEY", "")
    monkeypatch.setattr(config, "BREVO_SENDER_EMAIL", "sender@example.com")
    body = {"phone": USER["phone"], "email": "r@example.com"}
    assert client.post("/auth/otp/request", json=body).status_code == 503
    monkeypatch.setattr(config, "BREVO_API_KEY", "dummy")
    monkeypatch.setattr("app.otp.secrets.randbelow", lambda n: 123456)
    monkeypatch.setattr(httpx, "post", lambda url, **kw: httpx.Response(
        401, request=httpx.Request("POST", url), text="private provider details"))
    response = client.post("/auth/otp/request", json=body)
    assert response.status_code == 502 and "private" not in response.text
    assert client.post("/auth/signup", json={**USER, **body, "otp": "123456"}).status_code == 400
