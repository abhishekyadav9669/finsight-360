"""Verify the pinned UCI archives and publish aggregate research profiles only."""
import argparse
import hashlib
import io
import json
import urllib.request
import zipfile
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://archive.ics.uci.edu/static/public/"
SOURCES = {
    "UCI-CC": ("350/default+of+credit+card+clients.zip", "10.24432/C55S3H",
               "Yeh, I. (2009)", "default payment next month", 30000),
    "UCI-BM": ("222/bank+marketing.zip", "10.24432/C5K306",
               "Moro, S., Rita, P., & Cortez, P. (2014)", "y", 45211),
}
LIMIT = 20_000_000


def digest(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def member(blob: bytes, name: str) -> bytes:
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        matches = [m for m in archive.infolist() if m.filename == name]
        if len(matches) != 1 or matches[0].file_size > LIMIT:
            raise ValueError("Unexpected archive layout")
        return archive.read(matches[0])


def load_frame(key: str, blob: bytes):
    if key == "UCI-CC":
        b = member(blob, "default of credit card clients.xls")
        frame = pd.read_excel(io.BytesIO(b), engine="xlrd", header=1)
        expected = ["ID", "LIMIT_BAL", "SEX", "EDUCATION", "MARRIAGE", "AGE",
                    "PAY_0", *[f"PAY_{i}" for i in range(2, 7)],
                    *[f"{p}{i}" for p in ("BILL_AMT", "PAY_AMT") for i in range(1,7)],
                    "default payment next month"]
        if not frame.ID.is_unique or frame.ID.isna().any():
            raise ValueError("Missing or duplicate client ID")
    else:
        b = member(member(blob, "bank.zip"), "bank-full.csv")
        frame = pd.read_csv(io.BytesIO(b), sep=";")
        expected = ("age job marital education default balance housing loan contact day "
                    "month duration campaign pdays previous poutcome y").split()
    if list(frame) != expected:
        raise ValueError("Source schema drift")
    return frame, digest(b)


def describe(key: str, frame: pd.DataFrame) -> dict:
    target = SOURCES[key][3]
    y = frame[target]
    positive = 1 if key == "UCI-CC" else "yes"
    if y.isna().any() or set(y.unique()) != ({0,1} if key == "UCI-CC" else {"yes","no"}):
        raise ValueError("Unexpected target")
    # A matching profile is not proof that two people have the same identity.
    comparison = frame.drop(columns=["ID"], errors="ignore")
    return dict(rows=len(frame), columns=len(frame.columns), schema=frame.dtypes.astype(str).to_dict(),
                missing=frame.isna().sum().to_dict(),
                unknown={k:int((frame[k]=="unknown").sum()) for k in frame
                         if (frame[k]=="unknown").any()},
                exact_duplicates=int(frame.duplicated().sum()),
                duplicates_excluding_id=int(comparison.duplicated().sum()),
                target=target, counts={str(k):int(v) for k,v in y.value_counts().items()},
                positive_percent=round(100*float((y==positive).mean()),3))


def audit(key: str, download: bool) -> dict:
    path, doi, authors, _, count = SOURCES[key]
    raw = ROOT/"data/raw"/Path(path).name
    output = ROOT/"data/manifests"/(key+".json")
    prior = json.loads(output.read_text()) if output.exists() else {}
    if raw.exists():
        blob = raw.read_bytes()
    elif download:
        with urllib.request.urlopen(BASE+path, timeout=45) as response:
            blob = response.read(LIMIT+1)
    else:
        raise FileNotFoundError(f"{raw.name} missing. Use --download")
    if len(blob)>LIMIT or (prior and digest(blob)!=prior["sha256"]):
        raise ValueError(f"{key} unexpected size or hash. Review source version separately.")
    frame, content_hash = load_frame(key, blob)
    if len(frame)!=count:
        raise ValueError("Source row count changed")
    report = dict(dataset=key, source=BASE+path, doi=doi, authors=authors,
                  license="CC BY 4.0", scope="isolated research", schema_version=1,
                  retrieved_at=prior.get("retrieved_at",date.today().isoformat()),
                  sha256=digest(blob), table_sha256=content_hash, **describe(key,frame))
    if not raw.exists():
        raw.parent.mkdir(parents=True,exist_ok=True)
        with raw.open("xb") as stream:
            stream.write(blob)
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--download",action="store_true")
    args = parser.parse_args()
    for dataset in SOURCES:
        result = audit(dataset,args.download)
        print(dataset,{k:v for k,v in result.items() if k not in ("schema","missing")},
              "nulls",sum(result["missing"].values()))
