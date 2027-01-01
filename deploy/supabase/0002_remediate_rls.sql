-- ==============================================================================
-- KAIVINAI — SUPABASE SECURITY ADVISOR REMEDIATION (SCOPED)
-- Target: Resolve 'rls_disabled_in_public' across 23 Kaivinai tables in public schema
-- Scope: Strictly restricted to Kaivinai's 23 tables (Zero routine or extension disruption)
-- Posture: Zero-Bypass Defense-in-Depth (Deny direct PostgREST Data API access)
-- Reversible: See deploy/supabase/0002_rollback_rls.sql
-- ==============================================================================

BEGIN;

-- ------------------------------------------------------------------------------
-- 1. Enable Row Level Security (RLS) on Kaivinai's 23 public schema tables
-- Once enabled without permissive policies, PostgreSQL enforces default DENY ALL
-- for roles that do not hold BYPASSRLS (e.g., PostgREST 'anon' and 'authenticated').
-- Direct backend connections via 'postgres' (which holds BYPASSRLS) retain full access.
-- ------------------------------------------------------------------------------

-- Infrastructure Migration State
ALTER TABLE IF EXISTS public.alembic_version ENABLE ROW LEVEL SECURITY;

-- Core Taxonomy & Registries
ALTER TABLE IF EXISTS public.craft_traditions ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.embedding_models ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.materials ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.tools ENABLE ROW LEVEL SECURITY;

-- Identity, Governance & Sovereignty (Critical Sensitivity)
ALTER TABLE IF EXISTS public.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.artisan_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.governance_audit_log ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.consent_deeds ENABLE ROW LEVEL SECURITY;

-- Media Evidence & Artifacts
ALTER TABLE IF EXISTS public.master_media_assets ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.media_segments ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.keyframes ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.transcripts ENABLE ROW LEVEL SECURITY;

-- Knowledge Claims, Lineages & Provenance
ALTER TABLE IF EXISTS public.claim_lineages ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.knowledge_claims ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.claim_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.claim_relationships ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.claim_evidence_anchors ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.material_usages ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.tool_usages ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.review_events ENABLE ROW LEVEL SECURITY;

-- Vector Embeddings (Internal AI Indices)
ALTER TABLE IF EXISTS public.claim_embeddings_1024 ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.claim_embeddings_1536 ENABLE ROW LEVEL SECURITY;

-- Craft Lessons & Instructional Manuals (Visual Learning Platform)
ALTER TABLE IF EXISTS public.lessons ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.lesson_manuals ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.lesson_manual_chunks ENABLE ROW LEVEL SECURITY;

-- ------------------------------------------------------------------------------
-- 2. Revoke PostgREST Privileges strictly on Kaivinai's tables
-- Scoped specifically to Kaivinai objects.
-- Does NOT revoke schema-wide routines/functions (preserving extension routines
-- such as pgvector '<=>' operators or uuid-ossp functions in schema public).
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
                EXECUTE format('REVOKE ALL ON TABLE public.%I FROM anon;', t);
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                EXECUTE format('REVOKE ALL ON TABLE public.%I FROM authenticated;', t);
            END IF;
        END IF;
    END LOOP;
END
$$;

COMMIT;
