import type { Filters, RetrievalMode } from './Telemetry';

export function engineName(mode: RetrievalMode) {
  if (mode === 'semantic') return 'Semantic search';
  if (mode === 'hybrid') return 'Full-text + vector search';
  if (mode === 'lexical_fallback') return 'Full-text fallback · encoder unavailable';
  return 'PostgreSQL full-text search';
}

export function SearchSummary({filters, mode}: {filters: Filters; mode: RetrievalMode}) {
  const c = filters.criteria;
  const values = [
    filters.query === 'intern OR internship' ? 'All roles' : filters.query,
    filters.work_mode,
    filters.locations?.join(' or '),
    filters.skills?.join(c?.all_skills ? ' + ' : ' or '),
    filters.min_stipend_inr != null && `₹${filters.min_stipend_inr.toLocaleString('en-IN')}+ / month`,
    c?.include_unknown_stipend && 'Undisclosed pay included',
    c?.branch?.toUpperCase(), c?.grad_year,
    c?.india_only && 'India', c?.exclude_pg && 'Exclude PG-only',
    c?.open_non_cse && 'Open to non-CSE',
  ].filter(Boolean);
  return <div className="search-summary" aria-label="Search details">
    <strong>{engineName(mode)}</strong>
    <span>{values.join(' · ')}</span>
  </div>;
}
