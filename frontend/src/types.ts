export type WorkMode = 'remote' | 'onsite' | 'hybrid';
export type EventType = 'save' | 'dismiss' | 'click';

export interface Condition {
  operator:string; field?:string; value?:string|number|boolean|(string|number)[];
  children?:Condition[]; truth:'TRUE'|'FALSE'|'UNKNOWN'; unit?:string; n?:number;
}
export interface Listing {
  eligibility_trace?:(Condition & {level:string; rule_index:number; reason?:string})[];
  clarifications?:{field:string; question:string; affected:number}[];
  eligibility?:'eligible'|'potential'|'ineligible'|'insufficient';
  explanations?:string[]; match_signals?:string[];
  requirements?:{field:string;level:string;excerpt:string;source_id:string;method:string;version:string;uncertain:boolean}[];
  lifecycle?: 'active'|'stale'|'verification_unknown'|'closed'|null;
  source_url?: string|null; last_verified_at?: string|null; employment_type?: string|null; duration_months?: number|null;
  source?: string; posted_at?: string | null; last_seen_at?: string | null; missing_since?: string | null; original_location?: string | null;
  internship_id: string;
  title: string;
  company: string;
  location: string | null;
  work_mode: WorkMode | null;
  stipend_min_inr: number | null;
  stipend_max_inr: number | null;
  apply_url: string;
  score: number;
}

export interface Academics {
  experience_months?:number|null; program_years?:number|null; location?:string|null;
  degree?:string|null; branch?:string|null; grad_year?:number|null; study_year?:number|null;
  cgpa?:number|null; duration_months?:number|null; availability?:string|null; enrolled?:boolean|null;
}
export interface Profile {
  skill_mentions?: {mention:{text:string; name:string|null}}[];
  academics?:Academics;
  skills: string[];
  grad_year: number | null;
  target_roles: string[];
}

export type SuggestionAction = 'lower_stipend_floor' | 'expand_locations' | 'allow_any_work_mode'
  | 'broaden_query' | 'clarify_role' | 'retry_search';

export interface ConversationPlan {
  version:1;
  intent:string;
  action:string;
  reason:string;
  assumption:string;
  targets:string[];
  operations:{operation:string;field:string}[];
  state:{
    revision:number;
    displayed:string[];
    mode:string|null;
    hard:({criteria:Record<string,unknown>|null}&Record<string,unknown>)|null;
    scope:Record<string,unknown>;
    pending:{kind:string;question:string;options:string[]}|null;
  };
}
export interface TurnReply {
  plan?: ConversationPlan|null;
  conversation_id: string;
  turn_id: string;
  outcome: 'recommendations' | 'no_matches' | 'clarify_query' | 'profile_parsed'
    | 'preferences_saved' | 'feedback_recorded' | 'scenario';
  internship_ids: string[];
  listings: Listing[];
  match_reasons?: Record<string, string[]>;
  message: string;
  suggestion: { message: string; actions: SuggestionAction[] } | null;
  profile: Profile | null;
}

export interface TurnRequest {
  expected_revision?:number;
  turn_id: string;
  conversation_id?: string;
  message: string;
  resume_text?: string;
  save_resume_profile?: boolean;
  preference_patch?: {
    skills: string[];
    target_roles: string[];
    min_stipend_inr: number | null;
    preferred_locations: null;
    work_mode: WorkMode | null;
    resume_summary: null;
  };
}

export interface PublicConfig {
  simulator?:boolean; pilot?:boolean; archive_date?:string;
  auth: { url: string; publishable_key: string } | null;
  browser_sessions?: boolean;
  student_id?: string;
}

export interface Exchange {
  id: string;
  prompt: string;
  reply: TurnReply;
}
