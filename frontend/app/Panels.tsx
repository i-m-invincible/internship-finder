'use client';

import { useEffect, useId, useRef, useState, type CSSProperties } from 'react';
import {
  Bookmark, Check, CircleSlash, ExternalLink, FileScan, Fingerprint,
  Landmark, MapPin, Plus, ScanFace, SlidersHorizontal, Target, Upload, X,
} from 'lucide-react';
import { readResume } from '../src/upload';
import type { EventType, Listing, Profile, WorkMode } from '../src/types';
import './panels.css';

const money = new Intl.NumberFormat('en-IN');
const modes: (WorkMode | null)[] = [null, 'remote', 'hybrid', 'onsite'];
const displayMode = { remote: 'Remote', hybrid: 'Hybrid', onsite: 'On-site' };

interface OperatorProps {
  skills: string[];
  roles: string[];
  stipend: number;
  mode: WorkMode | null;
  saved: number;
  dismissed: number;
  busy: boolean;
  onSave: (skills: string[], roles: string[], stipend: number, mode: WorkMode | null) => Promise<void>;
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
    setPending('Parsing resume…');
    const profile = await onParse(source);
    onParsed(profile);
  }
  return <dialog ref={modal} className="op-dialog" aria-labelledby={heading}
    onCancel={(event) => { if (pending) event.preventDefault(); else onClose(); }}>
    <div className="op-dialog-title"><h2 id={heading}><FileScan /> Import resume</h2>
      <button type="button" disabled={!!pending} aria-label="Close resume importer" onClick={onClose}><X size={19} /></button></div>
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
    <label className="op-label" htmlFor={heading + '-text'}>Or paste resume text</label>
    <textarea id={heading + '-text'} value={text} maxLength={60000} disabled={!!pending}
      onChange={event => setText(event.target.value)} placeholder="Education, projects, skills…" rows={6} />
    <p className="op-note">Review the extracted skills before saving your profile.</p>
    {error && <p role="alert" className="op-error">{error}</p>}
    <button className="op-primary" type="button" disabled={!!pending || !text.trim()} onClick={async () => {
      setError(''); try { await parse(text.trim()); } catch (err) { setError(message(err)); }
      finally { setPending(''); }
    }}><FileScan size={15} />{pending || 'Parse resume'}</button>
  </dialog>;
}

export function OperatorProfile(props: OperatorProps) {
  const key = JSON.stringify([props.skills, props.roles, props.stipend, props.mode]);
  return <ProfileEditor key={key} {...props} />;
}

function ProfileEditor(props: OperatorProps) {
  const [skills, setSkills] = useState(props.skills);
  const [roles, setRoles] = useState(props.roles);
  const [stipend, setStipend] = useState(props.stipend);
  const [mode, setMode] = useState(props.mode);
  const [newSkill, setNewSkill] = useState('');
  const [adding, setAdding] = useState(false);
  const [importing, setImporting] = useState(false);
  const [saving, setSaving] = useState(false);
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  const rangeId = useId();
  const dirty = stipend !== props.stipend || mode !== props.mode ||
    JSON.stringify([skills, roles]) !== JSON.stringify([props.skills, props.roles]);
  const max = Math.max(100000, props.stipend);
  return <aside className="op-panel" aria-label="Operator profile">
    <h2 className="op-heading"><Fingerprint size={17} />Operator profile</h2>
    <div className="op-section op-identity">
      <span className="op-avatar" aria-hidden="true"><ScanFace size={35} strokeWidth={1.45}/></span>
      <div><strong>Guest Operator</strong><small>B.Tech student</small></div>
    </div>
    <div className="op-section">
      <button className="op-import" disabled={props.busy || saving} onClick={() => setImporting(true)}>
        <FileScan size={17} />Import resume<Upload size={14} />
      </button>
      <small className="op-note">Upload PDF or paste text</small>
    </div>
    <div className="op-section op-section-lines">
      <div className="op-label-row"><h3 className="op-label">Skill matrix</h3>
        <button aria-label="Add skill" type="button" disabled={skills.length >= 64} onClick={() => setAdding(!adding)}><Plus size={15} /></button></div>
      <div className="op-skills">{skills.map(skill =>
        <button type="button" className="op-chip" key={skill} aria-label={'Remove ' + skill}
          onClick={() => setSkills(skills.filter(item => item !== skill))}>{skill}<X size={10}/></button>)}
        {!skills.length && <span className="op-note">Add a skill to personalise matches.</span>}
      </div>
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
      <label className="op-label" htmlFor={rangeId}>Target stipend</label>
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
        try { await props.onSave(skills, roles, stipend, mode); setNote('Preferences saved.'); }
        catch (err) { setError(message(err)); } finally { setSaving(false); }
      }}><SlidersHorizontal size={14} />{saving ? 'Saving…' : 'Save preferences'}</button>
      {note && <p className="op-note" role="status">{note}</p>}
      {error && <p className="op-error" role="alert">{error}</p>}
    </div>
    <div className="op-counts">
      <div><span><Bookmark size={13}/>Saved</span><strong>{props.saved}</strong></div>
      <div><span><CircleSlash size={13}/>Dismissed</span><strong>{props.dismissed}</strong></div>
    </div>
    {importing && <ResumeDialog onClose={() => setImporting(false)} onParse={props.onParse} onParsed={profile => {
      setSkills(profile.skills); setRoles(profile.target_roles); setImporting(false);
      setNote('Resume parsed. Review your skills and save preferences.');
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

export function InternshipCard({ listing, reasons, saved, onEvent, index }: {
  listing: Listing; reasons: string[]; saved: boolean; index: number;
  onEvent: (listing: Listing, event: EventType) => Promise<void>;
}) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  async function act(event: EventType) {
    setPending(true); setError('');
    try { await onEvent(listing, event); } catch (err) { setError(message(err)); }
    finally { setPending(false); }
  }
  const salary = stipendLabel(listing);
  const reasonsTags = reasons.flatMap(reason => reason.startsWith('Matching skills: ')
    ? reason.slice('Matching skills: '.length).split(', ') : [reason]);
  const url = /^https?:\/\//i.test(listing.apply_url) ? listing.apply_url : null;
  return <article className="op-card" style={{ '--delay': Math.min(index, 6) * 55 + 'ms' } as CSSProperties}>
    <div className="op-card-top"><div className="op-company"><Landmark size={15}/>{listing.company}</div>
      <span className="op-score" title={url ? "Hybrid reciprocal rank fusion and preference boosts" : undefined}><Target size={12}/> {url ? 'RRF ' + listing.score.toFixed(4) : 'Sample listing'}</span></div>
    <h3>{listing.title}</h3>
    <div className="op-card-details">
      <span className={'op-pay' + ((listing.stipend_min_inr ?? 0) >= 30000 ? ' op-high' : '')}>{salary}{salary.includes('₹') && <small> /mo</small>}</span>
      <span>{listing.work_mode ? displayMode[listing.work_mode] : 'Mode undisclosed'}</span>
      {listing.location && <span><MapPin size={13}/>{listing.location}</span>}
    </div>
    {reasonsTags.length > 0 && <div className="op-reasons"><span>Why it matched</span>
      {reasonsTags.map((reason, n) => <small key={n}>{reason}</small>)}</div>}
    <div className="op-card-actions">
      {url && <a href={url} target="_blank" rel="noopener noreferrer" onClick={() => void act('click')}>Apply<ExternalLink size={13}/></a>}
      <button className="op-save" aria-label={'Save ' + listing.title} disabled={pending || saved} onClick={() => void act('save')}>
        {saved ? <Check size={14}/> : <Bookmark size={14}/>} {saved ? 'Saved' : 'Save'}</button>
      <button className="op-dismiss" aria-label={'Dismiss ' + listing.title} disabled={pending} onClick={() => void act('dismiss')}><X size={15}/>Dismiss</button>
    </div>
    {error && <p role="alert" className="op-error">{error}</p>}
  </article>;
}
