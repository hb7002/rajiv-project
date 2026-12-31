"""Signup, login, logout and profile."""


from fastapi import APIRouter, Depends, HTTPException, Request

from app import auth, config, db, otp, security
from app.schemas import Login, OtpRequest, ProfileUpdate, Signup
from app.services import markets

router = APIRouter()


FIELDS = ("name", "phone", "state", "district", "address", "pincode", "email")


def _check_state(state: str) -> None:
    if state not in markets.STATES:
        raise HTTPException(404, "Unknown state")


@router.post("/auth/otp/request")
def request_otp(body: OtpRequest, request: Request):
    if not security.otp_allowed(request.client.host if request.client else ""):
        raise HTTPException(429, "Too many OTP requests. Try again later.")
    with db.connect() as conn:
        if conn.execute("SELECT 1 FROM farmers WHERE phone = ?", (body.phone,)).fetchone():
            raise HTTPException(409, "This phone number is already registered")
    code = otp.send(body.phone, body.email)
    message = "Check your email for the signup code. It expires in 5 minutes."
    if config.OTP_MODE != "email":
        message = "Development code generated. It expires in 5 minutes."
    reply = {"message": message}
    if config.OTP_MODE == "test":
        reply["test_otp"] = code
    return reply


@router.post("/auth/signup", status_code=201)
def signup(body: Signup):
    _check_state(body.state)
    otp.verify(body.phone, body.email, body.otp)
    password_hash = auth.hash_password(body.password)
    try:
        with db.connect() as conn:
            cur = conn.execute(
                "INSERT INTO farmers (name, phone, village_id, password_hash, state, district, "
                "address, pincode, email) VALUES (?, ?, '', ?, ?, ?, ?, ?, ?) RETURNING id",
                (body.name, body.phone, password_hash, body.state, body.district,
                 body.address, body.pincode, body.email.lower()))
            conn.execute("DELETE FROM otps WHERE phone = ?", (body.phone,))
            return {"token": auth.create_session(conn, cur.fetchone()[0])}
    except db.IntegrityError:
        raise HTTPException(409, "This phone number is already registered")


@router.post("/auth/login")
def login(body: Login, request: Request):
    key = (body.phone, request.client.host if request.client else "")
    if security.login_blocked(key):
        raise HTTPException(429, "Too many wrong attempts. Try again in 15 minutes.")
    with db.connect() as conn:
        row = conn.execute("SELECT id, password_hash FROM farmers WHERE phone = ?",
                           (body.phone,)).fetchone()
    ok = auth.check_password(body.password, row["password_hash"] if row else auth.DUMMY_HASH)
    if not row or not ok:
        security.login_failed(key)
        raise HTTPException(401, "Wrong phone number or password")
    with db.connect() as conn:
        return {"token": auth.create_session(conn, row["id"])}


@router.post("/auth/logout")
def logout(farmer: dict = Depends(auth.current_farmer)):
    with db.connect() as conn:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (farmer["token_hash"],))
    return {"message": "Logged out"}


@router.get("/me")
def profile(farmer: dict = Depends(auth.current_farmer)):
    return {k: farmer[k] for k in FIELDS}


@router.put("/me")
def update_profile(body: ProfileUpdate, farmer: dict = Depends(auth.current_farmer)):
    _check_state(body.state)
    with db.connect() as conn:
        conn.execute(
            "UPDATE farmers SET name = ?, state = ?, district = ?, address = ?, pincode = ? "
            "WHERE id = ?",
            (body.name, body.state, body.district, body.address, body.pincode, farmer["id"]))
    return {**body.model_dump(), "phone": farmer["phone"], "email": farmer["email"]}


@router.delete("/me")
def delete_account(farmer: dict = Depends(auth.current_farmer)):
    """Removes the farmer and all their records."""
    with db.connect() as conn:
        conn.execute("DELETE FROM farmers WHERE id = ?", (farmer["id"],))
    return {"message": "Account deleted"}
