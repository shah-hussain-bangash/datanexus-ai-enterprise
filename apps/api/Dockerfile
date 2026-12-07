FROM python:3.12-slim
WORKDIR /opt/project/apps/api
COPY apps/api/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY apps/api/data.py apps/api/main.py apps/api/auth.py apps/api/login_throttle.py apps/api/audit_store.py apps/api/authorization.py apps/api/source_registry.py apps/api/tlc_manifest.py apps/api/tlc_reporting.py apps/api/tlc_quality.py apps/api/mta_observations.py apps/api/mta_monitor.py apps/api/mta_alert_history.py apps/api/mta_incident_review.py apps/api/mta_recovery_evidence.py ./
COPY apps/api/migrations/ ./migrations/
COPY apps/api/request_metrics.py ./
COPY apps/api/metrics_assistant.py apps/api/metrics_model_router.py ./
COPY apps/api/session_revocations.py apps/api/oidc.py apps/api/oidc_accounts.py ./
EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
