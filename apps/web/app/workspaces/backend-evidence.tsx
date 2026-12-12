"use client";
import {useEffect,useState} from "react";
import Link from "next/link";
import HistoricalGoldExplorer, {type GoldDay} from "./historical-gold-explorer";
import {DEFAULT_TAXI_MONTH,isTaxiMonth,TAXI_REPORTING_MONTHS,taxiAssistantHref,taxiMonthName,type TaxiMonth} from "../taxi-reporting-months";
import {Database,ShieldCheck,RefreshCw,AlertTriangle,LockKeyhole} from "lucide-react";

type Source={id:string;name:string;historical:string;latest:string;historical_state:string;latest_state:string;approved_snapshot:string|null;verified_rows:number|null};
type Catalog={tenant_id:string;environment:string;sources:Source[]};
type Bronze={tenant_id:string;source:string;state:string;downloads:{period:string;file_name:string;bytes:number;sha256:string;stage:string;schema_validated:boolean;row_count:null}[];caveat:string};
type GoldReport={tenant_id:string;source_month:string;source_sha256:string;gold_sha256?:string;preview_sha256?:string;daily_reporting_values_verified?:boolean;validated_source_rows:number;silver_rows:number;quarantined_rows:number;in_month_trip_count:number;outside_month_trip_count:number;in_month_days:number;outside_month_days:number;daily:GoldDay[];caveat:string};
type QualityEvidence={tenant_id:string;state:string;source_month:string;preview_sha256?:string;accepted_percent:number;quarantined_percent:number;source_records:number;silver_records:number;quarantined_records:number;out_of_month_trips:number;report_age_hours:number;report_age_band:string;validation_warning_counts:Record<string,number>;transformation_rejection_reasons:Record<string,number>;reconciliation_ok:boolean;production_approved:boolean;validation_completed_at_utc:string;report_generated_at_utc:string;live_source_freshness:null;caveat:string};
type MtaObservation={event_id:string;feed_id:string;provider_timestamp_utc:string;observation_age_seconds:number;entities:number;trip_updates:number;vehicle_positions:number;alerts:number};
type MtaResponse={tenant_id:string;state:string;count:number;observations:MtaObservation[];live_stream_connected:boolean;production_approved:boolean;caveat?:string};
type MtaMonitor={tenant_id:string;state:string;checked_at_utc:string;consumer_lag_messages:number|null;offset_state:string;stored_aggregate_records:number;latest_stored_source_age_seconds:number;snapshot_age_seconds:number;snapshot_stale:boolean;caveat:string};
type MtaAlertEntry={snapshot_sha256:string;source_snapshot_checked_at_utc:string;assessed_at_utc:string;status:string;alert_count:number;incident_lifecycle:string;alerts:{code:string;severity:string;reason:string;manual_action:string}[]};
type MtaAlertHistory={tenant_id:string;state:string;count:number;entries:MtaAlertEntry[];production_approved:boolean;caveat:string};
type IncidentReview={assessment_sha256:string;severity:string;alerts:string[];review_state:string;last_action_utc:string|null;assignee:string|null;resolution_self_reported:boolean};
type IncidentReviewResponse={tenant_id:string;state:string;count:number;incidents:IncidentReview[];production_approved:boolean;caveat?:string};
type MtaRecoveryReport={checked_at_utc:string;backup_file_name:string;backup_records:number;restored_records:number;sqlite_integrity:string;isolated_restore_verified:boolean;report_age_seconds:number;report_stale:boolean;backup_integrity_digest_matches:boolean;live_source_compared:boolean;kafka_recovery_tested:boolean;caveat:string};
type MtaRecoveryResponse={tenant_id:string;state:string;report:MtaRecoveryReport|null;production_approved:boolean;caveat:string};
type Readiness={tenant_id:string;release_status:string;approved_controls:number;required_controls:number;controls:{id:string;status:string}[]};
type Load<T>={state:"loading"|"ready"|"unauthorized"|"error";data?:T;message?:string};
type GoldLoad=Load<GoldReport>|{state:"stale";data?:undefined;message?:undefined};
type TaxiSelection={month:TaxiMonth|null;citedGold:string|null;citedPreview:string|null};

function readTaxiSelection():TaxiSelection{
 const query=new URLSearchParams(window.location.search);
 const [month=DEFAULT_TAXI_MONTH,...duplicates]=query.getAll("month");
 return {
  month:!duplicates.length&&isTaxiMonth(month)?month:null,
  citedGold:query.get("gold"),
  citedPreview:query.get("preview"),
 };
}

async function loadEvidence<T>(path:string,signal:AbortSignal,read?:(payload:unknown)=>T|null):Promise<Load<T>>{
 try{
  const result=await fetch("/api/portal/"+path,{credentials:"same-origin",cache:"no-store",signal});
  if(result.status===401||result.status===403)return {state:"unauthorized",message:"Authentication or permission required"};
  if(!result.ok)return {state:"error",message:"Backend unavailable (HTTP "+result.status+")"};
  const payload:unknown=await result.json();
  const data=read?read(payload):payload as T;
  if(data===null&&read)return {state:"error",message:"The reporting snapshot is incomplete or invalid"};
  return {state:"ready",data:data as T};
 }catch{
  return {state:"error",message:"Cannot reach backend API"};
 }
}

function readGoldReport(payload:unknown):GoldReport|null{
 if(!payload||typeof payload!=="object")return null;
 const report=payload as GoldReport;
 if(typeof report.source_month!=="string"||!/^\d{4}-(0[1-9]|1[0-2])$/.test(report.source_month)||
    typeof report.source_sha256!=="string"||!Array.isArray(report.daily)||
    (report.caveat!==undefined&&typeof report.caveat!=="string")||
    [report.validated_source_rows,report.silver_rows,report.quarantined_rows,report.in_month_trip_count,
     report.outside_month_trip_count,report.in_month_days,report.outside_month_days]
     .some(value=>value!==undefined&&!Number.isFinite(value)))return null;

 const daily:GoldDay[]=[];
 for(const row of report.daily as (GoldDay & {trip_distance_sum?:number})[]){
  if(!row||typeof row!=="object")return null;
  const distance=row.distance_sum===undefined?row.trip_distance_sum:row.distance_sum;
  if(typeof row.date!=="string"||!/^\d{4}-\d{2}-\d{2}$/.test(row.date)||
     !Number.isFinite(row.trip_count)||row.trip_count<0||!Number.isFinite(row.total_amount_sum)||
     typeof row.within_source_month!=="boolean"||typeof distance!=="number"||!Number.isFinite(distance))return null;
  daily.push({...row,distance_sum:distance});
 }
 return {...report,daily};
}

export default function BackendEvidence(){
 const [catalog,setCatalog]=useState<Load<Catalog>>({state:"loading"});
 const [readiness,setReadiness]=useState<Load<Readiness>>({state:"loading"});
 const [bronze,setBronze]=useState<Load<Bronze>>({state:"loading"});
 const [gold,setGold]=useState<GoldLoad>({state:"loading"});
 const [taxiSelection,setTaxiSelection]=useState<TaxiSelection|null>(null);
 const [quality,setQuality]=useState<Load<QualityEvidence>>({state:"loading"});
 const [mta,setMta]=useState<Load<MtaResponse>>({state:"loading"});
 const [monitor,setMonitor]=useState<Load<MtaMonitor>>({state:"loading"});
 const [history,setHistory]=useState<Load<MtaAlertHistory>>({state:"loading"});
 const [incidents,setIncidents]=useState<Load<IncidentReviewResponse>>({state:"loading"});
 const [recovery,setRecovery]=useState<Load<MtaRecoveryResponse>>({state:"loading"});
 const [refresh,setRefresh]=useState(0);
 useEffect(()=>{
  function syncSelection(){
   setGold({state:"loading"});
   setQuality({state:"loading"});
   setTaxiSelection(readTaxiSelection());
  }
  syncSelection();
  window.addEventListener("popstate",syncSelection);
  return()=>window.removeEventListener("popstate",syncSelection);
 },[]);
 useEffect(()=>{
  if(!taxiSelection)return;
  const {month,citedGold,citedPreview}=taxiSelection;
  if(month===null){
   setGold({state:"error",message:"Choose January or February 2024."});
   setQuality({state:"error",message:"Choose January or February 2024."});
   return;
  }
  const request=new AbortController();
  const query=month===DEFAULT_TAXI_MONTH?"":"?month="+month;
  setGold({state:"loading"});
  setQuality({state:"loading"});
  void loadEvidence<GoldReport>("nyc-tlc/reporting"+query,request.signal,payload=>{
   const report=readGoldReport(payload);
   return report?.source_month===month?report:null;
  }).then(report=>{
   if(request.signal.aborted)return;
   const citationMismatch = (citedGold!==null&&report.data?.gold_sha256!==citedGold)
     || (citedPreview!==null&&report.data?.preview_sha256!==citedPreview);
   setGold(report.state==="ready"&&citationMismatch?{state:"stale"}:report);
  });
  void loadEvidence<QualityEvidence>("nyc-tlc/quality"+query,request.signal,payload=>{
   const evidence=payload as QualityEvidence|null;
   if(evidence?.source_month!==month)return null;
   const metrics=[evidence.accepted_percent,evidence.quarantined_percent,evidence.out_of_month_trips,evidence.report_age_hours];
   const counters=[evidence.validation_warning_counts,evidence.transformation_rejection_reasons];
   if(metrics.some(value=>!Number.isFinite(value))||counters.some(value=>!value||typeof value!=="object"
       ||Array.isArray(value)||Object.values(value).some(count=>!Number.isInteger(count)||count<0)))return null;
   return evidence;
  }).then(report=>{
   if(!request.signal.aborted)setQuality(report);
  });
  return()=>request.abort();
 },[taxiSelection,refresh]);
 function changeTaxiMonth(month:TaxiMonth){
  const url=new URL(window.location.href);
  url.searchParams.set("month",month);
  url.searchParams.delete("gold");
  url.searchParams.delete("preview");
  window.history.pushState(null,"",url);
  setGold({state:"loading"});
  setQuality({state:"loading"});
  setTaxiSelection(readTaxiSelection());
 }
 useEffect(()=>{
  const request=new AbortController();
  async function load<T>(path:string,setter:(value:Load<T>)=>void){
   const result=await loadEvidence<T>(path,request.signal);
   if(!request.signal.aborted)setter(result);
  }
  setCatalog({state:"loading"});setReadiness({state:"loading"});setBronze({state:"loading"});setMta({state:"loading"});setMonitor({state:"loading"});setHistory({state:"loading"});setIncidents({state:"loading"});setRecovery({state:"loading"});
  void load<Catalog>("catalog",setCatalog);
  void load<Readiness>("readiness",setReadiness);
  void load<Bronze>("nyc-tlc/bronze",setBronze);
  void load<MtaResponse>("mta/observations",setMta);
  void load<MtaMonitor>("mta/monitor",setMonitor);
  void load<MtaAlertHistory>("mta/alert-history",setHistory);
  void load<IncidentReviewResponse>("mta/incident-reviews",setIncidents);
  void load<MtaRecoveryResponse>("mta/recovery",setRecovery);
  return()=>request.abort();
 },[refresh]);
 let visibleQuality=quality;
 if(quality.state==="ready"&&gold.state==="loading"){
  visibleQuality={state:"loading"};
 }else if(quality.state==="ready"&&gold.state==="stale"){
  visibleQuality={state:"error",message:"The cited snapshot is no longer active."};
 }else if(quality.state==="ready"&&gold.state==="ready"&&quality.data?.preview_sha256&&gold.data?.preview_sha256
          &&quality.data.preview_sha256!==gold.data.preview_sha256){
  visibleQuality={state:"error",message:"The report changed while loading. Refresh evidence to reconcile it."};
 }
 return <section className="evidence-root" aria-label="Authenticated enterprise backend readiness">
  <div className="evidence-heading"><div><span>REAL BACKEND / VERIFIED TENANT</span><h2>Source contracts & release readiness</h2><p>These panels request data from the local authenticated FastAPI service. A passing build or UI preview is not production approval.</p></div><button onClick={()=>setRefresh(x=>x+1)}><RefreshCw size={16}/> Refresh evidence</button></div>
  <div className="evidence-grid">
   <article className="evidence-card"><div className="evidence-title"><Database size={21}/><h3>Approved source catalog</h3></div>
    {catalog.state==="loading"?<p role="status">Loading authenticated source contracts...</p>:catalog.state==="unauthorized"?<div className="evidence-alert"><LockKeyhole size={18}/> Authentication required. <Link href="/sign-in">Sign in</Link> to access this protected endpoint.</div>:catalog.state==="error"?<div className="evidence-alert"><AlertTriangle size={18}/>{catalog.message}</div>:<><p>Verified local tenant: <strong>{catalog.data?.tenant_id}</strong></p><div className="evidence-rows">{catalog.data?.sources.map(s=><div key={s.id}><strong>{s.name}</strong><span>{s.historical_state==="not_connected"?"Historical: unavailable":"Historical: "+s.historical_state} • {s.latest_state==="not_connected"?"Latest: unavailable":"Latest: "+s.latest_state}</span></div>)}</div><small>Dataset metadata contracts only. No real provider observations were imported.</small></>}
   </article>
   <article className="evidence-card"><div className="evidence-title"><ShieldCheck size={21}/><h3>Production release controls</h3></div>
    {readiness.state==="loading"?<p role="status">Loading release-readiness evidence...</p>:readiness.state==="unauthorized"?<div className="evidence-alert"><LockKeyhole size={18}/> Sign in to view tenant release-readiness status.</div>:readiness.state==="error"?<div className="evidence-alert"><AlertTriangle size={18}/>{readiness.message}</div>:<><div className="evidence-count">{readiness.data?.approved_controls} / {readiness.data?.required_controls}<span>Approved controls — {readiness.data?.release_status}</span></div><div className="evidence-rows">{readiness.data?.controls.map(c=><div key={c.id}><strong>{c.id.replaceAll("_"," ")}</strong><span>{c.status.replaceAll("_"," ")}</span></div>)}</div></>}
   </article>
  </div>
  <article className="evidence-card" style={{marginTop:12}} aria-label="MTA local monitoring snapshot">
    <div className="evidence-title"><ShieldCheck size={21}/><h3>MTA Kafka lag and freshness — local snapshot</h3></div>
    {monitor.state==="loading"?<p role="status">Checking saved monitoring evidence...</p>:monitor.state==="unauthorized"?<p>Sign in to view monitoring evidence.</p>:monitor.state==="error"?<p role="alert">Monitoring snapshot unavailable: {monitor.message}. Run the read-only monitor with --save locally.</p>:monitor.data&&<>
      <p><strong>{monitor.data.snapshot_stale?"Stale snapshot":"Recent snapshot"}</strong> • checked {monitor.data.checked_at_utc} • age {Math.round(monitor.data.snapshot_age_seconds/60).toLocaleString()} min</p>
      <div className="tlc-quality-kpis">
        <div><small>Kafka consumer lag</small><strong>{monitor.data.consumer_lag_messages===null?"Unknown":monitor.data.consumer_lag_messages.toLocaleString()}</strong></div>
        <div><small>Stored aggregates</small><strong>{monitor.data.stored_aggregate_records.toLocaleString()}</strong></div>
        <div><small>Last stored provider age</small><strong>{Math.round(monitor.data.latest_stored_source_age_seconds/60).toLocaleString()} min</strong></div>
        <div><small>Offset condition</small><strong style={{fontSize:12}}>{monitor.data.offset_state.replaceAll("_"," ")}</strong></div>
      </div>
      <small>Saved evidence only; it does not poll Kafka or the MTA from the dashboard. {monitor.data.caveat}</small>
    </>}
  </article>
  <article className="evidence-card" style={{marginTop:12}} aria-label="MTA operational alert history">
    <div className="evidence-title"><AlertTriangle size={21}/><h3>MTA operational alert history</h3></div>
    {history.state==="loading"?<p role="status">Loading locally recorded alert assessments...</p>:history.state==="unauthorized"?<p>Sign in to review the MTA alert register.</p>:history.state==="error"?<p role="alert">Alert history unavailable: {history.message}</p>:history.data&&<>
      <p><strong>{history.data.count} recorded assessment(s)</strong> • local operator evidence • no automatic acknowledgement or resolution</p>
      {history.data.entries.length===0?<p>No alert assessments recorded. Run the register command locally to create evidence.</p>:<div className="evidence-rows">
        {history.data.entries.map(e=><div key={e.snapshot_sha256}><strong>{e.assessed_at_utc} • {e.status.replaceAll("_"," ")} • {e.incident_lifecycle}</strong><span>{e.alert_count} alert(s) • {e.alerts.map(a=>a.severity.toUpperCase()+": "+a.code).join(", ")||"No threshold breaches"}</span></div>)}
      </div>}
      <small>{history.data.caveat}</small>
    </>}
  </article>
  <article className="evidence-card" style={{marginTop:12}} aria-label="MTA incident review ledger">
    <div className="evidence-title"><ShieldCheck size={21}/><h3>MTA operator incident reviews</h3></div>
    {incidents.state==="loading"?<p role="status">Reading local incident review actions...</p>:incidents.state==="unauthorized"?<p>Sign in to view incident reviews.</p>:incidents.state==="error"?<p role="alert">Incident reviews unavailable: {incidents.message}</p>:incidents.data&&<>
      <p><strong>{incidents.data.count} incident assessment(s)</strong> • operator-managed local evidence • no automatic resolution</p>
      {incidents.data.incidents.length===0?<p>No actionable alert assessments recorded.</p>:<div className="evidence-rows">
        {incidents.data.incidents.map(e=><div key={e.assessment_sha256}><strong>{e.review_state.toUpperCase()} • {e.severity} • {e.assessment_sha256.slice(0,12)}…</strong><span>{e.alerts.join(", ")} • {e.assignee?"Assigned to "+e.assignee:"Not assigned"}{e.resolution_self_reported?" • operator-reported resolution (unverified)":""}</span></div>)}
      </div>}
      <small>{incidents.data.caveat||"Operator notes are not independently verified incident resolutions."}</small>
    </>}
  </article>
  <article className="evidence-card" style={{marginTop:12}} aria-label="MTA backup recovery evidence">
    <div className="evidence-title"><ShieldCheck size={21}/><h3>MTA Backup Recovery Evidence</h3></div>
    {recovery.state==="loading"?<p role="status">Reading saved restore verification...</p>:recovery.state==="unauthorized"?<p>Sign in to view backup evidence.</p>:recovery.state==="error"?<p role="alert">Recovery evidence unavailable: {recovery.message}</p>:recovery.data&&<>
      {recovery.data.report?<><p><strong>{recovery.data.report.report_stale?"Old verification":"Recent verification"}</strong> • {recovery.data.report.checked_at_utc} • {Math.round(recovery.data.report.report_age_seconds/3600)} hours old</p>
      <div className="tlc-quality-kpis">
        <div><small>Backup records</small><strong>{recovery.data.report.backup_records}</strong></div>
        <div><small>Restored records</small><strong>{recovery.data.report.restored_records}</strong></div>
        <div><small>SQLite integrity</small><strong>{recovery.data.report.sqlite_integrity}</strong></div>
        <div><small>Backup digest matches</small><strong>{recovery.data.report.backup_integrity_digest_matches?"Yes":"No"}</strong></div>
      </div>
      <p>Evidence: {recovery.data.report.backup_file_name}. Isolated restore: {recovery.data.report.isolated_restore_verified?"verified at report time":"not verified"}. Kafka recovery test: not performed.</p>
      </>:<p>No operator-saved recovery report yet. Validate an existing backup and save evidence locally.</p>}
      <small>{recovery.data.caveat}</small>
    </>}
  </article>
  <article className="evidence-card" style={{marginTop:12}} aria-label="MTA Kafka consumed observations">
    <div className="evidence-title"><Database size={21}/><h3>MTA Kafka consumed observations</h3></div>
    {mta.state==="loading"?<p role="status">Checking the local MTA aggregate store...</p>:mta.state==="unauthorized"?<p>Sign in to access MTA observations.</p>:mta.state==="error"?<p role="alert">MTA observations unavailable: {mta.message}</p>:mta.data&&<>
      <p><strong>{mta.data.count} stored observation(s)</strong> • development-only snapshot • not a continuous live feed</p>
      {mta.data.observations.length===0?<p>No consumed aggregate observations yet.</p>:<div className="evidence-rows">
        {mta.data.observations.map(o=><div key={o.event_id}><strong>{o.feed_id.toUpperCase()} • {o.provider_timestamp_utc}</strong><span>{o.entities.toLocaleString()} entities • {o.trip_updates.toLocaleString()} trip updates • {o.vehicle_positions.toLocaleString()} vehicles • {o.alerts.toLocaleString()} alerts • observed {Math.round(o.observation_age_seconds/60).toLocaleString()} min ago</span></div>)}
      </div>}
      <small>{mta.data.caveat||"One-shot local aggregate only. No live streaming status is implied."}</small>
    </>}
  </article>
  <article id="taxi-gold-reporting" className="evidence-card" style={{marginTop:12}} aria-label="Local NYC TLC Gold reporting"><div className="evidence-title"><Database size={21}/><h3>Local NYC TLC Gold reporting</h3></div>
   <div className="tlc-controls"><label>Taxi reporting month
    <select value={taxiSelection?.month??""} onChange={event=>{if(isTaxiMonth(event.target.value))changeTaxiMonth(event.target.value)}}>
     <option value="" disabled>Select a month</option>
     {TAXI_REPORTING_MONTHS.map(month=><option key={month} value={month}>{taxiMonthName(month,true)}</option>)}
    </select>
   </label>{taxiSelection?.month&&<Link href={taxiAssistantHref(taxiSelection.month)}>Ask the Taxi Metrics Assistant</Link>}</div>
   {gold.state==="stale"?<p role="status">The cited reporting snapshot is no longer active. <Link href={taxiAssistantHref(taxiSelection?.month??DEFAULT_TAXI_MONTH)}>Ask again using the active snapshot</Link>.</p>:
   gold.state==="loading"?<p role="status">Loading verified local daily aggregates...</p>:gold.state==="unauthorized"?<p>Sign in to access historical reporting.</p>:gold.state==="error"?<p>Historical reporting unavailable: {gold.message}. Run Phase 2.3 local export before viewing analytics.</p>:<><p><strong>Historical snapshot {gold.data?.source_month}</strong> • development-only, not a live source</p><div className="nx-health">
     {([["Validated source trips",gold.data?.validated_source_rows],["Accepted Silver trips",gold.data?.silver_rows],["Quarantined trips",gold.data?.quarantined_rows],["In-month trips",gold.data?.in_month_trip_count],["Outside-month trips",gold.data?.outside_month_trip_count]] as [string,number|undefined][]).map(([name,value])=><div key={name}><small>{name}</small><strong>{value===undefined?"—":value.toLocaleString()}</strong></div>)}
    </div><p>Verified data lineage: {gold.data?.source_sha256.slice(0,16)}… • {gold.data?.in_month_days} source-month dates / {gold.data?.outside_month_days} out-of-month dates</p>
    <p>{gold.data?.daily_reporting_values_verified===true
     ?"Daily dollar totals and mileage match the transform manifest."
     :"This preview has no recorded daily dollar or mileage check. Regenerate it to verify those figures."}</p>
    {gold.data&&<HistoricalGoldExplorer key={gold.data.source_month} daily={gold.data.daily} sourceMonth={gold.data.source_month}/>}
    <div className="evidence-rows" role="table" aria-label="Real historical daily Gold aggregates"><div role="row"><strong>Pickup date</strong><span>Trips • trip total (USD) • distance</span></div>{gold.data?.daily.map(d=><div role="row" key={d.date}><strong>{d.date}{d.within_source_month?"":" (outside source month)"}</strong><span>{d.trip_count.toLocaleString()} trips • ${d.total_amount_sum.toLocaleString()} • {d.distance_sum.toLocaleString()} mi</span></div>)}</div><small>{gold.data?.caveat}</small></>}
  </article>
  <article className="evidence-card" style={{marginTop:12}} aria-label="NYC TLC historical quality monitoring">
   <div className="evidence-title"><ShieldCheck size={21}/><h3>NYC TLC historical quality monitoring</h3></div>
   {visibleQuality.state==="loading"?<p role="status">Checking historical quality evidence...</p>:visibleQuality.state==="unauthorized"?<p>Sign in for quality monitoring.</p>:visibleQuality.state==="error"?<p role="alert">Quality evidence unavailable. {visibleQuality.message}</p>:visibleQuality.data&&<>
    <p><strong>{visibleQuality.data.reconciliation_ok?"Source / Silver / quarantine counts reconcile":"Reconciliation not verified"}</strong> • {taxiMonthName(visibleQuality.data.source_month,true)} • development-only</p>
    <div className="tlc-quality-kpis">
      <div><small>Accepted</small><strong>{visibleQuality.data.accepted_percent.toFixed(2)}%</strong></div>
      <div><small>Quarantined</small><strong>{visibleQuality.data.quarantined_percent.toFixed(2)}%</strong></div>
      <div><small>Outside-month trips</small><strong>{visibleQuality.data.out_of_month_trips.toLocaleString()}</strong></div>
      <div><small>Report age</small><strong>{visibleQuality.data.report_age_hours.toLocaleString()} hours</strong></div>
    </div>
    <p>Report age is elapsed time since the local historical export. <strong>It does not indicate live-feed freshness.</strong> {visibleQuality.data.report_age_band==="over_168_hours"?"Local export is over seven days old.":""}</p>
    <div className="evidence-grid">
     <div><h4>Validation warnings (overlapping)</h4><div className="evidence-rows">{Object.entries(visibleQuality.data.validation_warning_counts).map(([name,count])=><div key={name}><strong>{name.replaceAll("_"," ")}</strong><span>{count.toLocaleString()}</span></div>)}</div></div>
     <div><h4>Transformation rejection reasons (overlapping)</h4><div className="evidence-rows">{Object.entries(visibleQuality.data.transformation_rejection_reasons).map(([name,count])=><div key={name}><strong>{name.replaceAll("_"," ")}</strong><span>{count.toLocaleString()}</span></div>)}</div></div>
    </div>
    <small>{visibleQuality.data.caveat}</small>
   </>}
  </article>
  <article className="evidence-card" style={{marginTop:12}}><div className="evidence-title"><Database size={21}/><h3>NYC TLC — local historical acquisition</h3></div>
   {bronze.state==="loading"?<p>Checking local raw-file manifests...</p>:bronze.state==="unauthorized"?<p>Sign in to view locally acquired data.</p>:bronze.state==="error"?<p>Acquisition inventory unavailable: {bronze.message}</p>:<><p>Raw Parquet files found: <strong>{bronze.data?.downloads.length ?? 0}</strong> (Bronze only; no validated trip counts)</p><div className="evidence-rows">{bronze.data?.downloads.map(d=><div key={d.file_name}><strong>{d.period} • {d.file_name}</strong><span>{(d.bytes/1048576).toFixed(1)} MiB • {d.stage} • SHA-256: {d.sha256.slice(0,12)}…</span></div>)}</div>{bronze.data?.downloads.length===0&&<p>No source files acquired yet. Run the documented local NYC TLC collector first.</p>}<small>{bronze.data?.caveat}</small></>}
  </article>
 </section>;
}
