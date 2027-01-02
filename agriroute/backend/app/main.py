import logging
import psycopg
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app import config, db
from app.routes import auth, compare, forecast, intelligence, markets, messages, meta, recommend, sales
from app.security import security_middleware
from app.services import data_loader

log = logging.getLogger("agriroute")


@asynccontextmanager
async def lifespan(app: FastAPI):
    if config.OTP_MODE not in ("console", "test", "email"):
        raise RuntimeError("OTP_MODE must be console, test or email")
    if config.ENV == "production":
        if not config.DATABASE_URL:
            raise RuntimeError("Production requires a PostgreSQL DATABASE_URL")
        if config.OTP_MODE != "email":
            raise RuntimeError("Production requires OTP_MODE=email")
        if not (config.BREVO_API_KEY and config.BREVO_SENDER_EMAIL):
            raise RuntimeError("Set BREVO_API_KEY and BREVO_SENDER_EMAIL")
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


@app.exception_handler(psycopg.OperationalError)
async def database_unavailable(request: Request, exc: Exception):
    log.warning("PostgreSQL unavailable. Check connectivity and DNS.")
    return JSONResponse({"detail": "Database temporarily unavailable. Please retry in a minute."},
                        status_code=503, headers={"Retry-After": "60"})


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
app.include_router(intelligence.router)
app.include_router(messages.router)
app.include_router(sales.router)
app.include_router(compare.router)
app.include_router(markets.router)
app.include_router(meta.router)
app.include_router(forecast.router)
app.include_router(recommend.router)
