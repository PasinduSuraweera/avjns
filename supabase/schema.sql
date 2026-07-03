-- AVJNS knowledge-base store (SUPER PROMPT §6).
-- Postgres + pgvector. 384-d embeddings from all-MiniLM-L6-v2.

create extension if not exists vector;

create table if not exists kb_entries (
    id            text primary key,
    category_code int,
    category      text,
    topic         text,
    instrument    text,
    summary       text,
    content       jsonb,            -- full KB entry (key_points, victim_relevance, etc.)
    sources       jsonb,
    embedding     vector(384)
);

-- Approximate nearest-neighbour index (cosine).
-- NOTE: ivfflat needs data present before it is well-tuned; for a small KB this is fine.
create index if not exists kb_entries_embedding_idx
    on kb_entries using ivfflat (embedding vector_cosine_ops)
    with (lists = 100);

-- Optional category filter index for the RPC's WHERE clause.
create index if not exists kb_entries_category_code_idx
    on kb_entries (category_code);

-- ---------------------------------------------------------------------------
-- Cosine similarity match RPC.
-- Returns top-k by cosine similarity, optionally filtered by category_code.
-- Pass filter_category = NULL (or 0) to disable the category filter.
-- `similarity` is in [0,1] where 1 = identical (1 - cosine_distance).
-- ---------------------------------------------------------------------------
create or replace function match_kb_entries(
    query_embedding vector(384),
    match_count     int default 5,
    filter_category int default null
)
returns table (
    id            text,
    category_code int,
    category      text,
    topic         text,
    instrument    text,
    summary       text,
    content       jsonb,
    sources       jsonb,
    similarity    float
)
language sql stable
as $$
    select
        e.id,
        e.category_code,
        e.category,
        e.topic,
        e.instrument,
        e.summary,
        e.content,
        e.sources,
        1 - (e.embedding <=> query_embedding) as similarity
    from kb_entries e
    where filter_category is null
       or filter_category = 0
       or e.category_code = filter_category
    order by e.embedding <=> query_embedding
    limit match_count;
$$;
