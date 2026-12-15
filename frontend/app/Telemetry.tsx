import { Activity, Binary, CheckCheck, Clock3, Layers3, ListTree, PanelRightClose, SlidersHorizontal } from 'lucide-react';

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
export function Telemetry({traces,times,filters,verified,engine,collapse,sample}:{
  traces:Trace[];times:number[];filters:Filters|null;verified:number|null;engine:string;
  collapse:()=>void;sample:boolean;
}) {
 const last=times.at(-1);
 return <aside className="telemetry zone" aria-label="Live telemetry"><div className="zone-title"><Activity size={17}/><h2>Live telemetry</h2><button className="icon-only ml-auto" aria-label="Collapse telemetry" onClick={collapse}><PanelRightClose size={16}/></button></div>
 <div className="meter-section"><div className="micro muted"><Clock3 size={13}/> RESPONSE LATENCY</div>
 <div className="readout">{last===undefined?'—':Math.round(last).toLocaleString('en-IN')} <small>ms</small></div>
 <div className="scope-grid" aria-label="Recent measured response times"><svg viewBox="0 0 240 32" preserveAspectRatio="none" aria-hidden="true"><path d="M0 28H240" stroke="#295456" strokeDasharray="2 4"/>{times.slice(-20).map((ms,i,arr)=>{
 const x=239-(arr.length-1-i)*12;const height=3+ms/Math.max(1,...arr)*23;
 return <g key={i}><path d={`M${x-10} 28h3l2 -${height}l2 ${height}h3`} fill="none" stroke="#00f0ff"/></g>;})}</svg></div>
 </div>
 <section><h3 className="micro"><ListTree size={14}/> Execution trace</h3><ol className="timeline" aria-live="polite">{traces.slice(-12).map(t=><li className={t.state} key={t.id}><i/><div className="trace-top"><time>{t.time}</time><b>{t.state}</b></div><strong>{t.title}</strong><p>{t.detail}</p></li>)}</ol></section>
 <section><h3 className="micro"><SlidersHorizontal size={14}/> Active filters</h3>{filters?<dl className="filter-code">{Object.entries({query:filters.query||'any',mode:filters.work_mode||'any',stipend_min:filters.min_stipend_inr==null?'any':`₹${filters.min_stipend_inr.toLocaleString('en-IN')}`,location:filters.locations?.join(', ')||'any',skills:filters.skills?.join(', ')||'any'}).map(([k,v])=><div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>:<p className="quiet">Awaiting search parameters.</p>}</section>
 <section><h3 className="micro"><Layers3 size={14}/> Retrieval engine</h3><p className="engine"><Binary size={15}/>{engine}</p><div className="verification"><CheckCheck size={17}/><span>{verified===null?'Awaiting verification':`${verified} ${sample?'sample':'verified'} listing IDs`}</span></div></section>
 </aside>;
}
