import {authenticatedFetch} from './auth_client';
import React,{useEffect,useState} from 'react';
import type {SourceSpan} from './SourceInspector';

type Proof={level:string;span?:SourceSpan;catalog?:string;attribute?:string;excerpt?:string}|null;
type ObjectLink={id:string;source:string;target:string;type:string;lineage_level:string;excerpt:string;evidence:Proof};
type ColumnLink={source:string;source_column:string;target:string;target_column:string;relation:string;lineage_level:string;evidence:Proof};
type Projection={source:string;output_column:string;target:string;source_column:string;lineage_level:string;relation:string;evidence:Proof};
type Path={id:string;view:string;output_column:string;base_object:string;
  base_column:string;hop_count:number;lineage_level:string;resolution:string;
  steps:{view:string;output_column:string;source:string;source_column:string;
    lineage_level:string;evidence:Proof}[]};
type Lineage={
  version:number;project_id:string;center:string;column_paths:Path[];omitted_column_paths:number;unresolved_path_candidates:number;omitted_source_view_candidates:number;object_dependencies:ObjectLink[];
  column_relationships:ColumnLink[];direct_column_projections:Projection[];omitted_direct_column_projections:number;omitted_object_dependencies:number;
  omitted_column_relationships:number;unresolved_foreign_key_candidates:number;
  dataflow_status:string;notice:string;
};

export function LineageView({projectId,selected,labels,onInspect,onSelect}:{
  projectId:string;selected:string;labels:Record<string,string>;
  onInspect:(id:string,span?:SourceSpan|null)=>void;onSelect:(id:string)=>void;
}){
  const [result,setResult]=useState<Lineage|null>(null);
  const [loading,setLoading]=useState(true);
  const [error,setError]=useState('');
  useEffect(()=>{
    const controller=new AbortController();
    setResult(null);setLoading(true);setError('');
    authenticatedFetch('/api/projects/'+encodeURIComponent(projectId)+'/lineage?object='+
      encodeURIComponent(selected)+'&limit=50',{signal:controller.signal})
      .then(async response=>{
        if(!response.ok)throw new Error('Lineage evidence could not be loaded.');
        return await response.json() as Lineage;
      })
      .then(data=>{
        if(!controller.signal.aborted && data.project_id===projectId && data.center===selected)
          setResult(data);
      })
      .catch(()=>{
        if(!controller.signal.aborted)setError('Lineage evidence could not be loaded.');
      })
      .finally(()=>{if(!controller.signal.aborted)setLoading(false);});
    return ()=>controller.abort();
  },[projectId,selected]);
  if(loading)return <p role="status">Loading lineage evidence…</p>;
  if(error)return <p role="alert">{error}</p>;
  if(!result)return null;
  const display=(id:string)=>labels[id]??id;
  const source=(proof:Proof)=>proof?.span
    ? 'Source line '+(proof.span.start_line??'unknown')
    : proof?.level==='catalog' ? 'Recorded catalog metadata' : 'Exact source unavailable';
  return <div aria-label="Evidence lineage">
    <section className="hero">
      <h2>Evidence-backed lineage — {display(selected)}</h2>
      <p>{result.notice}</p>
      <p><strong>{result.dataflow_status==='direct_projection_only'
        ? 'Column lineage: verified supported projections/dependencies only.'
        : 'Column dataflow: not derived.'}</strong> Do not interpret foreign-key references as transformations.</p>
    </section>
    <section><h2>Recorded object dependencies ({result.object_dependencies.length})</h2>
      {result.object_dependencies.length===0 && <p>No resolved object dependencies for this object.</p>}
      {result.object_dependencies.map(edge=><div className="lineage-entry" key={edge.id}>
        <p><strong>{display(edge.source)}</strong> → {display(edge.target)} · {edge.type}</p>
        <small>{source(edge.evidence)} · object dependency, not confirmed dataflow</small>
        {edge.excerpt && <p className="muted">{edge.excerpt}</p>}
        <button type="button" onClick={()=>onSelect(edge.source)}>Explore source object</button>
        <button type="button" onClick={()=>onInspect(edge.source,edge.evidence?.span)}>Inspect source definition</button>
      </div>)}
      {result.omitted_object_dependencies>0 &&
        <p role="status">{result.omitted_object_dependencies} object relationships omitted.</p>}
    </section>
    <section><h2>Verified view column dependencies ({result.direct_column_projections?.length??0})</h2>
      {!result.direct_column_projections?.length &&
        <p>No verified view column dependencies for this object. Unsupported transformations remain unknown.</p>}
      {result.direct_column_projections?.map((item,index)=><div className="lineage-entry"
        key={item.source+item.output_column+item.target+item.source_column+index}>
        <p><strong>{display(item.source)}.{item.output_column}</strong> ←
          {' '}{display(item.target)}.{item.source_column}</p>
        <small>{item.lineage_level.replaceAll("_"," ")} · {source(item.evidence)}</small>
        <button type="button" onClick={()=>onInspect(item.source,item.evidence?.span)}>Inspect view definition</button>
      </div>)}
      {result.omitted_direct_column_projections>0 &&
        <p role="status">{result.omitted_direct_column_projections} direct projections omitted.</p>}
      {result.omitted_source_view_candidates>0 &&
        <p role="status">{result.omitted_source_view_candidates} connected view candidates not parsed because of the bounded analysis budget. This result is incomplete.</p>}
    </section>
    <section>
      <h2>Verified column ancestry paths ({result.column_paths?.length??0})</h2>
      {!result.column_paths?.length && <p>No independently proven multi-hop column ancestry for this object.</p>}
      {result.column_paths?.map(path=><details key={path.id}>
        <summary>{display(path.view)}.{path.output_column} ←
          {' '}{display(path.base_object)}.{path.base_column} · {path.hop_count} hop(s)</summary>
        <p>Resolution: {path.resolution}; each recorded hop has its own source evidence.</p>
        <ol>{path.steps.map((step,index)=><li key={path.id+index}>
          {display(step.view)}.{step.output_column} ← {display(step.source)}.{step.source_column}
          {' '}({step.lineage_level.replaceAll('_',' ')}, {source(step.evidence)})
          <button type="button" onClick={()=>onInspect(step.view,step.evidence?.span)}>Inspect step definition</button>
        </li>)}</ol>
      </details>)}
      {result.omitted_column_paths>0&&<p role="status">{result.omitted_column_paths} verified paths omitted.</p>}
      {result.unresolved_path_candidates>0&&
        <p role="status">{result.unresolved_path_candidates} ancestry candidates could not be verified.</p>}
    </section>
    <section><h2>Foreign-key column relationships ({result.column_relationships.length})</h2>
      {result.column_relationships.length===0 &&
        <p>No evidence-backed foreign-key column pairs for this object.</p>}
      {result.column_relationships.map((edge,index)=><div className="lineage-entry"
        key={edge.source+edge.source_column+edge.target+edge.target_column+index}>
        <p><strong>{display(edge.source)}.{edge.source_column}</strong> →
          {' '}{display(edge.target)}.{edge.target_column}</p>
        <small>Foreign-key reference, not dataflow · {source(edge.evidence)}</small>
        <button type="button" onClick={()=>onInspect(edge.source,edge.evidence?.span)}>Inspect constraint owner</button>
      </div>)}
      {result.omitted_column_relationships>0 &&
        <p role="status">{result.omitted_column_relationships} column relationships omitted.</p>}
      {result.unresolved_foreign_key_candidates>0 &&
        <p role="status">{result.unresolved_foreign_key_candidates} FK candidates could not be proven and are omitted.</p>}
    </section>
  </div>;
}
