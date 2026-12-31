"""Shapes of requests and responses. Bad input is rejected automatically."""
from datetime import date
from typing import Annotated, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

ID_PATTERN = r"^[a-z0-9_]{1,40}$"


class RecommendRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    village_id: str = Field(pattern=ID_PATTERN)
    quantity_kg: float = Field(gt=0, le=100_000, allow_inf_nan=False)
    vehicle_type: str = Field(pattern=ID_PATTERN)
    as_of: Optional[date] = None  # only for demos and backtests


class Today(BaseModel):
    price_per_kg: float
    net_revenue: float


class Week(BaseModel):
    expected: float
    low: float
    high: float


class MandiResult(BaseModel):
    mandi_id: str
    name: str
    distance_km: float
    price_date: date
    stale: bool
    today: Today
    week: Optional[Week]


class RecommendResponse(BaseModel):
    as_of: date
    advice: Literal["wait", "sell_now", "not_sure", "no_recent_data"]
    advice_mandi_id: Optional[str]
    close_call: bool
    warnings: list[str]
    mandis: list[MandiResult]


PHONE_PATTERN = r"^[6-9][0-9]{9}$"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Address(Strict):
    state: str = Field(min_length=2, max_length=60)
    district: str = Field(min_length=2, max_length=60)
    address: str = Field(min_length=3, max_length=200)
    pincode: str = Field(pattern=r"^[1-9][0-9]{5}$")


EMAIL_PATTERN = r"^$|^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$"


class OtpRequest(Strict):
    phone: str = Field(pattern=PHONE_PATTERN)
    email: str = Field(default="", max_length=254, pattern=EMAIL_PATTERN)


class Signup(Address):
    name: str = Field(min_length=2, max_length=60)
    phone: str = Field(pattern=PHONE_PATTERN)
    otp: str = Field(pattern=r"^[0-9]{6}$")
    email: str = Field(default="", max_length=254, pattern=EMAIL_PATTERN)
    password: str = Field(min_length=8, max_length=72)


class Login(Strict):
    phone: str = Field(pattern=PHONE_PATTERN)
    password: str = Field(min_length=1, max_length=72)


class ProfileUpdate(Address):
    name: str = Field(min_length=2, max_length=60)


class SaleIn(Strict):
    commodity: str = Field(default="Onion", max_length=60)
    sale_date: date
    mandi_id: str = Field(pattern=ID_PATTERN)
    buyer_name: str = Field(min_length=1, max_length=60)
    quantity_kg: float = Field(gt=0, le=100_000, allow_inf_nan=False)
    price_per_kg: float = Field(gt=0, le=1000, allow_inf_nan=False)
    expenses: float = Field(default=0, ge=0, le=10_000_000, allow_inf_nan=False)
    notes: str = Field(default="", max_length=200)


class BestMandi(Strict):
    commodity: str = Field(default="Onion", max_length=60)
    state: str = Field(min_length=2, max_length=60)
    quantity_kg: float = Field(gt=0, le=100_000, allow_inf_nan=False)
    # mandi id -> transport cost in rupees per quintal (100 kg) to that mandi
    costs: dict[str, Annotated[float, Field(ge=0, le=100_000, allow_inf_nan=False)]] = Field(
        min_length=1, max_length=200)
