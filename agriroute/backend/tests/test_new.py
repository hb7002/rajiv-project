import io
import json

from app import config
from app.services import markets
from scripts.fetch_mandis import sample_records
from tests.test_accounts import USER

PHONE = {"phone": USER["phone"]}


def test_otp(client):
    code = client.post("/auth/otp/request", json=PHONE).json()["test_otp"]
    assert client.post("/auth/otp/request", json=PHONE).status_code == 429  # too soon
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        r = client.post("/auth/signup", json={**USER, "otp": wrong})
        assert r.status_code == 400
    # after 5 wrong tries even the right code is refused
    assert client.post("/auth/signup", json={**USER, "otp": code}).status_code == 400


def test_console_mode_never_returns_code(client, monkeypatch):
    monkeypatch.setattr(config, "OTP_MODE", "console")
    assert "test_otp" not in client.post("/auth/otp/request", json=PHONE).json()


def test_best_mandi(client):
    markets.save(sample_records(), is_sample=True)
    mandis = client.get("/state-mandis?state=Maharashtra").json()
    assert len(mandis) == 4
    ids = {m["market"].split()[0]: m["market_id"] for m in mandis}
    body = {"state": "Maharashtra", "quantity_kg": 2000,
            "costs": {ids["Lasalgaon"]: 50, ids["Pune"]: 400}}
    best = client.post("/best-mandi", json=body).json()["best"]
    # Lasalgaon: 2000*18.5 - 20*50 = 36000; Pune: 2000*21 - 20*400 = 34000
    assert best["net_amount"] == 36000 and best["market"].startswith("Lasalgaon")
    body["costs"] = {ids["Pune"]: -1}
    assert client.post("/best-mandi", json=body).status_code == 422
    body["costs"] = {"nope": 1}
    assert client.post("/best-mandi", json=body).status_code == 404


def test_fetch_and_save_real_records(client, monkeypatch):
    markets.save(sample_records(), is_sample=True)
    row = {"state": "NCT of Delhi", "district": "Delhi", "market": "Azadpur", "variety": "Red",
           "arrival_date": config.today().strftime("%d/%m/%Y"), "modal_price": "2500"}
    reply = json.dumps({"total": 2, "records": [row, {**row, "modal_price": "bad"}]}).encode()
    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: io.BytesIO(reply))
    assert markets.save(markets.fetch()) == 1
    assert markets.states_with_data() == ["Delhi"]  # sample rows are gone
    assert markets.in_state("Delhi")[0]["price_per_kg"] == 25
