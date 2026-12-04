import {authenticatedFetch} from './auth_client';
import React, {useEffect, useRef, useState} from 'react';
import type {SourceSpan} from './SourceInspector';

type Item={id:string;name:string};
type Obj={id:string;name:string;kind:string;display_name?:string;
  columns:{name:string;definition:string}[]};
type Change={id:string;status:string;label:string;kind:string;
  before_object:string|null;after_object:string|null;changes:{kind:string;added?:string[];
    removed?:string[];modified?:{name:string}[]}[];
  after_evidence?:{span?:SourceSpan}|null};
type Diff={before_project:string;after_project:string;counts:Record<string,number>;
  changes:Change[];omitted_changes:number;warnings:string[];notice:string};
type Finding={id:string;kind:string;object:string;label:string;severity:string;
  certainty:string;detail:string;recommendation:string;verify_before_action:string;
  review_state:string;review_notes?:string|null;
  evidence?:{span?:SourceSpan}|null};
type Health={project_id:string;findings:Finding[];total_findings:number;
  omitted_findings:number;summary:Record<string,number>;notice:string};
type Impact={object:string;label:string;distance:number;impact_class:string;
  certainty:string;path:{dependent:string;dependency:string;type:string;
    evidence?:{span?:SourceSpan}|null;certainty:string}[];path_omitted:boolean};
type ScenarioResult={project_id:string;operation:string;object:string;column:string|null;
  new_type:string|null;scenario_only:boolean;executed:boolean;persisted:boolean;
  object_impact:{dependents:Impact[];total_dependents:number;omitted_dependents:number};
  column_impact:{verified_references:{object:string;kind:string;column:string;
    evidence?:{span?:SourceSpan}|null}[];omitted_verified_references:number;
    unexamined_view_candidates:number};warnings:string[]};

const opOptions=[
  {value:'drop_object',label:'Drop object'},
  {value:'drop_column',label:'Drop column'},
  {value:'change_column_type',label:'Change column type'},
  {value:'add_column',label:'Add column'},
];

async function fetchJson<T>(path:string,options?:RequestInit):Promise<T>{
  const response=await authenticatedFetch('/api'+path,options);
  if(!response.ok){const body=await response.json();throw Error(
    typeof body.detail==='string'?body.detail:'Request failed');}
  return response.json() as Promise<T>;
}

function saveFile(name:string,text:string,type:string){
  const url=URL.createObjectURL(new Blob([text],{type}));
  const link=document.createElement('a');
  link.href=url;link.download=name;link.click();
  URL.revokeObjectURL(url);
}

export function ChangeIntelligence({projectId,objects,projects,onInspect,canReview=true}:{
  projectId:string;objects:Obj[];projects:Item[];canReview?:boolean;
  onInspect:(id:string,span?:SourceSpan|null)=>void;
}){
  const [baseline,setBaseline]=useState('');
  const [comparison,setComparison]=useState<Diff|null>(null);
  const [health,setHealth]=useState<Health|null>(null);
  const [scenario,setScenario]=useState<ScenarioResult|null>(null);
  const [operation,setOperation]=useState('drop_object');
  const [objectId,setObjectId]=useState(objects[0]?.id??'');
  const [column,setColumn]=useState('');
  const [newType,setNewType]=useState('integer');
  const [loading,setLoading]=useState(false);
  const [error,setError]=useState('');
  const [reviewCandidate,setReviewCandidate]=useState('');
  const [reviewState,setReviewState]=useState('confirmed');
  const [reviewNote,setReviewNote]=useState('');
  const epoch=useRef(0);
  const object=objects.find(o=>o.id===objectId);
  const permitted=new Set(objects.map(o=>o.id));

  useEffect(()=>{
    const current=++epoch.current;
    setComparison(null);setScenario(null);setHealth(null);
    setBaseline('');setError('');setReviewCandidate('');
    const controller=new AbortController();
    void fetchJson<Health>('/projects/'+encodeURIComponent(projectId)+'/health',
      {signal:controller.signal}).then(data=>{
        if(epoch.current===current)setHealth(data);
      }).catch((reason:Error)=>{
        if(epoch.current===current&&reason.name!=='AbortError')setError(reason.message);
      });
    return ()=>{epoch.current++;controller.abort();};
  },[projectId]);

  async function run(task:()=>Promise<void>){
    const current=epoch.current;
    setError('');setLoading(true);
    try{await task();}
    catch(reason){if(epoch.current===current)setError(String(reason));}
    finally{if(epoch.current===current)setLoading(false);}
  }
  const endpoint='/projects/'+encodeURIComponent(projectId);

  const executeCompare=()=>void run(async()=>{
    if(!baseline)throw Error('Select a baseline snapshot.');
    const id=epoch.current;
    const data=await fetchJson<Diff>(endpoint+'/diff?baseline='+encodeURIComponent(baseline));
    if(epoch.current===id)setComparison(data);
  });

  const executeScenario=()=>void run(async()=>{
    const id=epoch.current;
    const body:Record<string,string>={operation,object_id:objectId};
    if(operation!=='drop_object')body.column=column;
    if(operation==='add_column'||operation==='change_column_type')body.new_type=newType;
    const data=await fetchJson<ScenarioResult>(endpoint+'/what-if',{
      method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    if(epoch.current===id)setScenario(data);
  });

  const downloadReport=(format:'json'|'markdown')=>void run(async()=>{
    const id=epoch.current;
    const params=new URLSearchParams({format});
    if(baseline)params.set('baseline',baseline);
    if(scenario){
      params.set('operation',scenario.operation);
      params.set('object_id',scenario.object);
      if(scenario.column)params.set('column',scenario.column);
      if(scenario.new_type)params.set('new_type',scenario.new_type);
    }
    const url=endpoint+'/modernization/report?'+params.toString();
    const response=await authenticatedFetch('/api'+url);
    if(!response.ok){const body=await response.json();throw Error(body.detail??'Report failed');}
    const text=await response.text();
    if(epoch.current!==id)return;
    saveFile('datavion-modernization.'+(format==='json'?'json':'md'),
      format==='json'?JSON.stringify(JSON.parse(text),null,2):text,
      format==='json'?'application/json':'text/markdown');
  });

  const saveReview=()=>void run(async()=>{
    const id=epoch.current;
    await fetchJson(endpoint+'/modernization/review',{
      method:'PUT',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({candidate_id:reviewCandidate,state:reviewState,
        meaning:reviewState==='unreviewed'?null:reviewNote}),
    });
    const updated=await fetchJson<Health>(endpoint+'/health');
    if(epoch.current===id){setHealth(updated);setReviewCandidate('');setReviewNote('');}
  });

  return <section aria-label="Change and modernization intelligence">
    <h2>Version changes &amp; modernization</h2>
    <p>Compare two saved schema snapshots. All impacts are hypothetical and require
      review. No DDL is executed, no rows are inspected, and nothing is deployed.</p>
    {error&&<p role="alert">{error}</p>}
    {loading&&<p role="status">Analyzing saved metadata…</p>}
    <section>
      <h3>Compare database snapshots</h3>
      <label>Baseline snapshot
        <select aria-label="Baseline snapshot" value={baseline}
          onChange={event=>{setBaseline(event.target.value);setComparison(null);}}>
          <option value="">Select baseline</option>
          {projects.filter(item=>item.id!==projectId).map(item=>
            <option key={item.id} value={item.id}>{item.name}</option>)}
        </select>
      </label>
      <button type="button" disabled={loading||!baseline} onClick={executeCompare}>
        Compare snapshots
      </button>
      {comparison&&<section aria-label="Schema version comparison">
        <h4>Recorded schema changes</h4>
        <p>Added {comparison.counts.added} · Removed {comparison.counts.removed} ·
           Modified {comparison.counts.modified} · Unchanged {comparison.counts.unchanged}</p>
        {comparison.changes.length===0&&<p>No recorded changes in this comparison.</p>}
        <ul>{comparison.changes.map(change=><li key={change.id}>
          <strong>{change.status} — {change.label}</strong> ({change.kind})
          {change.after_object&&permitted.has(change.after_object)&&
            <button type="button" onClick={()=>onInspect(change.after_object!,
              change.after_evidence?.span)}>Inspect current definition</button>}
          {change.changes.map((detail,i)=><small key={i}>
            {' '}{detail.kind}
            {detail.added?.length?' · added '+detail.added.join(', '):''}
            {detail.removed?.length?' · removed '+detail.removed.join(', '):''}
            {detail.modified?.length?' · modified '+detail.modified.map(x=>x.name).join(', '):''}
          </small>)}
        </li>)}</ul>
        {comparison.omitted_changes>0&&<p role="status">
          {comparison.omitted_changes} additional changes omitted.</p>}
        {comparison.warnings.map(warning=><p key={warning} role="status">{warning}</p>)}
        <p>{comparison.notice}</p>
      </section>}
    </section>
    <section>
      <h3>What-if schema change</h3>
      <label>Proposed operation
        <select aria-label="Proposed operation" value={operation}
          onChange={event=>{setOperation(event.target.value);setScenario(null);}}>
          {opOptions.map(option=><option key={option.value} value={option.value}>
            {option.label}</option>)}
        </select>
      </label>
      <label>Target object
        <select aria-label="Scenario target object" value={objectId}
          onChange={event=>{setObjectId(event.target.value);setScenario(null);setColumn('');}}>
          {objects.map(item=><option key={item.id} value={item.id}>
            {item.display_name??item.name??item.id}</option>)}
        </select>
      </label>
      {operation!=='drop_object'&&<label>Exact column name
        {operation==='add_column'?
          <input aria-label="Scenario column" value={column}
            onChange={event=>setColumn(event.target.value)} maxLength={128}/>:
          <select aria-label="Scenario column" value={column}
            onChange={event=>setColumn(event.target.value)}>
            <option value="">Choose column</option>
            {(object?.columns??[]).map(col=><option key={col.name} value={col.name}>
              {col.name}</option>)}
          </select>}
      </label>}
      {(operation==='change_column_type'||operation==='add_column')&&
        <label>Proposed data type
          <input aria-label="Proposed data type" value={newType}
            onChange={event=>setNewType(event.target.value)} maxLength={128}/>
        </label>}
      <button type="button" disabled={loading||!objectId} onClick={executeScenario}>
        Preview impact (no execution)
      </button>
      {scenario&&<section aria-label="Hypothetical impact preview">
        <h4>Hypothetical impact — not executed</h4>
        <p>{scenario.operation} · possible recorded dependents:
          {' '}{scenario.object_impact.total_dependents}</p>
        {scenario.object_impact.dependents.length===0&&
          <p>No recorded dependent object was found; unsupported dependencies may still exist.</p>}
        <ol>{scenario.object_impact.dependents.map(item=><li key={item.object}>
          {item.label} · {item.distance} hop(s)
          {permitted.has(item.object)&&<button type="button"
            onClick={()=>onInspect(item.object)}>Inspect possible dependent</button>}
          <details><summary>Review evidence path</summary>
            {item.path.map((step,i)=><p key={i}>
              {step.dependent} depends on {step.dependency} ({step.type}) · {step.certainty}
            </p>)}
            {item.path_omitted&&<p>Path truncated by evidence budget.</p>}
          </details>
        </li>)}</ol>
        <p>Verified column references: {scenario.column_impact.verified_references.length}</p>
        {scenario.column_impact.verified_references.map((ref,i)=><p key={i}>
          {ref.object}: {ref.kind}
          {permitted.has(ref.object)&&<button type="button"
            onClick={()=>onInspect(ref.object,ref.evidence?.span)}>Inspect evidence</button>}
        </p>)}
        {scenario.column_impact.unexamined_view_candidates>0&&<p role="status">
          {scenario.column_impact.unexamined_view_candidates} view candidates not proven.</p>}
        {scenario.object_impact.omitted_dependents>0&&<p role="status">
          {scenario.object_impact.omitted_dependents} downstream objects omitted.</p>}
        {scenario.warnings.map(warning=><p key={warning}>{warning}</p>)}
      </section>}
    </section>
    <section>
      <h3>Health and technical-debt candidates</h3>
      {!health&&<p>Loading project-specific metadata observations…</p>}
      {health&&<>
        <p>{health.total_findings} unverified review candidate(s) ·
          metadata observations, not measured runtime defects.</p>
        {health.findings.length===0&&<p>No catalog signals found. This is not a health certification.</p>}
        {health.findings.map(finding=><article key={finding.id} className="rule">
          <h4>{finding.label} — {finding.kind}</h4>
          <p>{finding.detail}</p>
          <p>{finding.recommendation} {finding.verify_before_action}</p>
          <small>{finding.certainty} · {finding.review_state}</small>
          {finding.review_notes&&<p>{finding.review_notes}</p>}
          <button type="button" onClick={()=>onInspect(finding.object,
            finding.evidence?.span)}>Inspect recorded source</button>
          <button type="button" disabled={!canReview} onClick={()=>{setReviewCandidate(finding.id);
            setReviewState(finding.review_state);setReviewNote(finding.review_notes??'');}}>
            Review modernization candidate
          </button>
        </article>)}
        {health.omitted_findings>0&&<p role="status">
          {health.omitted_findings} health findings omitted.</p>}
      </>}
      {reviewCandidate&&canReview&&<section aria-label="Modernization candidate review">
        <h4>Review modernization candidate</h4>
        <label>Review decision
          <select aria-label="Modernization review decision" value={reviewState}
            onChange={e=>setReviewState(e.target.value)}>
            <option value="confirmed">Confirmed for review</option>
            <option value="rejected">Rejected</option>
            <option value="unreviewed">Reset to unreviewed</option>
          </select>
        </label>
        <label>Review note (optional)
          <textarea aria-label="Modernization reviewer note" maxLength={500}
            value={reviewNote} onChange={e=>setReviewNote(e.target.value)}/>
        </label>
        <button type="button" disabled={loading} onClick={saveReview}>Save modernization review</button>
        <button type="button" onClick={()=>setReviewCandidate('')}>Cancel review</button>
      </section>}
    </section>
    <section>
      <h3>Export evidence-backed assessment</h3>
      <button type="button" disabled={loading} onClick={()=>downloadReport('json')}>
        Download modernization JSON
      </button>
      <button type="button" disabled={loading} onClick={()=>downloadReport('markdown')}>
        Download modernization Markdown
      </button>
      <p>Reports include the selected baseline comparison, latest what-if preview
        and current-project health observations where available. No raw SQL
        definitions or executable migration scripts.</p>
    </section>
  </section>;
}
