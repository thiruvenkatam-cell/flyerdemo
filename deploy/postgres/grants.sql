-- Applied after every migration by the `migrate` service (runs as flyer_owner).
-- Runtime role gets data access only; it cannot alter schema, and cannot rewrite the audit trail.
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO flyer_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO flyer_app;
REVOKE UPDATE, DELETE, TRUNCATE ON audit_logs FROM flyer_app;       -- append-only audit log
REVOKE UPDATE, DELETE, TRUNCATE ON shipment_events FROM flyer_app;  -- append-only tracking history
REVOKE ALL ON alembic_version FROM flyer_app;
GRANT SELECT ON alembic_version TO flyer_app;                       -- health check reads the revision
