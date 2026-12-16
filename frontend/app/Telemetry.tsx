export type RetrievalMode = 'hybrid'|'lexical'|'lexical_fallback'|'semantic';
export interface Filters {
  criteria?: {grad_year?:number|null; branch?:string|null; all_skills?:boolean; india_only?:boolean;
    exclude_pg?:boolean; open_non_cse?:boolean; include_unknown_stipend?:boolean}|null;
  query?:string; work_mode?:string|null; locations?:string[]; min_stipend_inr?:number|null; skills?:string[]; limit?:number;
}
export interface Receipt {
  name:string; status:string; call_id:string; filters:Filters|null; retrieval_mode:RetrievalMode|null;
  result_count:number|null; elapsed_ms:number|null;
}
export interface Snapshot {complete:boolean; verified_ids:string[]; calls:Receipt[]}
export interface Trace {id:string; title:string; detail:string; state:'ok'|'pending'|'error'; time:string}
export function Telemetry({traces,times,filters,verified,engine,sample}:{
 traces:Trace[];times:number[];filters:Filters|null;verified:number|null;engine:string;sample:boolean;
}) {
 const last=times.at(-1);
 const active=Object.entries({
   Role:filters?.query, 'Work mode':filters?.work_mode, Location:filters?.locations?.join(', '),
   'Minimum pay':filters?.min_stipend_inr==null?null:'₹'+filters.min_stipend_inr.toLocaleString('en-IN'),
   Skills:filters?.skills?.join(', '),
 }).filter(([,v])=>v);
 const names:Record<string,string>={sample_session:'Demo opened',sample_search:'Search completed',
   sample_preferences:'Preferences saved',sample_parse:'Sample profile parsed',sample_interaction:'Listing activity'};
 return <aside className="telemetry">
   <h2>Search insights</h2>
   <section><h3>Search mode</h3><p>{engine}</p>
     {verified!=null&&<p>{verified} {sample?'sample':'verified'} listing{verified===1?'':'s'} at search time</p>}</section>
   <section><h3>Active filters</h3>{active.length?<dl>{active.map(([k,v])=>
     <div key={k}><dt>{k}</dt><dd>{v==='ai'?'AI':v==='onsite'?'On-site':v}</dd></div>)}</dl>:<p>No active filters</p>}</section>
   <section><h3>Recent activity</h3><ol className="timeline" aria-live="polite">
     {traces.slice(-5).reverse().map(t=><li key={t.id} className={t.state}>
       <strong>{t.state==='ok'?(names[t.title]||t.title.replaceAll('_',' ')):t.state==='error'?'Action failed':'In progress'}</strong>
       <p>{t.detail}</p></li>)}</ol></section>
   <details><summary>Technical details</summary>
     {last!=null&&<p>{sample?'In-tab operation':'Last operation'} · {Math.round(last)} ms</p>}
     {traces.slice(-12).map(t=><p key={t.id}>{t.time} UTC · {t.title} · {t.state}</p>)}
   </details>
 </aside>;
}
