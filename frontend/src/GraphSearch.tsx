import {authenticatedFetch} from './auth_client';
import React, {useEffect, useRef, useState} from 'react';

type SearchHit = {id: string; label: string; kind: string};
type SearchResult = {
  version: number; project_id: string; query: string;
  results: SearchHit[]; omitted_results: number; limit: number;
};

/** Searches persisted object names only, not SQL contents or database rows. */
export function GraphSearch({projectId, onSelect}: {
  projectId: string; onSelect: (id: string) => void;
}) {
  const [query, setQuery] = useState('');
  const [result, setResult] = useState<SearchResult | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const request = useRef<AbortController | null>(null);

  useEffect(() => {
    setQuery('');
    setResult(null);
    setError('');
    setBusy(false);
    return () => request.current?.abort();
  }, [projectId]);

  async function search(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const term = query.trim();
    request.current?.abort();
    setResult(null);
    setError('');
    if (!term) return;

    const pending = new AbortController();
    request.current = pending;
    setBusy(true);
    try {
      const url = '/api/projects/' + encodeURIComponent(projectId) +
        '/graph-search?q=' + encodeURIComponent(term) + '&limit=20';
      const response = await authenticatedFetch(url, {signal: pending.signal});
      if (!response.ok) throw new Error('Could not search project objects.');
      const payload = await response.json() as SearchResult;
      if (!pending.signal.aborted && payload.project_id === projectId) setResult(payload);
    } catch {
      if (!pending.signal.aborted) setError('Could not search project objects.');
    } finally {
      if (!pending.signal.aborted) setBusy(false);
    }
  }

  return <div className="graph-search">
    <form onSubmit={search} role="search" aria-label="Search graph objects">
      <label htmlFor="graph-object-search">Find an object in this project</label>
      <div className="graph-search-controls">
        <input id="graph-object-search" type="search" maxLength={128}
          value={query} placeholder="Search tables, views or other objects"
          onChange={event => {
            request.current?.abort();
            setBusy(false);
            setQuery(event.target.value);
            setResult(null);
            setError('');
          }} />
        <button type="submit" disabled={busy || !query.trim()}>
          {busy ? 'Searching…' : 'Find'}
        </button>
      </div>
    </form>
    {error && <p role="alert">{error}</p>}
    {result && <div aria-label="Graph search results">
      {result.results.length === 0
        ? <p role="status">No matching objects in this project.</p>
        : <ul>{result.results.map(hit => <li key={hit.id}>
          <button type="button" onClick={() => {onSelect(hit.id); setResult(null);}}>
            {hit.kind} {hit.label}
          </button>
        </li>)}</ul>}
      {result.omitted_results > 0 &&
        <p role="status">{result.omitted_results} additional matches omitted. Narrow the search.</p>}
    </div>}
  </div>;
}
