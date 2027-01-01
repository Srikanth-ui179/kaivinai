-- ==============================================================================
-- KAIVINAI — ROLLBACK SCRIPT FOR SUPABASE SECURITY ADVISOR REMEDIATION (SCOPED)
-- Target: Revert 'deploy/supabase/0002_remediate_rls.sql'
-- Scope: Strictly restricted to Kaivinai's 23 tables in public schema
-- Actions:
--   1. Disables Row Level Security (RLS) on Kaivinai's 23 public schema tables.
--   2. Restores standard Supabase PostgREST table-level grants (SELECT, INSERT,
--      UPDATE, DELETE) to 'anon' and 'authenticated' strictly on the 23 tables.
-- Limitations & Irreversible States:
--   - If any table had custom, granular permissions prior to remediation (e.g. read-only
--     SELECT on craft_traditions without write access), this rollback grants standard
--     table-level privileges.
--   - Does NOT affect other tables, extensions, routines, or sequences.
-- ==============================================================================

BEGIN;

-- ------------------------------------------------------------------------------
-- 1. Disable Row Level Security (RLS) on Kaivinai's 23 public schema tables
-- ------------------------------------------------------------------------------

-- Infrastructure Migration State
ALTER TABLE IF EXISTS public.alembic_version DISABLE ROW LEVEL SECURITY;

-- Core Taxonomy & Registries
ALTER TABLE IF EXISTS public.craft_traditions DISABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.embedding_models DISABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.materials DISABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.tools DISABLE ROW LEVEL SECURITY;

-- Identity, Governance & Sovereignty
ALTER TABLE IF EXISTS public.users DISABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.artisan_profiles DISABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.governance_audit_log DISABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.consent_deeds DISABLE ROW LEVEL SECURITY;

-- Media Evidence & Artifacts
ALTER TABLE IF EXISTS public.master_media_assets DISABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.media_segments DISABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.keyframes DISABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.transcripts DISABLE ROW LEVEL SECURITY;

-- Knowledge Claims, Lineages & Provenance
ALTER TABLE IF EXISTS public.claim_lineages DISABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.knowledge_claims DISABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.claim_versions DISABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.claim_relationships DISABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.claim_evidence_anchors DISABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.material_usages DISABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.tool_usages DISABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.review_events DISABLE ROW LEVEL SECURITY;

-- Vector Embeddings (Internal AI Indices)
ALTER TABLE IF EXISTS public.claim_embeddings_1024 DISABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.claim_embeddings_1536 DISABLE ROW LEVEL SECURITY;

-- Craft Lessons & Instructional Manuals (Visual Learning Platform)
ALTER TABLE IF EXISTS public.lessons DISABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.lesson_manuals DISABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.lesson_manual_chunks DISABLE ROW LEVEL SECURITY;

-- ------------------------------------------------------------------------------
-- 2. Restore PostgREST Table-Level Privileges strictly on Kaivinai's tables
-- Re-grants standard Supabase default table permissions if roles exist.
-- ------------------------------------------------------------------------------
DO $$
DECLARE
    t text;
    kaivinai_tables text[] := ARRAY[
        'alembic_version',
        'craft_traditions',
        'embedding_models',
        'users',
        'artisan_profiles',
        'governance_audit_log',
        'materials',
        'tools',
        'claim_lineages',
        'master_media_assets',
        'material_usages',
        'tool_usages',
        'knowledge_claims',
        'media_segments',
        'claim_embeddings_1024',
        'claim_embeddings_1536',
        'claim_relationships',
        'claim_versions',
        'consent_deeds',
        'keyframes',
        'review_events',
        'transcripts',
        'claim_evidence_anchors',
        'lessons',
        'lesson_manuals',
        'lesson_manual_chunks'
    ];
BEGIN
    FOREACH t IN ARRAY kaivinai_tables LOOP
        IF EXISTS (SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = t) THEN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.%I TO anon;', t);
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.%I TO authenticated;', t);
            END IF;
        END IF;
    END LOOP;
END
$$;

COMMIT;
