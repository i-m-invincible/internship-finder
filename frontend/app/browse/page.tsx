'use client';
import Link from 'next/link';
import {useEffect, useState} from 'react';
import type {Listing} from '../../src/types';
import {DiscoveryMeta} from '../../src/DiscoveryMeta';
import '../panels.css';

export default function Browse() {
  if (process.env.NEXT_PUBLIC_DEMO_ONLY === 'true') {
    return <main className="deck-main py-8"><h1>Fictional portfolio demo</h1><p>Current vacancies are unavailable in this preview.</p><Link href="/">Open sample roles</Link></main>;
  }
  return <Catalogue/>;
}

function Catalogue() {
  const [term,setTerm]=useState(''), [city,setCity]=useState(''), [mode,setMode]=useState('');
  const [page,setPage]=useState(0), [query,setQuery]=useState(''), [result,setResult]=useState<Listing[]>([]);
  const [archive,setArchive]=useState<string>();
  const [state,setState]=useState('loading');
  const [health,setHealth]=useState<{fresh:number;configured:number;failed:number}|null>(null);
  useEffect(()=>{
    const controller = new AbortController();
    fetch('/api/config',{signal:controller.signal,cache:'no-store'}).then(r=>r.json()).then(c=>setArchive(c.archive_date)).catch(()=>{});
    fetch('/api/discovery/health',{signal:controller.signal,cache:'no-store'})
      .then(res=>res.ok ? res.json() : null).then(setHealth).catch(()=>{});
    return ()=>controller.abort();
  },[]);
  useEffect(()=>{
    const controller=new AbortController();
    async function load(){
      setState('loading');
      try {
        const res=await fetch('/api/discovery?'+query+'&page='+page,{signal:controller.signal,cache:'no-store'});
        if(!res.ok)throw Error();
        const rows=await res.json();
        if(!controller.signal.aborted){setResult(rows);setState('ready');}
      }catch{if(!controller.signal.aborted)setState('error');}
    }
    void load();return ()=>controller.abort();
  },[page,query]);
  return <main className="deck-main py-8"><Link href="/">← Command deck</Link><header className="masthead"><div className="mastcopy">
    <h1>Internships in India</h1>{archive&&<p>Historical snapshot from {archive}. Current availability is unknown.</p>}<p>Employer postings with an Indian location or explicit India eligibility.</p></div></header>
    <form className="flex flex-wrap items-end gap-4 mb-6" onSubmit={e=>{e.preventDefault();setPage(0);setQuery(new URLSearchParams({q:term,city,mode}).toString());}}>
      <label>Role or employer<input className="block border p-2" value={term} onChange={e=>setTerm(e.target.value)}/></label>
      <label>City<input className="block border p-2" value={city} onChange={e=>setCity(e.target.value)}/></label>
      <label>Work mode<select className="block bg-slate-900 border p-2" value={mode} onChange={e=>setMode(e.target.value)}>
        <option value="">Any mode</option>{['remote','hybrid','onsite'].map(x=><option key={x}>{x}</option>)}</select></label>
      <button className="run">Filter</button></form>
    {state==='loading'?<p role="status">Loading employer listings…</p>:state==='error'?<p role="alert">The live catalogue is unavailable. Try again shortly.</p>:<>
      {health && health.fresh<health.configured && <p role="status" className="mb-4">
        {health.fresh} of {health.configured} employer feeds checked successfully in the last day.
        {health.failed>0 && <> {health.failed} failed their latest check.</>} Coverage may be incomplete.
      </p>}
      {!result.length&&<p>{city||mode||term||page ? 'No matches here. Try another city or any work mode.' : 'No India listings to show yet. Check again after the next employer refresh.'}</p>}
      {result.slice(0,10).map(job=><article className="op-card" key={job.internship_id}><p className="op-company">{job.company}</p><h3>{job.title}</h3>
      <p>{job.original_location || job.location} · {job.work_mode || 'Work mode undisclosed'}</p><DiscoveryMeta job={job}/>
      <p className="op-note">{job.stipend_min_inr==null ? 'Stipend undisclosed' : job.stipend_min_inr===0 && job.stipend_max_inr===0 ? 'Unpaid' : 'Monthly stipend from INR '+job.stipend_min_inr.toLocaleString('en-IN')}</p>
      <div className="op-card-actions"><a href={job.apply_url} target="_blank" rel="noopener noreferrer">Apply on employer site</a></div></article>)}</>}
    <nav aria-label="Catalogue pages" className="flex gap-5 my-6"><button disabled={!page||state==='loading'} onClick={()=>setPage(page-1)}>Previous</button>
      <span>Page {page+1}</span><button disabled={state!=='ready'||result.length<=10} onClick={()=>setPage(page+1)}>Next</button></nav></main>;
}
