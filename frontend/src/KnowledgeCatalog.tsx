import React, {useEffect, useState} from 'react';

type Domain = {namespace:string; origin:string; object_count:number; review_state:string; business_domain:null};
type Term = {object_id:string; term:string; kind:string; namespace:string; review_state:string; meaning:null};
type Rule = {id:string; object_id:string; type:string; evidence:string; review_state:string; classification:string; source_span:null};
type Knowledge = {
  version:number; project_id:string; domains:Domain[]; glossary_candidates:Term[];
  rule_candidates:Rule[]; omitted:{domains:number; glossary_candidates:number; rule_candidates:number};
  notice:string;
};

export function KnowledgeCatalog({projectId, onInspect}: {
  projectId:string; onInspect:(id:string)=>void;
}) {
  const [knowledge,setKnowledge] = useState<Knowledge|null>(null);
  const [busy,setBusy] = useState(true);
  const [error,setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    setKnowledge(null); setError(''); setBusy(true);
    fetch('/api/projects/'+encodeURIComponent(projectId)+'/knowledge?limit=100',
      {signal:controller.signal})
      .then(async response => {
        if(!response.ok) throw new Error('Knowledge catalog could not be loaded.');
        return await response.json() as Knowledge;
      })
      .then(value => {if(!controller.signal.aborted && value.project_id===projectId) setKnowledge(value);})
      .catch(() => {if(!controller.signal.aborted) setError('Knowledge catalog could not be loaded.');})
      .finally(() => {if(!controller.signal.aborted) setBusy(false);});
    return () => controller.abort();
  },[projectId]);

  if(busy) return <section><p role="status">Loading knowledge catalog…</p></section>;
  if(error) return <section><p role="alert">{error}</p></section>;
  if(!knowledge) return null;

  return <div className="knowledge-catalog">
    <section className="hero">
      <h2>Evidence-backed knowledge catalog</h2>
      <p>{knowledge.notice}</p>
      <p>All terms and rules below are <strong>unreviewed candidates</strong>.
        A schema namespace is not automatically a confirmed business domain.</p>
    </section>
    <section>
      <h2>Schema namespaces ({knowledge.domains.length})</h2>
      {knowledge.domains.length===0 && <p>No namespace metadata was found.</p>}
      {knowledge.domains.map(domain => <div className="line" key={domain.namespace+domain.origin}>
        <span><strong>{domain.namespace}</strong> <small>({domain.origin.replaceAll('_',' ')})</small></span>
        <span>{domain.object_count} objects · unreviewed</span>
      </div>)}
      {knowledge.omitted.domains>0 && <p role="status">{knowledge.omitted.domains} more namespaces omitted.</p>}
    </section>
    <section>
      <h2>Glossary candidates ({knowledge.glossary_candidates.length})</h2>
      <p className="muted">These are object names, not business definitions. No meanings have been inferred.</p>
      {knowledge.glossary_candidates.length===0 && <p>No object names available.</p>}
      {knowledge.glossary_candidates.map(term => <div className="line" key={term.object_id}>
        <span><strong>{term.term}</strong><small> · {term.kind} · meaning unknown</small></span>
        <button type="button" onClick={()=>onInspect(term.object_id)}>Inspect definition</button>
      </div>)}
      {knowledge.omitted.glossary_candidates>0 && <p role="status">{knowledge.omitted.glossary_candidates} more terms omitted.</p>}
    </section>
    <section>
      <h2>Unreviewed rule candidates ({knowledge.rule_candidates.length})</h2>
      {knowledge.rule_candidates.length===0 && <p>No stored rule candidates found.</p>}
      {knowledge.rule_candidates.map(rule => <div className="rule" key={rule.id}>
        <small>{rule.type} · unreviewed · exact source offset unavailable</small>
        <p>{rule.evidence}</p>
        <button type="button" onClick={()=>onInspect(rule.object_id)}>Inspect source object</button>
      </div>)}
      {knowledge.omitted.rule_candidates>0 && <p role="status">{knowledge.omitted.rule_candidates} more rule candidates omitted.</p>}
    </section>
  </div>;
}
