"""Build and execute the project's own EDA notebook cells from the immutable demo."""

import contextlib
import io
import os
from pathlib import Path
from scripts.local_db import ROOT

os.environ.setdefault("MPLCONFIGDIR", str(ROOT / "artifacts/mpl"))
os.environ.setdefault("MPLBACKEND", "Agg")
import nbformat as nb

cells = [
    (
        "markdown",
        """# Loan mix and late payments
**FinSight 360 · Simulated INR portfolio · 1 December 2026**

Run from the repository or notebooks folder after generating the demo. Descriptive statistics summarize these records. Inference adds assumptions about how observations arise. This simulation cannot support a real underwriting decision.""",
    ),
    (
        "code",
        """from pathlib import Path
import pandas as pd, numpy as np, matplotlib.pyplot as plt, seaborn as sns
from scipy.stats import chi2_contingency
import json, hashlib
from decimal import Decimal
root=Path.cwd() if Path("data/manifests").exists() else Path.cwd().parent
folder=root/"data/synthetic/demo-57-2026-12-01"
manifest=json.loads((root/"data/manifests/demo.json").read_text())
cutoff=pd.Timestamp(manifest["as_of"])
def read(table):
    path=folder/(table+".csv")
    assert hashlib.sha256(path.read_bytes()).hexdigest()==manifest["tables"][table]["sha256"]
    return pd.read_csv(path)
loans=read("loans")
apps=read("loan_applications")
products=read("loan_products")
facts=(loans.merge(apps[["external_id","product_id","customer_id"]].rename(columns={"external_id":"app"}),left_on="application_id",right_on="app",validate="1:1")
       .merge(products[["product_code","category"]],left_on="product_id",right_on="product_code",validate="m:1"))
assert len(facts)==len(loans)
print("Coverage",facts.disbursed_date.min(),facts.disbursed_date.max(),len(facts),"loans")
print(facts[["principal","annual_rate","tenure_months"]].describe().round(3).to_string())
print("Missing by column",facts.isna().sum().to_dict())""",
    ),
    (
        "markdown",
        """## Distribution and association
Compare the mean with the median before choosing a typical amount. IQR fences identify records for review without deleting them. Pairwise correlations use complete pairs and cannot establish causation.""",
    ),
    (
        "code",
        """q1,q3=facts.principal.quantile([.25,.75])
iqr=q3-q1
flag=~facts.principal.between(q1-1.5*iqr,q3+1.5*iqr)
print("IQR",iqr,"Flagged",int(flag.sum()))
print(facts.groupby("category").principal.agg(["size","mean","median","sum"]).round(2))
fig,ax=plt.subplots(1,2,figsize=(11,4))
sns.histplot(data=facts,x="principal",bins=20,color="#06776d",ax=ax[0])
sns.heatmap(facts[["principal","annual_rate","tenure_months"]].corr(),annot=True,fmt=".2f",vmin=-1,vmax=1,cmap="vlag",ax=ax[1])
ax[0].set_xlabel("Principal (INR)")
fig.tight_layout()
plt.show()""",
    ),
    (
        "markdown",
        """## Late installments
Use one first due date per borrower to avoid counting repeat borrowers multiple times. Include successful payments through the due date only. A short payment on the due date counts as late even if the customer subsequently catches up. The statistical test is exploratory.""",
    ),
    (
        "code",
        """dues=read("repayment_schedules")
dues=dues[pd.to_datetime(dues.due_date)<=cutoff]
payments=read("repayments")
p=payments[payments.payment_status=="success"].merge(dues[["external_id","due_date"]].rename(columns={"external_id":"schedule_id"}),on="schedule_id",validate="m:1")
p=p[p.paid_at<=p.due_date].copy()
p["paise"]=(p.amount*100).round().astype("int64")
dues=dues.copy()
dues["late"]=dues.external_id.map(p.groupby("schedule_id").paise.sum()).fillna(0)<(dues.total_due*100).round()
each=(dues.merge(facts[["external_id","category","customer_id"]].rename(columns={"external_id":"loan_id"}),on="loan_id",validate="m:1")
      .sort_values(["due_date","external_id"]).drop_duplicates("customer_id"))
table=pd.crosstab(each.category,each.late)
print(table)
if min(table.shape)>1:
    stat,pvalue,_,expected=chi2_contingency(table,correction=False)
    if expected.min()>=5:
        print("n",len(each),"p-value",round(pvalue,4),"Cramer's V",round(np.sqrt(stat/(len(each)*(min(table.shape)-1))),4))
    else:
        print("Insufficient expected counts for chi-square.")""",
    ),
    (
        "code",
        """from scipy.stats import binomtest
decided=apps[apps.status.isin(["approved","rejected"])]
k=int((decided.status=="approved").sum())
interval=binomtest(k,len(decided)).proportion_ci(method="wilson")
print(f"Approved {k}/{len(decided)}. Illustrative Wilson interval {interval.low:.1%} to {interval.high:.1%}.")
top=facts.groupby("category").principal.sum().idxmax()
share=facts.loc[facts.category==top,"principal"].sum()/facts.principal.sum()
print(f"1. {top} has {share:.1%} of disbursed value. Check capacity against next quarter. Product mix is simulated.")
print(f"2. {each.late.sum()}/{len(each)} first dues were late. Pilot reminders and measure change against a control group. These simulated delays do not imply intent.")
print(f"3. {len(apps)-len(decided)} applications were outside the approval denominator. Track pending and withdrawn separately and validate the status mix on another snapshot. No causal interpretation.")""",
    ),
]
if __name__ == "__main__":
    dest = ROOT / "notebooks"
    dest.mkdir(exist_ok=True)
    notebook = nb.v4.new_notebook(
        metadata={
            "kernelspec": {
                "display_name": "Python 3",
                "language": "python",
                "name": "python3",
            }
        }
    )
    scope = {}
    index = 0
    for kind, code in cells:
        if kind == "markdown":
            cell = nb.v4.new_markdown_cell(code)
        else:
            index += 1
            cell = nb.v4.new_code_cell(code, execution_count=index)
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                exec(compile(code, "FinSight EDA", "exec"), scope)
            cell.outputs.append(
                nb.v4.new_output("stream", name="stdout", text=stdout.getvalue())
            )
            if index == 2:
                import base64

                image = io.BytesIO()
                scope["fig"].savefig(image, format="png", dpi=110)
                cell.outputs.append(
                    nb.v4.new_output(
                        "display_data",
                        data={"image/png": base64.b64encode(image.getvalue()).decode()},
                    )
                )
            print(stdout.getvalue())
        notebook.cells.append(cell)
    nb.validate(notebook)
    nb.write(notebook, dest / "02_eda.ipynb")
