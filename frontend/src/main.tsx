import React,{useState,useEffect,useRef} from 'react';import {AuthGate} from './AuthGate';import {secureApi} from './auth_client';import {AiEvidencePanel} from './AiEvidencePanel';import type {AiAnswer} from './AiEvidencePanel';import{createRoot}from'react-dom/client';import './style.css';import {GraphNeighborhood} from './GraphNeighborhood';import {SourceInspector} from './SourceInspector';import {LineageView} from './LineageView';import {KnowledgeCatalog} from './KnowledgeCatalog';import {ChangeIntelligence} from './ChangeIntelligence';import type {SourceSpan} from './SourceInspector';
type Obj={id:string,name:string,kind:string,sql:string,evidence?:{span?:SourceSpan}|null,display_name?:string,constraints?:{kind:string,columns:{display:string}[],resolution?:string}[],columns:{name:string,definition:string}[]};type Edge={source:string,target:string,type:string,evidence:string};type Project={id:string,name:string,objects:Obj[],edges:Edge[],rules:{object:string,evidence:string,type:string}[],warnings:string[],dialect?:string,metadata_schema_version?:number,partial_analysis?:boolean,diagnostics?:{code:string,message:string,span?:{start_line:number,start_column:number}}[]};type Item={id:string,name:string};type Answer=AiAnswer;
async function api<T>(path:string,init?:RequestInit):Promise<T>{return secureApi<T>(path,init)}const post=(x:unknown)=>({method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(x)});const pages=['Overview','Import database','Explorer','Business rules','Knowledge catalog','Dependencies','Lineage','Impact analysis','Change intelligence','Ask Datavion','Documentation','Diagnostics'];
type ImportStatus = {
  catalog_rows?: number;
  id: string;
  state: string;
  bytes_received: number;
  bytes_processed: number;
  objects: number;
};
const importTerminal = new Set(['completed', 'completed_with_limitations', 'failed', 'cancelled']);

function App({role='owner',secure=false}:{role?:string;secure?:boolean}){const[p,setP]=useState<Project|null>(null),[items,setItems]=useState<Item[]>([]),[page,setPage]=useState('Overview'),[busy,setBusy]=useState(false),[err,setErr]=useState(''),[filter,setFilter]=useState(''),[selected,setSelected]=useState(''),[question,setQuestion]=useState('How are flights and bookings related?'),[ai,setAI]=useState(false),[answer,setAnswer]=useState<Answer|null>(null),[imp,setImp]=useState<{object:string,distance:number}[]>([]),[conn,setConn]=useState({host:'localhost',port:5432,database:'demo',user:'postgres',password:'',schema_name:'bookings'});const operation = useRef(0);
const [engine, setEngine] = useState<'postgresql' | 'mysql'>('postgresql');
const [catalogImport, setCatalogImport] = useState(false);
const [dialect, setDialect] = useState('');
const [sourceSelection, setSourceSelection] = useState<{id:string;span:SourceSpan|null}|null>(null);
const [trackUpload, setTrackUpload] = useState(false);
const [importStatus, setImportStatus] = useState<ImportStatus | null>(null);
const [importActive, setImportActive] = useState(false);
const [importMessage, setImportMessage] = useState('');
const uploadRunning = useRef(false);
const trackedJob = useRef<string | null>(null);
const statusRevision = useRef(0);
const showId = (id: string) => p?.objects.find(item => item.id === id)?.display_name ?? id;
type Current = () => boolean;

async function refresh(current: Current) {
  const projects = await api<Item[]>('/projects');
  if (current()) setItems(projects);
}

useEffect(() => {
  const id = ++operation.current;
  const current = () => operation.current === id;
  void refresh(current).catch((error: Error) => {
    if (current()) setErr(error.message);
  });
  return () => { operation.current++; };
}, []);

async function run(task: (current: Current) => Promise<void>) {
  const id = ++operation.current;
  const current = () => operation.current === id;
  setBusy(true);
  setErr('');
  try {
    await task(current);
  } catch (error) {
    if (current()) setErr(String(error));
  } finally {
    if (current()) setBusy(false);
  }
}

function load(project: Project) {
  setP(project);
  setSelected(project.objects[0]?.id || '');
  setSourceSelection(null);
  setAnswer(null);
  setImp([]);
  setFilter('');
  setAI(false);
  setPage('Overview');
}

function chooseProject(id: string) {
  setAnswer(null);
  setImp([]);
  setAI(false);
  setConn(previous => ({...previous, password: ''}));
  void run(async current => {
    const project = await api<Project>('/projects/' + encodeURIComponent(id));
    if (current()) load(project);
  });
}

function selectObject(id: string) {
  operation.current++;
  setBusy(false);
  setErr('');
  setSelected(id);
  setSourceSelection(null);
  setImp([]);
}

function inspectSource(id: string, span?: SourceSpan | null) {
  if (!p?.objects.some(obj => obj.id === id)) return;
  operation.current++;
  setBusy(false);
  setErr('');
  setSelected(id);
  setSourceSelection({id, span: span ?? null});
  setImp([]);
  setPage('Explorer');
}

function importProject(path: string, request: RequestInit, tracked = false) {
  if (uploadRunning.current || role==='viewer') return;
  if (tracked) {
    uploadRunning.current = true;
    setCatalogImport(path === '/connect');
    setImportActive(true);
    setImportStatus(null);
    setImportMessage('');
    void run(async current => {
      let timer: ReturnType<typeof setTimeout> | undefined;
      let polling = true;
      try {
        const reserved = await api<ImportStatus>('/import-jobs', {method: 'POST'});
        const jobPath = '/import-jobs/' + encodeURIComponent(reserved.id);
        trackedJob.current = reserved.id;
        setImportStatus(reserved);
        const poll = async () => {
          try {
            const revision = statusRevision.current;
            const status = await api<ImportStatus>(jobPath);
            if (polling && revision === statusRevision.current) setImportStatus(status);
          } catch {
            // The upload response remains authoritative, even if one poll fails.
          }
          if (polling) timer = setTimeout(() => void poll(), 400);
        };
        timer = setTimeout(() => void poll(), 400);
        const separator = path.includes('?') ? '&' : '?';
        try {
          const project = await api<Project>(path + separator + 'job_id=' + encodeURIComponent(reserved.id), request);
          if (project.partial_analysis) {
            setImportMessage('Import saved with limitations. Select the project to review its diagnostics.');
          } else if (current()) {
            load(project);
          } else {
            setImportMessage('Import completed. Select the project from the workspace list.');
          }
          await refresh(current);
          if (!current()) {
            setItems(previous => previous.some(item => item.id === project.id)
              ? previous : [...previous, {id: project.id, name: project.name}]);
          }
        } catch (error) {
          const status = await api<ImportStatus>(jobPath).catch(() => null);
          if (status?.state === 'queued') {
            await api(jobPath, {method: 'DELETE'}).catch(() => null);
          }
          if (status?.state === 'cancelled' || current()) {
            setImportMessage(status?.state === 'cancelled' ? 'Import cancelled.' : String(error));
          }
        }
      } catch (error) {
        if (current()) setImportMessage(String(error));
      } finally {
        polling = false;
        clearTimeout(timer);
        trackedJob.current = null;
        uploadRunning.current = false;
        setImportActive(false);
        setImportStatus(null);
      }
    });
    return;
  }

  void run(async current => {
    const project = await api<Project>(path, request);
    if (!current()) return;
    load(project);
    await refresh(current);
  });
}
async function cancelUpload() {
  if (!importStatus || !importActive) return;
  const jobId = importStatus.id;
  try {
    const status = await api<ImportStatus>('/import-jobs/' + encodeURIComponent(jobId), {method: 'DELETE'});
    if (trackedJob.current === jobId) {
      statusRevision.current++;
      setImportStatus(status);
    }
  } catch (error) {
    if (trackedJob.current === jobId) setImportMessage(String(error));
  }
}
const obj=p?.objects.find(o=>o.id===selected);function download(name:string,text:string){const u=URL.createObjectURL(new Blob([text],{type:'text/plain'}));const a=document.createElement('a');a.href=u;a.download=name;a.click();URL.revokeObjectURL(u)}const docs=p?`# ${p.name}\n\n`+p.objects.map(o=>`## ${o.display_name??o.id} (${o.kind})\n\n\`\`\`sql\n${o.sql}\n\`\`\``).join('\n\n')+'\n\n## Dependencies\n'+p.edges.map(e=>`- ${showId(e.source)} → ${showId(e.target)}: ${e.type}`).join('\n'):'';
return <div className="shell"><aside><div className="brand">◈ Datavion<small>DATABASE INTELLIGENCE</small></div><label>WORKSPACE</label><select aria-label="Project" value={p?.id||''} onChange={e=>chooseProject(e.target.value)}><option value="" disabled>Select project</option>{items.map(i=><option key={i.id} value={i.id}>{i.name}</option>)}</select>{pages.map((s,i)=><button key={s} className={page===s?'nav active':'nav'} onClick={()=>setPage(s)}><span>{['▦','⇧','▤','◇','▣','↔','⇢','◎','⇄','✦','▧','⚙'][i]}</span>{s}</button>)}<footer>{secure?'Authenticated local organizations · development':'Unauthenticated local workspace'}</footer></aside><main><header><div><small>WORKSPACE / {p?.name||'New project'}</small><h1>{page}</h1></div><button onClick={()=>setPage('Import database')}>+ Import database</button></header>{busy&&<div role="status" className="notice">Processing… please wait.</div>}{err&&<div role="alert" className="error">{err}</div>}{importActive&&<section aria-label="Import progress"><p role="status">{importStatus ? importStatus.state.replaceAll('_', ' ') : 'Reserving import'}{importStatus && (catalogImport ? ' · '+(importStatus.catalog_rows ?? 0)+' catalog rows' : ' · '+importStatus.bytes_received+' file bytes staged · '+importStatus.bytes_processed+' bytes processed')}</p><progress aria-label="Import processing"/><button disabled={!importStatus || importStatus.state === 'persisting' || importStatus.state === 'cancelling' || importTerminal.has(importStatus.state)} onClick={()=>void cancelUpload()}>Cancel import</button></section>}{importMessage&&<p role="status">{importMessage}</p>}
{page==='Import database'||!p?<><section className="hero"><h2>Understand an existing database</h2><p>Import schema definitions without executing SQL or reading business records.</p><label>SQL dialect <select aria-label="SQL dialect" value={dialect} onChange={e=>setDialect(e.target.value)}><option value="">Legacy or generic</option><option value="postgresql">PostgreSQL</option><option value="mysql">MySQL</option><option value="mariadb">MariaDB (schema-only SQL)</option><option value="sqlserver">SQL Server (schema-only SQL)</option><option value="oracle">Oracle (schema-only SQL)</option></select></label><label><input type="checkbox" checked={trackUpload} disabled={importActive} onChange={e=>setTrackUpload(e.target.checked)}/> Show progress and allow cancellation</label><input aria-label="Database file" type="file" accept=".sql,.gz,.dump,.backup,.tar,.db,.sqlite,.sqlite3" disabled={busy||importActive||role==='viewer'} onChange={e=>{const f=e.target.files?.[0];if(f){const form=new FormData();form.append('file',f);importProject('/import'+(dialect?'?dialect='+encodeURIComponent(dialect):''),{method:'POST',body:form},trackUpload)}}}/><p className="muted">SQL, SQL.GZ, SQLite, PostgreSQL archives (trusted local configuration required). Upload limits depend on server configuration.</p><button disabled={busy||importActive||role==='viewer'} onClick={()=>importProject('/sample',{method:'POST'})}>Load synthetic airline sample</button></section><section><h2>Connect to a database</h2><p>Datavion imports catalog metadata. Connection credentials are cleared after submission.</p>
<label>Database engine <select aria-label="Database engine" disabled={importActive||role==='viewer'} value={engine} onChange={e=>{
  const next=e.target.value as 'postgresql'|'mysql';
  setEngine(next);
  setConn(previous=>({...previous,port:next==='mysql'?3306:5432,password:''}));
}}><option value="postgresql">PostgreSQL</option><option value="mysql">MySQL 8.4</option></select></label>
{engine==='mysql' && <p className="muted">MySQL accepts loopback connections only. The database name selects the namespace.</p>}
<form onSubmit={e=>{
  e.preventDefault();
  if (uploadRunning.current || busy || role==='viewer') return;
  const request=post({...conn,engine,metadata_format:'canonical'});
  setConn(previous=>({...previous,password:''}));
  importProject('/connect',request,true);
}}><div className="fields">{Object.entries(conn).filter(([key])=>engine==='postgresql'||key!=='schema_name').map(([k,v])=>
  <label key={k}>{({host:'Host',port:'Port',database:'Database',user:'Username',password:'Password',schema_name:'Schema'} as Record<string,string>)[k]}
  <input required disabled={importActive||role==='viewer'} min={k==='port'?1:undefined} max={k==='port'?65535:undefined}
    type={k==='password'?'password':k==='port'?'number':'text'} value={v}
    onChange={e=>setConn({...conn,[k]:k==='port'?Number(e.target.value):e.target.value})}/></label>
)}</div><button disabled={busy||importActive||role==='viewer'}>Connect and analyze</button></form></section></>:null}
{p&&page==='Overview'&&<><section className="hero"><h2>{p.name}</h2><p>Schema intelligence workspace · evidence-first analysis</p></section><div className="metrics">{[['Objects',p.objects.length],['Tables',p.objects.filter(o=>o.kind==='table').length],['Dependencies',p.edges.length],['Rule candidates',p.rules.length]].map(([k,v])=><section key={k}><small>{k}</small><strong>{v}</strong></section>)}</div><section><h2>Object inventory</h2>{[...new Set(p.objects.map(o=>o.kind))].map(k=><div className="line" key={k}>{k}<b>{p.objects.filter(o=>o.kind===k).length}</b></div>)}</section></>}
{p&&['Explorer','Dependencies','Lineage','Impact analysis'].includes(page)&&<div className="split"><section><input placeholder="Search objects" value={filter} onChange={e=>setFilter(e.target.value)}/><div className="objects">{p.objects.filter(o=>(o.display_name??o.id).toLowerCase().includes(filter.toLowerCase())).map(o=><button className={o.id===selected?'chosen':''} key={o.id} onClick={()=>selectObject(o.id)}><small>{o.kind}</small>{o.display_name??o.id}</button>)}</div></section><section><h2>{obj?.display_name??obj?.id}</h2>{page==='Explorer'&&<>{obj?.columns.map(c=><div className="line" key={c.name}><b>{c.name}</b><span>{c.definition}</span></div>)}{obj?.constraints?.map((constraint,index)=><div className="line" key={index}><b>{constraint.kind}</b><span>{constraint.columns.map(column=>column.display).join(', ')} {constraint.resolution}</span></div>)}{obj && <SourceInspector object={obj} target={sourceSelection?.id===obj.id ? sourceSelection.span : null}/>}</>}{page==='Dependencies'&&<GraphNeighborhood projectId={p.id} selected={selected} onSelect={selectObject} onInspect={inspectSource}/>}{page==='Lineage'&&<LineageView projectId={p.id} selected={selected}
 labels={Object.fromEntries(p.objects.map(o=>[o.id,o.display_name??o.name??o.id]))}
 onSelect={selectObject} onInspect={(id,span)=>inspectSource(id,span)}/>}{page==='Impact analysis'&&<><p>Find transitive dependents of the selected object. These are review candidates, not guaranteed failures.</p><button disabled={busy} onClick={()=>run(async current=>{const result=await api<{object:string,distance:number}[]>('/projects/'+encodeURIComponent(p.id)+'/impact?object='+encodeURIComponent(selected));if(current())setImp(result)})}>Analyze impact</button>{imp.map(i=><div className="line" key={i.object}>{showId(i.object)}<b>{i.distance===1?'Direct':`Indirect · ${i.distance} hops`}</b></div>)}<button onClick={()=>download('impact.json',JSON.stringify({object:selected,dependents:imp},null,2))}>Export impact</button></>}</section></div>}
{p&&page==='Change intelligence'&&
  <ChangeIntelligence key={p.id} projectId={p.id} objects={p.objects}
    projects={items} onInspect={inspectSource} canReview={role!=="viewer"}/>}
{p&&page==='Knowledge catalog'&&<KnowledgeCatalog projectId={p.id} canReview={role!=="viewer"} onInspect={(id,span)=>inspectSource(id,span)}/>}\n{p&&page==='Business rules'&&<section><h2>Extracted rule candidates</h2><p>SQL evidence, not confirmed business requirements.</p>{p.rules.map((r,i)=><div className="rule" key={i}><small>{r.type}</small><b>{showId(r.object)}</b><pre>{r.evidence}</pre></div>)}</section>}
{p&&page==='Ask Datavion'&&<section><h2>Ask about your database</h2><textarea value={question} onChange={e=>setQuestion(e.target.value)}/><label className="check"><input type="checkbox" checked={ai} onChange={e=>setAI(e.target.checked)}/> Send my question and filtered schema excerpts to the configured external AI provider. Review the schema and question for sensitive information before enabling.</label><button disabled={busy} onClick={()=>run(async current=>{const result=await api<Answer>('/projects/'+encodeURIComponent(p.id)+'/ask',post({question,use_ai:ai}));if(current())setAnswer(result)})}>Analyze question</button>{answer&&<AiEvidencePanel answer={answer} label={showId} onInspect={id=>inspectSource(id)}/>} </section>}
{p&&page==='Documentation'&&<section><button onClick={()=>download('database-documentation.md',docs)}>Download Markdown</button> <button onClick={()=>download('analysis.json',JSON.stringify(p,null,2))}>Download JSON</button><pre>{docs}</pre></section>}
{p&&page==='Diagnostics'&&<section><h2>Analysis limitations</h2>{p.metadata_schema_version&&<p>{p.dialect} metadata v{p.metadata_schema_version}{p.partial_analysis?' · Partial analysis':''}</p>}{p.diagnostics?.map((item,i)=><p key={i}>{item.code}{item.span && ' at '+item.span.start_line+':'+item.span.start_column} · {item.message}</p>)}{p.warnings.map((w,i)=><p key={i}>{w}</p>)}<p>{secure?'Local authenticated organization mode. Authentication and organization isolation are enabled, but public hosting is not approved.':'Local single-user mode without authentication or tenant isolation. Do not expose to the internet.'}</p>{(role==='owner'||role==='admin')&&<button className="danger" disabled={busy} onClick={()=>{if(confirm('Delete this project?'))run(async current=>{await api('/projects/'+encodeURIComponent(p.id),{method:'DELETE'});if(!current())return;setP(null);setAnswer(null);setImp([]);setAI(false);await refresh(current)})}}>Delete project</button>}</section>}
</main></div>};createRoot(document.getElementById('root')!).render(<AuthGate>{(role,org)=>(
  <App key={org} role={role} secure={org!=='local'}/>
)}</AuthGate>);
