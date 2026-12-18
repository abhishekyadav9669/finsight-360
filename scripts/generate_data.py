"""Reproducible INR demo extracts. No research records or credentials are read."""
import argparse
import calendar
import csv
import hashlib
import json
import math
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
STAGES = "visit register profile_complete application_start application_submit approved disbursed".split()
PROFILES = {"demo": (1000,2000,1200,10,12,10000,50000),
            "full": (25000,50000,30000,100,1000,100000,500000),
            "tiny": (10,20,12,3,3,24,120)}


def money(value):
    return Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def schedule(amount: Decimal, rate: Decimal, term: int, start: date):
    """Use an anchored day, clamping to month end without accumulating drift."""
    r = rate/12
    emi = money(amount*r/(1-(1+r)**(-term)) if r else amount/term)
    balance = amount
    for n in range(1,term+1):
        year, index = divmod(start.year*12+start.month-1+n,12)
        due = date(year,index+1,min(start.day,calendar.monthrange(year,index+1)[1]))
        interest = money(balance*r)
        principal = balance if n==term else emi-interest
        balance -= principal
        yield n,due,principal,interest
    assert balance == 0


def generate(output: Path, seed: int, profile: str, cutoff: date) -> dict:
    customers,apps,loans,lenders,campaigns,sessions,events = PROFILES[profile]
    rng = np.random.default_rng(seed)
    output.mkdir(parents=True,exist_ok=False)
    manifest = dict(kind="synthetic", as_of=str(cutoff), seed=seed,
                    profile=profile, currency="INR", schema_version=1, tables={})

    def write(name, fields, rows):
        path = output/(name+".csv")
        count = 0
        with path.open("w",encoding="utf-8",newline="") as f:
            writer = csv.writer(f,lineterminator="\n")
            writer.writerow(fields.split())
            for row in rows:
                writer.writerow(row)
                count += 1
        with path.open("rb") as f:
            checksum = hashlib.file_digest(f,"sha256").hexdigest()
        manifest["tables"][name] = dict(rows=count,sha256=checksum)

    def pick(items):
        return items[int(rng.integers(len(items)))]

    def integer(low,high):
        return int(rng.integers(low,high))

    start = cutoff-timedelta(days=729)
    signup = [start+timedelta(days=integer(0,365)) for _ in range(customers)]
    write("customers","external_id signup_date region age_group income_monthly existing_monthly_debt occupation_group",
          ((f"C{i}",d,pick(["West","East","North","South"]),pick(["21-29","30-44","45-60"]),
            integer(25,130)*1000,integer(0,12)*1000,pick(["salaried","self-employed"]))
           for i,d in enumerate(signup)))
    write("lenders","external_id display_label lender_type active",
          ((f"L{i}",f"Demo {i}",pick(["bank","nbfc"]),True) for i in range(lenders)))
    write("loan_products","product_code category rate_min rate_max min_tenure_months max_tenure_months currency",
          ((f"P{i}",name,"0.080000","0.180000",6,24,"INR")
           for i,name in enumerate(["education","personal","vehicle"])))
    statuses = ["approved"]*loans + [pick(["withdrawn","pending","rejected"]) for _ in range(apps-loans)]
    rng.shuffle(statuses)
    applications,contracts,dues,payments,transactions = [],[],[],[],[]
    for i,status in enumerate(statuses):
        c = integer(0,customers)
        applied = signup[c]+timedelta(days=integer(1,(cutoff-signup[c]).days-10))
        decided = applied+timedelta(days=integer(1,6)) if status!="pending" else None
        term = pick([6,12,18,24])
        amount = money(integer(10,501)*1000)
        applications.append((f"A{i}",f"C{c}",f"P{integer(0,3)}",amount,term,applied,decided,status,"demo"))
        if status!="approved":
            continue
        disbursed = decided+timedelta(days=integer(1,5))
        rate = Decimal(integer(8,19))/100
        loan = f"B{i}"
        transactions.append((f"D{i}",loan,None,"disbursement",disbursed,amount,"INR"))
        settled = True
        for n,due,p,interest in schedule(amount,rate,term,disbursed):
            sid = f"{loan}-{n}"
            dues.append((sid,loan,n,due,p,interest,p+interest))
            delay = pick([0,0,0,0,2,8,32,90,None])
            paid = money(0)
            if due<=cutoff and delay is not None:
                split = integer(0,5)==0
                first = money(p/2) if split else p
                parts = [(first,interest,delay)]
                if split and integer(0,2):
                    parts.append((p-first,money(0),delay+10))
                for principal,fee,days in parts:
                    when = due+timedelta(days=days)
                    if when>cutoff:
                        continue
                    ref = f"R{len(payments)}"
                    paid += principal+fee
                    payments.append((ref,sid,when,principal+fee,principal,fee,"success"))
                    transactions.append(("T"+ref,loan,ref,"repayment",when,principal+fee,"INR"))
            settled &= paid==p+interest
        contracts.append((loan,f"A{i}",f"L{integer(0,lenders)}",amount,format(rate,".6f"),term,
                          disbursed,"closed" if settled else "active","INR"))
    write("loan_applications","external_id customer_id product_id requested_amount requested_tenure_months application_date decision_date status source",applications)
    write("loans","external_id application_id lender_id principal annual_rate tenure_months disbursed_date status currency",contracts)
    write("repayment_schedules","external_id loan_id installment_no due_date principal_due interest_due total_due",dues)
    write("repayments","external_id schedule_id paid_at amount principal_paid interest_paid payment_status",payments)
    write("transactions","external_ref loan_id repayment_id type occurred_at amount currency",transactions)
    channels = [pick(["email","search","social"]) for _ in range(campaigns)]
    write("campaigns","external_id channel campaign_name start_date end_date spend currency",
          ((f"M{i}",ch,f"Demo {i}",start,cutoff,integer(100,50000),"INR") for i,ch in enumerate(channels)))
    visits = []
    def stream_events():
        for i in range(sessions):
            # Weekend and seasonal weighting, with visits allowed to drop out at any funnel stage.
            while True:
                day = integer(0,729)
                if rng.random() < 0.72+0.24*math.sin(day*2*math.pi/365):
                    break
            t = datetime.combine(start+timedelta(days=day),datetime.min.time(),tzinfo=timezone.utc)
            t += timedelta(seconds=integer(0,85000))
            count = 3 if i%2==0 else 7
            progress = min(count,int(rng.geometric(.24)))
            source = integer(0,campaigns)
            visits.append((f"S{i}",f"V{integer(0,sessions*3//4)}",None,f"M{source}",channels[source],
                           pick(["desktop","mobile"]),t.isoformat(),(t+timedelta(seconds=count*25)).isoformat()))
            for j in range(count):
                yield (f"E{i}-{j}",f"S{i}",STAGES[j] if j<progress else "page_view",
                       (t+timedelta(seconds=j*25)).isoformat(),j+1)
    write("website_events","event_key session_id event_name occurred_at sequence_no",stream_events())
    assert manifest["tables"]["website_events"]["rows"]==events
    write("website_sessions","external_id visitor_key customer_id campaign_id source device_type started_at ended_at",visits)
    bad = [[f"X{i}","C0","2026-01-01","100.00","web",f"Z{i}"] for i in range(20)]
    truth = {"missing_optional":[1],"duplicate_id":[2],"invalid_date":[3],"negative":[4],
             "broken_ref":[5],"invalid_amount":[6],"replayed_event":[7]}
    for row,col,value in [(1,4,""),(2,0,"X0"),(3,2,"2026-02-30"),(4,3,"-1"),
                          (5,1,"missing"),(6,3,"bad"),(7,5,"Z0")]:
        bad[row][col] = value
    write("dirty_fixture","external_id customer_id date amount source event_key",bad)
    manifest["fixture_zero_based_rows"] = truth
    (output/"manifest.json").write_text(json.dumps(manifest,indent=2,sort_keys=True)+"\n")
    return manifest


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed",type=int,default=57)
    parser.add_argument("--profile",choices=list(PROFILES),default="demo")
    parser.add_argument("--as-of",type=date.fromisoformat,default=date(2026,12,1))
    parser.add_argument("--out",type=Path)
    args = parser.parse_args()
    dest = args.out or ROOT/"data/synthetic"/f"{args.profile}-{args.seed}-{args.as_of}"
    if dest.exists():
        parser.error("Output exists. Choose another --out directory to preserve the first run.")
    data = generate(dest,args.seed,args.profile,args.as_of)
    print({k:v["rows"] for k,v in data["tables"].items()})
