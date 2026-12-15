import {useState} from 'react';
import type {Deck} from './deck';
import type {Listing} from '../src/types';

type Counts={baseline:string[]; scenario:string[]; gained:string[]; lost:string[]; worsened:string[];
  fixed:string[]; improved_gaps:string[]; improved_preferences:string[]; unresolved:string[]; review:string[];
  total:number; gross:number; net:number};
type Effort={low:number;high:number;roadmap:string[];guidance:{source:string;target:string;scope:string}[];sensitivity:Record<string,string>};
type Plan={selected:string[];effort:Effort;counts:Counts};
type Finding={level:string;before:string;after:string;excerpt:string;barriers:string[]};
export type Simulation={result:{as_of:string;kind:string;snapshot:string;counts:Counts;hypothetical:string[];confirmed:string[];
  changes:{id:string;title:string;company:string;baseline:string;hypothetical:string;review?:string;findings:Finding[]}[]};
  effort:Effort;limits:string[];alternatives:Plan[];method:string;proven_optimal:boolean;explanation:string;
  evaluated:number;attempted:number;space:number;options:{unit:string};names:Record<string,string>;
  contributions:{skill:string;joint:string[];alone:string[];needed_for:string[]}[]};

function Findings({data,choose}:{data:Simulation;choose:(ids:string[])=>void}){
  const r=data.result,c=r.counts,names=data.names;
  const list=(ids:string[])=>ids.map(k=>names[k]??k).join(', ')||'None';
  const cost=(e:Effort)=>(e.low===e.high?e.high:e.low+'–'+e.high)+' '+data.options.unit;
  const labels:[string,string[]][]=[['Baseline eligible',c.baseline],['Hypothetically eligible',c.scenario],
    ['Newly eligible',c.gained],['Mandatory gaps improved',c.improved_gaps],['Preferred clauses improved',c.improved_preferences],
    ['Still unresolved',c.unresolved],['Fixed conflicts',c.fixed],['Lost eligibility',c.lost],['Worsened',c.worsened],['Review evidence',c.review]];
  return <div className="sim-result">
    <strong>{r.kind} · {r.as_of} · {c.total} selected opportunities</strong>
    <p>Confirmed skills · {list(r.confirmed)}</p>
    <p>Hypothetical additions · {list(r.hypothetical)} ({cost(data.effort)})</p>
    <p>Newly eligible {c.gross} of {c.total} · Net change {c.net}</p>
    <p>{data.method==='manual'?'Manual evaluation':data.proven_optimal?'Exact within this scope':'Best found · incomplete search'}
      {' · '}{data.attempted} of {data.space} combinations checked, {data.evaluated} evaluated.</p>
    {data.limits.length>0&&<p>Limits · {data.limits.join(', ')}</p>}
    <small>{data.explanation}</small>
    {data.method!=='manual'&&!data.proven_optimal&&<p>Some combinations may work better. Try fewer skills to compare every combination.</p>}
    {labels.map(([label,ids])=><p key={label}>{label} · {ids.length}
      {ids.length>0&&' — '+r.changes.filter(j=>ids.includes(j.id)).map(j=>j.title+' at '+j.company).join(', ')}</p>)}
    {r.changes.map(j=><details key={j.id}>
      <summary>{j.title} · {j.company} · {j.baseline} → {j.hypothetical}</summary>
      {j.review&&<p>{j.review}</p>}
      {!j.review&&!j.findings.length&&<p>No verified requirements available.</p>}
      {j.findings.map((f,i)=><div key={i}><p>{f.level} · {f.before} → {f.after} {f.barriers.join(', ')}</p>
        <blockquote>{f.excerpt}</blockquote></div>)}
    </details>)}
    {data.contributions.map(x=><p key={x.skill}>{names[x.skill]} alone unlocks {x.alone.length}. Needed for {x.needed_for.length} gains in this plan, including {x.joint.length} joint gains.</p>)}
    {data.effort.guidance.length>0&&<details><summary>Suggested foundations</summary>
      <p>Study suggestions only. These do not establish qualifications.</p>
      {data.effort.guidance.map((x,i)=><p key={i}>{names[x.source]} → {names[x.target]} · {x.scope}</p>)}
      <p>Included study order · {list(data.effort.roadmap)}</p>
    </details>}
    {Object.entries(data.effort.sensitivity).map(([b,v])=><p key={b}>Budget {b} {data.options.unit} · {v} under your estimates</p>)}
    {!!data.alternatives.length&&<strong>Other trade-offs among evaluated plans</strong>}
    {data.alternatives.map(p=><button type="button" key={p.selected.join()} onClick={()=>choose(p.selected)}>
      Try {list(p.selected)} · {cost(p.effort)} · {p.counts.gross} new · {p.counts.improved_gaps.length} improved · {p.counts.worsened.length} worsened</button>)}
    <small>Snapshot {r.snapshot.slice(0,12)} · Current openings may close before you finish studying.</small>
  </div>;
}

export function Simulator({deck}:{deck:Deck}){
  const s=deck.getSnapshot();
  const recent=[...s.exchanges].reverse().find(x=>x.reply.plan?.action==='search')?.reply.listings??[];
  const [scope,select]=useState('chat');
  const sources:Record<string,Listing[]>={chat:recent,form:s.matches,saved:s.saved};
  const rows=sources[scope].filter(j=>!s.dismissed.includes(j.internship_id));
  return <details className="zone academic-form simulator">
    <summary>Career simulator · experimental</summary>
    <p>Choose results, then try the skills you might learn. Your saved profile stays unchanged. Results cover selected postings only. They cannot predict hiring or future availability.</p>
    <label>Opportunity scope<select value={scope} onChange={e=>select(e.target.value)}>
      <option value="chat">Latest chat search</option><option value="form">Latest filter search</option><option value="saved">Shortlist</option>
    </select></label>
    {rows.length?<Controls key={JSON.stringify([scope,rows.map(j=>j.internship_id),s.skills,s.academics])} jobs={rows} deck={deck}/>:<p>Choose a scope with visible results or run a search first.</p>}
  </details>;
}

function Controls({jobs,deck}:{jobs:Listing[];deck:Deck}){
  const [vocab,load]=useState<Record<string,string>>({});
  const [chosen,choose]=useState<string[]>([]);
  const [estimate,setEstimate]=useState<Record<string,[string,string]>>({});
  const [foundations,include]=useState(false);
  const [extra,extend]=useState<string[]>([]);
  const [unit,units]=useState('skills');
  const [pending,wait]=useState(false);
  const [problem,fail]=useState('');
  const [answer,set]=useState<Simulation>();
  const [snapshot,pin]=useState<string>();
  const [confirmed,show]=useState<string[]>([]);
  async function start(){
    wait(true);
    try{
      const [names,p]=await Promise.all([deck.vocabulary(),deck.insights()]);
      load(names);show(p.skills.filter(x=>x.relationship==='confirmed').map(x=>x.mention.id));fail('');
    }catch{fail('Could not load saved skills. Try again.');}finally{wait(false);}
  }
  async function run(form:FormData,auto:boolean){
    wait(true);fail('');set(undefined);
    try{
      const budget=String(form.get('budget')??'');
      if(!budget)throw Error('Enter a budget.');
      if(unit!=='skills'&&!chosen.length)throw Error('Choose skills and enter your own effort estimates.');
      const costs:Record<string,{low:number;high:number}>={};
      const targets=new Set(chosen);
      if(foundations&&unit!=='skills'){
        const info=await Promise.all(chosen.map(k=>deck.related(k)));
        info.flatMap(r=>r.paths.flat()).forEach(e=>{if(!confirmed.includes(e.source))targets.add(e.source);});
        extend([...targets].filter(k=>!chosen.includes(k)));
      }
      if(unit!=='skills')for(const k of targets){
        const [lo,hi]=estimate[k]??['',''];
        if(!lo)throw Error('Supply estimates for each included skill and foundation.');
        costs[k]={low:Number(lo),high:Number(hi||lo)};
      }
      const role=String(form.get('role')??'').trim();
      const options={unit,budget:Number(budget),costs,include_foundations:foundations,roles:role?[role]:[],
        objective:form.get('objective'),...(auto?{candidates:chosen}:{additions:chosen}),
        sensitivity:[Math.floor(Number(budget)*.75),Math.min(100000,Math.ceil(Number(budget)*1.25))],
        expected_snapshot:snapshot};
      const result=await deck.simulate({listing_ids:form.getAll('job'),options},auto);
      set(result);pin(result.result.snapshot);
    }catch(e){fail(e instanceof Error?e.message:'Could not evaluate this selection.');}finally{wait(false);}
  }
  return <>
    {!Object.keys(vocab).length?<button type="button" disabled={pending} onClick={start}>Set up scenario</button>:
    <form onChange={()=>{set(undefined);fail('');}} onSubmit={e=>{
      e.preventDefault();
      const auto=(e.nativeEvent as SubmitEvent).submitter?.id==='optimize-plan';
      void run(new FormData(e.currentTarget),auto);
    }}>
      <fieldset disabled={pending}>
      <legend>Choose up to 12 listings</legend>
      {jobs.map((j,i)=><label key={j.internship_id}><input type="checkbox" name="job" value={j.internship_id} defaultChecked={i<12} onChange={()=>pin(undefined)}/>{j.title} · {j.company}</label>)}
      <label>Words in the job title<input name="role" maxLength={100} onChange={()=>pin(undefined)} placeholder="All selected titles"/></label>
      <p>Confirmed · {confirmed.map(k=>vocab[k]).join(', ')||'None'}</p>
      <label>Hypothetical skill<select value="" onChange={e=>{if(e.target.value){choose([...chosen,e.target.value]);extend([]);}}}>
        <option value="">Add a skill</option>
        {Object.entries(vocab).filter(([k])=>!confirmed.includes(k)&&!chosen.includes(k)).sort((a,b)=>a[1].localeCompare(b[1])).map(([k,v])=><option key={k} value={k}>{v}</option>)}
      </select></label>
      <small>Optimization uses the chosen candidates. With no candidates, a skill-count budget uses the skills in the selected requirements.</small>
      <label>Budget unit<select value={unit} onChange={e=>units(e.target.value)}><option value="skills">Additional skills</option><option value="hours">My estimated hours</option><option value="points">Effort points</option></select></label>
      <label>Budget<input type="number" name="budget" min="0" max="100000" required defaultValue="2"/></label>
      <label>Goal<select name="objective"><option value="eligibility">Newly eligible opportunities</option><option value="gaps">Improve mandatory skill gaps</option></select></label>
      <label><input type="checkbox" checked={foundations} onChange={e=>{include(e.target.checked);extend([]);}}/>Count suggested foundations in my budget</label>
      {[...chosen,...extra].map(k=><div key={k}>
        {chosen.includes(k)?<button type="button" onClick={()=>{choose(chosen.filter(v=>v!==k));extend([]);set(undefined);}}>Remove {vocab[k]}</button>:<span>Foundation · {vocab[k]}</span>}
        {unit!=='skills'&&['Lower','Upper'].map((label,i)=><label key={label}>{label} {unit} for {vocab[k]}<input type="number" min={0} max={100000} value={estimate[k]?.[i]??''} placeholder={i?'Same as lower':'Your estimate'} onChange={e=>{
          const pair:[string,string]=[...(estimate[k]??['',''])];pair[i]=e.target.value;setEstimate({...estimate,[k]:pair});
        }}/></label>)}
      </div>)}
      <button type="submit">Evaluate scenario</button>
      <button type="submit" id="optimize-plan">Optimize Skill Combination</button>
      </fieldset>
    </form>}
    {pending&&<p role="status">Checking your selection…</p>}
    {problem&&<p role="alert">{problem}</p>}
    {snapshot&&<button type="button" onClick={()=>{pin(undefined);set(undefined);}}>Allow a refreshed snapshot</button>}
    {answer&&<Findings data={answer} choose={keys=>{choose(keys);extend([]);set(undefined);}}/>}
  </>;
}
