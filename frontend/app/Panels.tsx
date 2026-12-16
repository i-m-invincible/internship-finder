'use client';

import {SkillPanel} from './SkillPanel';
import {EligibilityInspector} from './EligibilityInspector';
import {DiscoveryMeta} from '../src/DiscoveryMeta';
import { useEffect, useId, useRef, useState, type CSSProperties } from 'react';
import {
  Bookmark, Check, CircleSlash, ExternalLink, FileScan, CircleHelp, CircleCheck, TriangleAlert,
  Banknote, MapPin, Plus, GraduationCap, BriefcaseBusiness, SlidersHorizontal, Upload, X,
} from 'lucide-react';
import { sampleResume } from '../src/demo';
import { readResume } from '../src/upload';
import type { Academics, EventType, Listing, Profile, WorkMode } from '../src/types';
import './panels.css';

const sample = process.env.NEXT_PUBLIC_DEMO_ONLY === 'true';
const money = new Intl.NumberFormat('en-IN');
const modes: (WorkMode | null)[] = [null, 'remote', 'hybrid', 'onsite'];
const displayMode = { remote: 'Remote', hybrid: 'Hybrid', onsite: 'On-site' };

interface OperatorProps {
  academics: Academics; locations:string[];
  skills: string[];
  roles: string[];
  stipend: number;
  mode: WorkMode | null;
  saved: number;
  dismissed: number;
  busy: boolean;
  onSave: (skills: string[], roles: string[], stipend: number, mode: WorkMode | null, academics:Academics, locations:string[]) => Promise<void>;
  onParse: (text: string) => Promise<Profile>;
}

function message(error: unknown) {
  return error instanceof Error ? error.message : 'The request failed. Please try again.';
}

function ResumeDialog({ onClose, onParse, onParsed }: {
  onClose: () => void;
  onParse: OperatorProps['onParse'];
  onParsed: (profile: Profile) => void;
}) {
  const modal = useRef<HTMLDialogElement>(null);
  const upload = useRef<HTMLInputElement>(null);
  const heading = useId();
  const [text, setText] = useState('');
  const [pending, setPending] = useState('');
  const [error, setError] = useState('');
  useEffect(() => {
    const node = modal.current;
    node?.showModal();
    return () => node?.close();
  }, []);

  async function parse(source: string) {
    if (source.length > 60000) throw new Error('The resume exceeds 60,000 characters. Paste a shorter version.');
    setPending('Parsing resume…');
    const profile = await onParse(source);
    onParsed(profile);
  }
  return <dialog ref={modal} className="op-dialog" aria-labelledby={heading}
    onCancel={(event) => { event.preventDefault(); if (!pending) { event.currentTarget.close(); onClose(); } }}>
    <div className="op-dialog-title"><h2 id={heading}><FileScan /> {sample?'Review sample profile':'Import resume'}</h2>
      <button type="button" disabled={!!pending} aria-label="Close resume importer" onClick={()=>{modal.current?.close();onClose();}}><X size={19} /></button></div>
    {process.env.NEXT_PUBLIC_DEMO_ONLY === 'true' ?
      <button type="button" className="op-upload" disabled={!!pending} onClick={() => setText(sampleResume)}>
        <FileScan size={22} /><strong>Use fictional student profile</strong><small>B.Tech 2027 / Python, SQL, FastAPI and PyTorch</small>
      </button> : <>
    <button type="button" className="op-upload" disabled={!!pending} onClick={() => upload.current?.click()}>
      <Upload size={22} /><strong>Choose a resume file</strong><small>PDF or TXT · Up to 5 MB</small>
    </button>
    <input ref={upload} type="file" hidden accept=".pdf,.txt,application/pdf,text/plain" onChange={async event => {
      const file = event.currentTarget.files?.[0];
      event.currentTarget.value = '';
      if (!file) return;
      setError(''); setPending('Reading file…');
      try { await parse(await readResume(file)); } catch (err) { setError(message(err)); }
      finally { setPending(''); }
    }} />
    </>}
    <label className="op-label" htmlFor={heading + '-text'}>{process.env.NEXT_PUBLIC_DEMO_ONLY === 'true' ? 'Sample details · read only' : 'Or paste resume text'}</label>
    <textarea readOnly={sample} id={heading + '-text'} value={text} disabled={!!pending}
      onChange={event => setText(event.target.value)} placeholder="Education, projects, skills…" rows={6} />
    <p className="op-note">Check your education and skills before saving your profile.</p>
    {error && <p role="alert" className="op-error">{error}</p>}
    <button className="op-primary" type="button" disabled={!!pending || !text.trim()} onClick={async () => {
      setError(''); try { await parse(text.trim()); } catch (err) { setError(message(err)); }
      finally { setPending(''); }
    }}><FileScan size={15} />{pending || 'Parse resume'}</button>
  </dialog>;
}

export function OperatorProfile(props: OperatorProps) {
  const key = JSON.stringify([props.skills, props.roles, props.stipend, props.mode,props.academics,props.locations]);
  return <ProfileEditor key={key} {...props} />;
}

function ProfileEditor(props: OperatorProps) {
  const [draftLinks,showDraft]=useState<Profile['skill_mentions']>();
  const [skills, setSkills] = useState(props.skills);

  const [stipend, setStipend] = useState(props.stipend);
  const [mode, setMode] = useState(props.mode);
  const [academics,setAcademics]=useState(props.academics);
  const [cityText,setCityText]=useState(props.locations.join(', '));
  const [roleText,setRoleText]=useState(props.roles.join(', '));
  const roles = roleText.split(',').map(v=>v.trim()).filter(Boolean);
  const [newSkill, setNewSkill] = useState('');
  const [adding, setAdding] = useState(false);
  const trigger=useRef<HTMLButtonElement>(null);
  const [importing, setImporting] = useState(false);
  const [saving, setSaving] = useState(false);
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  const rangeId = useId();
  const dirty = JSON.stringify(academics)!==JSON.stringify(props.academics) || cityText!==props.locations.join(', ') || stipend !== props.stipend || mode !== props.mode ||
    JSON.stringify([skills, roles]) !== JSON.stringify([props.skills, props.roles]);
  const max = Math.max(100000, props.stipend);
  return <aside className="op-panel" aria-label="Your profile">
    <h2 className="op-heading">Your profile</h2>
    <div className="op-identity">
      <span className="op-avatar"><GraduationCap size={23}/></span>
      <div><strong>{sample?'Sample student':'Guest student'}</strong>
        <small>{[props.academics.degree?.toLowerCase()==='btech'?'B.Tech':props.academics.degree,props.academics.grad_year].filter(Boolean).join(' · ')||
          (props.academics.branch?'':'Education not set')}</small>
        {props.academics.branch&&<small>{props.academics.branch}</small>}</div>
    </div>
    <button className="op-import" ref={trigger} disabled={props.busy || saving} onClick={() => setImporting(true)}>
      <FileScan size={17} />{sample?'Review sample profile':'Import resume'}
    </button>
    {dirty&&<p className="op-note">Unsaved changes · review before saving</p>}
    <div className="op-section op-section-lines">
      <details className="academic-form"><summary>Education and preferences</summary>
        <label>Preferred roles (comma-separated)<input value={roleText} onChange={e=>setRoleText(e.target.value)}/></label>
        <label>Preferred cities (comma-separated)<input value={cityText} onChange={e=>setCityText(e.target.value)}/></label>
        {([['degree','Degree','text'],['branch','Engineering branch','text'],['grad_year','Graduation year','number'],
          ['study_year','Year of study','number'],['cgpa','CGPA out of 10 (optional)','number'],['availability','Available from','date'],
          ['experience_months','Relevant experience in months','number'],['program_years','Program length in years','number'],['location','Available work city','text'],
          ['duration_months','Desired duration in months','number']] as const).map(([field,label,type])=><label key={field}>{label}
          <input data-academic={field} type={type} step={field==='cgpa'?'0.01':undefined} value={academics[field]??''} onChange={e=>setAcademics({...academics,
            [field]:e.target.value===''?null:type==='number'?Number(e.target.value):e.target.value})}/></label>)}
        <label>Currently enrolled<select data-academic="enrolled" value={academics.enrolled==null?'':String(academics.enrolled)} onChange={e=>setAcademics({...academics,enrolled:e.target.value===''?null:e.target.value==='true'})}>
          <option value="">Unspecified</option><option value="true">Yes</option><option value="false">No</option></select></label>
        <button type="button" onClick={()=>{showDraft(undefined);setSkills([]);setRoleText('');setCityText('');setAcademics({});setMode(null);setStipend(0);setNote('Review and save to clear your profile.');}}>Clear profile fields</button>
      </details>
      <div className="op-label-row"><h3 className="op-label">Technical skills</h3>
        <button aria-label="Add skill" type="button" disabled={skills.length >= 64} onClick={() => setAdding(!adding)}><Plus size={15} />Add</button></div>
      <div className="op-skills">{skills.map(skill =>
        <button type="button" className="op-chip" key={skill} aria-label={'Remove ' + skill}
          onClick={() => setSkills(skills.filter(item => item !== skill))}>{skill}<X size={13}/></button>)}
        {!skills.length && <span className="op-note">Add a skill to personalise matches.</span>}
      </div>
      {draftLinks?.length ? <p className="op-note">Unconfirmed mentions - {draftLinks.map(({mention:m})=>m.name??(m.text+' (unresolved)')).join(', ')}. Review the skill chips before saving.</p>:null}
      <SkillPanel/>
      {adding && <form className="op-add" onSubmit={event => {
        event.preventDefault(); const term = newSkill.trim();
        if (!term) return;
        if (!skills.some(s => s.toLowerCase() === term.toLowerCase())) setSkills([...skills, term]);
        setNewSkill(''); setAdding(false);
      }}><input autoFocus aria-label="New skill" value={newSkill} maxLength={128}
        onChange={event => setNewSkill(event.target.value)} placeholder="e.g. FastAPI"/>
        <button type="submit">Add</button></form>}
    </div>
    <div className="op-section op-section-lines">
      <label className="op-label" htmlFor={rangeId}>Minimum stipend</label>
      <div className="op-stipend">₹{money.format(stipend)}<small> / month</small></div>
      <input id={rangeId} className="op-range" type="range" min={0} max={max} step={1000} value={stipend}
        style={{ '--percent': (stipend / max * 100) + '%' } as CSSProperties}
        aria-valuetext={money.format(stipend) + ' rupees per month'} onChange={event => setStipend(Number(event.target.value))} />
      <div className="op-scale"><span>₹0</span><span>₹{money.format(max)}</span></div>
    </div>
    <div className="op-section op-section-lines">
      <h3 className="op-label">Work mode</h3>
      <div className="op-modes" role="group" aria-label="Work mode">{modes.map(item =>
        <button type="button" key={item ?? 'any'} aria-pressed={item === mode} onClick={() => setMode(item)}>{item ? displayMode[item] : 'Any'}</button>)}</div>
      <button type="button" className="op-persist" disabled={!dirty || saving || props.busy} onClick={async () => {
        setError(''); setSaving(true);
        try { await props.onSave(skills, roles, stipend, mode,academics,cityText.split(',').map(v=>v.trim()).filter(Boolean)); showDraft(undefined);setNote('Preferences saved.'); }
        catch (err) { setError(message(err)); } finally { setSaving(false); }
      }}><SlidersHorizontal size={14} />{saving ? 'Saving…' : 'Save preferences'}</button>
      {note && <p className="op-note" role="status">{note}</p>}
      {error && <p className="op-error" role="alert">{error}</p>}
    </div>
    <div className="op-counts">
      <div><span><Bookmark size={13}/>Saved</span><strong>{props.saved}</strong></div>
      <div><span><CircleSlash size={13}/>Dismissed</span><strong>{props.dismissed}</strong></div>
    </div>
    {importing && <ResumeDialog onClose={() => { setImporting(false); requestAnimationFrame(()=>trigger.current?.focus()); }} onParse={props.onParse} onParsed={profile => {
      showDraft(profile.skill_mentions); setSkills(profile.skills); setRoleText(profile.target_roles.join(', ')); setAcademics({...academics,...profile.academics,...(profile.grad_year ? {grad_year:profile.grad_year}:{})}); setImporting(false); requestAnimationFrame(()=>trigger.current?.focus());
      setNote('Review Education and preferences, then save your profile.');
    }} />}
  </aside>;
}

function stipendLabel(job: Listing) {
  const min = job.stipend_min_inr, max = job.stipend_max_inr;
  if (min === null && max === null) return 'Undisclosed';
  if (max === 0 || (min === 0 && max === null)) return 'Unpaid';
  if (min === null && max !== null) return 'Up to ₹' + money.format(max);
  return '₹' + money.format(min!) + (max !== null && min !== max ? '–' + money.format(max) : '');
}

export function InternshipCard({ listing, reasons, saved, onEvent, index, structured=false }: {
  structured?: boolean;
  listing: Listing; reasons: string[]; saved: boolean; index: number;
  onEvent: (listing: Listing, event: EventType) => Promise<void>;
}) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const [saveRequested,markSave]=useState(false);
  async function act(event: EventType) {
    if(event==='save')markSave(true);
    setPending(true); setError('');
    try { await onEvent(listing, event); } catch (err) { setError(message(err)); }
    finally { setPending(false); }
  }
  const salary = stipendLabel(listing);
  const status = listing.eligibility ?? 'insufficient';
  const labels = {eligible:'Meets checked requirements',potential:'Potentially eligible',
    ineligible:'Requirement conflict',insufficient:'Eligibility needs confirmation'};
  const explanations = listing.explanations ?? [];
  const primary = explanations.find(s => s.startsWith('Conflicts')) ??
    explanations.find(s => s.startsWith('Needs confirmation')) ?? explanations[0];
  const evidence = [...new Set(listing.requirements?.map(r => r.excerpt))];
  const skills = reasons.filter(r=>/^Matching skills[: ·]/.test(r)).flatMap(r=>r.replace(/^Matching skills[: ·]+/,'').split(', '));
  const notes = reasons.filter(r=>!/^Matching skills[: ·]/.test(r));
  const url = !sample && /^https?:\/\//i.test(listing.apply_url) ? listing.apply_url : null;
  const initials=listing.company.replace(/([a-z])([A-Z])/g,'$1 $2').split(/\s+/).slice(0,2).map(word=>word[0]).join('').toUpperCase();
  const Icon=status==='eligible'?CircleCheck:status==='ineligible'?TriangleAlert:CircleHelp;
  return <article className="op-card" data-listing={listing.internship_id} data-reveal={structured&&index<5&&!saved?true:undefined} style={{ '--delay': index * 35 + 'ms' } as CSSProperties}>
    <div className="op-card-top">
      <div className="op-company"><span aria-hidden="true">{initials}</span>{listing.company}</div>
      {!url && <span className="sample-tag">Sample listing</span>}
    </div>
    <h3>{listing.title}</h3>
    <div className="op-card-details">
      <span className="op-pay"><Banknote size={17}/>{salary}{salary.includes('₹') && <small>/ month</small>}</span>
      <span><BriefcaseBusiness size={15}/>{listing.work_mode ? displayMode[listing.work_mode] : 'Mode undisclosed'}</span>
      {(listing.original_location || listing.location) && <span><MapPin size={16}/>{listing.original_location || listing.location}</span>}
    </div>
    {!!reasons.length && <div className="op-reasons"><strong>Why this matches</strong>
      {skills.map(skill=><span key={skill}>{skill}</span>)}
      {notes.map((reason,n)=><p key={n}>{reason}</p>)}</div>}
    <DiscoveryMeta job={listing}/>
    <div className={'op-score '+status}><Icon size={16}/>{sample?'Eligibility unknown':labels[status]}</div>
    {sample&&<p className="op-note">This fictional role has no employer requirements to verify.</p>}
    {primary && <div className={'op-evidence ' + status}>
      <p>{primary.replace('grad_year', 'graduation year').replace('study_year', 'year of study')}</p>
      {evidence[0] && !explanations.some(line => line.includes(evidence[0])) && <blockquote>{evidence[0]}</blockquote>}
    </div>}
    {primary&&status==='insufficient'&&<p className="op-note">There is too little verified information to decide. Check the original posting before ruling yourself out.</p>}
    {!!evidence.some(Boolean) && <EligibilityInspector listing={listing}/>}
    <SkillPanel listing={listing.internship_id}/>
    <div className="op-card-actions">
      {url && <a href={url} target="_blank" rel="noopener noreferrer" onClick={() => void act('click')}>Apply<ExternalLink size={13}/></a>}
      <button className="op-save" aria-label={(saved?'Saved ':'Save ') + listing.title} aria-pressed={saved} disabled={pending || saved} onClick={() => void act('save')}>
        {saved ? <Check className={saveRequested?'confirmation':undefined} size={14}/> : <Bookmark size={14}/>} {saved ? 'Saved' : 'Save'}</button>
      <button className="op-dismiss" aria-label={'Dismiss ' + listing.title} disabled={pending} onClick={() => void act('dismiss')}><X size={15}/>Dismiss</button>
    </div>
    {error && <p role="alert" className="op-error">{error}</p>}
  </article>;
}
