"""Publish Unified Power BI project definitions to a Git review branch."""
import argparse,hashlib,json,os,re,subprocess,sys,time
from datetime import datetime,timezone
from pathlib import Path,PurePosixPath

URL='https://github.com/shah-hussain-bangash/datanexus-ai-enterprise.git'
PREFIX='dashboards/powerbi'
NAME='DataNexus_Unified'
REPO_ID='shah-hussain-bangash/datanexus-ai-enterprise'
REVIEW_BRANCH='codex/powerbi-dashboard-sync'
IGNORED={'.pbi','.git','node_modules','__pycache__'}
REPORT_DEFINITION = re.compile(
    r'definition/(?:report(?:Extensions)?\.json|version\.json|'
    r'pages/(?:pages\.json|[^/]+/(?:page\.json|visuals/[^/]+/(?:visual|mobile)\.json))|'
    r'bookmarks/(?:bookmarks\.json|[^/]+\.bookmark\.json))'
)
REPORT_RESOURCES = re.compile(
    r'StaticResources/(?:RegisteredResources/DataNexusTheme\.json|SharedResources/BaseThemes/[^/]+\.json)'
)
README='''# DataNexus AI - one-page Power BI dashboard

Open `DataNexus_Unified.pbip` in Power BI Desktop. The single dataset dropdown
updates all five KPI cards, weekday pattern, daily trend, daily value chart,
record quality donut, and daily analysis table on the same page.
Date and region slicers refine the selected source. Clear them before switching
between sources with different time or geography coverage.

## Connected local historical datasets

NYC Taxi, MTA ridership, aviation stored sample, NOAA weather, NOAA coastal
water, USGS river flow, USGS seismic events, EIA energy demand, and Dubai
property aggregates. Metrics and units change with the selected source.
The aviation data is a sample. Dubai property provenance and license are
unverified. Numeric completeness does not imply production approval.
EIA coverage contains 162 observed hours, not a complete 168-hour week.

## Load data

Set PowerBIDataRoot to your local Power BI folder using Transform data > Edit
parameters. Install pyarrow in your Python environment. Run:

```text
python Update_DataNexus_Unified.py --repo <local-DataNexus-repository> --output <PowerBIDataRoot>/DataNexus_Unified_Data.json
```

The exporter reads existing local artifacts under data/dev. It never fetches
provider data or writes to those artifacts. Then use Home > Refresh in Power BI.
The teal Home > Refresh label on the report is a reminder; it is not an
in-report refresh action. Dataset selection filters imported data immediately.

## Save dashboard work to GitHub

Edit and save this PBIP project. The watcher waits for a stable save, sanitizes
machine-specific paths, and uses Git credentials to publish project changes
to the `codex/powerbi-dashboard-sync` review branch.

The watcher selects known report and model definition files. Imported data files
and local caches stay local. Review saved filter values, bookmark values, and
model expressions before merging. Refresh requires the corresponding local
artifacts.
'''
IGNORE='''**/.pbi/
*.pbix
*.pbit
*.abf
*.pbipcache
*.sqlite*
*.parquet
*.csv
*.env
*.log
DataNexus_Overview_Data.json
DataNexus_Unified_Data.json
reporting_preview.json
sync-status.json
'''

def prepare(source):
    source=source.resolve()
    files={}
    entry=source/(NAME+'.pbip')
    if not entry.is_file():raise ValueError('Save the DataNexus_Unified PBIP project first')
    candidates=[entry]
    for suffix in ('.Report','.SemanticModel'):
        folder=source/(NAME+suffix)
        candidates += [p for p in folder.rglob('*') if is_project_file(p.relative_to(source).as_posix()) and p.is_file()]
    root_strings=[str(Path.home()/'DataNexus-AI-Enterprise'),str(source)]
    for p in candidates:
        if p.resolve()!=p:raise ValueError('Unexpected linked project definition: '+p.name)
        if p.stat().st_size>2_000_000:raise ValueError('Unexpected large project definition: '+p.name)
        text=p.read_text(encoding='utf-8-sig')
        if not text.strip():raise ValueError('Incomplete save: '+p.name)
        if p.suffix in ('.json','.pbip','.pbir','.pbism') or p.name=='.platform':json.loads(text)
        if p.suffix=='.tmdl':
            # Use shared query parameters in the public source, keeping the author's
            # local project unchanged. Never publish personal Windows paths.
            for s,param in zip(root_strings,('DataNexusRoot','PowerBIDataRoot')):
                text=text.replace('File.Contents("'+s+'\\','File.Contents('+param+' & "\\')
            if re.search(r'C:\\Users\\',text,re.I):raise ValueError('Unparameterized personal path in '+p.name)
        if p.suffix=='.json' and p.name=='visual.json':
            d=json.loads(text)
            # Replace snapshot-specific prose with reusable pipeline descriptions.
            def clean(v):
                if isinstance(v,str):
                    v=re.sub(r'\b[\d,]+ distinct rows quarantined\b','Rejected rows retained separately',v)
                    v=re.sub(r'\b\d+ in-month dates; \d+ outside month\b','Pickup dates retain their original month boundaries',v)
                elif isinstance(v,list):v=[clean(x) for x in v]
                elif isinstance(v,dict):v={k:clean(x) for k,x in v.items()}
                return v
            text=json.dumps(clean(d),indent=2,ensure_ascii=True)+'\n'
        if re.search(r'(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9]{30,})',text):raise ValueError('Potential credential in '+p.name)
        files[p.relative_to(source).as_posix()]=text
    files[NAME+'.SemanticModel/definition/expressions.tmdl']='''expression DataNexusRoot = "C:\\DataNexus-AI-Enterprise" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]
    lineageTag: d87c79b5-c4b5-4f1a-b1ca-41e02fd82ba8

expression PowerBIDataRoot = "C:\\DataNexus-PowerBI-Local" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]
    lineageTag: 3c8f0985-af67-459b-a2dc-3ab10f1b78da
'''.replace('    lineageTag:','\tlineageTag:')
    model=NAME+'.SemanticModel/definition/model.tmdl'
    for parameter in ('DataNexusRoot', 'PowerBIDataRoot'):
        reference = f'ref expression {parameter}'
        if reference not in (line.strip() for line in files[model].splitlines()):
            files[model] = files[model].rstrip() + '\n\n' + reference + '\n'
    files['README.md']=README;files['.gitignore']=IGNORE
    files['Update_DataNexus_Unified.py']=(source/'Update_DataNexus_Unified.py').read_text(encoding='utf-8')
    files['PowerBI_GitHub_Sync.py']=Path(__file__).read_text(encoding='utf-8')
    return files

def digest(files):
    h=hashlib.sha256()
    for p,t in sorted(files.items()):h.update(p.encode());h.update(b'\0');h.update(t.encode());h.update(b'\0')
    return h.hexdigest()

def git(folder,*args):
    env=os.environ.copy();env.update(GIT_TERMINAL_PROMPT='0',GCM_INTERACTIVE='Never')
    p=subprocess.run(['git','-c','credential.interactive=never','-C',str(folder),*args],capture_output=True,text=True,encoding='utf-8',errors='replace',env=env,timeout=90,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if p.returncode:raise RuntimeError('git '+args[0]+': '+(p.stderr or p.stdout).strip())
    return p.stdout.strip()

def status(state_dir,**values):
    state_dir.mkdir(parents=True,exist_ok=True)
    d={'checked_utc':datetime.now(timezone.utc).isoformat(),'process_id':os.getpid(),**values}
    (state_dir/'sync-status.json').write_text(json.dumps(d,indent=2)+'\n',encoding='utf-8')

def is_project_file(relative):
    path=PurePosixPath(relative)
    if relative!=path.as_posix() or path.is_absolute() or '\\' in relative or ':' in relative:
        return False
    if relative==NAME+'.pbip':
        return True
    if len(path.parts)<2 or any(part.casefold() in IGNORED or part=='..' for part in path.parts):
        return False
    content=path.relative_to(path.parts[0]).as_posix()
    if path.parts[0]==NAME+'.Report':
        return (content in {'.platform','definition.pbir','semanticModelDiagramLayout.json'}
                or REPORT_DEFINITION.fullmatch(content) is not None
                or REPORT_RESOURCES.fullmatch(content) is not None)
    if path.parts[0]==NAME+'.SemanticModel':
        return (content in {'.platform','definition.pbism','diagramLayout.json'}
                or (path.parts[1]=='definition' and path.suffix=='.tmdl'))
    return False

def project_files(files):
    return {path:text for path,text in files.items() if is_project_file(path)}

def verify_changes(changes):
    fields=changes.rstrip('\0').split('\0') if changes else []
    if len(fields)%2 or any(
        action not in ('A','M') or not path.startswith(PREFIX+'/')
        or not is_project_file(path[len(PREFIX)+1:])
        for action,path in zip(fields[::2],fields[1::2])
    ):
        raise ValueError('Sync can only add or update Unified project files')

def verify_review_history(checkout, revision):
    commits = f'origin/main..{revision}'
    if git(checkout, 'rev-list', '--merges', commits):
        raise ValueError('Review merge commits in the Power BI sync branch')
    for commit in git(checkout, 'rev-list', commits).splitlines():
        verify_changes(git(checkout, 'diff', '--name-status', '--no-renames', '-z', commit+'^', commit))

def sync(files,state):
    files=project_files(files)
    required={NAME+'.pbip',NAME+'.Report/definition.pbir',NAME+'.SemanticModel/definition.pbism',
              NAME+'.SemanticModel/definition/model.tmdl'}
    if not required<=files.keys():raise ValueError('Incomplete Unified project save')
    checkout=state/'checkout-review'
    if not (checkout/'.git').is_dir():
        state.mkdir(parents=True,exist_ok=True)
        git(state,'clone','--single-branch','--branch','main',URL,str(checkout))
        git(checkout,'switch','--create',REVIEW_BRANCH)
    if git(checkout,'remote','get-url','origin')!=URL:raise ValueError('Unexpected Git remote')
    if git(checkout,'branch','--show-current')!=REVIEW_BRANCH:raise ValueError('Unexpected sync branch')
    if git(checkout,'status','--porcelain=v1','-z','--untracked-files=no'):
        raise ValueError('Review tracked changes in the sync checkout before retrying')

    git(checkout,'fetch','origin','main')
    remote_ref = f'refs/heads/{REVIEW_BRANCH}'
    tracking_ref = f'refs/remotes/origin/{REVIEW_BRANCH}'
    remote_review = git(checkout, 'ls-remote', '--heads', 'origin', remote_ref)
    if remote_review:
        git(checkout, 'fetch', 'origin', f'{remote_ref}:{tracking_ref}')
        verify_review_history(checkout, tracking_ref)
        git(checkout, 'merge', '--ff-only', tracking_ref)
    git(checkout,'merge','--ff-only','origin/main')
    verify_review_history(checkout, 'HEAD')

    target=checkout.resolve()/PREFIX
    if target.resolve()!=target:raise ValueError('Invalid dashboard destination')
    for path in git(checkout,'ls-files','-z','--',PREFIX).split('\0'):
        rel=path[len(PREFIX)+1:]
        if is_project_file(rel) and rel not in files:
            raise ValueError('Review missing Unified project file before syncing: '+rel)
    for rel,text in files.items():
        path=target/rel
        if path.resolve()!=path or not path.is_relative_to(target):
            raise ValueError('Invalid project path')
        path.parent.mkdir(parents=True,exist_ok=True)
        if not path.exists() or path.read_text(encoding='utf-8')!=text:path.write_text(text,encoding='utf-8')
    paths=[PREFIX+'/'+rel for rel in files]
    for index in range(0,len(paths),32):
        git(checkout,'add','--',*paths[index:index+32])
    staged=git(checkout,'diff','--cached','--name-status','--no-renames','-z')
    verify_changes(staged)
    if staged:
        # Reuse the user's existing commit identity; do not store credentials.
        git(checkout,'commit','-m','feat(powerbi): sync saved dashboard project')
    verify_review_history(checkout, 'HEAD')
    sha=git(checkout,'rev-parse','HEAD')
    upstream_sha = remote_review.split()[0] if remote_review else git(checkout, 'rev-parse', 'origin/main')
    if sha != upstream_sha:
        git(checkout, 'push', 'origin', f'HEAD:{remote_ref}')
    status(state,state='synced',commit=sha,repository=REPO_ID,branch=REVIEW_BRANCH,scope=PREFIX,files=len(files))
    return sha

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,default=Path(__file__).resolve().parent)
    p.add_argument('--state',type=Path,default=Path(__file__).resolve().parent.parent/'work/powerbi-github-sync')
    p.add_argument('--prepare',type=Path)
    p.add_argument('--watch',action='store_true')
    p.add_argument('--once',action='store_true')
    p.add_argument('--start',action='store_true')
    p.add_argument('--stop',action='store_true')
    args=p.parse_args();source=args.source.resolve();state=args.state.resolve()
    if args.stop:
        state.mkdir(parents=True,exist_ok=True)
        (state/'stop.request').touch()
        print('Dashboard auto-sync will stop within a few seconds.');return
    if args.start:
        state.mkdir(parents=True,exist_ok=True)
        if (state/'stop.request').exists():(state/'stop.request').unlink()
        runtime=Path(sys.executable).with_name('pythonw.exe')
        if not runtime.exists():runtime=Path(sys.executable)
        subprocess.Popen([str(runtime),str(Path(__file__).resolve()),'--source',str(source),'--state',str(state),'--watch'],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),close_fds=True)
        print('Dashboard-only auto-sync started.');return
    if args.prepare:
        files=prepare(source);args.prepare.mkdir(parents=True,exist_ok=True)
        for path,text in files.items():
            dest=args.prepare/path;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_text(text,encoding='utf-8')
        print('Prepared',len(files),'project files');return
    if args.once:print(sync(prepare(source),state));return
    if not args.watch:p.error('Choose --prepare, --once, --start, --stop or --watch')
    # Process-level lock prevents duplicate startup/watch workers.
    import msvcrt
    state.mkdir(parents=True,exist_ok=True)
    lock=(state/'watch.lock').open('a+b');lock.seek(0)
    try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    except OSError:return
    seen=None;uploaded=None;quiet=time.monotonic();retry=0
    while not (state/'stop.request').exists():
        try:
            files=prepare(source);current=digest(project_files(files))
            if current!=seen:seen=current;quiet=time.monotonic()
            if current!=uploaded and time.monotonic()-quiet>=12 and time.monotonic()>=retry:
                sync(files,state);uploaded=current
        except Exception as exc:
            status(state,state='pending',error=str(exc),scope=PREFIX)
            retry=time.monotonic()+60
        time.sleep(3)
    status(state,state='stopped',scope=PREFIX)

if __name__=='__main__':main()
