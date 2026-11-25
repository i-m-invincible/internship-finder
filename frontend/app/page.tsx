'use client';

import {useEffect, useState, useSyncExternalStore} from 'react';
import {Activity, ArrowUpRight, Bookmark, ChevronRight, Command, CornerDownLeft, Crosshair, Database, PanelRightOpen, Radio, Send, SlidersHorizontal, SquareTerminal, Terminal, Zap} from 'lucide-react';
import {Deck} from './deck';
import {OperatorProfile,InternshipCard} from './Panels';
import {Telemetry} from './Telemetry';
import {Terrain} from './Terrain';

const prompts=[
 ['Remote FastAPI','Remote FastAPI internships paying at least ₹30k/month'],
 ['AI / ML roles','Find AI or machine learning internships in India, any work mode and any stipend'],
 ['Bengaluru hybrid','Show hybrid software internships in Bengaluru, any stipend'],
];
const pad=(v:number)=>String(v).padStart(2,'0');
function Brand(){
 return <div className="brand"><span className="brand-mark" aria-hidden="true"><i/><i/><i/></span><span>VECTOR<span className="brand-light">DECK</span></span></div>;
}
export default function Home(){
 const [deck]=useState(()=>new Deck());
 const s=useSyncExternalStore(deck.subscribe,deck.getSnapshot,deck.getSnapshot);
 const [text,setText]=useState(''),[tab,setTab]=useState<'console'|'saved'>('console');
 const [drawer,setDrawer]=useState(true),[mobileProfile,setMobileProfile]=useState(false),[mobileTelemetry,setMobileTelemetry]=useState(false);
 useEffect(()=>{void deck.start();},[deck]);
 const send=(value:string)=>{if(!value.trim()||s.busy)return;setTab('console');setText('');void deck.send(value.trim());};
 const history=[...s.exchanges].reverse();
 const profile=<OperatorProfile skills={s.skills} roles={s.roles} stipend={s.stipend} mode={s.mode} saved={s.savedCount} dismissed={s.dismissedCount} busy={s.busy}
 onSave={(...args)=>deck.save(...args)} onParse={t=>deck.parse(t)}/>;
 return <div className="deck-shell">
 <header className="topbar"><div className="topbar-inner"><Brand/><span className="top-separator"/><nav aria-label="Workspace"><button className={tab==='console'?'active':''} onClick={()=>setTab('console')}><SquareTerminal size={15}/> Workspace</button><button className={tab==='saved'?'active':''} onClick={()=>setTab('saved')}><Bookmark size={15}/> Shortlist <span className="nav-count">{pad(s.savedCount)}</span></button></nav><div className="top-status"><span className="status-dot"/>{s.status==='sample'?'Sample session':s.status==='live'?'Session online':'Connecting'}</div><span className="avatar" aria-label="Guest Operator">GO</span></div></header>
 <main className="deck-main"><header className="masthead"><div className="mastcopy"><div className="kicker"><span/> INTERNSHIP INTELLIGENCE</div><h1>Command deck<span>.</span></h1><p>Discover, rank, and track your next internship.</p></div><div className="terrain-box"><Terrain/></div><span className="registration reg-l"/><span className="registration reg-r"/></header>
 <div className="mobile-tools"><button aria-expanded={mobileProfile} onClick={()=>setMobileProfile(!mobileProfile)}><SlidersHorizontal size={15}/>Operator profile</button><button aria-expanded={mobileTelemetry} onClick={()=>{setMobileTelemetry(!mobileTelemetry);setDrawer(true);}}><Activity size={15}/>Telemetry</button></div>
 <div className={'zones '+(!drawer?'folded':'')}><aside className={'profile-wrap '+(mobileProfile?'mobile-open':'')}>{profile}{s.classic&&<a className="classic" href="/classic/">Student sign-in <ArrowUpRight size={13}/></a>}</aside>
 <div className="middle"><section className="zone console"><div className="zone-title"><Terminal size={17}/><h2>Agent console</h2><span className="mini-status"><i/>{s.busy?'BUSY':'READY'}</span>{!drawer&&<button className="icon-only" aria-label="Expand telemetry" onClick={()=>{setDrawer(true);setMobileTelemetry(true);}}><PanelRightOpen size={17}/></button>}</div>
 <div className="console-input"><label htmlFor="prompt" className="prompt-label"><ChevronRight size={15}/> QUERY INPUT</label><form onSubmit={e=>{e.preventDefault();send(text);}}><textarea rows={2} id="prompt" maxLength={60000} value={text} onChange={e=>setText(e.target.value)} placeholder="Describe your ideal internship…" onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();send(text);}}}/><div className="input-floor"><small><CornerDownLeft size={12}/> Enter to send</small><button className="run" type="submit" disabled={s.busy||!text.trim()}><Send size={14}/> Run query</button></div></form>
 <div className="quick-prompts"><Zap size={13}/>{prompts.map(([label,q])=><button key={q} onClick={()=>send(q)} disabled={s.busy}>{label}</button>)}</div></div></section>
 {s.error&&<div role="alert" className="alert">{s.error}<button onClick={()=>void deck.retry()}>Retry last query</button></div>}
 {s.busy&&<div className="skeleton" role="status"><Radio size={15}/>{s.activity}<i/><i/></div>}
 {tab==='saved'?<section><div className="result-title"><Bookmark size={16}/><h2>Shortlist</h2><span>{pad(s.savedCount)} SAVED</span></div>
 {!s.saved.length&&<div className="empty"><Bookmark/>Save an internship to see it here.</div>}
 {s.saved.map((job,i)=><InternshipCard key={job.internship_id} listing={job} index={i} saved reasons={[]} onEvent={(a,b)=>deck.interact(a,b)}/>)}</section>:
 history.map((entry,n)=>{
 const jobs=entry.reply.listings.filter(j=>!s.dismissed.includes(j.internship_id));
 return <section className="result-group" key={entry.id}><div className="result-title"><Crosshair size={17}/><h2>{entry.reply.outcome==='recommendations'?'Matched internships':'Agent response'}</h2><span>{pad(jobs.length)} RESULTS</span></div>
 <div className="user-command"><span>YOU</span>{entry.prompt}</div>
 {(!jobs.length||entry.reply.outcome!=='recommendations')&&<div className="empty"><SquareTerminal size={19}/><div>{entry.reply.outcome==='recommendations'?'All matches from this turn have been dismissed.':entry.reply.message}{entry.reply.suggestion&&entry.reply.suggestion.message!==entry.reply.message&&<p>{entry.reply.suggestion.message}</p>}</div></div>}
 {jobs.map((job,i)=><InternshipCard key={job.internship_id} listing={job} index={i} reasons={entry.reply.match_reasons?.[job.internship_id]||[]} saved={s.saved.some(j=>j.internship_id===job.internship_id)} onEvent={(a,b)=>deck.interact(a,b)}/>)}
 {n<history.length-1&&<hr/>}</section>;})}
 </div>{drawer&&<div className={'telemetry-wrap '+(mobileTelemetry?'mobile-open':'')}><Telemetry traces={s.traces} times={s.times} filters={s.filters} verified={s.verified} engine={s.engine} sample={s.status==='sample'} collapse={()=>{setDrawer(false);setMobileTelemetry(false);}}/></div>}</div>
 </main><footer className="deck-footer"><span><Command size={12}/> VECTORDECK</span><span><Database size={12}/>{s.status==='sample'?'LOCAL SAMPLE CATALOGUE':s.status==='live'?'FASTAPI CONNECTION':'INITIALIZING'}</span></footer>
 </div>;
}
