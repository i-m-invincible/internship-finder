'use client';

import Link from 'next/link';
import {useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore} from 'react';
import {Bookmark, LayoutGrid, Search, RotateCcw, UserRound, ListFilter, Info, CornerDownLeft, ArrowUpRight, X} from 'lucide-react';
import {SkillContext} from './SkillPanel';
import {Deck} from './deck';
import {ConversationScope} from './ConversationScope';
import {SearchSummary} from './SearchSummary';
import {Simulator} from './Simulator';
import {MatchForm} from './MatchForm';
import {OperatorProfile,InternshipCard} from './Panels';
import {Telemetry} from './Telemetry';
import {Terrain} from './Terrain';

const SAMPLE = process.env.NEXT_PUBLIC_DEMO_ONLY === 'true';
const prompts=[
 SAMPLE ? ['Remote Python','Remote Python internships paying at least INR 20k/month'] : ['Remote FastAPI','Remote FastAPI internships paying at least ₹30k/month'],
 ['AI / ML roles','Find AI or machine learning internships in India, any work mode and any stipend'],
 ['Bengaluru hybrid','Show hybrid software internships in Bengaluru, any stipend'],
];
function Brand(){
 return <div className="brand"><svg aria-hidden="true" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 36"><path fill="#173e36" d="M0 3h10l10 18 10-18h10L22 35h-4z"/><path fill="#b9d77d" d="M14 3h12l-6 11z"/></svg>VectorDeck</div>;
}

function SidePanel({panel, name, children}:{
 panel:React.RefObject<HTMLDialogElement|null>;name:'profile'|'insights';children:React.ReactNode;
}){
 useEffect(()=>{
   const node=panel.current!;
   const media=matchMedia(name==='profile'?'(min-width:1024px)':'(min-width:1280px)');
   function sync(){
     if(node.open)node.close();
     // Static rails must not take keyboard focus on page load.
     if(media.matches)node.setAttribute('open','');
   }
   sync();
   media.addEventListener('change',sync);
   return ()=>media.removeEventListener('change',sync);
 },[panel,name]);
 return <dialog ref={panel} className={name+'-wrap rail'} aria-label={name==='profile'?'Your profile':'Search insights'}>
   <button className="close-rail" aria-label={'Close '+name} onClick={()=>panel.current?.close()}><X size={20}/></button>
   {children}
 </dialog>;
}
export default function Home(){
 const [deck]=useState(()=>new Deck());
 const s=useSyncExternalStore(deck.subscribe,deck.getSnapshot,deck.getSnapshot);
 const [text,setText]=useState(''),[tab,setTab]=useState<'console'|'saved'>('console');
 const profilePanel=useRef<HTMLDialogElement>(null), insights=useRef<HTMLDialogElement>(null);
 useEffect(()=>{void deck.start();},[deck]);
 useEffect(()=>{
   function review(event:Event){
     const field=(event as CustomEvent<string>).detail;
     if(!profilePanel.current?.open)profilePanel.current?.showModal();
     requestAnimationFrame(()=>{
       const form=document.querySelector<HTMLDetailsElement>('.profile-wrap details.academic-form');
       if(!form)return;
       form.open=true;
       const input=field==='skills'?document.querySelector<HTMLElement>('.op-panel [aria-label="Add skill"]'):
         form.querySelector<HTMLElement>('[data-academic="'+CSS.escape(field)+'"]');
       const target=input??form.querySelector('summary');
       target?.focus();
       target?.scrollIntoView({block:'center'});
     });
   }
   window.addEventListener('review-academic-field',review);
   return ()=>window.removeEventListener('review-academic-field',review);
 },[]);
 const send=(value:string)=>{if(!value.trim()||s.busy)return;setTab('console');document.querySelector<HTMLTextAreaElement>('#prompt')?.setCustomValidity('');setText('');void deck.send(value.trim());};
 const latest=useRef<HTMLElement>(null);
 const previousIds=useRef(new Set<string>());
 useLayoutEffect(()=>{
   // A repeated result or a tab change should never replay an entrance.
   const cards=latest.current?.querySelectorAll<HTMLElement>('article[data-listing]');
   const ids=new Set<string>();
   cards?.forEach((card,i)=>{
     const id=card.dataset.listing!;
     ids.add(id);
     if(i<5&&!previousIds.current.has(id)) card.dataset.reveal='true';
   });
   previousIds.current=ids;
 },[s.exchanges]);
 const history=[...s.exchanges].reverse();
 const profile=<OperatorProfile academics={s.academics} locations={s.locations} skills={s.skills} roles={s.roles} stipend={s.stipend} mode={s.mode} saved={s.savedCount} dismissed={s.dismissedCount} busy={s.busy}
 onSave={(...args)=>deck.save(...args)} onParse={t=>deck.parse(t)}/>;
 return <SkillContext.Provider value={s.status==="live"?{deck,revision:JSON.stringify([s.skills,s.academics])}:null}><div className="deck-shell">
 <header className="topbar"><div className="topbar-inner"><Brand/>
   <nav aria-label="Workspace">
     <button aria-current={tab==='console'?'page':undefined} className={tab==='console'?'active':''} onClick={()=>setTab('console')}><LayoutGrid size={16}/> Workspace</button>
     <button aria-current={tab==='saved'?'page':undefined} className={tab==='saved'?'active':''} onClick={()=>setTab('saved')}><Bookmark size={16}/> Shortlist <span className="nav-count">{s.savedCount}</span></button>
   </nav>
   <div className="top-status"><UserRound size={17}/>{s.status==='sample'?'Demo session':s.status==='live'?'Guest session':'Connecting'}</div>
 </div></header>
 <main className="deck-main">
 <header className="masthead"><div>
   <h1>{tab==='saved'?'Your shortlist':'Career workspace'}</h1>
   <p>{tab==='saved'?'Review the internships you saved.':'Find internships by skill, location and stipend.'}</p>
 </div><Terrain/></header>
 {SAMPLE ? <div className="sample-banner"><Info size={17}/><div><strong>Fictional portfolio demo</strong> <span>Sample student and fictional roles. You can’t apply. Changes stay in this tab.</span></div>
   <button type="button" onClick={()=>window.location.reload()}><RotateCcw size={15}/>Reset demo</button></div>
   : <div className="catalogue-note"><Link href="/browse/">Browse verified India internships</Link></div>}
 <div className="mobile-tools">
   <button onClick={()=>profilePanel.current?.showModal()} aria-haspopup="dialog"><UserRound size={16}/>Your profile</button>
   <button onClick={()=>insights.current?.showModal()} aria-haspopup="dialog"><ListFilter size={16}/>Search insights</button>
 </div>
 <div className="zones">
 <SidePanel panel={profilePanel} name="profile">{profile}{s.classic&&<a className="classic" href="/classic/">Student sign-in <ArrowUpRight size={13}/></a>}</SidePanel>
 <div className="middle">
 {tab==='console'&&<section className="console">
   <h2><label htmlFor="prompt">Internship search</label></h2>
   <form onSubmit={e=>{e.preventDefault();send(text);}}>
     <Search size={20}/>
     <textarea rows={2} id="prompt" maxLength={60000} value={text} onChange={e=>{setText(e.target.value);e.target.setCustomValidity(e.target.value.trim()?'':'Describe a role or skill.');}} placeholder="Try a role, skill or city…" required
       onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();if(!text.trim())e.currentTarget.reportValidity();else send(text);}}}/>
     <div className="input-floor"><small><CornerDownLeft size={14}/> Enter to search · Shift + Enter for a new line</small>
       <button className="run" type="submit" disabled={s.busy}>{s.busy?'Working…':'Search'}</button></div>
   </form>
   <div className="quick-prompts"><span>Try</span>{prompts.map(([label,q])=><button key={q} onClick={()=>send(q)} disabled={s.busy}>{label}</button>)}</div>
 </section>}
 {s.status==='live' && tab==='console' && history[0] && <ConversationScope reply={history[0].reply} busy={s.busy} send={send}/>}
 {!SAMPLE&&s.status==='sample'&&<p className="catalogue-note">Fictional sample jobs for practice only.</p>}
 {s.archive&&<p className="catalogue-note">Historical postings from {s.archive}. Availability today is unknown. Use these for practice only.</p>}
 {s.status==='live' && tab==='console' && <MatchForm key={JSON.stringify([s.academics,s.locations,s.stipend,s.mode,s.skills,s.roles])} deck={deck}/>}
 {s.status==='live'&&s.simulator&&tab==='console'&&<Simulator deck={deck}/>}
 {s.error&&<div role="alert" className="alert">{s.error}{deck.canRetry()&&<button onClick={()=>void deck.retry()}>Retry last query</button>}</div>}
 {s.busy&&<div className="skeleton" role="status">{s.activity}</div>}
 {tab==='saved'?<section>
   <div className="result-title"><h2>Shortlist</h2><span>{s.saved.length} saved</span></div>
   {!s.saved.length&&<div className="empty"><Bookmark/>Save an internship to see it here.<button onClick={()=>setTab('console')}>Back to search</button></div>}
   {s.saved.map((job,i)=><InternshipCard key={job.internship_id} listing={job} index={i} saved reasons={[]} onEvent={(a,b)=>deck.interact(a,b)}/>)}</section>:
 history.map((entry,n)=>{
   const jobs=entry.reply.listings.filter(j=>!s.dismissed.includes(j.internship_id));
   const title=entry.reply.plan?.action==='hypothetical'?'Hypothetical assessment':entry.reply.plan?.action==='compare'?'Comparison':'Results';
   const content=<section ref={n===0?latest:undefined} className="result-group">
     <div className="result-title"><h2>{title}</h2><span>{jobs.length}</span></div>
     <p className="user-command">{entry.prompt}</p>
     {n===0&&s.status==='sample'&&s.filters&&<div className="active-filters">
       {[[s.filters.query==='ai'?'AI':s.filters.query,'Any role'],[s.filters.work_mode,'Any work mode'],[s.filters.locations?.[0],'Any location'],
         [s.filters.min_stipend_inr!=null?'₹'+s.filters.min_stipend_inr.toLocaleString('en-IN')+'+':null,'Any stipend']]
         .map(([value,command])=>value&&command?<button key={command} disabled={s.busy} aria-label={'Remove '+value+' filter'} onClick={()=>send(command+' internships')}>{value==="onsite"?"On-site":value}<X size={14}/></button>:null)}
     </div>}
     {entry.search&&<SearchSummary {...entry.search}/>}
     {(!jobs.length||entry.reply.outcome!=='recommendations')&&<div className="empty"><div>{entry.reply.outcome==='recommendations'?'All matches from this turn have been dismissed.':entry.reply.message}{entry.reply.suggestion&&entry.reply.suggestion.message!==entry.reply.message&&<p>{entry.reply.suggestion.message}</p>}</div></div>}
     {jobs.map((job,i)=><InternshipCard key={job.internship_id} listing={job} index={i} reasons={entry.reply.match_reasons?.[job.internship_id]||[]} saved={s.saved.some(j=>j.internship_id===job.internship_id)} onEvent={(a,b)=>deck.interact(a,b)}/>)}
   </section>;
   return n?<details className="history" key={entry.id}><summary>Earlier search · {entry.prompt}</summary>{content}</details>:<div key={entry.id}>{content}</div>;
 })}
 </div>
 <SidePanel panel={insights} name="insights">
   <Telemetry traces={s.traces} times={s.times} filters={s.filters} verified={s.verified} engine={s.engine} sample={s.status==='sample'}/>
 </SidePanel>
 </div></main>
 <footer className="deck-footer"><span>VectorDeck</span><span>{s.status==='sample'?'Fictional catalogue':s.status==='live'?'Connected to internship catalogue':'Connecting'}</span></footer>
 </div></SkillContext.Provider>;
}
