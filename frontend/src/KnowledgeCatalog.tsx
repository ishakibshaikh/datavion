import {authenticatedFetch} from './auth_client';
import React, {useEffect, useRef, useState} from 'react';
import type {SourceSpan} from './SourceInspector';

type ReviewState = 'unreviewed'|'confirmed'|'rejected';
type Domain = {id:string; namespace:string; origin:string; object_count:number;
  review_state:ReviewState; business_domain:string|null};
type Term = {object_id:string; term:string; kind:string; namespace:string;
  review_state:ReviewState; meaning:string|null};
type Rule = {id:string; object_id:string; type:string; evidence:string;
  review_state:ReviewState; classification:string; source_span:SourceSpan|null; review_notes?:string|null};
type Workflow = {id:string;object_id:string;related_object_id:string;object_name:string;
  related_name:string;relation:string;classification:string;review_state:ReviewState;
  review_notes:string|null;business_process:null;evidence:{span?:SourceSpan;catalog?:string}};
type Knowledge = {
  version:number; project_id:string; domains:Domain[]; glossary_candidates:Term[];
  rule_candidates:Rule[]; workflow_candidates:Workflow[]; omitted:{domains:number; glossary_candidates:number; rule_candidates:number; workflow_candidates:number};
  notice:string;
};
type Editor = {kind:'domain'|'glossary'|'rule'|'workflow'; candidate_id:string; label:string;
  state:ReviewState; meaning:string};

export function KnowledgeCatalog({projectId, onInspect, canReview=true}: {
  projectId:string; onInspect:(id:string,span?:SourceSpan|null)=>void; canReview?:boolean;
}) {
  const [knowledge,setKnowledge] = useState<Knowledge|null>(null);
  const [busy,setBusy] = useState(true);
  const [saving,setSaving] = useState(false);
  const [error,setError] = useState('');
  const [notice,setNotice] = useState('');
  const [editor,setEditor] = useState<Editor|null>(null);
  const [revision,setRevision] = useState(0);
  const activeProject = useRef(projectId);
  activeProject.current = projectId;

  useEffect(() => {
    const controller = new AbortController();
    setKnowledge(null); setError(''); setBusy(true);
    authenticatedFetch('/api/projects/'+encodeURIComponent(projectId)+'/knowledge?limit=100',
      {signal:controller.signal})
      .then(async response => {
        if(!response.ok) throw new Error('Knowledge catalog could not be loaded.');
        return await response.json() as Knowledge;
      })
      .then(value => {if(!controller.signal.aborted && value.project_id===projectId) setKnowledge(value);})
      .catch(() => {if(!controller.signal.aborted) setError('Knowledge catalog could not be loaded.');})
      .finally(() => {if(!controller.signal.aborted) setBusy(false);});
    return () => controller.abort();
  },[projectId,revision]);

  useEffect(() => {
    setEditor(null); setNotice(''); setSaving(false);
  },[projectId]);

  async function submitReview(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if(!editor || saving) return;
    const submittedProject = projectId;
    setSaving(true); setError(''); setNotice('');
    try {
      const response = await authenticatedFetch('/api/projects/'+encodeURIComponent(submittedProject)+'/knowledge/review', {
        method:'PUT',
        headers:{'Content-Type':'application/json'},
        body:JSON.stringify({
          kind:editor.kind,candidate_id:editor.candidate_id,state:editor.state,
          meaning:editor.state==='unreviewed'?null:editor.meaning.trim()||null,
        }),
      });
      if(!response.ok) throw new Error('Could not save this local review.');
      if(activeProject.current===submittedProject) {
        setEditor(null);
        setNotice('Review saved locally. This is not a verified database fact.');
        setRevision(value=>value+1);
      }
    } catch {
      if(activeProject.current===submittedProject) setError('Could not save this local review.');
    } finally {
      if(activeProject.current===submittedProject) setSaving(false);
    }
  }

  if(busy) return <section><p role="status">Loading knowledge catalog…</p></section>;
  if(error && !knowledge) return <section><p role="alert">{error}</p></section>;
  if(!knowledge) return null;

  return <div className="knowledge-catalog">
    <section className="hero">
      <h2>Evidence-backed knowledge catalog</h2>
      <p>{knowledge.notice}</p>
      <p>All terms and rules start as <strong>unreviewed candidates</strong>.
        Review decisions are local annotations, not automatic proof of business meaning.
        A schema namespace is not automatically a confirmed business domain.</p>
    </section>
    {notice && <p role="status">{notice}</p>}
    {error && <p role="alert">{error}</p>}
    <section>
      <h2>Schema namespaces ({knowledge.domains.length})</h2>
      {knowledge.domains.length===0 && <p>No namespace metadata was found.</p>}
      {knowledge.domains.map(domain => <div className="line" key={domain.id}>
        <span><strong>{domain.namespace}</strong> <small>({domain.origin.replaceAll('_',' ')})</small>
          <small> · {domain.review_state}{domain.business_domain ? ' · '+domain.business_domain : ''}</small></span>
        <span>{domain.object_count} objects
          <button type="button" disabled={!canReview} onClick={()=>setEditor({
            kind:'domain',candidate_id:domain.id,label:domain.namespace,
            state:domain.review_state,meaning:domain.business_domain??'',
          })}>Review namespace</button>
        </span>
      </div>)}
      {knowledge.omitted.domains>0 && <p role="status">{knowledge.omitted.domains} more namespaces omitted.</p>}
    </section>
    <section>
      <h2>Glossary candidates ({knowledge.glossary_candidates.length})</h2>
      <p className="muted">These are object names. Business definitions must be supplied by a reviewer.</p>
      {knowledge.glossary_candidates.length===0 && <p>No object names available.</p>}
      {knowledge.glossary_candidates.map(term => <div className="line" key={term.object_id}>
        <span><strong>{term.term}</strong><small> · {term.kind} · {term.review_state}
          {term.meaning ? ' · '+term.meaning : ' · meaning unknown'}</small></span>
        <span><button type="button" onClick={()=>onInspect(term.object_id)}>Inspect definition</button>
          <button type="button" disabled={!canReview} onClick={()=>setEditor({
            kind:'glossary',candidate_id:term.object_id,label:term.term,
            state:term.review_state,meaning:term.meaning??'',
          })}>Review term</button></span>
      </div>)}
      {knowledge.omitted.glossary_candidates>0 && <p role="status">{knowledge.omitted.glossary_candidates} more terms omitted.</p>}
    </section>
    <section>
      <h2>Rule candidates ({knowledge.rule_candidates.length})</h2>
      {knowledge.rule_candidates.length===0 && <p>No stored rule candidates found.</p>}
      {knowledge.rule_candidates.map(rule => <div className="rule" key={rule.id}>
        <small>{rule.type} · {rule.review_state} · {rule.source_span
          ? 'source line '+rule.source_span.start_line : 'exact source offset unavailable'}</small>
        <p>{rule.evidence}</p>
        {rule.review_notes && <p>Reviewer note: {rule.review_notes}</p>}
        <button type="button" onClick={()=>onInspect(rule.object_id,rule.source_span)}>Inspect source object</button>
        <button type="button" disabled={!canReview} onClick={()=>setEditor({
          kind:'rule',candidate_id:rule.id,label:rule.evidence,
          state:rule.review_state,meaning:rule.review_notes??'',
        })}>Review rule</button>
      </div>)}
      {knowledge.omitted.rule_candidates>0 && <p role="status">{knowledge.omitted.rule_candidates} more rule candidates omitted.</p>}
    </section>
    <section>
      <h2>Workflow assumptions ({knowledge.workflow_candidates?.length??0})</h2>
      <p className="muted">Recorded routine references suggest possible process steps only.
        SQL dependencies cannot prove business workflow order or user intent.</p>
      {!knowledge.workflow_candidates?.length &&
        <p>No evidence-backed routine workflow assumptions were identified. Business workflows remain unknown.</p>}
      {knowledge.workflow_candidates?.map(workflow=><div className="rule" key={workflow.id}>
        <strong>{workflow.object_name}</strong> → {workflow.related_name}
        <small>Recorded {workflow.relation} reference · {workflow.review_state} · candidate, not verified process
          {workflow.evidence?.span?.start_line?' · source line '+workflow.evidence.span.start_line:''}</small>
        {workflow.review_notes&&<p>Reviewer note: {workflow.review_notes}</p>}
        <button type="button" onClick={()=>onInspect(workflow.object_id,workflow.evidence?.span)}>Inspect routine definition</button>
        <button type="button" disabled={!canReview} onClick={()=>setEditor({
          kind:'workflow',candidate_id:workflow.id,label:workflow.object_name+' → '+workflow.related_name,
          state:workflow.review_state,meaning:workflow.review_notes??'',
        })}>Review workflow assumption</button>
      </div>)}
      {(knowledge.omitted.workflow_candidates??0)>0 &&
        <p role="status">{knowledge.omitted.workflow_candidates} workflow assumptions omitted.</p>}
    </section>
    {editor && canReview && <section aria-label="Knowledge candidate review">
      <h2>Review candidate</h2>
      <p>{editor.kind}: {editor.label}</p>
      <form onSubmit={event=>void submitReview(event)}>
        <label htmlFor="review-decision">Review decision</label>
        <select id="review-decision" value={editor.state}
          onChange={event=>setEditor({...editor,state:event.target.value as ReviewState})}>
          <option value="unreviewed">Unreviewed (reset)</option>
          <option value="confirmed">Confirmed by local reviewer</option>
          <option value="rejected">Rejected by local reviewer</option>
        </select>
        <label htmlFor="review-meaning">Reviewer note or business meaning (optional)</label>
        <textarea id="review-meaning" maxLength={500} value={editor.meaning}
          onChange={event=>setEditor({...editor,meaning:event.target.value})}/>
        <div className="knowledge-review-actions">
          <button type="submit" disabled={saving}>{saving?'Saving…':'Save review'}</button>
          <button type="button" disabled={saving} onClick={()=>setEditor(null)}>Cancel review</button>
        </div>
      </form>
    </section>}
  </div>;
}
