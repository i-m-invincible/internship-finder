import type { Listing, Profile, TurnReply, TurnRequest, WorkMode } from './types';

type Role = 'python' | 'ai' | 'frontend' | 'backend';

interface DemoListing extends Listing {
  roles: Role[];
  skills: string[];
  initials: string;
  colour: string;
}

export interface DemoFilters {
  role: Role | null;
  mode: WorkMode | null;
  city: string | null;
  floor: number | null;
}

const catalog: DemoListing[] = [
  {
    internship_id: '10000000-0000-4000-8000-000000000001', title: 'Python Engineering Intern', company: 'ByteHarbor',
    location: 'Bengaluru', work_mode: 'remote', stipend_min_inr: 22_000, stipend_max_inr: 28_000,
    apply_url: '', score: 0, roles: ['python', 'backend'], skills: ['Python', 'SQL', 'FastAPI'], initials: 'B', colour: 'teal',
  },
  {
    internship_id: '10000000-0000-4000-8000-000000000002', title: 'Applied AI Intern', company: 'Mosaic Labs',
    location: 'Pune', work_mode: 'remote', stipend_min_inr: 25_000, stipend_max_inr: 32_000,
    apply_url: '', score: 0, roles: ['python', 'ai'], skills: ['Python', 'PyTorch', 'Machine Learning'], initials: 'M', colour: 'iris',
  },
  {
    internship_id: '10000000-0000-4000-8000-000000000003', title: 'Software Backend Intern', company: 'Fieldwork Systems',
    location: 'Hyderabad', work_mode: 'remote', stipend_min_inr: 18_000, stipend_max_inr: 24_000,
    apply_url: '', score: 0, roles: ['python', 'backend'], skills: ['Python', 'PostgreSQL', 'REST APIs'], initials: 'F', colour: 'sand',
  },
  {
    internship_id: '10000000-0000-4000-8000-000000000004', title: 'Frontend Engineering Intern', company: 'Copper Studio',
    location: 'Bengaluru', work_mode: 'hybrid', stipend_min_inr: 20_000, stipend_max_inr: 25_000,
    apply_url: '', score: 0, roles: ['frontend'], skills: ['React', 'TypeScript', 'CSS'], initials: 'C', colour: 'sand',
  },
  {
    internship_id: '10000000-0000-4000-8000-000000000005', title: 'Computer Vision Intern', company: 'Prism Robotics',
    location: 'Bengaluru', work_mode: 'hybrid', stipend_min_inr: 26_000, stipend_max_inr: 34_000,
    apply_url: '', score: 0, roles: ['ai', 'python'], skills: ['Python', 'PyTorch', 'Computer Vision'], initials: 'P', colour: 'iris',
  },
];

export const examplePrompt = 'Find remote internships where I can use Python.';
export const sampleResume = 'B.Tech Computer Science. Expected graduation: 2027.\nSkills: Python, SQL, FastAPI, PyTorch.\nTarget role: AI Intern.';
export const sampleDetails = (id: string) => catalog.find((item) => item.internship_id === id);

const rolePatterns: [Role, RegExp][] = [
  ['ai', /\b(?:ai|ml|machine learning|computer vision|pytorch|data science)\b/i],
  ['frontend', /\b(?:front[ -]?end|react|typescript|javascript|web design)\b/i],
  ['backend', /\b(?:back[ -]?end|api|fastapi|sql)\b/i],
  ['python', /\b(?:python|software|engineering)\b/i],
];

function profileFromText(text: string): Profile {
  const available = Array.from(new Set(catalog.flatMap((item) => item.skills)));
  const skills = available.filter((skill) =>
    new RegExp(`\\b${skill}\\b`, 'i').test(text));
  const grad = /\b(?:graduation|graduate|class of)\D{0,24}(20\d{2})/i.exec(text);
  const target = /target(?: role)?\s*:\s*([^\n.]{1,100})/i.exec(text);
  return { skills, grad_year: grad ? Number(grad[1]) : null, target_roles: target ? [target[1].trim()] : [] };
}

export function guestTurn(
  request: TurnRequest, previous: DemoFilters, dismissed: string[], profile: Profile | null,
): { reply: TurnReply; filters: DemoFilters } {
  const base = {
    conversation_id: request.conversation_id ?? request.turn_id,
    turn_id: request.turn_id,
    internship_ids: [] as string[],
    listings: [] as Listing[],
    profile: null,
    suggestion: null,
  };
  if (request.resume_text) {
    return { filters: previous, reply: {
      ...base, outcome: 'profile_parsed', message: 'Here’s what I found in your resume.',
      profile: profileFromText(request.resume_text),
    } };
  }
  const query = request.message.toLowerCase();
  const changedRole = rolePatterns.find(([, pattern]) => pattern.test(query))?.[0];
  const profileRole = profile && /\b(profile|resume|my skills)\b/.test(query)
    ? rolePatterns.find(([, pattern]) => pattern.test([...profile.target_roles, ...profile.skills].join(' ')))?.[0]
    : undefined;
  const city = catalog.find((item) => item.location && query.includes(item.location.toLowerCase()))?.location
    ?? (/\bbangalore\b/.test(query) ? 'Bengaluru' : null);
  const mode = /\bany (?:work mode|mode)\b/.test(query) ? null
    : /\b(remote|wfh)\b/.test(query) ? 'remote'
    : /\bhybrid\b/.test(query) ? 'hybrid'
    : /\bon[ -]?site\b/.test(query) ? 'onsite' : previous.mode;
  const amount = /(?:₹|inr\s*|rs\.?\s*|at least\s+|(?:min(?:imum)?)\s+)([\d,]+(?:\.\d+)?)\s*(k)?/i.exec(query);
  const floor = /\b(?:any stipend|no (?:stipend|minimum)|remove the stipend)\b/.test(query) ? null
    : amount ? Number(amount[1].replaceAll(',', '')) * (amount[2] ? 1_000 : 1) : previous.floor;
  const filters: DemoFilters = {
    role: changedRole ?? profileRole ?? (/\bany role\b/.test(query) ? null : previous.role),
    mode, floor,
    city: /\b(?:any location|any city|anywhere)\b/.test(query) ? null : city ?? previous.city,
  };
  if (!filters.role && !filters.mode && !filters.city && filters.floor === null && !/\b(internships?|any role)\b/.test(query)) {
    return { filters, reply: { ...base, outcome: 'clarify_query', message: 'Which role or skill should I start with?' } };
  }
  const listings = catalog.filter((item) =>
    !dismissed.includes(item.internship_id)
    && (!filters.role || item.roles.includes(filters.role))
    && (!filters.mode || item.work_mode === filters.mode)
    && (!filters.city || item.location === filters.city)
    && (filters.floor === null || (item.stipend_min_inr ?? -1) >= filters.floor));
  if (!listings.length) return { filters, reply: {
    ...base, outcome: 'no_matches', message: 'No sample internships meet all of those filters.',
    suggestion: { message: 'Try loosening a filter and search again.', actions: ['allow_any_work_mode', 'expand_locations', 'lower_stipend_floor'] },
  } };
  const match_reasons = Object.fromEntries(listings.map((item) => {
    const matching = item.skills.filter((skill) => profile?.skills.includes(skill) || query.includes(skill.toLowerCase()));
    const reasons = [];
    if (matching.length) reasons.push(`Matching skills · ${matching.join(', ')}`);
    if (filters.city) reasons.push(`Matches your ${filters.city} location filter`);
    if (filters.mode === 'remote') reasons.push('Matches your remote-work filter');
    if (filters.floor !== null) reasons.push('Meets your monthly stipend minimum');
    if (!reasons.length) reasons.push(`Relevant skills · ${item.skills.slice(0, 3).join(', ')}`);
    return [item.internship_id, reasons];
  }));
  const modeLabel = filters.mode === 'onsite' ? 'on-site' : filters.mode;
  const scope = [modeLabel ? `for ${modeLabel} work` : null, filters.city ? `in ${filters.city}` : null,
    filters.floor === null ? null : `paying at least ₹${filters.floor.toLocaleString('en-IN')}/month`]
    .filter(Boolean).join(' ');
  return { filters, reply: {
    ...base, outcome: 'recommendations', listings, internship_ids: listings.map((item) => item.internship_id), match_reasons,
    message: `I found ${listings.length} sample internship${listings.length === 1 ? '' : 's'}${scope ? ` ${scope}` : ''}. You can narrow them down in a follow-up.`,
  } };
}

export const emptyFilters: DemoFilters = { role: null, mode: null, city: null, floor: null };

export const initialDemo = () => guestTurn(
  { turn_id: crypto.randomUUID(), message: examplePrompt }, emptyFilters, [], null,
);
