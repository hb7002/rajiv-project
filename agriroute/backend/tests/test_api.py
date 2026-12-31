from datetime import date, timedelta

from app import config

BODY = {"village_id": "v1", "quantity_kg": 2000, "vehicle_type": "tempo"}


def test_get_routes(client):
    for url in ("/health", "/villages", "/vehicles", "/mandis",
                "/prices/pune", "/forecast?mandi_id=pune&horizon=7"):
        assert client.get(url).status_code == 200, url


def test_recommend(client):
    data = client.post("/recommend", json=BODY).json()
    assert data["advice"] in ("wait", "sell_now", "not_sure")
    money = [m["today"]["net_revenue"] for m in data["mandis"]]
    assert money == sorted(money, reverse=True)


def test_old_data_gives_no_advice(client):
    # Sample data ends today, so move the file's dates back by ten days
    path = config.DATA_DIR / "prices.csv"
    lines = path.read_text().splitlines()
    cutoff = (config.today() - timedelta(days=10)).isoformat()
    path.write_text("\n".join([lines[0]] + [x for x in lines[1:] if x[:10] <= cutoff]))
    from app.services import data_loader
    data_loader.clear_cache()
    data = client.post("/recommend", json=BODY).json()
    assert data["advice"] == "no_recent_data"
    assert all(m["stale"] for m in data["mandis"])


def test_bad_input_is_rejected(client):
    for change in ({"quantity_kg": -5}, {"quantity_kg": 10**9},
                   {"village_id": "../../etc"}, {"extra": 1}):
        assert client.post("/recommend", json={**BODY, **change}).status_code == 422
    assert client.post("/recommend", json={**BODY, "village_id": "nope"}).status_code == 404


def test_security(client, monkeypatch):
    assert client.get("/health").headers["X-Content-Type-Options"] == "nosniff"
    assert client.get("/health", headers={"host": "evil.example"}).status_code == 400
    assert client.post("/recommend", content="x" * 9000).status_code == 413
    bad = client.get("/health", headers={"origin": "https://evil.example"})
    assert "access-control-allow-origin" not in bad.headers
    monkeypatch.setattr(config, "RATE_LIMIT_PER_MINUTE", 1)
    assert client.get("/health").status_code == 429
    assert client.get("/app/app.js").status_code == 200


def test_backtest_runs(client):
    from scripts.backtest import run
    count, result = run(days=60)
    assert count > 0 and all(v is not None for v in result.values())
