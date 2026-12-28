from fastapi import APIRouter

from app.services import data_loader

router = APIRouter()


@router.get("/health")
def health():
    return {"status": "ok"}


@router.get("/villages")
def villages():
    return [{"village_id": k, "name": v} for k, v in data_loader.villages().items()]


@router.get("/vehicles")
def vehicles():
    return list(data_loader.vehicles().values())


@router.get("/mandis")
def mandis():
    p = data_loader.prices()
    latest = p.groupby("mandi_id")["date"].max().to_dict()
    return [
        {"mandi_id": k, "name": v, "latest_price_date": latest.get(k)}
        for k, v in data_loader.mandis().items()
    ]
