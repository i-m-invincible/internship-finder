import Link from 'next/link';
import {
  Bookmark, BriefcaseBusiness, FileText, GraduationCap, LogIn, Paperclip,
  RotateCcw, Send, Sparkles, X,
} from 'lucide-react';
import type { SupabaseClient } from '@supabase/supabase-js';
import { useCallback, useEffect, useRef, useState, type ChangeEvent, type FormEvent } from 'react';
import { endBrowserSession, getSaved, readConfig, recordEvent, sendTurn, startBrowserSession } from './api';
import { emptyFilters, examplePrompt, guestTurn, initialDemo, sampleDetails, sampleResume, type DemoFilters } from './demo';
import { Dialog } from './Dialog';
import { ListingCard, stipend } from './ListingCard';
import type { EventType, Exchange, Listing, Profile, SuggestionAction, TurnRequest } from './types';
import { readResume } from './upload';

const STATIC_DEMO = process.env.NEXT_PUBLIC_DEMO_ONLY === 'true';
const promptOptions = ['At least ₹25,000/month', 'Hybrid AI roles in Bengaluru', 'Backend internships'];
const actions: Record<SuggestionAction, { label: string; prompt?: string }> = {
  lower_stipend_floor: { label: 'Any stipend', prompt: 'Remove the stipend minimum.' },
  expand_locations: { label: 'Any location', prompt: 'Search in any location.' },
  allow_any_work_mode: { label: 'Any work mode', prompt: 'Allow any work mode.' },
  broaden_query: { label: 'Broaden search', prompt: 'Show similar roles with broader search terms.' },
  clarify_role: { label: 'Describe a role' },
  retry_search: { label: 'Search again', prompt: 'Retry the last search.' },
};

interface Workspace {
  exchanges: Exchange[];
  conversationId?: string;
  profile: Profile | null;
  saved: Listing[];
  dismissed: string[];
}

interface StudentSession {
  user: { id: string };
  access_token?: string;
}

function emptyWorkspace(): Workspace {
  return { exchanges: [], profile: null, saved: [], dismissed: [] };
}

function resumeConversation(userId: string) {
  try { return sessionStorage.getItem(`internship-thread:${userId}`) ?? undefined; } catch { return undefined; }
}

function rememberConversation(userId: string, conversationId: string | null) {
  const key = `internship-thread:${userId}`;
  try {
    if (conversationId) sessionStorage.setItem(key, conversationId);
    else sessionStorage.removeItem(key);
  } catch { /* Storage can be unavailable in a private browsing context. */ }
}

function errorMessage(error: unknown, fallback: string) {
  return error instanceof Error && error.message !== 'Failed to fetch' ? error.message : fallback;
}

export function App() {
  const [example] = useState(initialDemo);
  const [guest, setGuest] = useState<Workspace>(() => ({
    ...emptyWorkspace(), conversationId: example.reply.conversation_id,
    exchanges: [{ id: example.reply.turn_id, prompt: examplePrompt, reply: example.reply }],
  }));
  const [filters, setFilters] = useState<DemoFilters>(example.filters);
  const [live, setLive] = useState(emptyWorkspace);
  const [mode, setMode] = useState<'demo' | 'live'>('demo');
  const [auth, setAuth] = useState<SupabaseClient | null>(null);
  const [session, setSession] = useState<StudentSession | null>(null);
  const [browserSessions, setBrowserSessions] = useState(false);
  const [signInOpen, setSignInOpen] = useState(false);
  const [email, setEmail] = useState('');
  const [signInStatus, setSignInStatus] = useState('');
  const [signInPending, setSignInPending] = useState(false);
  const [resultTab, setResultTab] = useState<'matches' | 'saved'>('matches');
  const [sample, setSample] = useState<Listing | null>(null);
  const [message, setMessage] = useState('');
  const [attachment, setAttachment] = useState<{ name: string; text: string } | null>(null);
  const [reading, setReading] = useState(false);
  const [sending, setSending] = useState(false);
  const [workingCard, setWorkingCard] = useState<string | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [canRetry, setCanRetry] = useState(false);
  const fileField = useRef<HTMLInputElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const history = useRef<HTMLDivElement>(null);
  const activeStudent = useRef<string | null>(null);
  const retry = useRef<{ request: TurnRequest; prompt: string } | null>(null);
  const demo = mode === 'demo';
  const workspace = demo ? guest : live;
  const changeWorkspace = demo ? setGuest : setLive;
  const latestSearch = workspace.exchanges.findLast(({ reply }) =>
    reply.outcome === 'recommendations' || reply.outcome === 'no_matches');
  const matches = latestSearch?.reply.listings.filter((listing) => !workspace.dismissed.includes(listing.internship_id)) ?? [];
  const visible = resultTab === 'matches' ? matches : workspace.saved;
  const operationPending = Boolean(sending || reading || workingCard || signInPending);

  const syncStudent = useCallback((value: StudentSession | null) => {
    const nextStudent = value?.user.id ?? null;
    if (activeStudent.current !== nextStudent) {
      activeStudent.current = nextStudent;
      setLive({ ...emptyWorkspace(), conversationId: nextStudent ? resumeConversation(nextStudent) : undefined });
    }
    setSession(value);
  }, []);

  useEffect(() => {
    if (STATIC_DEMO) return;
    let stopped = false;
    let stopListening: (() => void) | undefined;
    void readConfig().then(async (config) => {
      if (stopped) return;
      if (config.browser_sessions) {
        setBrowserSessions(true);
        if (config.student_id) {
          syncStudent({ user: { id: config.student_id } });
          setMode('live');
        }
        return;
      }
      if (!config.auth) return;
      const { createClient } = await import('@supabase/supabase-js');
      if (stopped) return;
      const client = createClient(config.auth.url, config.auth.publishable_key, {
        auth: { flowType: 'pkce' },
      });
      setAuth(client);
      const { data } = client.auth.onAuthStateChange((event, value) => {
        syncStudent(value);
        if (value && (event === 'SIGNED_IN' || event === 'INITIAL_SESSION')) {
          setMode('live');
          setSignInOpen(false);
        } else if (!value && event === 'SIGNED_OUT') {
          setMode('demo');
        }
      });
      stopListening = () => data.subscription.unsubscribe();
    }).catch(() => { /* The sample demo also works without a connected API. */ });
    return () => { stopped = true; stopListening?.(); };
  }, [syncStudent]);

  useEffect(() => {
    if (!session) return;
    let active = true;
    void getSaved(session.access_token).then(({ listings }) => {
      if (active) setLive((view) => ({ ...view, saved: listings }));
    }).catch(() => { if (active) setNotice('Your shortlist could not be loaded.'); });
    return () => { active = false; };
  }, [session]);

  useEffect(() => {
    if (history.current) history.current.scrollTop = history.current.scrollHeight;
  }, [workspace.exchanges.length, sending]);

  async function submit(request: TurnRequest, prompt: string) {
    if (sending) return;
    if (!demo && !session) { setSignInOpen(true); return; }
    retry.current = { request, prompt };
    setCanRetry(false);
    setSending(true);
    setError('');
    setNotice('');
    try {
      const output = demo ? guestTurn(request, filters, workspace.dismissed, workspace.profile) : null;
      const result = output ? output.reply : await sendTurn(session!.access_token, request);
      if (output) setFilters(output.filters);
      if (!demo && session) rememberConversation(session.user.id, result.conversation_id);
      changeWorkspace((view) => ({
        ...view, conversationId: result.conversation_id, profile: result.profile ?? view.profile,
        exchanges: [...view.exchanges, { id: result.turn_id, prompt, reply: result }],
      }));
      retry.current = null;
      if (result.outcome === 'recommendations' || result.outcome === 'no_matches') setResultTab('matches');
      setMessage('');
      setAttachment(null);
    } catch (problem) {
      setError(errorMessage(problem, 'The search could not connect. Try again.'));
      setCanRetry(true);
    } finally {
      setSending(false);
    }
  }

  function send(text: string, upload = attachment) {
    const clean = text.trim();
    if (!clean && !upload) return;
    const prompt = upload ? `${clean || 'Parse my resume.'} · ${upload.name}` : clean;
    void submit({ turn_id: crypto.randomUUID(), conversation_id: workspace.conversationId,
      message: clean || 'Extract my skills from the attached resume.', resume_text: upload?.text }, prompt);
  }

  async function uploadFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.currentTarget.files?.[0];
    event.currentTarget.value = '';
    if (!file) return;
    setReading(true);
    setError('');
    setCanRetry(false);
    try {
      const resume = { name: file.name, text: await readResume(file) };
      setAttachment(resume);
      send(message, resume);
    } catch (problem) {
      setError(errorMessage(problem, 'The resume could not be opened.'));
    } finally {
      setReading(false);
    }
  }

  function resetConversation() {
    if (!demo && session) rememberConversation(session.user.id, null);
    setFilters(emptyFilters);
    changeWorkspace((view) => ({ ...view, exchanges: [], conversationId: undefined, profile: null }));
    setAttachment(null);
    setMessage('');
    retry.current = null;
    setCanRetry(false);
    setError('');
    setResultTab('matches');
    input.current?.focus();
  }

  async function interact(listing: Listing, event: EventType) {
    if (event === 'click') {
      if (demo) setSample(listing);
      else if (session) void recordEvent(session.access_token, listing.internship_id, event).catch(() => {});
      return;
    }
    if (workingCard || (!demo && !session)) return;
    setWorkingCard(listing.internship_id);
    setNotice('');
    try {
      if (!demo && session) await recordEvent(session.access_token, listing.internship_id, event);
      changeWorkspace((view) => event === 'save' ? { ...view, saved: [listing, ...view.saved] }
        : { ...view, saved: view.saved.filter((item) => item.internship_id !== listing.internship_id),
          dismissed: [...view.dismissed, listing.internship_id] });
      setNotice(event === 'save' ? 'Added to your shortlist.' : 'Internship dismissed.');
    } catch (problem) {
      setNotice(errorMessage(problem, 'The action could not be saved. Try again.'));
    } finally {
      setWorkingCard(null);
    }
  }

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!auth) return;
    setSignInStatus('');
    setSignInPending(true);
    try {
      const { error: signInError } = await auth.auth.signInWithOtp({
        email: email.trim(), options: { emailRedirectTo: `${location.origin}/classic/` },
      });
      setSignInStatus(signInError ? signInError.message : 'Check your inbox and open the sign-in link in this browser.');
    } catch {
      setSignInStatus('The sign-in link could not be sent. Try again.');
    } finally {
      setSignInPending(false);
    }
  }

  function selectWorkspace(next: 'demo' | 'live') {
    if (mode === next) return;
    setMode(next);
    setMessage('');
    setAttachment(null);
    setError('');
    setNotice('');
    setResultTab('matches');
    setCanRetry(false);
    retry.current = null;
  }

  async function switchTo(next: 'demo' | 'live') {
    if (next !== 'live' || session) {
      selectWorkspace(next);
      return;
    }
    if (!browserSessions) { setSignInOpen(true); return; }
    setSignInPending(true);
    try {
      const { student_id } = await startBrowserSession();
      syncStudent({ user: { id: student_id } });
      selectWorkspace('live');
    } catch (problem) {
      setError(errorMessage(problem, 'Live search could not start. Try again.'));
    } finally {
      setSignInPending(false);
    }
  }

  async function signOut() {
    if (!session) return;
    setSignInPending(true);
    try {
      if (browserSessions) await endBrowserSession();
      else if (auth) {
        const { error } = await auth.auth.signOut({ scope: 'local' });
        if (error) throw error;
      }
      rememberConversation(session.user.id, null);
      syncStudent(null);
      selectWorkspace('demo');
    } catch (problem) {
      setError(errorMessage(problem, 'The session could not be closed. Try again.'));
    } finally {
      setSignInPending(false);
    }
  }

  function saveProfile() {
    const profile = workspace.profile;
    if (demo || !profile) return;
    void submit({ turn_id: crypto.randomUUID(), conversation_id: workspace.conversationId,
      message: 'Save the extracted skills and target roles to my preferences.', preference_patch: {
        skills: profile.skills, target_roles: profile.target_roles, min_stipend_inr: null,
        preferred_locations: null, work_mode: null, resume_summary: null,
      } }, 'Save my resume profile');
  }

  return (
    <>
      <header className="site-header">
        <div className="header-inner">
          <Link className="brand" href="/" aria-label="Internship Finder home">
            <span className="brand-mark"><BriefcaseBusiness size={22} strokeWidth={2.3} /></span>
            <span>Internship<span className="brand-accent">Finder</span></span>
          </Link>
          <nav className="mode-control" aria-label="Workspace mode">
            <button className={demo ? 'mode-active' : ''} type="button" aria-pressed={demo} disabled={operationPending} onClick={() => switchTo('demo')}><span className="mode-dot" />Guest Demo</button>
            {!STATIC_DEMO && <button className={!demo ? 'mode-active' : ''} type="button" aria-pressed={!demo} disabled={operationPending} onClick={() => void switchTo('live')}><LogIn size={16} />{browserSessions ? 'Live search' : session ? 'Student workspace' : 'Student sign-in'}</button>}
            {session && <button className="sign-out" type="button" disabled={operationPending} onClick={() => void signOut()}>Sign out</button>}
          </nav>
        </div>
      </header>

      <main className="workspace">
        <section className="intro" aria-labelledby="main-heading">
          <div>
            <h1 id="main-heading">Find an internship <em>that fits.</em></h1>
            <p>Describe the work you want. Refine by skills, stipend, or location as you go.</p>
          </div>
          <div className="mode-description">
            <span className="mode-icon">{demo ? <Sparkles size={19} /> : <GraduationCap size={21} />}</span>
            <div><strong>{demo ? 'Sample catalogue' : 'Live catalogue'}</strong><p>{demo ? 'No account needed' : 'Your shortlist carries across sessions'}</p></div>
          </div>
        </section>

        <div className="workspace-grid">
          <section className="panel chat-panel" aria-labelledby="chat-title">
            <div className="panel-heading">
              <div className="panel-title"><span className="panel-symbol"><Sparkles size={19} /></span><h2 id="chat-title">Conversation</h2></div>
              <button type="button" className="small-button new-chat" disabled={operationPending} onClick={resetConversation}><RotateCcw size={15} />New chat</button>
            </div>

            <div ref={history} className="history" role="log" aria-label="Conversation history" aria-live="polite">
              {!workspace.exchanges.length && <div className="welcome">
                <span className="bot-mark"><Sparkles size={18} /></span>
                <div><strong>{workspace.conversationId ? 'Pick up where you left off.' : 'What kind of work interests you?'}</strong>
                  <p>{workspace.conversationId ? 'Tell me what to change about your last search.' : 'Try asking for remote Python internships or upload a resume to start from your skills.'}</p></div>
              </div>}
              {workspace.exchanges.map(({ id, prompt, reply }) => <div className="exchange" key={id}>
                <div className="user-message"><span className="sr-only">You: </span>{prompt}</div>
                <div className="bot-row">
                  <span className="bot-mark" aria-hidden="true"><Sparkles size={16} /></span>
                  <div className="bot-message">
                    <p><span className="sr-only">Finder: </span>{reply.message}</p>
                    {reply.suggestion && reply.suggestion.message !== reply.message && <p className="suggestion">{reply.suggestion.message}</p>}
                    {id === workspace.exchanges.at(-1)?.id && reply.suggestion && <div className="inline-actions">
                      {reply.suggestion.actions.map((action) => <button key={action} type="button" disabled={operationPending} onClick={() => {
                        const next = actions[action].prompt;
                        if (next) send(next, null); else input.current?.focus();
                      }}>{actions[action].label}</button>)}
                    </div>}
                    {reply.profile && <div className="profile-result">
                      {reply.profile.skills.length > 0 && <div className="skill-tags">{reply.profile.skills.map((skill) => <span key={skill}>{skill}</span>)}</div>}
                      {reply.profile.grad_year && <p>Graduation {reply.profile.grad_year}</p>}
                      {reply.profile.target_roles.length > 0 && <p>Target roles · {reply.profile.target_roles.join(', ')}</p>}
                      {(!reply.profile.skills.length && !reply.profile.grad_year && !reply.profile.target_roles.length) && <p>No explicit skills, roles, or graduation year were found.</p>}
                      <div className="inline-actions">
                        {reply.profile.skills.length + reply.profile.target_roles.length > 0 && <button type="button" disabled={operationPending} onClick={() => send(demo ? 'Find internships using my resume' : `Find internships using ${reply.profile!.target_roles.concat(reply.profile!.skills).slice(0, 8).join(', ')}.`, null)}>Find matching roles</button>}
                        {!demo && (reply.profile.skills.length > 0 || reply.profile.target_roles.length > 0) && reply.profile === workspace.profile && <button type="button" disabled={operationPending} onClick={saveProfile}>Save profile</button>}
                      </div>
                    </div>}
                  </div>
                </div>
              </div>)}
              {sending && <div className="bot-row" aria-label="Working"><span className="bot-mark"><Sparkles size={16} /></span><div className="bot-message working">Working on your request<span>…</span></div></div>}
            </div>

            <div className="chat-bottom">
              <div className="prompt-options" aria-label="Suggested requests">
                {promptOptions.map((prompt) => <button type="button" key={prompt} disabled={operationPending} onClick={() => send(prompt, null)}>{prompt}</button>)}
              </div>
              {error && <div className="form-error" role="alert">{error}{canRetry && <button type="button" disabled={operationPending} onClick={() => { if (retry.current) void submit(retry.current.request, retry.current.prompt); }}>Retry request</button>}</div>}
              <form className="composer" onSubmit={(event) => { event.preventDefault(); send(message); }}>
                {attachment && <div className="attachment"><FileText size={15} /><span>{attachment.name}</span><button type="button" className="icon-button" aria-label="Remove resume" disabled={operationPending} onClick={() => setAttachment(null)}><X size={15} /></button></div>}
                <label htmlFor="chat-input" className="sr-only">Message to Internship Finder</label>
                <textarea id="chat-input" ref={input} rows={2} maxLength={60000} placeholder="Ask for an internship or refine your results…" value={message} onChange={(event) => setMessage(event.target.value)} onKeyDown={(event) => {
                  if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                    event.preventDefault();
                    if (!operationPending) send(message);
                  }
                }} />
                <div className="composer-actions">
                  <input type="file" ref={fileField} hidden accept=".pdf,.txt,application/pdf,text/plain" onChange={(event) => void uploadFile(event)} />
                  <button type="button" className="attach" disabled={operationPending} onClick={() => fileField.current?.click()}><Paperclip size={17} />{reading ? 'Reading resume…' : 'Upload resume'}</button>
                  <button type="submit" className="send" disabled={operationPending || (!message.trim() && !attachment)}><Send size={16} />Send</button>
                </div>
              </form>
              <div className="upload-note"><span>PDF or TXT · up to 5 MB</span>{demo && <button type="button" disabled={operationPending} onClick={() => send('Parse this sample resume.', { name: 'Sample resume.txt', text: sampleResume })}>Use sample resume</button>}</div>
            </div>
          </section>

          <section className="panel results-panel" aria-labelledby="results-title">
            <div className="panel-heading">
              <div className="panel-title"><span className="panel-symbol results-symbol"><BriefcaseBusiness size={19} /></span><h2 id="results-title">Internships</h2></div>
              <span className="result-count">{visible.length} {resultTab === 'saved' ? 'saved' : `match${visible.length === 1 ? '' : 'es'}`}</span>
            </div>
            <div className="result-tabs" aria-label="Listings view">
              <button type="button" aria-pressed={resultTab === 'matches'} onClick={() => setResultTab('matches')}>Matches</button>
              <button type="button" aria-pressed={resultTab === 'saved'} onClick={() => setResultTab('saved')}><Bookmark size={15} />Shortlist{workspace.saved.length ? ` (${workspace.saved.length})` : ''}</button>
            </div>
            {notice && <p className="card-notice" role="status">{notice}</p>}
            <div className="listing-stack">
              {visible.length ? visible.map((listing) => <ListingCard key={listing.internship_id} listing={listing} demo={demo}
                reasons={latestSearch?.reply.match_reasons?.[listing.internship_id] ?? (resultTab === 'saved' ? [] : ['Retrieved for your search'])}
                saved={workspace.saved.some((item) => item.internship_id === listing.internship_id)} pending={Boolean(workingCard)}
                onSave={() => void interact(listing, 'save')} onDismiss={() => void interact(listing, 'dismiss')} onApply={() => void interact(listing, 'click')} />)
                : <div className="empty"><span className="empty-icon">{resultTab === 'saved' ? <Bookmark size={22} /> : <BriefcaseBusiness size={22} />}</span>
                  <h3>{resultTab === 'saved' ? 'Your shortlist is empty' : latestSearch ? 'No matches to show' : 'Your matches will appear here'}</h3>
                  <p>{resultTab === 'saved' ? 'Save a role to find it again here.' : latestSearch ? 'Try adjusting your search in the conversation.' : 'Send a request to find internships.'}</p></div>}
            </div>
          </section>
        </div>
      </main>

      {signInOpen && <Dialog title="Student sign-in" onClose={() => setSignInOpen(false)}>
        {auth ? <form className="sign-in-form" onSubmit={(event) => void signIn(event)}>
          <p>Use an email link to start searching live listings and keep your shortlist.</p>
          <label htmlFor="student-email">Email</label>
          <input id="student-email" type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} required />
          <button type="submit" className="send" disabled={signInPending}>{signInPending ? 'Sending…' : 'Email me a sign-in link'}</button>
          {signInStatus && <p role="status">{signInStatus}</p>}
        </form> : <p>Student sign-in isn’t configured on this deployment. You can continue in Guest Demo.</p>}
      </Dialog>}
      {sample && <Dialog title={sample.title} onClose={() => setSample(null)}>
        <p>{sample.company} · {sample.location} · {stipend(sample)}</p>
        <div className="skill-tags">{sampleDetails(sample.internship_id)?.skills.map((skill) => <span key={skill}>{skill}</span>)}</div>
        <p>This fictional listing is included so you can try the search and shortlist.</p>
      </Dialog>}
    </>
  );
}
