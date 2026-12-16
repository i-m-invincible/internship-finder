'use client';

import {useState, type FormEvent} from 'react';
import {SearchSummary} from './SearchSummary';
import {Deck} from './deck';
import {usePilot,Rating} from './Pilot';
import {InternshipCard} from './Panels';

export function MatchForm({deck}: {deck: Deck}) {
  const [results,setResults] = useState<Awaited<ReturnType<Deck['match']>> | null>(null);
  const [loading,setLoading] = useState(false);
  const [error,setError] = useState('');
  const state = deck.getSnapshot();
  const pilot=usePilot();
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const value = (key: string) => String(form.get(key) ?? '').trim();
    const terms = (key: string) => value(key).split(',').map(s => s.trim()).filter(Boolean);
    const completed=pilot.begin();
    setLoading(true);
    setError('');
    setResults(null);
    try {
      const response = await deck.match({
        query: value('query') || 'intern OR internship', limit: 10,
        work_mode: value('mode') || null, locations: terms('cities'), skills: terms('skills'),
        min_stipend_inr: value('floor') ? Number(value('floor')) : null,
        criteria: {all_skills: true, branch: value('branch') || null,
          grad_year: value('year') ? Number(value('year')) : null,
          india_only: form.has('india'), exclude_pg: form.has('pg'),
          open_non_cse: form.has('branches'), include_unknown_stipend: form.has('undisclosed')}
      });
      setResults(response);
      if(state.pilot) completed(response.retrieval_mode,response.listings.length);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Search failed.');
    } finally { setLoading(false); }
  }
  const visible = results?.listings.filter(job => !state.dismissed.includes(job.internship_id));
  return <details className="zone academic-form match-form"><summary>Search with filters</summary>
    {state.pilot&&pilot.panel}
    <form onSubmit={submit}><fieldset disabled={loading}>
      <label>Role or keywords<input name="query" maxLength={512} placeholder="Software engineering"/></label>
      <label>Locations, separated by commas<input name="cities" defaultValue={state.locations.join(', ')}/></label>
      <label>Match all skills, separated by commas<input name="skills" placeholder="Python, SQL"/></label>
      <label>Work mode<select name="mode" defaultValue={state.mode ?? ''}><option value="">Any</option>
        {['remote','hybrid','onsite'].map(mode => <option key={mode}>{mode}</option>)}</select></label>
      <label>Minimum monthly stipend (₹)<input name="floor" type="number" min="0" defaultValue={state.stipend || ''}/></label>
      <label>Graduation year<input name="year" type="number" min="1900" max="2100" defaultValue={state.academics.grad_year ?? ''}/></label>
      <label>Engineering branch<input name="branch" defaultValue={state.academics.branch ?? ''}/></label>
      {Object.entries({india:'Accessible from India', pg:'Exclude postgraduate-only roles',
        branches:'Explicitly open to non-CSE branches', undisclosed:'Include undisclosed stipends'}).map(([key,label]) =>
          <label key={key}><input name={key} type="checkbox"/> {label}</label>)}
      <button className="run" type="submit">{loading ? 'Searching…' : 'Find internships'}</button>
    </fieldset></form>
    {error && <p role="alert">{error}</p>}
    {results && <SearchSummary filters={results.filters} mode={results.retrieval_mode}/>}
    {visible && <p role="status">{visible.length ? visible.length+' results. Check employer requirements below.' : 'No matches. Try fewer filters or include undisclosed stipends.'}</p>}
    {results&&visible?.map((job,i) => {
      const position=results.listings.indexOf(job)+1;
      const track=state.pilot&&pilot.round?pilot.tracker(results.retrieval_mode,position):null;
      return <div key={job.internship_id}>
        <InternshipCard structured listing={job} index={i} reasons={[]}
          saved={state.saved.some(item => item.internship_id === job.internship_id)}
          onEvent={async(j,e)=>{await deck.interact(j,e);track?.(e);}}/>
        {track&&<Rating key={pilot.round} track={track}/>}
      </div>;
    })}
  </details>;
}
