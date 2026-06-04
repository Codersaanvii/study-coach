-- Run this in Supabase SQL Editor
create extension if not exists vector;

-- Students
create table students (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  streak_days int default 0,
  last_session_date date,
  total_sessions int default 0,
  created_at timestamptz default now()
);
alter table students enable row level security;

-- Documents
create table documents (
  id uuid primary key default gen_random_uuid(),
  student_id uuid references students(id) on delete cascade,
  filename text not null,
  uploaded_at timestamptz default now()
);
alter table documents enable row level security;

-- Chunks
create table chunks (
  id uuid primary key default gen_random_uuid(),
  document_id uuid references documents(id) on delete cascade,
  text text not null,
  embedding vector(384),
  page_number int,
  topic_id uuid,
  created_at timestamptz default now()
);
alter table chunks enable row level security;

-- Topics
create table topics (
  id uuid primary key default gen_random_uuid(),
  student_id uuid references students(id) on delete cascade,
  title text not null,
  source_doc uuid references documents(id),
  mastery_level int default 0,
  error_count int default 0,
  correct_streak int default 0,
  next_review_due timestamptz,
  last_reviewed timestamptz,
  created_at timestamptz default now()
);
alter table topics enable row level security;

-- Topic prerequisites
create table topic_prerequisites (
  topic_id uuid references topics(id) on delete cascade,
  prerequisite_id uuid references topics(id) on delete cascade,
  primary key (topic_id, prerequisite_id)
);
alter table topic_prerequisites enable row level security;

-- Sessions
create table sessions (
  id uuid primary key default gen_random_uuid(),
  student_id uuid references students(id) on delete cascade,
  started_at timestamptz default now(),
  ended_at timestamptz,
  duration_seconds int,
  questions_asked int default 0,
  correct_answers int default 0,
  topics_covered uuid[],
  difficulty_progression int[],
  weak_spots_at_close text[]
);
alter table sessions enable row level security;

-- Session events
create table session_events (
  id uuid primary key default gen_random_uuid(),
  session_id uuid references sessions(id) on delete cascade,
  topic_id uuid references topics(id),
  question text,
  student_answer text,
  was_correct boolean,
  difficulty_level int,
  hint_used boolean default false,
  created_at timestamptz default now()
);
alter table session_events enable row level security;

-- Vector similarity search function
create or replace function match_chunks(
  query_embedding vector(384),
  student_id_filter uuid,
  match_count int default 5
)
returns table (
  id uuid,
  text text,
  page_number int,
  similarity float
)
language sql stable
as $$
  select
    c.id,
    c.text,
    c.page_number,
    1 - (c.embedding <=> query_embedding) as similarity
  from chunks c
  join documents d on c.document_id = d.id
  where d.student_id = student_id_filter
  order by c.embedding <=> query_embedding
  limit match_count;
$$;

-- RLS safety net policies for the service role
create policy "service role only" on students using (false);
create policy "service role only" on documents using (false);
create policy "service role only" on chunks using (false);
create policy "service role only" on topics using (false);
create policy "service role only" on topic_prerequisites using (false);
create policy "service role only" on sessions using (false);
create policy "service role only" on session_events using (false);
