"""A farmer's own sale records and dashboard. Nobody can see another farmer's data."""
from statistics import median

from fastapi import APIRouter, Depends, HTTPException

from app import config, db
from app.auth import current_farmer
from app.schemas import SaleIn
from app.services import data_loader

router = APIRouter()


def _records(farmer_id: int) -> list[dict]:
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT id, commodity, sale_date, mandi_id, buyer_name, quantity_kg, price_per_kg, expenses, notes "
            "FROM sales WHERE farmer_id = ? ORDER BY sale_date DESC, id DESC",
            (farmer_id,)).fetchall()
        quotes = {}
        for row in conn.execute(
            "SELECT s.id, p.market, p.modal_price FROM sales s JOIN market_prices p "
            "ON p.commodity=s.commodity AND p.market_id=s.mandi_id AND p.price_date=s.sale_date "
            "WHERE s.farmer_id=?", (farmer_id,)):
            quotes.setdefault(row["id"], []).append(row["modal_price"])
        labels = dict(conn.execute("SELECT DISTINCT p.market_id, p.market FROM market_prices p "
                                   "JOIN sales s ON p.market_id=s.mandi_id WHERE s.farmer_id=?", (farmer_id,)))
    prices = data_loader.prices()
    market = {(m, d.isoformat()): float(p)
              for m, d, p in zip(prices["mandi_id"], prices["date"], prices["modal_price"])}
    result = []
    for row in rows:
        r = dict(row)
        r["net_amount"] = round(r["quantity_kg"] * r["price_per_kg"] - r["expenses"], 2)
        # The mandi's price that day, to compare with what the farmer got
        r["market_name"] = labels.get(r["mandi_id"], data_loader.mandis().get(r["mandi_id"], r["mandi_id"]))
        r["market_price"] = (median(quotes[r["id"]]) if r["id"] in quotes else
                             market.get((r["mandi_id"], r["sale_date"])) if r["commodity"] == "Onion" else None)
        r["difference_per_kg"] = (None if r["market_price"] is None
                                  else round(r["price_per_kg"] - r["market_price"], 2))
        result.append(r)
    return result


def _group(records: list[dict], key: str) -> list[dict]:
    groups: dict = {}
    for r in records:
        g = groups.setdefault(r[key], {key: r[key], "sales": 0, "quantity_kg": 0, "net_amount": 0})
        g["sales"] += 1
        g["quantity_kg"] += r["quantity_kg"]
        g["net_amount"] = round(g["net_amount"] + r["net_amount"], 2)
    return sorted(groups.values(), key=lambda g: -g["net_amount"])


@router.post("/sales", status_code=201)
def add_sale(body: SaleIn, farmer: dict = Depends(current_farmer)):
    if body.commodity != "Onion" or body.mandi_id not in data_loader.mandis():
        with db.connect() as conn:
            if not conn.execute("SELECT 1 FROM market_prices WHERE commodity=? AND market_id=? LIMIT 1",
                                (body.commodity, body.mandi_id)).fetchone():
                raise HTTPException(404, "Unknown crop or mandi")
    if body.sale_date > config.today():
        raise HTTPException(422, "Sale date cannot be in the future")
    with db.connect() as conn:
        cur = conn.execute(
            "INSERT INTO sales (farmer_id, sale_date, mandi_id, buyer_name, quantity_kg, "
            "price_per_kg, expenses, notes, commodity) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
            (farmer["id"], body.sale_date.isoformat(), body.mandi_id, body.buyer_name,
             body.quantity_kg, body.price_per_kg, body.expenses, body.notes, body.commodity))
        return {"id": cur.fetchone()[0]}


@router.get("/sales")
def list_sales(farmer: dict = Depends(current_farmer)):
    return _records(farmer["id"])


@router.delete("/sales/{sale_id}")
def delete_sale(sale_id: int, farmer: dict = Depends(current_farmer)):
    if not 0 < sale_id < 2**31:
        raise HTTPException(404, "Record not found")
    with db.connect() as conn:
        cur = conn.execute("DELETE FROM sales WHERE id = ? AND farmer_id = ?",
                           (sale_id, farmer["id"]))
    if cur.rowcount == 0:
        raise HTTPException(404, "Record not found")
    return {"message": "Deleted"}


@router.get("/dashboard")
def dashboard(farmer: dict = Depends(current_farmer)):
    records = _records(farmer["id"])
    return {
        "total_sales": len(records),
        "total_quantity_kg": sum(r["quantity_kg"] for r in records),
        "total_net_amount": round(sum(r["net_amount"] for r in records), 2),
        "by_mandi": _group(records, "mandi_id"),
        "by_buyer": _group(records, "buyer_name"),
        "recent": records[:5],
    }
