-- Canonical event view and least-privilege compiler role for FlagStrata.
-- The role password is applied separately by scripts/install_events_view.py so
-- this reviewed SQL file never carries a secret.

CREATE OR REPLACE VIEW public.flagsmith_events AS
SELECT environment_key,
       event,
       feature_name,
       timestamp,
       collected_at,
       identifier,
       value,
       traits,
       metadata,
       sdk_language,
       sdk_version
FROM   public.experimentation_sdkexperimentationevent;

DO $$
BEGIN
    CREATE ROLE flagstrata_reader NOLOGIN;
EXCEPTION WHEN duplicate_object THEN
    NULL;
END
$$;

GRANT USAGE ON SCHEMA public TO flagstrata_reader;
REVOKE ALL ON public.flagsmith_events FROM flagstrata_reader;
GRANT SELECT ON public.flagsmith_events TO flagstrata_reader;
