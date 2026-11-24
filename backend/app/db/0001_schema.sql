CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE internships (
	id UUID DEFAULT gen_random_uuid() NOT NULL,
	source TEXT NOT NULL,
	external_id TEXT NOT NULL,
	title TEXT NOT NULL,
	company TEXT NOT NULL,
	location TEXT,
	work_mode TEXT,
	stipend_min_inr INTEGER,
	stipend_max_inr INTEGER,
	duration_months INTEGER,
	skills_json JSONB DEFAULT '[]'::jsonb NOT NULL,
	embedding VECTOR(1536),
	search_tsv TSVECTOR GENERATED ALWAYS AS (
setweight(to_tsvector('english'::regconfig, title), 'A') ||
setweight(to_tsvector('simple'::regconfig, company), 'B') ||
setweight(jsonb_to_tsvector('simple'::regconfig, skills_json, '["string"]'::jsonb), 'B') ||
setweight(to_tsvector('english'::regconfig, description), 'C')
) STORED NOT NULL,
	description TEXT NOT NULL,
	apply_url TEXT NOT NULL,
	content_hash TEXT NOT NULL,
	posted_at TIMESTAMP WITH TIME ZONE,
	expires_at TIMESTAMP WITH TIME ZONE,
	is_active BOOLEAN DEFAULT true NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_internships_source_external UNIQUE (source, external_id),
	CONSTRAINT ck_internships_mode CHECK (work_mode IN ('remote','onsite','hybrid')),
	CONSTRAINT ck_internships_stipend CHECK (stipend_min_inr >= 0 AND stipend_max_inr >= 0 AND stipend_max_inr >= stipend_min_inr),
	CONSTRAINT ck_internships_duration CHECK (duration_months > 0),
	CONSTRAINT ck_internships_skills CHECK (jsonb_typeof(skills_json) = 'array' AND NOT jsonb_path_exists(skills_json, '$[*] ? (@.type() != "string")'))
);

CREATE INDEX ix_internships_cosine ON internships USING hnsw (embedding vector_cosine_ops);

CREATE INDEX ix_internships_filter ON internships (is_active, work_mode, stipend_min_inr);

CREATE INDEX ix_internships_search ON internships USING gin (search_tsv);

CREATE TABLE users (
	id UUID DEFAULT gen_random_uuid() NOT NULL,
	auth_subject TEXT NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (auth_subject)
);

CREATE TABLE conversations (
	id UUID DEFAULT gen_random_uuid() NOT NULL,
	user_id UUID NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_conversations_user_id ON conversations (user_id);

CREATE TABLE user_interactions (
	id UUID DEFAULT gen_random_uuid() NOT NULL,
	user_id UUID NOT NULL,
	internship_id UUID NOT NULL,
	event_type TEXT NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT ck_interactions_event CHECK (event_type IN ('view','click','save','dismiss')),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
	FOREIGN KEY(internship_id) REFERENCES internships (id) ON DELETE CASCADE
);

CREATE INDEX ix_interactions_history ON user_interactions (user_id, internship_id, event_type);

CREATE TABLE user_preferences (
	user_id UUID NOT NULL,
	skills TEXT[] DEFAULT '{}'::text[] NOT NULL,
	target_roles TEXT[] DEFAULT '{}'::text[] NOT NULL,
	min_stipend_inr INTEGER,
	preferred_locations TEXT[] DEFAULT '{}'::text[] NOT NULL,
	work_mode TEXT,
	resume_summary TEXT,
	PRIMARY KEY (user_id),
	CONSTRAINT ck_preferences_mode CHECK (work_mode IN ('remote','onsite','hybrid')),
	CONSTRAINT ck_preferences_stipend CHECK (min_stipend_inr >= 0),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE messages (
	id UUID DEFAULT gen_random_uuid() NOT NULL,
	conversation_id UUID NOT NULL,
	turn_id UUID NOT NULL,
	sequence INTEGER NOT NULL,
	role TEXT NOT NULL,
	content TEXT NOT NULL,
	tool_calls_json JSONB DEFAULT '[]'::jsonb NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_messages_order UNIQUE (conversation_id, sequence),
	CONSTRAINT ck_messages_role CHECK (role IN ('user','assistant','tool')),
	FOREIGN KEY(conversation_id) REFERENCES conversations (id) ON DELETE CASCADE
);
