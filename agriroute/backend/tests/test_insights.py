import base64
import hashlib
import hmac
from datetime import date, timedelta

import pytest

from app import config, db
from app.services import distance, intelligence, markets, messages
from app.services.forecaster import predict
from scripts.daily_alerts import run
from scripts.price_history import backtest
from tests.test_accounts import USER, signup


def record(day, market="Near", crop="Tomato", price=20):
    return {"commodity": crop, "state": USER["state"], "district": USER["district"],
            "market": market, "arrival_date": day.strftime("%d/%m/%Y"), "modal_price": price*100}


def mid(market):
    return markets.market_id(USER["state"], USER["district"], market)


@pytest.fixture
def feed(client):
    day = config.today()
    markets.save([record(day-timedelta(days=i)) for i in range(140)] +
                 [record(day, "Far", price=25), record(day, crop="Onion", price=5)])
    with db.connect() as conn:
        for name, km in [("Near", 50), ("Far", 51)]:
            conn.execute("INSERT INTO distances VALUES (?, ?, ?, 0)",
                         (distance.address_key(USER), mid(name), km))
    return client


def test_forecast_and_history(feed):
    assert feed.get("/state-mandis?state=Maharashtra").json()[0]["price_per_kg"] == 5
    series = intelligence.history("Tomato", mid("Near"))
    for horizon in [7, 14]:
        url = f"/insights/forecast?market_id={mid('Near')}&commodity=Tomato&horizon={horizon}"
        result = feed.get(url)
        assert result.status_code == 200, result.text
        assert result.json()["expected"] == 20
        assert backtest(series, horizon)[1] == 0
        day = series[-1][0]
        assert predict(series+[(day+timedelta(days=1), 999)], day, horizon)["expected"] == 20
        assert predict(series, day+timedelta(days=4), horizon) is None
    assert feed.get("/forecast?mandi_id=pune&horizon=14").status_code == 200


def test_trip_and_offer(feed):
    body = {"state": "Maharashtra", "commodity": "Tomato", "quantity_kg": 100,
            "time_value_per_hour": 100, "storage_loss_7d": .1, "storage_rs_7d": 20,
            "trader_offer_per_kg": 19, "trips": {
                mid("Near"): {"km": 50, "hours": 1, "transport_rs": 100},
                mid("Far"): {"km": 51, "hours": 4, "transport_rs": 400}}}
    res = feed.post("/insights/decision", json=body)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["best_now"] == "trader"
    assert data["bargain"]["indicative_range_per_kg"] == [18, 20]
    assert data["results"][0]["week_net_rs"]["expected"] == 1580
    body["trips"][mid("Far")]["hours"] = -1
    assert feed.post("/insights/decision", json=body).status_code == 422


def test_season(client):
    url = "/insights/plan?commodity=Tomato&state=Maharashtra&district=Nashik&maturity_days=90"
    assert client.get(url).status_code == 422
    year = config.today().year
    markets.save([record(date(y, m, d), price=m*2) for y in range(year-3, year)
                  for m in (5, 9) for d in (1, 2, 3)])
    data = client.get(url).json()
    assert data["harvest_months"][0]["month"] == 9
    assert data["candidate_sowing_window"][0].endswith("-06-03")


@pytest.fixture
def sms(feed, monkeypatch):
    for name, value in {"PUBLIC_BASE_URL": "https://example.org", "TWILIO_SID": "AC123",
                        "TWILIO_TOKEN": "secret", "TWILIO_FROM": "+1000",
                        "SARVAM_API_KEY": "mock"}.items():
        monkeypatch.setattr(config, name, value)
    headers = signup(feed)
    assert feed.get("/messages/preview?text=tomato").status_code == 401
    assert "Near" in feed.get("/messages/preview?text=tomato", headers=headers).json()["reply"]

    def post(text, signed=True, **extra):
        form = {"Body": text, "From": "+91"+USER["phone"], "To": "+1000", "AccountSid": "AC123", **extra}
        payload = "https://example.org/messages/twilio"+"".join(k+form[k] for k in sorted(form))
        sig = base64.b64encode(hmac.new(b"secret", payload.encode(), hashlib.sha1).digest()).decode()
        return feed.post("/messages/twilio", data=form, headers={"X-Twilio-Signature": sig if signed else ""})
    return post


def test_webhook_alerts(sms, monkeypatch):
    sent = []
    monkeypatch.setattr(messages, "send", lambda *args: sent.append(args))
    assert sms("alert tomato", False).status_code == 403
    assert run()["eligible"] == 0
    assert "Near" in sms("tomato").text and "Far" not in sms("tomato").text
    assert "enabled" in sms("ALERT tomato").text
    assert run()["eligible"] == 1 and not sent
    assert run(True)["submitted"] == 1
    assert run(True)["submitted"] == 0 and len(sent) == 1
    assert "stopped" in sms("STOP").text
    assert run()["eligible"] == 0


def test_voice(sms, feed, monkeypatch):
    sent = []
    monkeypatch.setattr(messages, "send", lambda *args: sent.append(args))
    monkeypatch.setattr("app.routes.messages.recording", lambda url: b"audio")
    monkeypatch.setattr(messages, "sarvam", lambda path, **kwargs: {
        "speech-to-text": {"transcript": "tomato price", "language_code": "hi-IN"},
        "translate": {"translated_text": "translated"},
        "text-to-speech": {"audios": ["bXAz"]}}[path])
    assert "hi" in sms("LANG hi").text
    assert "translated" in sms("tomato").text
    sms("", From="whatsapp:+91"+USER["phone"], To="whatsapp:+1000",
        MediaUrl0="test", MediaContentType0="audio/ogg")
    path = sent[0][-1].removeprefix(config.PUBLIC_BASE_URL)
    assert feed.get(path).content == b"mp3"
    with db.connect() as conn:
        conn.execute("UPDATE replies SET expires=0")
    assert feed.get(path).status_code == 404


def test_legacy_migration(client):
    with db.connect() as conn:
        conn.execute("DROP TABLE market_prices")
        conn.execute("CREATE TABLE market_prices(market_id,state,district,market,price_date,"
                     "variety,modal_price,is_sample)")
        conn.execute("INSERT INTO market_prices VALUES ('123','MH','D','M','2025-01-01','',25,0)")
    db.init()
    db.init()
    assert markets.in_state("MH")[0]["price_per_kg"] == 25


def test_catalog_and_crop_sales(feed):
    headers = signup(feed)
    assert feed.get("/ready").json()["database"] == ("postgresql" if config.DATABASE_URL else "sqlite")
    assert {r["commodity"] for r in feed.get("/market-catalog").json()} == {"Onion", "Tomato"}
    key = mid("Near")
    history = feed.get(f"/insights/history?market_id={key}&commodity=Tomato").json()
    assert history[-1]["price_per_kg"] == 20
    assert feed.get(f"/compare/{key}?commodity=Tomato&horizon=14").json()["summary"]["checked"]
    body = {"state": "Maharashtra", "commodity": "Tomato", "quantity_kg": 100, "costs": {key: 10}}
    assert feed.post("/best-mandi", json=body).json()["best"]["net_amount"] == 1990
    body = {"commodity": "Tomato", "sale_date": config.today().isoformat(), "buyer_name": "Buyer",
            "mandi_id": key, "quantity_kg": 100, "price_per_kg": 18}
    assert feed.post("/sales", json=body, headers=headers).status_code == 201
    row = feed.get("/sales", headers=headers).json()[0]
    assert row["market_price"] == 20 and row["market_name"] == "Near"
    assert row["difference_per_kg"] == -2 and row["commodity"] == "Tomato"


def test_migration_source(client, tmp_path):
    import sqlite3
    from scripts.migrate_sqlite import migrate
    path = tmp_path / "source.db"
    src = sqlite3.connect(path)
    src.execute("CREATE TABLE farmers(id INTEGER, name TEXT, phone TEXT, village_id TEXT, "
                "password_hash TEXT, created_at TEXT)")
    src.execute("INSERT INTO farmers VALUES (1,'Test','9999999999','v1','hash','2025-01-01')")
    src.commit()
    src.close()
    assert migrate(path) == {"farmers": 1}
    if config.DATABASE_URL:
        assert migrate(path, True) == {"farmers": 1}
        signup(client)
        with pytest.raises(ValueError):
            migrate(path, True)
