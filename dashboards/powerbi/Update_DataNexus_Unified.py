"""Build a read-only, daily aggregate for the one-page DataNexus Power BI report.

The historical mode reads local artifacts and requires pyarrow for taxi
reconciliation. The synthetic demo uses only built-in fictional values.
Neither mode calls providers or writes to source artifacts.
"""
import argparse, datetime as dt, json, math, os, sqlite3, tempfile
from pathlib import Path

def taxi_preview_rows(folder, pq):
    preview = json.loads((folder / "reporting_preview.json").read_text(encoding="utf-8"))
    daily = preview["daily"]
    gold_path = folder / "gold_daily_trips.parquet"
    if "gold_sha256" in preview and not gold_path.is_file():
        raise ValueError("Taxi reporting preview is missing its Gold file")
    if gold_path.exists():
        with gold_path.open("rb") as stream:
            gold = pq.ParquetFile(stream)
            row_count = gold.metadata.num_rows
            if row_count > 400:
                raise ValueError("Taxi Gold row count exceeds the reporting limit")
            columns = ["pickup_date", "trip_count", "total_amount_sum", "trip_distance_sum"]
            gold_rows = gold.read(columns=columns).to_pylist()
        expected = {
            row["pickup_date"].isoformat(): (row["trip_count"], round(row["total_amount_sum"], 2),
                                            round(row["trip_distance_sum"], 2))
            for row in gold_rows
        }
        amounts = ("total_amount_sum", "distance_sum")
        if any(type(row.get("trip_count")) is not int
               or any(type(row.get(field)) not in (int, float) for field in amounts) for row in daily):
            raise ValueError("Invalid taxi daily reporting values")
        actual = {row["date"]: (row["trip_count"], row["total_amount_sum"], row["distance_sum"]) for row in daily}
        if len(actual) != len(daily) or len(expected) != row_count or actual != expected:
            raise ValueError("Taxi daily reporting values do not match Gold")
    return daily


def build(repo, *, public_preview=False, synthetic_demo=False, taxi_only=False):
    if sum((public_preview, synthetic_demo, taxi_only)) > 1:
        raise ValueError('Choose only one reporting mode')
    root=repo/'data/dev'; rows={}; datasets=[]
    def meta(id,name,labels,formats,context,vm='sum',am='mean',sm='sum',trend='activity',note='Required numeric fields present; not a production quality certification.'):
        datasets.append(dict(ID=id,Dataset=name,Context=context,QualityNote=note,
            Metric1=labels[0],Metric2=labels[1],Metric3=labels[2],Metric4=labels[3],
            Format1=formats[0],Format2=formats[1],Format3=formats[2],Format4=formats[3],
            ValueMode=vm,AverageMode=am,SecondaryMode=sm,TrendMode=trend))
    def add(id,date,region,activity,value,vw,avg,aw,secondary,peak,good=1,bad=0):
        key=(id,date[:10],region)
        if key not in rows:
            day=dt.date.fromisoformat(date[:10]);rows[key]=dict(DatasetID=id,Date=date[:10],Region=region,Day=day.strftime('%a'),DayOrder=day.weekday(),Activity=0,ValueTotal=0,ValueWeight=0,AverageTotal=0,AverageWeight=0,Secondary=0,Peak=None,Good=0,Bad=0)
        r=rows[key]
        for k,v in [('Activity',activity),('ValueTotal',value),('ValueWeight',vw),('AverageTotal',avg),('AverageWeight',aw),('Secondary',secondary),('Good',good),('Bad',bad)]:
            if v is not None and math.isfinite(float(v)):r[k]+=v
        if peak is not None:r['Peak']=max(r['Peak'],peak) if r['Peak'] is not None else peak
    def load(folder):
        paths=[p for p in (root/folder).glob('*.json') if '.manifest.' not in p.name]
        if len(paths)!=1:raise ValueError('Expected one historical snapshot in '+folder)
        return json.loads(paths[0].read_text(encoding='utf-8'))
    def result():
        facts=list(rows.values())
        for dataset in datasets:
            selected=[row['Date'] for row in facts if row['DatasetID']==dataset['ID']]
            if not selected:raise ValueError('Empty dataset '+dataset['ID'])
            dataset['Coverage']=min(selected)+' to '+max(selected)
        return dict(generated_utc=dt.datetime.now(dt.timezone.utc).isoformat(),datasets=datasets,daily=facts)

    n='#,0'; dec='#,0.00'; usd='"$"#,0.00'; aed='"AED "#,0.00'
    if synthetic_demo:
        context = 'Synthetic demo | Fictional values and areas'
        note = 'Completeness of fictional sample records.'
        # Keep the saved report's default Taxi selection visible on a fresh import.
        meta('taxi', 'NYC Taxi | Jan 2024', ['Sample trips', 'Sample totals | USD', 'Sample mean | USD', 'Sample distance | miles'],
             [n, usd, usd, dec], context, note=note)
        meta('mta', 'MTA Transit | Synthetic demo', ['Sample entries', 'Sample transfers', 'Entries per station-hour', 'Sample station-hours'],
             [n, n, dec, n], context, note=note)
        meta('aviation', 'Aviation | Synthetic demo', ['Sample observations', 'Mean altitude | m', 'Mean speed | m/s', 'Positioned observations'],
             [n, dec, dec, n], context, vm='mean', note=note)
        meta('weather', 'Weather & Climate | Synthetic demo', ['Sample observations', 'Mean high | C', 'Mean low | C', 'Precipitation | mm'],
             [n, dec, dec, dec], context, vm='mean', trend='value', note=note)
        meta('coastal', 'Coastal Water | Synthetic demo', ['Sample observations', 'Mean height | m', 'Peak height | m', 'Recorded days'],
             [n, dec, dec, n], context, vm='mean', am='max', sm='days', trend='value', note=note)
        meta('river', 'River & Watershed | Synthetic demo', ['Sample observations', 'Mean discharge | cfs', 'Peak discharge | cfs', 'Recorded days'],
             [n, dec, dec, n], context, vm='mean', am='max', sm='days', trend='value', note=note)
        meta('seismic', 'Seismic Activity | Synthetic demo', ['Sample events', 'Mean magnitude', 'Mean depth | km', 'Peak magnitude'],
             [n, dec, dec, '0.0'], context, vm='mean', sm='max', note=note)
        meta('energy', 'Energy Grid | Synthetic demo', ['Sample hours', 'Sample demand | MWh', 'Mean hourly demand | MWh', 'Peak demand | MWh'],
             [n, n, dec, n], context, sm='max', trend='value', note=note)
        meta('property', 'Dubai Property | Synthetic demo', ['Sample sales', 'Sample value | AED', 'Sample mean | AED', 'Fixture groups'],
             [n, aed, aed, n], context, note=note)
        for index, scale in enumerate((2, 3, 5, 4, 3, 6, 4), start=1):
            day = f'2024-01-{index:02d}'
            region = 'Sample area A' if index % 2 else 'Sample area B'
            trips, entries, sales = 40 + 5 * scale, 400 + 50 * scale, scale
            fare = trips * (15 + scale)
            property_value = sales * (900000 + 100000 * scale)
            demand = 100 + 5 * scale
            add('taxi', day, region, trips, fare, 1, fare, trips, trips * 2.5, None, trips, 1)
            add('mta', day, region, entries, scale * 9, 1, entries, 4, 4, None, 4)
            add('aviation', day, region, scale, scale * 900, scale, scale * 80, scale, scale, None, scale)
            add('weather', day, region, 1, 10 + scale, 1, 3 + scale, 1, index % 3, None)
            add('coastal', day, region, 2, 1 + scale / 10, 2, 0, 0, 0, 0.8 + scale / 10, 2)
            add('river', day, region, 1, 70 + 6 * scale, 1, 0, 0, 0, 70 + 6 * scale)
            add('seismic', day, region, 1, 4 + scale / 10, 1, 5 + scale, 1, 0, 4 + scale / 10)
            add('energy', day, region, 2, demand * 2, 2, demand * 2, 2, 0, demand + 5, 2)
            add('property', day, region, sales, property_value, 1, property_value, sales, 1, None)
        return {**result(), 'synthetic_demo': True}

    meta('taxi','NYC Taxi | Jan 2024',['Accepted trips','Trip totals | USD','Average trip total | USD','Distance | miles'],[n,usd,usd,dec],'NYC TLC Yellow Taxi | Historical January 2024 | USD / miles',note='Taxi source rows accepted by local rules. Date filters apply to pickup dates; out-of-month rows excluded.')
    import pyarrow.parquet as pq, pyarrow.compute as pc, pyarrow as pa
    counts=pc.value_counts(pc.cast(pq.read_table(root/'nyc_tlc/yellow_tripdata_2024-01.parquet',columns=['tpep_pickup_datetime']).column(0),pa.date32())).to_pylist()
    raw={str(x['values']):x['counts'] for x in counts}
    daily=taxi_preview_rows(root/'nyc_tlc/silver_gold_2024_01', pq)
    accepted={x['date']:x for x in daily if x['date'].startswith('2024-01-')}
    for date in sorted({day for day in raw if day.startswith('2024-01-')} | accepted.keys()):
        x=accepted.get(date,{})
        count=x.get('trip_count',0);bad=raw.get(date,0)-count
        if bad<0:raise ValueError('Taxi reconciliation failed')
        amount=x.get('total_amount_sum',0)
        add('taxi',date,'New York City',count,amount,1,amount,count,x.get('distance_sum',0),0,count,bad)
    if taxi_only:
        return result()
    meta('mta','MTA Transit | Jan 2024',['Subway ridership','Transfers','Riders per station-hour','Station-hour records'],[n,n,dec,n],'MTA Open NY | Station-hour aggregates | January 2024')
    for x in load('mta_ridership'):
        good=all(isinstance(x.get(k),(float,int)) for k in ('ridership','transfers'))
        add('mta',x['transit_timestamp'],x['borough'],x.get('ridership',0),x.get('transfers',0),1,x.get('ridership',0),1,1,0,int(good),int(not good))
    meta('aviation','Aviation | Stored sample',['Stored observations','Mean altitude | m','Mean speed | m/s','Positioned observations'],[n,dec,dec,n],'OpenSky stored sample | Historical observations | Not live telemetry')
    db=sqlite3.connect('file:'+str(root/'aviation.sqlite3')+'?mode=ro',uri=True)
    for date,rawdata in db.execute('select source_time,raw_json from events'):
        p=json.loads(rawdata)['payload'];alt=p.get('geo_altitude_m');speed=p.get('velocity_mps');pos=p.get('latitude') is not None and p.get('longitude') is not None
        good=alt is not None and speed is not None and pos
        add('aviation',date,'Stored sample',1,alt,1 if alt is not None else 0,speed,1 if speed is not None else 0,int(pos),0,int(good),int(not good))
    db.close()
    datasets[-1]['ValueMode']='mean'
    meta('weather','Weather & Climate | Jan 2024',['Daily observations','Mean high | C','Mean low | C','Precipitation | mm'],[n,dec,dec,dec],'NOAA NCEI | Central Park station USW00094728 | Metric units',vm='mean',trend='value')
    for x in load('noaa_weather'):
        good=all(x.get(k) is not None for k in ('tmax_c','tmin_c','precip_mm'))
        add('weather',x['date'],'Central Park, NYC',1,x['tmax_c'],1,x['tmin_c'],1,x['precip_mm'],0,int(good),int(not good))
    meta('coastal','Coastal Water | Jan 1-7 2024',['Hourly observations','Mean height | m','Peak height | m','Recorded days'],[n,dec,dec,n],'NOAA CO-OPS | The Battery 8518750 | Height above MLLW / meters',vm='mean',am='max',sm='days',trend='value')
    for x in load('noaa_coastal'):add('coastal',x['date'],'The Battery, NYC',1,x['height_m'],1,0,0,0,x['height_m'],int(x['height_m'] is not None),int(x['height_m'] is None))
    meta('river','River & Watershed | Jan 1-7 2024',['Daily observations','Mean discharge | cfs','Peak discharge | cfs','Recorded days'],[n,dec,dec,n],'USGS 01491000 | Daily mean streamflow | Cubic feet per second',vm='mean',am='max',sm='days',trend='value')
    for x in load('usgs_river'):add('river',x['date'],'USGS 01491000',1,x['mean_discharge_cfs'],1,0,0,0,x['mean_discharge_cfs'],int(x['mean_discharge_cfs'] is not None),int(x['mean_discharge_cfs'] is None))
    meta('seismic','Seismic Activity | Jan 1-7 2024',['Earthquake events','Mean magnitude','Mean depth | km','Peak magnitude'],[n,'0.00',dec,'0.0'],'USGS ComCat | Global events magnitude >= 4.5 | Historical window',vm='mean',sm='max')
    for x in load('usgs_seismic'):
        good=x.get('magnitude') is not None and x.get('depth_km') is not None
        add('seismic',x['date'],'Global',1,x['magnitude'],1,x['depth_km'],1,0,x['magnitude'],int(good),int(not good))
    meta('energy','Energy Grid | Jan 1-7 2024',['Observed hours','Total demand | MWh','Mean hourly demand | MWh','Peak hourly demand | MWh'],[n,n,dec,n],'EIA-930 | PJM demand | 162 observed hours; Jan 1 begins 06:00 UTC',sm='max',trend='value')
    for x in load('eia_energy_bulk'):add('energy',x['date'],'PJM',1,x['demand_mwh'],1,x['demand_mwh'],1,0,x['demand_mwh'],int(x['demand_mwh'] is not None),int(x['demand_mwh'] is None))
    if public_preview:
        property_rows = [
            {"date": "2026-11-01", "area": "Sample area A", "sales_count": 3, "total_amount_aed": 4800000},
            {"date": "2026-11-02", "area": "Sample area B", "sales_count": 2, "total_amount_aed": 3200000},
        ]
        meta('property','Dubai Property | Synthetic preview',['Sample sales','Sample value | AED','Sample mean | AED','Fixture groups'],[n,aed,aed,n],'Synthetic demonstration | Fictional values and areas',note='Completeness describes fixture fields only.')
    else:
        property_rows = load('dubai_property')
        meta('property','Dubai Property | Local review',['Reported sales','Sales value | AED','Average sale | AED','Aggregate records'],[n,aed,aed,n],'Operator-supplied CSV | November 2026 | Provenance and license unverified',note='Numeric completeness of aggregate records only. Source provenance and license remain unverified.')
    for x in property_rows:
        good=x.get('sales_count') is not None and x.get('total_amount_aed') is not None
        add('property',x['date'],x['area'],x['sales_count'],x['total_amount_aed'],1,x['total_amount_aed'],x['sales_count'],1,0,int(good),int(not good))
    return result()

def write_export(data, output):
    output.parent.mkdir(parents=True,exist_ok=True)
    descriptor, filename = tempfile.mkstemp(dir=output.parent, prefix='.unified-export-')
    staging = Path(filename)
    try:
        with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
            json.dump(data, stream, ensure_ascii=True, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        staging.replace(output)
    finally:
        staging.unlink(missing_ok=True)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--repo',type=Path,default=Path.home()/'DataNexus-AI-Enterprise');p.add_argument('--output',type=Path)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument('--public-preview',action='store_true',help='Use synthetic Dubai property rows. Review the other source terms before distribution.')
    mode.add_argument('--synthetic-demo',action='store_true',help='Use fictional data for all nine dataset selections without reading local source files.')
    mode.add_argument('--taxi-only',action='store_true',help='Export the local January NYC Taxi report without requiring other providers.')
    a=p.parse_args()
    if (a.synthetic_demo or a.taxi_only) and a.output is None:
        p.error('--synthetic-demo and --taxi-only require --output in a separate local folder')
    data=build(a.repo,public_preview=a.public_preview,synthetic_demo=a.synthetic_demo,taxi_only=a.taxi_only)
    write_export(data,a.output or Path(__file__).parent/'DataNexus_Unified_Data.json')
    for d in data['datasets']:
        r=[x for x in data['daily'] if x['DatasetID']==d['ID']]
        print(d['ID'],len(r),'daily/region groups; activity',sum(x['Activity'] for x in r),'; coverage',d['Coverage'])

if __name__=='__main__':main()
