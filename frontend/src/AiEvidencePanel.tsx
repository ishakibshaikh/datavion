import React from 'react';

export type AiAnswer={
  mode:string;answer:string;
  evidence:{id:string;sql:string}[];
  retrieval?:{id:string;score:number;lexical_score:number;vector_score:number;support:string}[];
  claims?:{text:string;citations:{id:string;quote:string}[]}[];
  citations?:{id:string;quote:string}[];
};

export function AiEvidencePanel({answer,label,onInspect}:{
  answer:AiAnswer;
  label:(id:string)=>string;
  onInspect:(id:string)=>void;
}){
  const ids=new Set(answer.evidence.map(item=>item.id));
  // Provider-visible IDs may have credential-like strings redacted.
  // Retrieval IDs are local-only and remain aligned with outbound excerpts.
  const sourceId=(id:string)=>{
    const index=answer.evidence.findIndex(item=>item.id===id);
    return index<0 ? id : answer.retrieval?.[index]?.id??id;
  };
  return <section aria-label="AI evidence and citations">
    <h3>{answer.mode}</h3>
    <p className="answer">{answer.answer}</p>
    <p className="muted">Local candidate ranking uses token matches and offline subword vectors,
      not a neural semantic model. Provider excerpts are checked against redacted schema
      sources; citation validation does not prove business inferences or runtime behavior.</p>
    {(answer.claims?.length??0)>0 && <div>
      <h4>Validated source excerpts ({answer.claims?.length})</h4>
      {answer.claims?.map((claim,i)=><article key={i} className="rule">
        <blockquote>{claim.text}</blockquote>
        <ul>{claim.citations.map((citation,j)=><li key={j}>
          <strong>{label(citation.id)}</strong>
          <button type="button" onClick={()=>onInspect(sourceId(citation.id))}
            disabled={!ids.has(citation.id)}>Inspect cited object</button>
          <small>Validated quote from the outbound evidence set</small>
        </li>)}</ul>
      </article>)}
    </div>}
    {(answer.retrieval?.length??0)>0 && <div>
      <h4>Evidence ranking</h4>
      <p className="muted">Each item has positive exact-token support. Vector similarity
        only changes ranking; it never creates an otherwise unsupported citation.</p>
      <ol>{answer.retrieval?.map(hit=><li key={hit.id}>
        {label(hit.id)} · hybrid {hit.score.toFixed(3)} ·
        lexical {hit.lexical_score.toFixed(3)} · subword {hit.vector_score.toFixed(3)}
      </li>)}</ol>
    </div>}
    {answer.evidence.map(item=><details key={item.id}>
      <summary>{label(item.id)}</summary>
      <button type="button" onClick={()=>onInspect(sourceId(item.id))}>Inspect source object</button>
      <pre>{item.sql}</pre>
    </details>)}
  </section>;
}
