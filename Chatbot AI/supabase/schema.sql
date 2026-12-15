begin;

-- Mengaktifkan pgvector untuk menyimpan dan mencari embedding.
create extension if not exists vector with schema extensions;

-- Menyimpan dokumen yang dipakai chatbot untuk pencarian.
create table if not exists public.chatbot_documents (
    knowledge_source text not null check (knowledge_source in ('backend', 'dummy')),
    embedding_profile text not null,
    document_id text not null,
    title text not null,
    category text not null,
    content text not null,
    revision timestamptz not null,
    embedding extensions.vector(768) not null,
    primary key (knowledge_source, embedding_profile, document_id)
);

-- Mencari dokumen terdekat dengan filter kategori opsional.
create or replace function public.match_chatbot_documents(
    p_knowledge_source text,
    p_embedding_profile text,
    p_query_embedding extensions.vector(768),
    p_categories text[] default null,
    p_match_count integer default 5
)
returns table (
    id text,
    title text,
    category text,
    content text,
    similarity double precision
)
language sql
stable
security invoker
set search_path = ''
as $$
    select
        d.document_id as id,
        d.title,
        d.category,
        d.content,
        1.0::double precision - (
            d.embedding operator(extensions.<=>) p_query_embedding::extensions.vector(768)
        ) as similarity
    from public.chatbot_documents as d
    where d.knowledge_source = p_knowledge_source
      and d.embedding_profile = p_embedding_profile
      and (coalesce(cardinality(p_categories), 0) = 0 or d.category = any(p_categories))
    order by d.embedding operator(extensions.<=>) p_query_embedding::extensions.vector(768), d.document_id
    limit greatest(1, least(coalesce(p_match_count, 5), 50))
$$;

-- Memberi akses Data API kepada layanan chatbot.
alter table public.chatbot_documents enable row level security;

revoke all on table public.chatbot_documents from public, anon, authenticated;
grant select, insert, update, delete on table public.chatbot_documents to service_role;

revoke all on function public.match_chatbot_documents(
    text, text, extensions.vector, text[], integer
) from public, anon, authenticated;

grant execute on function public.match_chatbot_documents(
    text, text, extensions.vector, text[], integer
) to service_role;

commit;
