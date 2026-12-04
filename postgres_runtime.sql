-- Apply after import in the same transaction, with the dedicated login already created.
GRANT USAGE ON SCHEMA topic_radar TO topic_radar_app;
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA topic_radar TO topic_radar_app;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA topic_radar TO topic_radar_app;
DO $policy$
DECLARE tab record;
BEGIN
    FOR tab IN SELECT tablename FROM pg_tables WHERE schemaname = 'topic_radar' LOOP
        EXECUTE format('CREATE POLICY radar_backend ON topic_radar.%I TO topic_radar_app USING (true) WITH CHECK (true)', tab.tablename);
    END LOOP;
END
$policy$;
