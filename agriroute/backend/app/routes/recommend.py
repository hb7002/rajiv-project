from datetime import date

from fastapi import APIRouter, HTTPException

from app import config
from app.schemas import RecommendRequest, RecommendResponse
from app.services import advisor, data_loader

router = APIRouter()


@router.post("/recommend", response_model=RecommendResponse)
def recommend(req: RecommendRequest):
    if req.village_id not in data_loader.villages():
        raise HTTPException(404, "Unknown village")
    if req.vehicle_type not in data_loader.vehicles():
        raise HTTPException(404, "Unknown vehicle type")
    as_of = req.as_of or config.today()
    if as_of > config.today():
        raise HTTPException(422, "as_of cannot be in the future")
    return advisor.recommend(req.village_id, req.quantity_kg, req.vehicle_type, as_of)
