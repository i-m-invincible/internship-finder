import {createContext, useContext, useId, useState} from 'react';
import type {Deck} from './deck';
import type {Condition} from '../src/types';
import {ConditionLine} from './EligibilityInspector';

type Mention = {name:string|null; text:string; id:string};
type Edge = {source:string; target:string; relationship:string; scope:string; foundation:string};
export interface Insights {
  skills:{relationship:string; mention:Mention}[];
  assessment?:{stale:boolean; conditions:{
    state:string; rule:{excerpt:string; level:string}; trace:Condition; skills:Mention[];
  }[]};
}
export interface Relations {
  edges:Edge[]; paths:Edge[][]; nodes:Record<string,{name:string}>; truncated:boolean;
}

export const SkillContext=createContext<{deck:Deck; revision:string}|null>(null);

function Explore({deck,skill}:{deck:Deck;skill:Mention}) {
  const [data,set]=useState<Relations>();
  const [error,fail]=useState(false);
  const [loading,wait]=useState(false);
  if (!skill.name) return <span>Unresolved · {skill.text}</span>;
  const related=data?.edges.filter(e=>e.relationship==='related_to')
    .map(e=>data.nodes[e.source===skill.id?e.target:e.source].name);
  const domains=data?.edges.filter(e=>e.relationship==='used_for').map(e=>data.nodes[e.target].name);
  return <div>
    <button type="button" className="skill-action" aria-expanded={!!data} disabled={loading}
      onClick={async()=>{
        if(data){set(undefined);return;}
        wait(true);fail(false);
        try{set(await deck.related(skill.id));}catch{fail(true);}finally{wait(false);}
      }}>{skill.name} {loading?'…':data?'−':'+'}</button>
    {error&&<p role="alert">Relationships unavailable. Try again.</p>}
    {data&&<div className="skill-links">
      {!!domains?.length&&<p>Used in {domains.join(', ')}</p>}
      {!!related?.length&&<p>Related tools or topics · {related.join(', ')}. These do not count as equivalents.</p>}
      <strong>Suggested foundations</strong>
      {data.paths.map((path,i)=><p key={i}>{[...path.map(e=>data.nodes[e.source].name),skill.name].join(' → ')}
        <small>{path.map(e=>e.scope).join(' · ')}</small></p>)}
      {!data.paths.length&&<p>No study path recorded.</p>}
      <small>Project suggestions only. Employers set their own requirements.{data.truncated?' Showing a limited view.':''}</small>
    </div>}
  </div>;
}

function Panel({deck,listing}:{deck:Deck;listing?:string}) {
  const [data,set]=useState<Insights>();
  const [error,fail]=useState(false);
  const [loading,wait]=useState(false);
  const id=useId();
  const gaps=data?.assessment?.conditions.filter(c=>c.skills.length);
  const terms=[...new Map([...(data?.skills.map(x=>x.mention)??[]),...(gaps?.flatMap(x=>x.skills)??[])]
    .filter(x=>x.name).map(m=>[m.id,m])).values()];
  return <div className="skill-panel">
    <button type="button" className="skill-action" aria-controls={id} aria-expanded={!!data}
      disabled={loading} onClick={async()=>{
        if(data){set(undefined);return;}
        wait(true);fail(false);
        try{set(await deck.insights(listing));}catch{fail(true);}finally{wait(false);}
      }}>{listing?'Check skill gaps':'Review saved skills'} {loading?'…':data?'−':'+'}</button>
    <div id={id} hidden={!data}>
      {data&&<>
        <strong>Saved profile</strong>
        {data.skills.map(({relationship,mention:m},i)=><p key={i}>{m.name??m.text} · {m.name?relationship:'unresolved'}</p>)}
        {!data.skills.length&&<p>No saved skills. Missing information stays unknown.</p>}
        {listing&&(data.assessment?.stale?<p>Employer evidence needs refreshing.</p>:
          gaps?.length?gaps.map((c,i)=><section key={i}>
            <strong>{c.rule.level==='preferred'?'Preferred':c.rule.level==='required'?'Mandatory':'Unclear'} · {c.state}</strong>
            {c.state!=='review'&&<ul><ConditionLine node={c.trace}/></ul>}
            <blockquote>{c.rule.excerpt}</blockquote>
          </section>):<p>No verified skill clauses found.</p>)}
        {!!terms.length&&<><strong>Explore skills</strong>
          {terms.map(m=><Explore key={m.id} deck={deck} skill={m}/>)}</>}
      </>}
    </div>
    {error&&<p role="alert">Skill details unavailable. Refresh the search and try again.</p>}
  </div>;
}

export function SkillPanel({listing}:{listing?:string}) {
  const ctx=useContext(SkillContext);
  return ctx?<Panel key={ctx.revision+listing} listing={listing} deck={ctx.deck}/>:null;
}
