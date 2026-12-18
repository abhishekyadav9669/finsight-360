"""Isolated UCI-CC research. Activation is bound to both artifact and model card."""

import gzip
import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StrictInt, Field, model_validator

from .credit_model import NUMERIC, STATUS, FEATURES, score
from .workspace import actor, client, require, wrap
from .intake import now

router = APIRouter(prefix="/api/v1")
PATH = Path(__file__).resolve().parents[2] / "models/credit"
FAMILY = "UCI-CC"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def authorized(user=Depends(actor)):
    if (
        user["role"] not in {"admin", "risk", "analyst"}
        or "portfolio" not in user["permissions"]
    ):
        raise HTTPException(403, "Research access denied")
    return user


@lru_cache(maxsize=1)
def decode(raw, metadata):
    card = json.loads(metadata)
    if (
        card["family"] != FAMILY
        or card["features"] != FEATURES
        or card["sha256"] != sha(raw)
        or card["version"] != "cc-" + sha(raw)[:12]
    ):
        raise ValueError("Model checksum or schema mismatch")
    obj = json.loads(gzip.decompress(raw))
    if (
        obj["kind"] != card["selected"]
        or obj["levels"] != card["levels"]
        or set(card["bounds"]) != set(NUMERIC)
        or set(card["levels"]) != set(STATUS)
        or len(obj["mean"]) != len(NUMERIC)
        or len(obj["scale"]) != len(NUMERIC)
        or not 0 <= score(obj, card["sample"]) <= 1
    ):
        raise ValueError("Invalid model schema")
    return card, obj, sha(metadata)


def bundle():
    try:
        return decode(
            (PATH / "weights.json.gz").read_bytes(), (PATH / "card.json").read_bytes()
        )
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        ArithmeticError,
        EOFError,
    ) as exc:
        raise HTTPException(503, "MODEL_UNAVAILABLE") from exc


def active(c, checksum):
    return (
        c.finsight_app.active_models.find_one({"_id": FAMILY, "card_sha256": checksum})
        is not None
    )


@router.get("/models")
def models(user=Depends(authorized), c=Depends(client)):
    card, _, checksum = bundle()
    return wrap(dict(**card, active=active(c, checksum), card_sha256=checksum))


@router.get("/models/{version}/card")
def download(version: str, user=Depends(authorized)):
    card, _, _ = bundle()
    if version != card["version"]:
        raise HTTPException(404, "Unknown model")
    return JSONResponse(
        card, headers={"Content-Disposition": f'attachment; filename="{version}.json"'}
    )


class Approval(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    reviewed: Literal[True]
    card_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


@router.post("/models/{version}/activate")
def activate(
    version: str,
    approval: Approval,
    user=Depends(actor),
    email=Depends(require("manage")),
    c=Depends(client),
):
    if user["role"] != "admin":
        raise HTTPException(403, "Admin required")
    card, _, checksum = bundle()
    if version != card["version"] or approval.card_sha256 != checksum:
        raise HTTPException(409, "Review the current model card")
    if (
        card["models"][card["selected"]]["validation"]["average_precision"]
        <= card["models"]["dummy"]["validation"]["average_precision"]
    ):
        raise HTTPException(409, "Validation result does not beat the baseline")
    with c.start_session() as s, s.start_transaction():
        c.finsight_app.active_models.replace_one(
            {"_id": FAMILY},
            dict(
                _id=FAMILY, version=version, card_sha256=checksum, at=now(), actor=email
            ),
            session=s,
            upsert=True,
        )
        c.finsight_app.audit.insert_one(
            dict(
                actor=email,
                action="model.activate",
                at=now(),
                version=version,
                card_sha256=checksum,
            ),
            session=s,
        )
    return wrap(dict(active=True, version=version))


class Simulation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    family: Literal["UCI-CC"]
    model_id: str = Field(max_length=48)
    features: dict[str, StrictInt]
    low: float = Field(default=0.20, gt=0, lt=1)
    high: float = Field(default=0.50, gt=0, lt=1)

    @model_validator(mode="after")
    def validate_inputs(self):
        if self.low >= self.high or set(self.features) != set(FEATURES):
            raise ValueError("Provide all 19 fields and ordered band cutoffs")
        return self


@router.post("/risk/predict")
def predict(body: Simulation, user=Depends(authorized), c=Depends(client)):
    card, model, checksum = bundle()
    if not active(c, checksum):
        raise HTTPException(503, "MODEL_UNAVAILABLE")
    if body.model_id != card["version"]:
        raise HTTPException(409, "Reload the model card")
    for k, v in body.features.items():
        if k in NUMERIC:
            lo, hi = card["bounds"][k]
            if not lo <= v <= hi:
                raise HTTPException(422, f"{k} outside training range [{lo}, {hi}]")
        elif v not in card["levels"][k]:
            raise HTTPException(422, f"{k} is an unseen repayment code")
    p = score(model, body.features)
    if not math.isfinite(p) or not 0 <= p <= 1:
        raise HTTPException(503, "MODEL_UNAVAILABLE")
    c.finsight_app.audit.insert_one(
        dict(
            actor=user["email"],
            action="model.simulate",
            version=card["version"],
            at=now(),
        )
    )
    return wrap(
        dict(
            probability=p,
            band="Low" if p < body.low else "Medium" if p < body.high else "High",
            version=card["version"],
            warning=card["warning"],
            limitations=card["limitations"],
            top_features=card["importance"][:5],
        )
    )
