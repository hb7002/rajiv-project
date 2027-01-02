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


def test_price_retention(client, monkeypatch):
    from datetime import timedelta
    from app import db
    from scripts.fetch_mandis import refresh
    today = config.today()
    def row(age):
        return {"commodity":"Tomato","state":"Delhi","district":"Delhi","market":"Azadpur",
                "arrival_date":(today-timedelta(days=age)).strftime("%d/%m/%Y"),"modal_price":2500}
    markets.save([row(90),row(89)])
    monkeypatch.setattr(markets,"fetch_mirror",lambda *a,**kw: [])
    assert refresh("Tomato",10)==0
    assert markets.prune_prices("Tomato")==0
    monkeypatch.setattr(markets,"fetch_mirror",lambda *a,**kw: [row(0)])
    assert refresh("Tomato",10)==1
    refresh("Tomato",10)
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM market_prices").fetchone()[0]==2
        assert conn.execute("SELECT median_price FROM district_months").fetchone()[0]==25
