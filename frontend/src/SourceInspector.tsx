import React from 'react';

export type SourceSpan = {
  document_id: string; start_offset: number; end_offset: number;
  start_line: number; start_column: number;
};
export type SourceEvidence = {span?: SourceSpan} | null;

export type InspectableObject = {
  id: string; sql: string; evidence?: SourceEvidence;
};

/** Only highlight a real span contained in the selected object's retained SQL.
 * Offsets count Unicode code points, not UTF-16 code units.
 */
export function sourceSlice(object: InspectableObject, target?: SourceSpan | null) {
  const objectSpan = object.evidence?.span;
  if (!objectSpan || !target ||
      !objectSpan.document_id || target.document_id !== objectSpan.document_id ||
      target.start_offset < objectSpan.start_offset ||
      target.end_offset > objectSpan.end_offset ||
      target.end_offset <= target.start_offset) return null;

  const scalars = Array.from(object.sql);
  if (scalars.length !== objectSpan.end_offset - objectSpan.start_offset) return null;
  const start = target.start_offset - objectSpan.start_offset;
  const end = target.end_offset - objectSpan.start_offset;
  if (start < 0 || end > scalars.length) return null;
  return {
    before: scalars.slice(0, start).join(''),
    match: scalars.slice(start, end).join(''),
    after: scalars.slice(end).join(''),
  };
}

export function SourceInspector({object, target}: {
  object: InspectableObject; target?: SourceSpan | null;
}) {
  const text = sourceSlice(object, target);
  const definition = object.evidence?.span;
  return <div className="source-inspector">
    {definition
      ? <p className="muted">Retained definition starts at line {definition.start_line},
          column {definition.start_column} of the imported SQL document.
          Only this object's statement is stored, not the full file.</p>
      : <p className="muted">Legacy or catalog metadata: exact SQL-file source positions
          are unavailable. The stored definition is displayed without a claimed match.</p>}
    {target && !text && <p role="status">The referenced source range is unavailable
      in this retained definition; no source text has been highlighted.</p>}
    {text
      ? <pre aria-label="Source definition">{text.before}<mark>{text.match}</mark>{text.after}</pre>
      : <pre aria-label="Source definition">{object.sql}</pre>}
  </div>;
}
