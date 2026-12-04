import React, {useEffect, useState} from 'react';

type SourceSpan = {start_line: number; start_column: number; end_line: number; end_column: number};
type SourceEvidence = {level?: string; span?: SourceSpan};
type GraphNode = {id: string; label: string; kind: string; evidence?: SourceEvidence | null};
type GraphEdge = {id: string; source: string; target: string; type: string;
  evidence: string; source_evidence?: SourceEvidence | SourceEvidence[] | null};
type Graph = {version: number; project_id: string; center: string; nodes: GraphNode[];
  edges: GraphEdge[]; omitted_nodes: number; omitted_edges: number; limit: number};

function sourceLocation(evidence: SourceEvidence | SourceEvidence[] | null | undefined): string | null {
  const candidates = Array.isArray(evidence) ? evidence : evidence ? [evidence] : [];
  const span = candidates.find(item => item && item.span &&
    Number.isSafeInteger(item.span.start_line) && item.span.start_line > 0 &&
    Number.isSafeInteger(item.span.end_line) && item.span.end_line >= item.span.start_line)?.span;
  if (!span) return null;
  return span.start_line === span.end_line
    ? 'Source line ' + span.start_line
    : 'Source lines ' + span.start_line + '–' + span.end_line;
}

export function GraphNeighborhood({projectId, selected, onSelect}: {
  projectId: string; selected: string; onSelect: (id: string) => void;
}) {
  const [graph, setGraph] = useState<Graph | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const request = new AbortController();
    setLoading(true);
    setError('');
    setGraph(null);
    fetch('/api/projects/' + encodeURIComponent(projectId) + '/graph?object=' +
      encodeURIComponent(selected) + '&limit=40', {signal: request.signal})
      .then(async response => {
        if (!response.ok) throw new Error('Could not load this graph neighborhood.');
        return await response.json() as Graph;
      })
      .then(data => { if (!request.signal.aborted) setGraph(data); })
      .catch(() => { if (!request.signal.aborted) setError('Could not load this graph neighborhood.'); })
      .finally(() => { if (!request.signal.aborted) setLoading(false); });
    return () => request.abort();
  }, [projectId, selected]);

  if (loading) return <p role="status">Loading dependency neighborhood…</p>;
  if (error) return <p role="alert">{error}</p>;
  if (!graph || graph.project_id !== projectId || graph.center !== selected) return null;

  const labels = new Map(graph.nodes.map(n => [n.id, n.label]));
  const incoming = graph.edges.filter(e => e.target === selected && e.source !== selected);
  const outgoing = graph.edges.filter(e => e.source === selected && e.target !== selected);
  const self = graph.edges.filter(e => e.source === selected && e.target === selected);

  const link = (edge: GraphEdge, neighbor: string) =>
    <li key={edge.id} className="graph-link">
      <button type="button" onClick={() => onSelect(neighbor)}
        aria-label={'Explore ' + (labels.get(neighbor) ?? neighbor)}>
        {labels.get(neighbor) ?? neighbor}
      </button>
      <small>{edge.type}</small>
      <details><summary>Relationship evidence</summary>
        {edge.evidence && <p>{edge.evidence}</p>}
        {sourceLocation(edge.source_evidence)
          ? <p>{sourceLocation(edge.source_evidence)}</p>
          : <p>Source position is unavailable for this relationship.</p>}
      </details>
    </li>;

  return <div className="graph-neighborhood" aria-label="Dependency graph neighborhood">
    <p className="muted">Graph v{graph.version} · arrows run from the referencing object toward its dependency.
      Use Tab and Enter to explore adjacent objects.</p>
    <div className="graph-grid">
      <div><h3>Depends on this object ({incoming.length})</h3>
        {incoming.length
          ? <ul>{incoming.map(e => link(e, e.source))}</ul>
          : <p className="muted">No incoming dependencies in this view.</p>}</div>
      <div className="graph-center">
        <small>Selected object</small>
        <strong>{labels.get(selected) ?? selected}</strong>
        <small>{graph.nodes.find(n => n.id === selected)?.kind ?? 'object'}</small>
        {sourceLocation(graph.nodes.find(n => n.id === selected)?.evidence)
          ? <p>{sourceLocation(graph.nodes.find(n => n.id === selected)?.evidence)}</p>
          : <p>Source position unavailable.</p>}
      </div>
      <div><h3>This object depends on ({outgoing.length})</h3>
        {outgoing.length
          ? <ul>{outgoing.map(e => link(e, e.target))}</ul>
          : <p className="muted">No outgoing dependencies in this view.</p>}</div>
    </div>
    {self.length > 0 && <p>{self.length} self-referencing relationship(s) are recorded.</p>}
    {(graph.omitted_nodes > 0 || graph.omitted_edges > 0) &&
      <p role="status" className="notice">
        Bounded graph view: {graph.omitted_nodes} neighboring objects and {graph.omitted_edges}
        relationships omitted. Select another object to explore further.
      </p>}
  </div>;
}
