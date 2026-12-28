from app import config, db

USER = {"name": "Ramesh", "phone": "9876543210", "password": "onion-2026", "state": "Maharashtra",
        "district": "Nashik", "address": "Ward 2, Niphad", "pincode": "422303"}


def signup(client, phone=USER["phone"]):
    code = client.post("/auth/otp/request", json={"phone": phone}).json()["test_otp"]
    r = client.post("/auth/signup", json={**USER, "phone": phone, "otp": code})
    assert r.status_code == 201
    return {"Authorization": "Bearer " + r.json()["token"]}


def sale():
    return {"sale_date": config.today().isoformat(), "mandi_id": "pune", "buyer_name": "Patil",
            "quantity_kg": 1000, "price_per_kg": 20, "expenses": 500}


def test_login_logout(client):
    auth = signup(client)
    assert client.post("/auth/otp/request", json={"phone": USER["phone"]}).status_code == 409
    good = {"phone": USER["phone"], "password": USER["password"]}
    assert client.post("/auth/login", json=good).status_code == 200
    assert client.get("/me", headers=auth).json()["name"] == "Ramesh"
    assert client.post("/auth/logout", headers=auth).status_code == 200
    assert client.get("/me", headers=auth).status_code == 401


def test_password_is_not_stored_or_echoed(client):
    signup(client)
    with db.connect() as conn:
        assert USER["password"] not in conn.execute("SELECT password_hash FROM farmers").fetchone()[0]
    bad = client.post("/auth/signup", json={**USER, "password": "short7x"})
    assert bad.status_code == 422 and "short7x" not in bad.text


def test_wrong_password_gets_blocked(client):
    signup(client)
    wrong = {"phone": USER["phone"], "password": "wrong"}
    codes = [client.post("/auth/login", json=wrong).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]


def test_records_are_private(client):
    a, b = signup(client), signup(client, "9123456780")
    sale_id = client.post("/sales", json=sale(), headers=a).json()["id"]
    assert client.get("/sales", headers=b).json() == []
    assert client.delete(f"/sales/{sale_id}", headers=b).status_code == 404
    assert client.get("/sales").status_code == 401
    d = client.get("/dashboard", headers=a).json()
    assert d["total_net_amount"] == 19500 and d["by_buyer"][0]["buyer_name"] == "Patil"
    assert d["recent"][0]["market_price"] is not None
    assert client.delete("/me", headers=a).status_code == 200
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM sales").fetchone()[0] == 0


def test_compare_and_new_data(client):
    before = client.get("/compare/pune?horizon=1").json()
    assert before["summary"]["checked"] > 0 and before["rows"][0]["actual"] is None
    path = config.DATA_DIR / "prices.csv"
    path.write_text("\n".join(x for x in path.read_text().splitlines()
                              if x[:10] != config.today().isoformat()) + "\n")
    after = client.get("/compare/pune?horizon=1").json()
    assert after["rows"][0]["made_on"] < before["rows"][0]["made_on"]


def test_pages(client):
    for name in ("index", "signup", "dashboard", "profile", "mandis"):
        r = client.get(f"/app/{name}.html")
        assert r.status_code == 200 and "Content-Security-Policy" in r.headers
