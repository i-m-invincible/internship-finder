import {useRef,useState} from 'react';
import type {RetrievalMode} from './Telemetry';
import type {EventType} from '../src/types';

type Signal=EventType|'impression'|'relevant'|'irrelevant'|'misleading'|'unclear';
type Bucket={mode:RetrievalMode; position:number; signal:Signal; count:number};

export function usePilot(){
  const [active,enable]=useState(false);
  const [buckets,setBuckets]=useState<Bucket[]>([]);
  const generation=useRef(0);
  const [round,start]=useState(0);
  function toggle(next:boolean){
    generation.current++;
    enable(next);
    setBuckets([]);
    start(0);
  }
  function record(ticket:number,mode:RetrievalMode,positions:number[],signal:Signal){
    if(!active || ticket!==generation.current)return;
    setBuckets(old=>{
      const copy=old.map(b=>({...b}));
      for(const position of positions){
        const bucket=copy.find(b=>b.mode===mode&&b.position===position&&b.signal===signal);
        if(bucket)bucket.count++;
        else copy.push({mode,position,signal,count:1});
      }
      return copy;
    });
  }
  function begin(){
    const ticket=generation.current;
    return (mode:RetrievalMode,count:number)=>{
      if(!active||ticket!==generation.current)return;
      start(n=>n+1);
      record(ticket,mode,Array.from({length:count},(_,i)=>i+1),'impression');
    };
  }
  function tracker(mode:RetrievalMode,position:number){
    const ticket=generation.current;
    return (signal:Signal)=>record(ticket,mode,[position],signal);
  }
  const panel=<details className="pilot">
    <summary>Optional feedback for adult pilot participants</summary>
    <p>Use a sample profile. This counts new filter results, clicks, saves, dismissals and your ratings by rank and search method in this tab. No names, searches or resumes enter these counts. Nothing is sent automatically. Normal app actions still work as usual.</p>
    <label><input type="checkbox" checked={active} onChange={e=>toggle(e.target.checked)}/> I am 18 or older and agree to count these actions until I leave or withdraw.</label>
    {active&&<>
      <p role="status">{buckets.reduce((n,b)=>n+b.count,0)} actions counted locally. Run a new filter search to rate results.</p>
      <button type="button" onClick={()=>toggle(false)}>Withdraw and erase counts</button>
      {buckets.length>0&&<a download="pilot-counts.json" href={'data:application/json;charset=utf-8,'+encodeURIComponent(JSON.stringify({version:'pilot-v1',scope:'filter results',buckets}))}>Download my anonymous counts</a>}
      <p>Delete any downloaded copies separately. Share only if you choose.</p>
    </>}
  </details>;
  return {panel,begin,tracker,round};
}

export function Rating({track}:{track:(s:Signal)=>void}){
  const [done,setDone]=useState(false);
  return done?<p role="status">Rating counted in this tab.</p>:<fieldset className="pilot">
    <legend>Does this role match your search?</legend>
    {(['relevant','irrelevant','misleading','unclear'] as const).map((signal,i)=>
      <button type="button" key={signal} onClick={()=>{track(signal);setDone(true);}}>
        {['Relevant','Off topic','Misleading match','Explanation unclear'][i]}
      </button>)}
  </fieldset>;
}
