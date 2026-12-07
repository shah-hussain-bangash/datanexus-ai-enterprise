# Production Operations — OP-001
**Not production-ready until the following are demonstrated.**

## SLOs and operational ownership
Define ingestion freshness, successful event processing, query availability, dashboard latency and AI workflow completion. Set alert thresholds after measuring baselines.

The [local Portal API read benchmark](g4-portal-read-baseline.md) measures authenticated read latency and throughput with a synthetic data fixture.

## Observability
OpenTelemetry distributed traces, structured logs with redaction, service metrics, broker lag, data quality, model evaluation and cost dashboards.

The [local Portal API metrics endpoint](g4-portal-request-monitoring.md) reports per-route status and latency counts for an authorized operator.

## Incident runbooks
Provider outage/rate limit; stuck consumer group; schema incompatibility; lakehouse sink failure; compromised credential; agent retry storm; data deletion request.

## Backup and DR
Version datasets, encrypt backups, restore PostgreSQL/state, reconstruct materialized views, replay Kafka when allowed, and rehearse RTO/RPO. Document evidence from actual drills.

## Release readiness
Change approval, staged rollout, smoke tests, rollback runbook, incident contacts, license review and security sign-off.

The [local Portal API rollback drill](g5-portal-config-rollback.md) verifies
that sign-in recovers after restoring a known-good configuration.
