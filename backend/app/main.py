"""Local MongoDB workspace with separate public research summaries."""

import json
import time
from . import operations
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel

from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from .complaints import router as complaint_router
from .marketing import router as marketing_router
from .evidence import router as evidence_router
from .assistant import router as assistant_router
from .report_jobs import router as jobs_router
from .advanced import router as advanced_router
from .admin import router as admin_router
from .sql_workspace import router as sql_router
from .reporting import router as reporting_router
from .loan_breakdown import router as loan_breakdown_router
from .risk import router as risk_router
from .workspace import router
from .emi import router as emi_router
from .explore import router as finance_router

app = FastAPI(title="FinSight 360", version="0.16.0")
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)
app.include_router(router)
app.include_router(assistant_router)
app.include_router(jobs_router)
app.include_router(advanced_router)
app.include_router(admin_router)
app.include_router(marketing_router)
app.include_router(complaint_router)
app.include_router(evidence_router)
app.include_router(sql_router)
app.include_router(risk_router)
app.include_router(reporting_router)
app.include_router(loan_breakdown_router)
app.include_router(emi_router)
app.include_router(finance_router)
BASE = Path(__file__).resolve().parents[2] / "data/manifests"


class Study(BaseModel):
    dataset: str
    rows: int
    columns: int
    positive_percent: float
    counts: dict[str, int]
    doi: str
    unknown: dict[str, int]


class Research(BaseModel):
    data: list[Study]
    meta: dict[str, str]


@app.get("/api/v1/research/profiles")
def profiles() -> Research:
    """Serve two public aggregate profiles without any identifying fields."""
    try:
        studies = [
            Study.model_validate(json.loads((BASE / (key + ".json")).read_text()))
            for key in ("UCI-CC", "UCI-BM")
        ]
    except (OSError, ValueError) as exc:
        raise HTTPException(503, "Research profiles unavailable") from exc
    return Research(data=studies, meta={"request_id": str(uuid4())})


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError):
    # Invalid requests may contain form values or credentials. Return field names only.
    fields = sorted(
        {
            str(e["loc"][1])
            for e in exc.errors()
            if len(e["loc"]) > 1
            and str(e["loc"][1])
            in {
                "email",
                "password",
                "new",
                "current",
                "role",
                "active",
                "upload_mb",
                "report_days",
                "session_minutes",
            }
        }
    )
    return JSONResponse(
        status_code=422,
        content={
            "detail": "Check " + (", ".join(fields) or "the input fields") + ".",
            "request_id": operations.request_id.get(),
        },
    )


@app.middleware("http")
async def private_pages(request: Request, call_next):
    identifier = uuid4().hex
    token = operations.request_id.set(identifier)
    started = time.monotonic()
    try:
        response = await call_next(request)
    except Exception:
        response = JSONResponse(
            {"detail": "Request failed. Try again.", "request_id": identifier},
            status_code=500,
        )
    finally:
        operations.request_id.reset(token)
    if request.url.path.startswith("/api/"):
        response.headers["X-Request-ID"] = identifier
        response.headers["Cache-Control"] = "no-store"
        route = getattr(request.scope.get("route"), "path", None) or "unknown"
        operations.record(route, identifier, response.status_code, started)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path == "/":
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        )
    return response
