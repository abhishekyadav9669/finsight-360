"""Check a running local demo with its own generated user. No credentials printed."""
import json
import csv
import re
from decimal import Decimal
import httpx
from scripts.local_db import STATE,ROOT

def main():
    user="analyst@gmail.com"
    with httpx.Client(base_url="http://127.0.0.1:3000",trust_env=False,timeout=12) as client:
        html=client.get("/").raise_for_status().text
        assets=re.findall(r'"/assets/([^"]+)"',html)
        assert len(assets)>=2
        for asset in assets:
            client.get("/assets/"+asset).raise_for_status()
        client.get("/api/v1/health/ready").raise_for_status()
        password=json.loads((STATE/"demo-logins.json").read_text())[user]
        login=client.post("/api/v1/auth/login",json=dict(email=user,password=password)).raise_for_status()
        overview=client.get("/api/v1/analytics/overview").raise_for_status().json()["data"]
        with (ROOT/"data/synthetic/demo-57-2026-12-01/loans.csv").open() as f:
            principal=sum(Decimal(row["principal"]) for row in csv.DictReader(f))
        assert sum(Decimal(r["amount"]) for r in overview["monthly"])==principal==Decimal(overview["disbursed"])
        assert sum(r["loans"] for r in overview["monthly"])==overview["loans"]==1200
        print("Assets OK. Portfolio verified", {k:v for k,v in overview.items() if k!="monthly"})
        client.post("/api/v1/auth/logout",headers={"X-CSRF-Token":login.json()["data"]["csrf"]}).raise_for_status()
        assert client.get("/api/v1/auth/me").status_code==401

if __name__=="__main__":
    main()
