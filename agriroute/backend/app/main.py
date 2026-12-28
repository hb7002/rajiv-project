import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app import config, db
from app.routes import auth, compare, forecast, markets, meta, recommend, sales
from app.security import security_middleware
from app.services import data_loader

log = logging.getLogger("agriroute")


@asynccontextmanager
async def lifespan(app: FastAPI):
    if config.OTP_MODE not in ("console", "test", "email", "twilio"):
        raise RuntimeError("OTP_MODE must be console, test, email or twilio")
    if config.OTP_MODE == "email" and not (config.EMAIL_USER and config.EMAIL_PASS):
        raise RuntimeError("Set EMAIL_USER and EMAIL_PASS in the .env file")
    if config.ENV == "production" and config.OTP_MODE == "test":
        raise RuntimeError("OTP_MODE=test must not be used in production")
    data_loader.load_all()
    db.init()
    yield


prod = config.ENV == "production"
app = FastAPI(
    title="AgriRoute API",
    lifespan=lifespan,
    docs_url=None if prod else "/docs",
    redoc_url=None,
    openapi_url=None if prod else "/openapi.json",
)

# The last middleware added runs first
app.middleware("http")(security_middleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.ALLOWED_ORIGINS,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type", "Authorization"],
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=config.ALLOWED_HOSTS)


@app.exception_handler(Exception)
async def hide_errors(request: Request, exc: Exception):
    log.exception("Unhandled error", exc_info=exc)  # details stay in server logs
    return JSONResponse({"detail": "Something went wrong"}, 500)


@app.exception_handler(RequestValidationError)
async def invalid_input(request: Request, exc: RequestValidationError):
    # Never send the submitted values (such as passwords) back
    errors = [{"field": str(e["loc"][-1]), "message": e["msg"]} for e in exc.errors()]
    return JSONResponse({"detail": errors}, 422)


@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/app/index.html")


app.mount("/app", StaticFiles(directory=config.BASE_DIR / "app" / "static"), name="pages")
app.include_router(auth.router)
app.include_router(sales.router)
app.include_router(compare.router)
app.include_router(markets.router)
app.include_router(meta.router)
app.include_router(forecast.router)
app.include_router(recommend.router)
