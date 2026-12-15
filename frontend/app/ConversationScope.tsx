import type {TurnReply} from '../src/types';

const labels:Record<string,string>={
  query:'Role',locations:'City',skills:'Skill',work_mode:'Mode',employer:'Employer',
  duration_months:'Months',grad_year:'Batch',min_stipend_inr:'Min INR/month',maximum_inr:'Max INR/month',
  india_only:'India',include_unknown_stipend:'Include unknown stipend',exclude_pg:'Exclude postgraduate',
  open_non_cse:'Open to non-CSE',branch:'Branch',preferences:'Prefer',exclusions:'Exclude',
};
export function ConversationScope({reply,busy,send}:{reply:TurnReply,busy:boolean,send:(s:string)=>void}) {
  const plan=reply.plan;
  if(!plan)return null;
  const {hard,scope,mode,pending}=plan.state;
  const values={...hard,...hard?.criteria,...scope};
  const parts=Object.entries(values).flatMap(([field,value])=>{
    if(!labels[field]||value==null||value===false||value==='intern OR internship')return [];
    return (Array.isArray(value)?value:[value]).map((part,i)=>{
      const text=part===true?labels[field]:labels[field]+' '+String(part).replaceAll('"','');
      const command=Array.isArray(value)?'remove item '+field+' '+i:'remove filter '+field;
      return <button type="button" key={field+i} data-field={field} disabled={busy}
        aria-label={'Remove '+text} onClick={()=>send(command)}>{text} <span aria-hidden>×</span></button>;
    });
  });
  const modeName=mode==='semantic'?'Semantic search':mode==='lexical_fallback'?'Full-text fallback (encoder unavailable)':mode==='lexical'?'PostgreSQL full-text search':mode==='hybrid'?'Hybrid search':'';
  const changes=plan.operations.filter(op=>op.field!=='all_skills').map(op=>op.operation.toLowerCase().replaceAll('_',' ')+' '+(labels[op.field]??op.field).toLowerCase());
  return <section className="conversation-scope" aria-label="Current chat search">
    <header><strong>Chat search</strong><small>{modeName}</small>
      <button type="button" disabled={busy} onClick={()=>send('Clear my search')}>Reset search</button></header>
    {parts.length>0&&<div className="scope-chips">{parts}</div>}
    <div role="status">
      {changes.length>0&&<p>Changes · {changes.join(', ')}</p>}
      {plan.assumption&&<p>{plan.assumption}</p>}
      {!pending && plan.reason && plan.reason!=='Using your search filters.'&&<p>{plan.reason}</p>}
      {pending&&<p>{pending.question}</p>}
    </div>
    {pending&&<div className="scope-chips">
      {(['relax','save','dismiss'].includes(pending.kind)?['Yes','No']:pending.options).map((s,i)=>
        <button type="button" disabled={busy} key={i} onClick={()=>send(s)}>{s}</button>)}
    </div>}
    {!pending && plan.state.displayed.length>0&&<div className="scope-chips">
      <button type="button" disabled={busy} onClick={()=>send('Am I eligible for the first one?')}>Check first match</button>
      {plan.state.displayed.length>1&&<button type="button" disabled={busy} onClick={()=>send('Compare the first and second ones')}>Compare first two</button>}
    </div>}
  </section>;
}
