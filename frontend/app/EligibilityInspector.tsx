import type { Listing, Condition } from '../src/types';

const labels = {TRUE:'Met', FALSE:'Not met', UNKNOWN:'Needs confirmation'};
const groups: Record<string,string> = {
  ALL_OF:'All of these', ANY_OF:'Any one of these', NOT:'Excluded condition',
};
const fields: Record<string,string> = {
  degree:'Degree', branch:'Branch', grad_year:'Graduation year', study_year:'Year of study',
  enrolled:'Enrolled', skills:'Skill', cgpa:'CGPA', experience_months:'Experience',
  duration_months:'Commitment', other:'Verify with employer'
};
const comparisons: Record<string,string> = {GTE:'at least ', LTE:'at most ', BETWEEN:'between '};
export function ConditionLine({node}:{node:Condition}) {
  const {operator,field,children,value,unit} = node;
  const display = Array.isArray(value) ? value.join(operator==='BETWEEN'?' and ':' or ') : String(value);
  const label = operator==='AT_LEAST_N' ? 'At least '+node.n+' of these' :
    groups[operator] ?? ((fields[field??''] ?? field?.replaceAll('_',' '))+' · '+(comparisons[operator]??'')+display+
      (unit && unit!=='year' && unit!=='ISO date'?' '+unit:''));
  return <li>
    <span className={'verdict '+node.truth}>{labels[node.truth]}</span> {label}
    {children?.length ? <ul>{children.map((child,i)=><ConditionLine key={i} node={child}/>)}</ul> : null}
    {operator==='ANY_OF' && node.truth==='TRUE' && <small>One option is met. The other options are optional.</small>}
  </li>;
}

export function EligibilityInspector({listing}:{listing:Listing}) {
  const trace=listing.eligibility_trace??[];
  const groups = [
    ['Mandatory',trace.filter(t=>t.level==='required' && t.truth!=='UNKNOWN')],
    ['Unresolved',trace.filter(t=>t.level!=='preferred' && t.truth==='UNKNOWN')],
    ['Preferred',trace.filter(t=>t.level==='preferred')],
  ] as const;
  const question=listing.clarifications?.[0];
  const conflict=trace.find(t=>t.level==='required' && t.truth==='FALSE');
  const target=conflict ? listing.requirements?.[conflict.rule_index]?.field : question?.field;
  return <details className="academic-form eligibility-inspector">
    <summary>Employer evidence</summary>
    <small>These checks cover stated requirements only. The employer makes the hiring decision.</small>
    {groups.map(([label,items])=>items.length>0 && <section key={label}>
      <h4>{label}</h4>
      {items.map(t=><div key={t.rule_index}>
        {t.reason ? <p>Needs confirmation · {t.reason}</p> : <ul><ConditionLine node={t}/></ul>}
        <blockquote>{listing.requirements?.[t.rule_index]?.excerpt}</blockquote>
      </div>)}
    </section>)}
    {!trace.length && listing.requirements?.map((r,i)=><blockquote key={i}>{r.excerpt}</blockquote>)}
    {question && <p>{question.question}</p>}
    {target && <button type="button" className="review-field" onClick={()=>
      window.dispatchEvent(new CustomEvent('review-academic-field',{detail:target}))}>
      Review {fields[target]?.toLowerCase()??'profile'} in profile
    </button>}
    {!!listing.match_signals?.length && <section>
      <h4>Why this result appeared</h4>
      {listing.match_signals.map(line=><p key={line}>{line}</p>)}
      <small>Search signals are separate from eligibility. Missing evidence stays unknown.</small>
    </section>}
    <small>Source {listing.requirements?.[0]?.source_id}</small>
  </details>;
}
