import {getSaved, readConfig, recordEvent, request, sendTurn, startBrowserSession} from '../src/api';
import {emptyFilters, examplePrompt, guestTurn, type DemoFilters} from '../src/demo';
import type {Academics,EventType, Exchange, Listing, Profile, TurnRequest, WorkMode} from '../src/types';
import {engineName} from './SearchSummary';
import type {Filters, RetrievalMode, Snapshot, Trace} from './Telemetry';

const defaults = {academics:{} as Academics,locations:[] as string[],skills:['Python','FastAPI','PostgreSQL'],roles:['backend'],stipend:0,mode:null as WorkMode|null};
const STATIC_DEMO = process.env.NEXT_PUBLIC_DEMO_ONLY === 'true';
type Operator = {academics:Academics;preferred_locations:string[];skills:string[];target_roles:string[];min_stipend_inr:number|null;work_mode:WorkMode|null;saved_count:number;dismissed_count:number};
type Status = 'connecting'|'live'|'sample';
interface State {
 simulator:boolean;pilot:boolean;archive?:string;matches:Listing[];
 status: Status; busy:boolean; activity:string; error:string; classic:boolean;
 academics:Academics; locations:string[]; skills:string[]; roles:string[]; stipend:number; mode:WorkMode|null;
 saved:Listing[]; savedCount:number; dismissed:string[]; dismissedCount:number;
 exchanges:(Exchange & {search?: {filters:Filters; mode:RetrievalMode}})[]; traces:Trace[]; times:number[]; filters:Filters|null; engine:string; verified:number|null;
}
const initial:State={simulator:false,pilot:false,matches:[],...defaults,status:'connecting',busy:true,activity:'Opening guest session',error:'',classic:false,
 saved:[],savedCount:0,dismissed:[],dismissedCount:0,exchanges:[],traces:[],times:[],filters:null,engine:'Standby',verified:null};

import type {Insights,Relations} from './SkillPanel';

import type {Simulation} from './Simulator';

export class Deck {
 vocabulary(){return request<Record<string,string>>('/api/portfolio/skills',{},this.token);}
 simulate(payload:unknown,automatic:boolean){
   return request<Simulation>('/api/portfolio/'+(automatic?'optimize':'evaluate'),{method:'POST',body:JSON.stringify(payload)},this.token);
 }
 insights(listing?:string){
   return request<Insights>('/api/skills/insights'+(listing?'?listing_id='+encodeURIComponent(listing):''),{},this.token);
 }
 related(term:string){
   return request<Relations>('/api/skills/lookup',{method:'POST',body:JSON.stringify({term})},this.token);
 }
 private state:State=initial;
 private listeners=new Set<()=>void>();
 private started=false;
 private token?:string;
 private conversation?:string;
 private retryable?:TurnRequest;
 private demoFilters:DemoFilters=emptyFilters;
 private pendingEvents=new Set<string>();
 getSnapshot=()=>this.state;
 subscribe=(fn:()=>void)=>{this.listeners.add(fn);return ()=>{this.listeners.delete(fn);};};
 private set(value:Partial<State>) {this.state={...this.state,...value};this.listeners.forEach(fn=>fn());}
 private log(id:string,title:string,detail:string,state:Trace['state']='ok'){
   const traces=[...this.state.traces];const i=traces.findIndex(x=>x.id===id);
   const row={id,title,detail,state,time:traces[i]?.time||new Date().toISOString().slice(11,19)};
   if(i<0)traces.push(row);else traces[i]=row;
   this.set({traces:traces.slice(-60)});
 }
 private timed(start:number){this.set({times:[...this.state.times.slice(-19),performance.now()-start]});}
 private error(problem:unknown){this.set({error:problem instanceof Error?problem.message:'The request could not complete.'});}
 private async loadOperator(){
   const [p,s]=await Promise.all([request<Operator>('/api/operator',{},this.token),getSaved(this.token)]);
   this.set({academics:p.academics,locations:p.preferred_locations,skills:p.skills,roles:p.target_roles,stipend:p.min_stipend_inr??0,mode:p.work_mode,savedCount:p.saved_count,dismissedCount:p.dismissed_count,saved:s.listings});
 }
 async start(){
   if(this.started)return;this.started=true;
   try{
     if(STATIC_DEMO)throw new Error('Offline');
     const cfg=await readConfig(); this.set({simulator:!!cfg.simulator,pilot:!!cfg.pilot,archive:cfg.archive_date});
     if(cfg.browser_sessions){await startBrowserSession();}
     else if(cfg.auth){
       this.set({classic:true});
       const {createClient}=await import('@supabase/supabase-js');
       const client=createClient(cfg.auth.url,cfg.auth.publishable_key);
       const {data}=await client.auth.getSession();
       const session=data.session??(await client.auth.signInAnonymously()).data.session;
       if(!session)throw new Error('Guest API session unavailable');
       this.token=session.access_token;
       client.auth.onAuthStateChange((_,s)=>{this.token=s?.access_token;});
     }else throw new Error('Offline');
     await this.loadOperator();
     this.set({status:'live',busy:false,engine:'Awaiting search'});
     this.log('session','guest_session','Authenticated operator connected.');
   }catch{
     this.set({status:'sample',academics:STATIC_DEMO?{degree:'B.Tech',branch:'Computer Science',grad_year:2027}:{},busy:false,engine:'Local sample catalogue'});
     this.log('session','sample_session',STATIC_DEMO?'Fictional roles in this tab.':'Browser preview · FastAPI disconnected.');
   }
   await this.send(examplePrompt);
 }
 private async turn(body:TurnRequest){
   const url='/api/turns/'+body.turn_id+'/telemetry'+(body.conversation_id?'?conversation_id='+body.conversation_id:'');
   let finished=false;
   let timer:ReturnType<typeof setTimeout>|undefined;
   let search: {filters:Filters; mode:RetrievalMode} | undefined;
   const apply=(snap:Snapshot)=>{
     for(const call of snap.calls){
       this.log(body.turn_id+call.call_id,call.name,
         [call.result_count!=null?`${call.result_count} candidates`:'Tool receipt',call.elapsed_ms!=null?`${call.elapsed_ms} ms`:null].filter(Boolean).join(' · '),
         call.status==='ok'?'ok':call.status==='pending'?'pending':'error');
       if(call.filters)this.set({filters:call.filters});
       if(call.retrieval_mode && call.filters){
         search={filters:call.filters,mode:call.retrieval_mode};
         this.set({engine:engineName(call.retrieval_mode)});
       }
     }
     if(snap.complete)this.set({verified:snap.verified_ids.length});
   };
   const poll=async()=>{
     try{const snap=await request<Snapshot>(url,{},this.token);if(!finished)apply(snap);}catch{/* The final read retries once the turn commits. */}
     if(!finished)timer=setTimeout(()=>void poll(),450);
   };
   timer=setTimeout(()=>void poll(),180);
   try {
     const reply=await sendTurn(this.token,body);
     finished=true;
     try{apply(await request<Snapshot>(url,{},this.token));}
     catch{this.log(body.turn_id+'trace','turn_telemetry','Trace could not be loaded.','error');}
     return {reply,search};
   }finally{finished=true;clearTimeout(timer);}
 }
 async send(message:string){
   if(this.state.busy||!message.trim())return;
   const body=this.retryable?.message===message?this.retryable:{message,turn_id:crypto.randomUUID(),conversation_id:this.conversation,expected_revision:this.state.exchanges.at(-1)?.reply.plan?.state.revision};
   this.retryable=body;this.set({busy:true,activity:'Executing search',error:'',verified:null});
   const start=performance.now();
   try{
     let reply, search;
     if(this.state.status==='sample'){
       const result=guestTurn(body,this.demoFilters,this.state.dismissed,{skills:this.state.skills,target_roles:this.state.roles,grad_year:null});
       reply=result.reply;this.demoFilters=result.filters;
       this.set({filters:{query:result.filters.role??undefined,locations:result.filters.city?[result.filters.city]:[],work_mode:result.filters.mode,min_stipend_inr:result.filters.floor},verified:reply.internship_ids.length});
       this.log(body.turn_id,'sample_search',`${reply.listings.length} local catalogue results.`);
     }else{({reply,search}=await this.turn(body));}
     this.timed(start);this.conversation=reply.conversation_id;this.retryable=undefined;
     if(reply.plan?.action==='dismiss')this.set({dismissed:[...this.state.dismissed,...reply.plan.targets]});
     this.set({exchanges:[...this.state.exchanges,{id:body.turn_id,prompt:message.startsWith('remove item ')?'Remove search filter':message,reply,search}]});
     if(reply.outcome==='feedback_recorded')await this.loadOperator();
   }catch(e){this.error(e);}finally{this.set({busy:false,activity:''});}
 }
 canRetry=()=>!!this.retryable;
 retry=()=>this.retryable&&this.send(this.retryable.message);
 async save(skills:string[],roles:string[],stipend:number,mode:WorkMode|null,academics:Academics,locations:string[]){
   if(this.state.busy)throw Error('Wait for the current request.');
   this.set({busy:true,activity:'Saving preferences',error:''});const start=performance.now();
   try{
     if(this.state.status==='live'){
       await request('/api/operator',{method:'PUT',body:JSON.stringify({academics,skills,target_roles:roles,
         min_stipend_inr:stipend||null,work_mode:mode,preferred_locations:locations})},this.token);
       this.log(crypto.randomUUID(),'confirmed_profile','Confirmed profile updated.');
       this.conversation=undefined;
       this.set({matches:[],exchanges:[],filters:null,verified:null,engine:'Awaiting search'});
       this.retryable=undefined;
       await this.loadOperator();
     }else{
       this.demoFilters={...this.demoFilters,mode,floor:stipend||null};
       this.log(crypto.randomUUID(),'sample_preferences','Local profile updated.');
       this.set({skills,roles,stipend,mode,academics,locations});
     }
     this.timed(start);
   }finally{this.set({busy:false,activity:''});}
 }
 async parse(text:string):Promise<Profile>{
   if(this.state.busy)throw Error('Wait for the current request.');
   this.set({busy:true,activity:'Parsing resume',error:''});const start=performance.now(),id=crypto.randomUUID();
   const name=this.state.status==='sample'?'sample_parse':'parse_resume_profile';
   this.log(id,name,'Extracting skills and target roles.','pending');
   try{
     const p=this.state.status==='sample'?guestTurn({message:'Parse resume',resume_text:text,turn_id:id},emptyFilters,[],null).reply.profile!:
       await request<Profile>('/api/operator/resume-draft',{method:'POST',body:JSON.stringify({resume_text:text})},this.token);
     this.log(id,name,`${p.skills.length} skills extracted.`);this.timed(start);return p;
   }catch(e){this.log(id,name,'Resume parsing failed.','error');throw e;}
   finally{this.set({busy:false,activity:''});}
 }
 async match(filters: Filters){
   const result=await request<{listings: Listing[]; filters: Filters; retrieval_mode: RetrievalMode}>('/api/internships/match',{method:'POST',body:JSON.stringify(filters)},this.token);
   this.set({matches:result.listings,filters:result.filters,engine:engineName(result.retrieval_mode),verified:result.listings.length});
   return result;
 }
 async interact(job:Listing,event:EventType){
   const id=job.internship_id;
   if(this.pendingEvents.has(id)||(event==='save'&&this.state.saved.some(x=>x.internship_id===id))||this.state.dismissed.includes(id))return;
   this.pendingEvents.add(id);
   try{
     if(this.state.status==='live')await recordEvent(this.token,id,event);
     if(event==='save')this.set({saved:[job,...this.state.saved],savedCount:this.state.savedCount+1});
     if(event==='dismiss'){
       const saved=this.state.saved.filter(x=>x.internship_id!==id);
       this.set({saved,savedCount:this.state.savedCount-(this.state.saved.length-saved.length),dismissed:[...this.state.dismissed,id],dismissedCount:this.state.dismissedCount+1});
     }
     this.log(crypto.randomUUID(),this.state.status==='sample'?'sample_interaction':'record_interaction',event+' · '+job.company);
     if(this.state.status==='live'&&event!=='click')await this.loadOperator();
   }catch(e){this.error(e);}finally{this.pendingEvents.delete(id);}
 }
}
