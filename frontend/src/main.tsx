import {createRoot} from "react-dom/client";
import {useState,useEffect} from "react";
import "./style.css";
import Workspace from "./Workspace";

type Study = {dataset:string;rows:number;columns:number;positive_percent:number;
  counts:Record<string,number>;unknown:Record<string,number>;doi:string};

function App(){
  const [data,setData] = useState<Study[]>([]);
  const [error,setError] = useState(false);
  useEffect(()=>{
    fetch("/api/v1/research/profiles").then(response=>{
      if(!response.ok) throw Error();
      return response.json();
    }).then(body=>setData(body.data)).catch(()=>setError(true));
  },[]);
  return <><header>FinSight 360 <span>Research / Data quality</span></header>
    <h1>Research datasets</h1>
    <p>Historical observations from UCI. Rates describe the sample, not model performance.</p>
    {error?<p role="alert">Cannot load profiles. Check the API and reload.</p>:!data.length?<p>Loading profiles…</p>:null}
    <section>{data.map(s=>{
      const credit = s.dataset==="UCI-CC";
      return <article key={s.dataset}>
        <small>{credit?"TAIWAN · CREDIT CARDS":"PORTUGAL · MARKETING"}</small>
        <h2>{credit?"Next-month default":"Deposit subscription"}</h2>
        <strong>{s.positive_percent.toFixed(2)}%</strong>
        <progress value={s.positive_percent} max="100" aria-label="Observed positive share"/>
        <p>{(s.counts[credit?"1":"yes"]).toLocaleString("en-US")} of {s.rows.toLocaleString("en-US")} records</p>
        <details><summary>Review data quality</summary>
          <p>{s.columns} source columns. Exclude {credit?"client ID":"call duration"} from model inputs.</p>
          {Object.entries(s.unknown).map(([key,n])=><p key={key}>{key} · {n.toLocaleString("en-US")} unknown</p>)}
        </details>
        <a href={"https://doi.org/"+s.doi}>Source dataset ↗</a></article>;
    })}</section></>;
}
createRoot(document.getElementById("root")!).render(<Workspace research={<App/>}/>);
