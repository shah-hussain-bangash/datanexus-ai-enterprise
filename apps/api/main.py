"""Local signed-session API: not production SSO or RBAC."""
import os
import sqlite3
import time
import jwt
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from auth import authenticate, end_session, issue_token, oidc_account, oidc_enabled, require_user, session_db_path, settings, TTL_SECONDS
import oidc
import session_revocations
from authorization import require_local_evidence, require_permission, require_tenant
from data import read_event_summary, read_events
from source_registry import catalog as get_catalog, readiness as get_readiness
from tlc_manifest import available_downloads
from tlc_reporting import DEFAULT_REPORTING_MONTH, REPORTING_MONTHS, read_preview
from tlc_quality import quality_evidence
from metrics_assistant import answer_question
from metrics_model_router import route_question
from mta_observations import read_mta_observations
from mta_monitor import latest_monitor
from mta_alert_history import read_alert_history
from mta_incident_review import review_status
from mta_recovery_evidence import latest_recovery
from request_metrics import METRICS_PATH, RequestMetrics, RequestMetricsMiddleware
from login_throttle import throttle, WINDOW_SECONDS
from audit_store import enabled as audit_enabled, initialize as initialize_audit, record_event, recent_events
DB_PATH = os.getenv("DATANEXUS_SQLITE_PATH", "/opt/project/data/dev/aviation.sqlite3")
app = FastAPI(title="DataNexus Portal API", version="0.2.1")
request_stats = RequestMetrics()
app.add_middleware(RequestMetricsMiddleware, metrics=request_stats)

@app.on_event("startup")
def startup_storage():
    session_revocations.initialize(session_db_path())
    if oidc_enabled():
        oidc_account(None)  # Validate the mapping or open the provisioned store before serving requests.
        oidc.initialize(session_db_path())
    if audit_enabled():
        initialize_audit()

class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=1024)
@app.get("/health")
def health():
    return {"status": "ok", "service": "datanexus-portal-api", "version": "0.2.0"}
@app.post("/auth/login")
def login(payload: LoginRequest):
    if oidc_enabled():
        raise HTTPException(status_code=403, detail="Use enterprise sign-in")
    # Process-local backoff only; production identity must enforce distributed limits.
    if throttle.saturated(payload.username):
        record_event("auth_blocked", payload.username, os.getenv("DATANEXUS_ADMIN_TENANT", "demo"), "blocked")
        raise HTTPException(status_code=429, detail="Too many login attempts", headers={"Retry-After": str(WINDOW_SECONDS)})
    remaining = throttle.retry_after(payload.username)
    if remaining:
        record_event("auth_blocked", payload.username, os.getenv("DATANEXUS_ADMIN_TENANT", "demo"), "blocked")
        raise HTTPException(status_code=429, detail="Too many login attempts", headers={"Retry-After": str(remaining)})
    try:
        token = authenticate(payload.username, payload.password)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="Local sign-in not configured") from exc
    if not token:
        record_event("auth_login", payload.username, os.getenv("DATANEXUS_ADMIN_TENANT", "demo"), "failure")
        throttle.failure(payload.username)
        raise HTTPException(status_code=401, detail="Invalid credentials")
    record_event("auth_login", payload.username, os.getenv("DATANEXUS_ADMIN_TENANT", "demo"), "success")
    throttle.success(payload.username)
    return {"access_token": token, "token_type": "bearer", "expires_in": TTL_SECONDS}


class OIDCCompletion(BaseModel):
    attempt: str = Field(min_length=1, max_length=128)
    state: str = Field(min_length=1, max_length=128)
    code: str = Field(min_length=1, max_length=4096)


@app.post("/auth/oidc/start")
def oidc_start():
    try:
        return oidc.start()
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(503, "Enterprise sign-in unavailable") from exc


@app.post("/auth/oidc/finish")
def oidc_finish(payload: OIDCCompletion):
    try:
        subject, expiry = oidc.finish(payload.attempt, payload.state, payload.code)
        account, generation = oidc_account(subject)
        if account is None:
            raise HTTPException(403, "OIDC account is not authorized for this portal")
        secret, _, _, _ = settings()
        now = int(time.time())
        ttl = min(TTL_SECONDS, expiry - now)
        if ttl <= 0:
            raise HTTPException(401, "Provider identity expired")
        token = issue_token(account.username, account.role, account.tenant_id, secret, now,
                            oidc_subject=subject, generation=generation, ttl=ttl)
        record_event("auth_login", account.username, account.tenant_id, "success")
        return {"access_token": token, "expires_in": ttl}
    except jwt.PyJWTError as exc:
        raise HTTPException(401, "Provider identity rejected") from exc
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, RuntimeError) as exc:
        raise HTTPException(503, "Enterprise sign-in unavailable") from exc


@app.post("/auth/logout", status_code=204, dependencies=[Depends(end_session)])
def logout():
    return Response(status_code=204)
@app.get("/auth/me")
def me(user: dict = Depends(require_user)):
    return user
@app.get("/api/v1/events")
def events(limit: int = Query(100, ge=1, le=500), q: str = Query("", max_length=80), tenant_id: str | None = Query(None, max_length=100), user: dict = Depends(require_permission("aviation:read"))):
    try:
        return read_events(DB_PATH, limit=limit, query=q, tenant_id=require_tenant(user, requested_tenant=tenant_id))
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=503, detail="Local event database unavailable") from exc
@app.get("/api/v1/overview")
def overview(user: dict = Depends(require_permission("overview:read"))):
    try:
        return {
            "events": read_event_summary(DB_PATH, tenant_id=require_tenant(user)),
            "environment": "local-development",
            "workspace": {"role": user["role"], "tenant_id": user["tenant_id"], "username": user["username"],
                          "auth_mode": "oidc" if oidc_enabled() else "password"},
            "systems": [
                {"name": "Kafka event backbone", "key": "kafka", "status": "not_instrumented"},
                {"name": "Spark processing", "key": "spark", "status": "not_instrumented"},
                {"name": "Iceberg / REST catalog", "key": "iceberg", "status": "not_instrumented"},
                {"name": "S3-compatible object storage", "key": "s3", "status": "not_instrumented"},
            ],
            "limitations": [
                "SQLite counts do not indicate streaming or object-store health.",
                "Portal roles and tenant assignments are configured for the local environment.",
                "Infrastructure telemetry and immutable enterprise audit trails remain future phases.",
            ],
        }
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=503, detail="Local event database unavailable") from exc
@app.get("/api/v1/quality")
def quality(user: dict = Depends(require_permission("quality:read"))):
    try:
        return {"events": read_event_summary(DB_PATH, tenant_id=user["tenant_id"]),
                "checks": [
                    {"name": "Primary-key uniqueness in sampled tenant events", "status": "sample_only"},
                    {"name": "Coordinate availability in sampled tenant events", "status": "sample_only"},
                    {"name": "Iceberg snapshot audit", "status": "not_connected"},
                ]}
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=503, detail="Local event database unavailable") from exc

@app.get("/api/v1/audit")
def audit_events(limit: int = Query(50, ge=1, le=100), user: dict = Depends(require_permission("audit:read"))):
    try:
        return {"events": recent_events(require_tenant(user), limit=limit)}
    except (OSError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail="Audit journal unavailable") from exc

@app.get("/api/v1/catalog")
def source_catalog(user: dict = Depends(require_permission("catalog:read"))):
    return get_catalog(require_tenant(user))

@app.get("/api/v1/readiness")
def source_readiness(user: dict = Depends(require_permission("readiness:read"))):
    return get_readiness(require_tenant(user))

@app.get(METRICS_PATH)
def request_metrics(response: Response, user: dict = Depends(require_permission("operations:read"))):
    require_tenant(user, requested_tenant=os.getenv("DATANEXUS_ADMIN_TENANT", "demo"))
    response.headers["Cache-Control"] = "no-store"
    return request_stats.snapshot()

@app.get("/api/v1/nyc-tlc/bronze")
def nyc_tlc_bronze(user: dict = Depends(require_local_evidence)):
    tenant = require_tenant(user)
    return {"tenant_id":tenant,"source":"nyc_tlc_yellow_taxi","state":"local_bronze_inventory_only",
            "downloads":available_downloads(os.getenv("DATANEXUS_DATA_ROOT", "/opt/project/data/dev")),
            "caveat":"Raw checksummed Parquet is NOT validated row data, Gold analytics or live data."}

@app.get("/api/v1/nyc-tlc/reporting")
def nyc_tlc_reporting(
    month: str = DEFAULT_REPORTING_MONTH,
    user: dict = Depends(require_local_evidence),
):
    tenant = require_tenant(user)
    if month not in REPORTING_MONTHS:
        raise HTTPException(status_code=422, detail="Unsupported local reporting month")
    try:
        snapshot = read_preview(os.getenv("DATANEXUS_DATA_ROOT", "/opt/project/data/dev"), month)
        return {"tenant_id": tenant, **snapshot}
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise HTTPException(status_code=503, detail="Local historical reporting evidence unavailable") from exc

@app.get("/api/v1/nyc-tlc/quality")
def nyc_tlc_quality(month: str = DEFAULT_REPORTING_MONTH, user: dict = Depends(require_local_evidence)):
    tenant = require_tenant(user)
    if month not in REPORTING_MONTHS:
        raise HTTPException(status_code=422, detail="Unsupported local reporting month")
    try:
        evidence = quality_evidence(os.getenv("DATANEXUS_DATA_ROOT", "/opt/project/data/dev"), requested_month=month)
        return {"tenant_id": tenant, **evidence}
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise HTTPException(status_code=503, detail="Local historical quality evidence unavailable") from exc


class MetricsQuestion(BaseModel, extra="forbid"):
    question: str = Field(min_length=1, max_length=160)


@app.post("/api/v1/nyc-tlc/metrics-assistant")
def nyc_tlc_metrics_assistant(
    payload: MetricsQuestion,
    request: Request,
    response: Response,
    month: str = DEFAULT_REPORTING_MONTH,
    user: dict = Depends(require_local_evidence),
):
    response.headers["Cache-Control"] = "no-store"
    if month not in REPORTING_MONTHS or len(request.query_params.getlist("month")) > 1:
        raise HTTPException(status_code=422, detail="Unsupported local reporting month")
    try:
        return answer_question(
            payload.question,
            lambda: read_preview(os.getenv("DATANEXUS_DATA_ROOT", "/opt/project/data/dev"), month),
            route=route_question,
            source_month=month,
        )
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise HTTPException(status_code=503, detail="Local historical reporting evidence unavailable") from exc


@app.get("/api/v1/mta/observations")
def mta_observations(user: dict = Depends(require_local_evidence)):
    tenant = require_tenant(user)
    try:
        evidence = read_mta_observations(os.getenv("DATANEXUS_DATA_ROOT", "/opt/project/data/dev"))
        return {"tenant_id":tenant, **evidence}
    except (OSError, ValueError, TypeError, sqlite3.Error) as exc:
        raise HTTPException(status_code=503,detail="Local MTA aggregate observations unavailable") from exc

@app.get("/api/v1/mta/monitor")
def mta_monitor(user: dict = Depends(require_local_evidence)):
    tenant = require_tenant(user)
    try:
        report = latest_monitor(os.getenv("DATANEXUS_DATA_ROOT", "/opt/project/data/dev"))
        return {"tenant_id":tenant,**report}
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error) as exc:
        raise HTTPException(status_code=503,detail="Local MTA monitoring evidence unavailable") from exc

@app.get("/api/v1/mta/alert-history")
def mta_alert_history(user: dict = Depends(require_local_evidence)):
    tenant = require_tenant(user)
    try:
        history = read_alert_history(os.getenv("DATANEXUS_DATA_ROOT", "/opt/project/data/dev"))
        return {"tenant_id":tenant,**history}
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error) as exc:
        raise HTTPException(status_code=503,detail="Local MTA alert history unavailable") from exc

@app.get("/api/v1/mta/incident-reviews")
def mta_incident_reviews(user: dict = Depends(require_local_evidence)):
    tenant = require_tenant(user)
    try:
        evidence = review_status(os.getenv("DATANEXUS_DATA_ROOT", "/opt/project/data/dev"))
        return {"tenant_id":tenant,**evidence}
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise HTTPException(status_code=503,detail="Local MTA incident review evidence unavailable") from exc

@app.get("/api/v1/mta/recovery")
def mta_recovery(user: dict = Depends(require_local_evidence)):
    tenant = require_tenant(user)
    try:
        evidence = latest_recovery(os.getenv("DATANEXUS_DATA_ROOT", "/opt/project/data/dev"))
        return {"tenant_id":tenant,**evidence}
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error) as exc:
        raise HTTPException(status_code=503,detail="Local MTA recovery evidence unavailable") from exc
