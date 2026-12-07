"""Read-only local DataNexus inventory for the Power BI end-to-end report.

Run this before Home > Refresh. Reads aggregate counts and file metadata only;
does not call external providers, change DataNexus, or run pipeline jobs.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

def load_module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1048576),b''):h.update(block)
    return h.hexdigest()

def collect(repo, *, require_chart_inputs=False, usgs_recent_dir=None, nws_recent_dir=None, coastal_recent_dir=None, river_recent_dir=None, energy_recent_dir=None):
    data=repo/'data/dev'; now=datetime.now(timezone.utc).isoformat()
    gold=data/'nyc_tlc/silver_gold_2024_01'
    snap=json.loads((gold/'reporting_preview.json').read_text(encoding='utf-8'))
    manifest=json.loads((gold/'transform_manifest.json').read_text(encoding='utf-8'))
    bronze=data/'nyc_tlc/yellow_tripdata_2024-01.parquet'
    validation=json.loads((data/'nyc_tlc/validation/yellow_tripdata_2024-01.parquet.validation.json').read_text(encoding='utf-8'))
    checks={
        'Original source checksum':sha(bronze)==snap['source_sha256'],
        'Complete validation evidence':validation.get('complete_row_scan') is True and validation.get('required_schema_validated') is True and validation.get('source_sha256')==snap['source_sha256'] and validation.get('row_count')==snap['validated_source_rows'],
        'Gold checksum':sha(gold/'gold_daily_trips.parquet')==snap['gold_sha256'],
        'Silver checksum':sha(gold/'silver_trips.parquet')==snap['silver_sha256'],
        'Transform manifest checksum':sha(gold/'transform_manifest.json')==snap['transform_manifest_sha256'],
        'Source row reconciliation':snap['validated_source_rows']==snap['silver_rows']+snap['quarantined_rows'],
        'Gold trip reconciliation':sum(r['trip_count'] for r in snap['daily'])==snap['silver_rows'],
        'Snapshot stage':snap['stage']=='local_historical_reporting_preview',
        'Month coverage reconciliation':snap['in_month_trip_count']+snap['outside_month_trip_count']==snap['silver_rows'] and len({r['date'] for r in snap['daily']})==len(snap['daily']),
    }
    if not all(checks.values()):raise ValueError('DataNexus snapshot failed integrity checks: '+str(checks))
    av={'events':None,'aircraft':None,'positions':None,'latest':None}
    av_series=[];aviation_path=data/'aviation.sqlite3'
    if aviation_path.is_file():
        with closing(sqlite3.connect(aviation_path.resolve().as_uri()+'?mode=ro',uri=True,timeout=3)) as db:
            db.execute('PRAGMA query_only=ON')
            row=db.execute('SELECT COUNT(*),COUNT(DISTINCT icao24),SUM(latitude IS NOT NULL AND longitude IS NOT NULL),MAX(source_time) FROM events').fetchone()
            av=dict(zip(av,row))
            av_series=[{'date':day,'events':count} for day,count in db.execute('SELECT SUBSTR(source_time,1,10),COUNT(*) FROM events GROUP BY SUBSTR(source_time,1,10) ORDER BY 1')]
    mta=[];mta_path=data/'mta/mta_aggregate.sqlite3'
    if mta_path.is_file():
        with closing(sqlite3.connect(mta_path.resolve().as_uri()+'?mode=ro',uri=True,timeout=3)) as db:
            db.execute('PRAGMA query_only=ON');db.row_factory=sqlite3.Row
            mta=[dict(r) for r in db.execute('SELECT provider_timestamp_utc,observed_at_utc,feed_id,entities,trip_updates,vehicle_positions,alerts FROM mta_aggregates ORDER BY provider_timestamp_utc')]
    latest=mta[-1] if mta else {}
    import sys
    sys.path.insert(0,str(repo/'scripts'))
    usgs=load_module('datanexus_usgs',repo/'scripts/ingest_usgs_seismic.py')
    seismic_data=usgs.load(data/'usgs_seismic')
    seismic=seismic_data['records'] if seismic_data else []
    recent_module = load_module(
        "datanexus_usgs_recent", Path(__file__).resolve().parents[2] / "scripts" / "ingest_usgs_recent.py"
    )
    recent_data = recent_module.load(usgs_recent_dir if usgs_recent_dir is not None else data / "usgs_recent")
    recent_events = recent_data["records"] if recent_data else []
    recent_snapshot = []
    if recent_data:
        recent_meta = recent_data["metadata"]
        age = int((datetime.now(timezone.utc) - datetime.fromisoformat(recent_meta["provider_generated_utc"])).total_seconds())
        recent_snapshot.append({
            "provider_generated_utc": recent_meta["provider_generated_utc"],
            "retrieved_at_utc": recent_meta["retrieved_at_utc"],
            "exported_at_utc": now,
            "age_seconds_at_export": age,
            "event_count": len(recent_events),
            "freshness_at_export": "Clock difference" if age < 0 else (
                "Within 15 minutes" if age <= 900 else "Older than 15 minutes"
            ),
            "mode": "Stored on-demand snapshot",
        })
    noaa=load_module('datanexus_noaa_weather',repo/'scripts/ingest_noaa_weather.py')
    weather_data=noaa.load(data/'noaa_weather')
    weather=weather_data['records'] if weather_data else []
    nws_module = load_module(
        "datanexus_nws_recent", Path(__file__).resolve().parents[2] / "scripts" / "ingest_nws_recent.py"
    )
    nws_data = nws_module.load(nws_recent_dir if nws_recent_dir is not None else data / "nws_recent")
    weather_recent = nws_data["records"] if nws_data else []
    weather_snapshot = []
    if nws_data:
        nws_meta = nws_data["metadata"]
        age = int((datetime.now(timezone.utc) - datetime.fromisoformat(nws_meta["observed_utc"])).total_seconds())
        weather_snapshot.append({
            "station_id": nws_meta["station_id"], "observed_utc": nws_meta["observed_utc"],
            "retrieved_at_utc": nws_meta["retrieved_at_utc"], "exported_at_utc": now,
            "age_seconds_at_export": age, "record_count": len(weather_recent),
            "freshness_at_export": "Clock difference" if age < 0 else (
                "Within 3 hours" if age <= nws_module.MAX_AGE_SECONDS else "Older than 3 hours"
            ),
            "mode": "Stored on-demand observation",
        })
    coops=load_module('datanexus_coops',repo/'scripts/ingest_noaa_coastal.py')
    coastal_data=coops.load(data/'noaa_coastal')
    coastal_rows=coastal_data['records'] if coastal_data else []
    coastal_module = load_module(
        "datanexus_noaa_coastal_recent", Path(__file__).resolve().parents[2] / "scripts" / "ingest_noaa_coastal_recent.py"
    )
    coastal_snapshot = coastal_module.load(coastal_recent_dir if coastal_recent_dir is not None else data / "noaa_coastal_recent")
    coastal_recent = []
    if coastal_snapshot:
        age = int((datetime.now(timezone.utc) - datetime.fromisoformat(coastal_snapshot["observation"]["time_utc"])).total_seconds())
        coastal_recent.append({
            **coastal_snapshot["observation"], "retrieved_at_utc": coastal_snapshot["retrieved_at_utc"],
            "exported_at_utc": now, "age_seconds_at_export": age,
            "freshness_at_export": "Clock difference" if age < 0 else (
                "Within 1 hour" if age <= coastal_module.MAX_AGE_SECONDS else "Older than 1 hour"
            ),
        })
    usgs_river=load_module('datanexus_usgs_river',repo/'scripts/ingest_usgs_river.py')
    river_data=usgs_river.load(data/'usgs_river')
    river_module = load_module(
        "datanexus_usgs_river_recent", Path(__file__).resolve().parents[2] / "scripts" / "ingest_usgs_river_recent.py"
    )
    river_snapshot = river_module.load(river_recent_dir if river_recent_dir is not None else data / "usgs_river_recent")
    river_recent = []
    if river_snapshot:
        age = int((datetime.now(timezone.utc) - datetime.fromisoformat(river_snapshot["observation"]["time_utc"])).total_seconds())
        river_recent.append({
            **river_snapshot["observation"], "retrieved_at_utc": river_snapshot["retrieved_at_utc"],
            "exported_at_utc": now, "age_seconds_at_export": age,
            "freshness_at_export": "Clock difference" if age < 0 else (
                "Within 3 hours" if age <= river_module.MAX_AGE_SECONDS else "Older than 3 hours"
            ),
        })
    river_rows=river_data['records'] if river_data else []
    eia=load_module('datanexus_eia',repo/'scripts/ingest_eia_energy.py')
    energy_data=eia.load(data/'eia_energy')
    eia_bulk=load_module('datanexus_eia_bulk',repo/'scripts/ingest_eia930_bulk.py')
    bulk_data=eia_bulk.load(data/'eia_energy_bulk')
    if bulk_data and energy_data:raise ValueError('EIA API and bulk snapshots both present; select one verified historical source')
    energy_data=bulk_data or energy_data
    energy_rows=energy_data['records'] if energy_data else []
    dld=load_module('datanexus_dld',repo/'scripts/ingest_dld_transactions.py')
    property_data=dld.load(data/'dubai_property')
    property_rows=property_data['records'] if property_data else []
    ridership = load_module("datanexus_mta_ridership", repo / "scripts/ingest_mta_ridership.py")
    ridership_data = ridership.load(data / "mta_ridership")
    station_hours = ridership_data["records"] if ridership_data else []
    stations = ridership_data["stations"] if ridership_data else []
    registry=load_module('datanexus_source_registry',repo/'apps/api/source_registry.py')
    gate=load_module('datanexus_release_gate',repo/'scripts/release_gate.py').readiness_report(repo/'production-evidence')
    sources=[
        {'Feed':'NYC TLC Yellow Taxi','Domain':'Urban Mobility','Mode':'Historical batch','Records':snap['validated_source_rows'],'Unit':'source trips','Observed UTC':snap['generated_at_utc'],'Status':'Validated local history','Evidence':'Parquet + validation + reconciled Gold','Scope':'January 2024 source; validated month boundaries retained'},
        {'Feed':'MTA GTFS-RT','Domain':'Urban Mobility','Mode':'Stored observations','Records':len(mta) if mta_path.is_file() else None,'Unit':'stored observations','Observed UTC':latest.get('provider_timestamp_utc'),'Status':'Stored observations' if mta else 'No stored observations','Evidence':'Read-only aggregate SQLite store','Scope':'One-shot observations; no continuous subscription verified'},
        {'Feed':'Aviation event sink','Domain':'Aviation','Mode':'Local sample','Records':av['events'],'Unit':'stored events','Observed UTC':av['latest'],'Status':'Local sample only' if av['events'] else 'No stored events','Evidence':'Read-only local SQLite event store','Scope':'Small historical sample; live OpenSky collection not established'},
    ]
    domain_coverage=[]
    if ridership_data:
        sources.append({"Feed": "MTA Open NY Station-Hour Ridership", "Domain": "Urban Mobility",
                        "Mode": "Historical bounded station-hour batch", "Records": len(station_hours),
                        "Unit": "station-hour groups", "Observed UTC": ridership_data["metadata"]["retrieved_at_utc"],
                        "Status": "Validated local history", "Evidence": "Open NY, record hashes and provider totals",
                        "Scope": "January 2024 station-hour aggregates"})
    for d in registry.SOURCE_CONTRACTS:
        if d['id']=='mobility':
            verified_modes=sum((x['Records'] or 0)>0 for x in sources if x['Domain']=='Urban Mobility')
            domain_coverage.append({'Domain ID':'mobility','Domain':d['name'],'Region':d['region'],
                'Historical Source':d['historical'],'Latest Source':d['latest'],
                'Historical Connection':'Verified local NYC TLC and MTA station-hour snapshots' if ridership_data else 'Verified local NYC TLC monthly snapshot',
                'Latest Connection':'Bounded stored MTA events' if mta else 'No stored MTA observations',
                'Verified Local Feeds':verified_modes,'Continuous Live Verified':False,
                'Data Available':verified_modes>0,'Connection State':'local_evidence_only' if verified_modes else 'not_connected',
                'Licensing State':'review_required','Refresh Mode':'manual_import',
                'Evidence Type':'Local files and SQLite; not provider SLA'})
        else:
            domain_coverage.append({'Domain ID':d['id'],'Domain':d['name'],'Region':d['region'],
                'Historical Source':d['historical'],'Latest Source':d['latest'],
                'Historical Connection':'Not connected','Latest Connection':'Not connected',
                'Verified Local Feeds':0,'Continuous Live Verified':False,'Data Available':False,
                'Connection State':'not_connected','Licensing State':'pending',
                'Refresh Mode':'not_configured','Evidence Type':'Catalog design only'})
    if seismic_data:
        item=next(x for x in domain_coverage if x['Domain ID']=='seismic')
        item.update({'Historical Connection':'Validated local USGS snapshot', 'Verified Local Feeds':1,
                     'Data Available':True,'Connection State':'local_historical_snapshot',
                     'Refresh Mode':'manual_import','Evidence Type':'USGS GeoJSON historical snapshot SHA-256'})
    if weather_data:
        item=next(x for x in domain_coverage if x['Domain ID']=='weather')
        item.update({'Historical Connection':'Validated local NOAA daily station snapshot',
                     'Verified Local Feeds':1,'Data Available':True,
                     'Connection State':'local_historical_snapshot',
                     'Refresh Mode':'manual_import',
                     'Evidence Type':'NOAA NCEI station observations with records SHA-256'})
    if coastal_data:
        item=next(x for x in domain_coverage if x['Domain ID']=='coastal')
        item.update({'Historical Connection':'Verified local NOAA hourly heights',
                     'Verified Local Feeds':1,'Data Available':True,
                     'Connection State':'local_historical_snapshot',
                     'Refresh Mode':'manual_import',
                     'Evidence Type':'CO-OPS verified hourly heights + SHA-256; MLLW datum'})
    if river_data:
        item=next(x for x in domain_coverage if x['Domain ID']=='river')
        item.update({'Historical Connection':'Verified local USGS daily mean streamflow',
                     'Verified Local Feeds':1,'Data Available':True,
                     'Connection State':'local_historical_snapshot',
                     'Refresh Mode':'manual_import',
                     'Evidence Type':'USGS daily mean discharge and SHA-256; cfs'})
    if property_data:
        item=next(x for x in domain_coverage if x['Domain ID']=='property')
        item.update({'Historical Connection':'Local DLD-shaped CSV aggregated; source review pending',
                     'Verified Local Feeds':0,'Data Available':True,
                     'Connection State':'local_unverified_source',
                     'Licensing State':'review_required','Refresh Mode':'manual_import',
                     'Evidence Type':'Operator-supplied CSV hash; no provider origin certification'})
    if energy_data:
        item=next(x for x in domain_coverage if x['Domain ID']=='energy')
        item.update({'Historical Connection':'Verified local EIA-930 PJM hourly demand' if bulk_data else 'Verified local EIA US48 hourly demand',
                     'Verified Local Feeds':1,'Data Available':True,
                     'Connection State':'local_historical_snapshot',
                     'Refresh Mode':'manual_import',
                     'Evidence Type':'EIA-930 six-month BALANCE CSV and SHA-256' if bulk_data else 'EIA API v2 demand and SHA-256; key not exported'})
    domain_coverage.append({'Domain ID':'aviation','Domain':'Aviation','Region':'Global',
        'Historical Source':'Local aviation SQLite events','Latest Source':'No verified live source',
        'Historical Connection':'Local event sample' if av['events'] else 'No local events',
        'Latest Connection':'Not connected','Verified Local Feeds':1 if av['events'] else 0,
        'Continuous Live Verified':False,'Data Available':bool(av['events']),
        'Connection State':'local_sample_only' if av['events'] else 'not_connected',
        'Licensing State':'review_required','Refresh Mode':'manual_import',
        'Evidence Type':'SQLite sample; not validated external coverage'})
    for d in registry.SOURCE_CONTRACTS:
        if d['id']=='mobility':continue
        sources.append({'Feed':d['historical'],'Domain':d['name'],'Mode':d['update_model'],'Records':None,'Unit':'unverified','Observed UTC':None,'Status':'Planned / no verified data','Evidence':'Design contract only','Scope':d['latest']})
    if seismic_data:
        sources.append({'Feed':'USGS ComCat','Domain':'Seismic Activity','Mode':'Historical bounded batch',
          'Records':len(seismic),'Unit':'earthquake events','Observed UTC':seismic_data['metadata']['retrieved_at_utc'],
          'Status':'Validated local history','Evidence':'USGS provenance and record SHA-256',
          'Scope':seismic_data['metadata']['start']+' to '+seismic_data['metadata']['end']+' exclusive'})
    if weather_data:
        sources.append({'Feed':'NOAA NCEI GHCN Daily','Domain':'Weather & Climate',
            'Mode':'Historical bounded daily station batch',
            'Records':len(weather),'Unit':'station-days',
            'Observed UTC':weather_data['metadata']['retrieved_at_utc'],
            'Status':'Validated local history','Evidence':'NOAA daily-summaries + SHA-256',
            'Scope':weather_data['metadata']['station']+' '+weather_data['metadata']['start']+' to '+weather_data['metadata']['end']})
    if coastal_data:
        sources.append({'Feed':'NOAA CO-OPS Verified Hourly Heights','Domain':'Coastal Water Levels',
            'Mode':'Historical hourly station batch','Records':len(coastal_rows),
            'Unit':'hourly observations','Observed UTC':coastal_data['metadata']['retrieved_at_utc'],
            'Status':'Verified local history','Evidence':'CO-OPS station + MLLW + SHA-256',
            'Scope':coastal_data['metadata']['station']+' '+coastal_data['metadata']['start']+' to '+coastal_data['metadata']['end']})
    if river_data:
        sources.append({'Feed':'USGS Daily Mean River Discharge','Domain':'River & Watershed',
            'Mode':'Historical daily station batch','Records':len(river_rows),
            'Unit':'site-days','Observed UTC':river_data['metadata']['retrieved_at_utc'],
            'Status':'Validated local history','Evidence':'Modern USGS API + record digest',
            'Scope':river_data['metadata']['site']+' '+river_data['metadata']['start']+' to '+river_data['metadata']['end']})
    if energy_data:
        sources.append({'Feed':'EIA-930 PJM Hourly Electricity Demand' if bulk_data else 'EIA US48 Hourly Electricity Demand','Domain':'Energy Grid',
            'Mode':'Historical hourly regional batch','Records':len(energy_rows),
            'Unit':'hourly demand records','Observed UTC':energy_data['metadata']['retrieved_at_utc'],
            'Status':'Validated local history','Evidence':'EIA-930 six-month BALANCE CSV + SHA-256' if bulk_data else 'EIA API v2 + SHA-256',
            'Scope':energy_data['metadata']['respondent']+' '+energy_data['metadata']['start']+' to '+energy_data['metadata']['end']})
    if property_data:
        sources.append({'Feed':'Dubai DLD Transactions (operator-supplied CSV)','Domain':'Dubai Property',
            'Mode':'Local historical aggregate for review',
            'Records':property_data['metadata']['sales_rows'],'Unit':'sales transactions',
            'Observed UTC':property_data['metadata']['retrieved_at_utc'],
            'Status':'Local CSV only; official provenance and reuse review pending',
            'Evidence':'Schema checks and SHA-256; source not independently verified',
            'Scope':'Area/date/property type aggregates; no party identifiers'})
    if recent_snapshot:
        sources.append({
            "Feed": "USGS M2.5+ Past Day", "Domain": "Seismic Activity",
            "Mode": "On-demand recent snapshot", "Records": len(recent_events),
            "Unit": "published events", "Observed UTC": recent_snapshot[0]["provider_generated_utc"],
            "Status": recent_snapshot[0]["freshness_at_export"],
            "Evidence": "Official GeoJSON with timestamp, count and record digest",
            "Scope": "Provider past-day feed",
        })
    if weather_snapshot:
        sources.append({
            "Feed": "NWS Central Park Latest Observation", "Domain": "Weather & Climate",
            "Mode": "On-demand observation snapshot", "Records": len(weather_recent),
            "Unit": "station observations", "Observed UTC": weather_snapshot[0]["observed_utc"],
            "Status": weather_snapshot[0]["freshness_at_export"],
            "Evidence": "Official NWS observation with timestamp, units, quality codes and digest",
            "Scope": "Central Park KNYC",
        })
    if coastal_recent:
        observation = coastal_recent[0]
        sources.append({
            "Feed": "NOAA The Battery Latest Water Level", "Domain": "Coastal Water Levels",
            "Mode": "On-demand observation snapshot", "Records": 1, "Unit": "station observations",
            "Observed UTC": observation["time_utc"], "Status": observation["quality_status"],
            "Evidence": "Official NOAA observation with datum, timestamp, quality flags and digest",
            "Scope": "The Battery 8518750; metres above MLLW",
        })
    if river_recent:
        observation = river_recent[0]
        sources.append({
            "Feed": "USGS Latest Instantaneous Streamflow", "Domain": "River & Watershed",
            "Mode": "On-demand observation snapshot", "Records": 1, "Unit": "site observations",
            "Observed UTC": observation["time_utc"], "Status": observation["approval_status"],
            "Evidence": "Official USGS reading with series, units, approval status and digest",
            "Scope": "USGS-01491000; instantaneous discharge in cubic feet per second",
        })
    energy_module = load_module(
        "datanexus_eia930_recent", Path(__file__).resolve().parents[2] / "scripts" / "ingest_eia930_recent.py"
    )
    energy_snapshot = energy_module.load(energy_recent_dir if energy_recent_dir is not None else data / "eia_energy_recent")
    energy_recent = []
    if energy_snapshot:
        energy_recent = [
            {**row, "imported_at_utc": energy_snapshot["imported_at_utc"]}
            for row in energy_snapshot["records"]
        ]
        sources.append({
            "Feed": "EIA-930 Recent Reported PJM Demand", "Domain": "Energy Grid",
            "Mode": "On-demand published CSV snapshot", "Records": len(energy_recent),
            "Unit": "reported PJM hours", "Observed UTC": energy_recent[-1]["hour_ending_utc"],
            "Status": "Published batch snapshot",
            "Evidence": "Official BALANCE file with source and record checksums",
            "Scope": "PJM; latest reported demand in the downloaded publication",
        })
    feed_count=sum((x['Records'] or 0)>0 and x['Status']!='Local CSV only; official provenance and reuse review pending' for x in sources)
    domains=len(set(x['Domain'] for x in sources))
    metrics={'captured_utc':now,'local_feeds':feed_count,'catalog_feeds':len(sources),'catalog_domains':domains,'approved_controls':gate['passed'],'required_controls':gate['required'],'release_status':gate['status'],'aviation_events':av['events'],'aviation_aircraft':av['aircraft'],'aviation_positions':av['positions'],'aviation_latest':av['latest'],'mta_observations':len(mta),'mta_latest_entities':latest.get('entities'),'mta_latest_trip_updates':latest.get('trip_updates'),'mta_latest_vehicle_positions':latest.get('vehicle_positions'),'mta_latest_alerts':latest.get('alerts'),'mta_latest_provider_utc':latest.get('provider_timestamp_utc'),'mta_latest_observed_utc':latest.get('observed_at_utc'),'continuous_feeds_verified':0,'integrity_checks_passed':sum(checks.values()),'integrity_checks_total':len(checks)}
    pipeline=[
        {'Order':1,'Stage':'Acquire','Status':'Local artifact present','Count':snap['validated_source_rows'],'Unit':'source rows','Evidence':'Original NYC TLC monthly Parquet','Detail':'Source month: '+snap['source_month']},
        {'Order':2,'Stage':'Validate','Status':'Evidence recorded','Count':snap['validated_source_rows'],'Unit':'scanned rows','Evidence':'Complete row scan + source identity','Detail':'Preliminary local data-quality policy'},
        {'Order':3,'Stage':'Curate','Status':'Reconciled','Count':snap['silver_rows'],'Unit':'accepted rows','Evidence':'Source = accepted + quarantined','Detail':f"{snap['quarantined_rows']:,} distinct rows quarantined"},
        {'Order':4,'Stage':'Aggregate','Status':'Reconciled','Count':len(snap['daily']),'Unit':'daily groups','Evidence':'Gold trip sum = accepted row count','Detail':f"{snap['in_month_days']} in-month dates; {snap['outside_month_days']} outside month"},
        {'Order':5,'Stage':'Report','Status':'Integrity checked','Count':sum(checks.values()),'Unit':'passed checks','Evidence':'Snapshot hashes + reconciliations','Detail':'Same local snapshot used by the DataNexus portal'},
        {'Order':6,'Stage':'Analyze','Status':'Power BI local import','Count':6,'Unit':'report pages','Evidence':'Power BI semantic model + interactive visuals','Detail':'Refresh imports current local reporting files'},
    ]
    services=[{'Component':a,'Evidence state':b,'Meaning':c} for a,b,c in [
        ('NYC TLC batch pipeline','Verified local artifacts','Acquisition, validation, Silver, Gold and reporting outputs reconcile'),
        ('MTA observation store','Stored aggregates','Provider timestamps retained; not proof of a continuously running feed'),
        ('Aviation event store','Historical sample','Event counts are from the local SQLite sink'),
        ('Kafka / Spark / Iceberg','Runtime not monitored','Configuration and code do not establish current service health'),
        ('PostgreSQL audit / API','Runtime not checked','No authenticated runtime health or database queries performed'),
        ('ML / GenAI / agents','Evaluation not verified','No verified model accuracy, grounding or agent execution evidence'),
        ('Production release',gate['status'],f"{gate['passed']}/{gate['required']} controls have approved evidence metadata"),
    ]]
    controls=[{'Control':x['control'].replace('_',' ').title(),'Status':'Approved evidence' if x['verified'] else 'No approved evidence','Detail':x['reason'],'Approved':int(x['verified'])} for x in gate['controls']]
    payload = {'metrics':[metrics],'sources':sources,'pipeline':pipeline,'services':services,'controls':controls,'mta':mta,'aviation_daily':av_series,'domain_coverage':domain_coverage,'seismic_events':seismic,'seismic_recent':recent_events,'seismic_recent_snapshot':recent_snapshot,'weather_daily':weather,'weather_recent':weather_recent,'weather_recent_snapshot':weather_snapshot,'coastal_hourly':coastal_rows,'coastal_recent':coastal_recent,'river_daily':river_rows,'river_recent':river_recent,'energy_hourly':energy_rows,'energy_recent':energy_recent,'property_daily':property_rows,'checks':[{'Check':k,'Result':'Passed' if v else 'Failed'} for k,v in checks.items()]}

    recent_panel = load_module(
        "datanexus_powerbi_recent_panel", Path(__file__).resolve().parents[2] / "scripts" / "powerbi_recent_panel.py"
    )
    payload["recent_snapshots"] = recent_panel.build(payload)
    payload["mta_station_hourly"] = station_hours
    payload["mta_stations"] = stations
    if require_chart_inputs:
        verifier_path = Path(__file__).resolve().parents[2] / "scripts" / "verify_powerbi_snapshot.py"
        verifier = load_module("datanexus_powerbi_snapshot_check", verifier_path)
        verifier.verify(payload, snap)
    return payload


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo',type=Path,default=Path.home()/'DataNexus-AI-Enterprise')
    p.add_argument('--output',type=Path,default=Path(__file__).resolve().parent/'DataNexus_Overview_Data.json')
    p.add_argument('--require-chart-inputs', action='store_true',
                   help='Replace the overview only if all nine chart inputs pass verification.')
    p.add_argument('--usgs-recent-dir', type=Path, help='Override the directory of stored USGS recent snapshots.')
    p.add_argument('--nws-recent-dir', type=Path, help='Override the directory of stored NWS observations.')
    p.add_argument('--coastal-recent-dir', type=Path, help='Override the directory of stored NOAA latest coastal observations.')
    p.add_argument('--river-recent-dir', type=Path, help='Override the directory of stored USGS instantaneous streamflow observations.')
    p.add_argument('--energy-recent-dir', type=Path, help='Override the directory of stored recent EIA data.')
    args = p.parse_args()
    repo = args.repo.resolve()
    try:
        options = {'usgs_recent_dir': args.usgs_recent_dir.resolve()} if args.usgs_recent_dir else {}
        if args.nws_recent_dir:
            options['nws_recent_dir'] = args.nws_recent_dir.resolve()
        if args.coastal_recent_dir:
            options['coastal_recent_dir'] = args.coastal_recent_dir.resolve()
        if args.river_recent_dir:
            options['river_recent_dir'] = args.river_recent_dir.resolve()
        if args.energy_recent_dir:
            options['energy_recent_dir'] = args.energy_recent_dir.resolve()
        payload = collect(repo, require_chart_inputs=args.require_chart_inputs, **options)
    except FileNotFoundError as exc:
        missing = Path(exc.filename) if exc.filename else None
        if missing is not None and missing.is_relative_to(repo):
            missing = missing.relative_to(repo)
        p.exit(1, f"Overview export rejected: missing local input {missing or exc}. "
                  "See dashboards/powerbi/README.md for the required local data.\n")
    except ValueError as exc:
        p.exit(1, f"Overview export rejected: {exc}\n")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix='.overview-',suffix='.json',dir=args.output.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(payload,f,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
        os.replace(tmp,args.output)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
    print('Overview refreshed:',args.output)
    print('Local feeds:',payload['metrics'][0]['local_feeds'],'| Release:',payload['metrics'][0]['release_status'])

if __name__=='__main__':main()
