export type WorkMode = 'remote' | 'onsite' | 'hybrid';
export type EventType = 'save' | 'dismiss' | 'click';

export interface Listing {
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

export interface Profile {
  skills: string[];
  grad_year: number | null;
  target_roles: string[];
}

export type SuggestionAction = 'lower_stipend_floor' | 'expand_locations' | 'allow_any_work_mode'
  | 'broaden_query' | 'clarify_role' | 'retry_search';

export interface TurnReply {
  conversation_id: string;
  turn_id: string;
  outcome: 'recommendations' | 'no_matches' | 'clarify_query' | 'profile_parsed'
    | 'preferences_saved' | 'feedback_recorded';
  internship_ids: string[];
  listings: Listing[];
  match_reasons?: Record<string, string[]>;
  message: string;
  suggestion: { message: string; actions: SuggestionAction[] } | null;
  profile: Profile | null;
}

export interface TurnRequest {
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
  auth: { url: string; publishable_key: string } | null;
  browser_sessions?: boolean;
  student_id?: string;
}

export interface Exchange {
  id: string;
  prompt: string;
  reply: TurnReply;
}
