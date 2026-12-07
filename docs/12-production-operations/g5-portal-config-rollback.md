# G5 Portal API configuration rollback rehearsal

Use a local Docker engine and Python. Run from the repository root.

```powershell
docker build --tag datanexus-portal-rollback:local --file apps/api/Dockerfile .
$imageId = docker image inspect --format '{{.Id}}' datanexus-portal-rollback:local
python -m scripts.rehearse_portal_config_rollback --image-id $imageId
```

The drill uses one pinned image ID and generated sign-in credentials. It
starts a known-good configuration, verifies sign-in and the session identity,
then replaces it on the same loopback port with a configuration that lacks the
administrator password hash. The candidate still passes the health endpoint
but must fail the sign-in probe. The drill then replaces the candidate with
the known-good configuration and verifies sign-in again.

The result records the health and sign-in status for each step and the elapsed
time from rejection to verified recovery. Containers are removed when each
step finishes. The rehearsal uses disposable containers without host mounts
and does not read the project's portal credentials.

This exercise verifies local configuration rollback for the API. Production
acceptance still requires a staged release, image-version rollback, data
compatibility checks, ingress traffic verification, and operational sign-off.

## Local rehearsal recorded December 7, 2026

The same image and loopback port were used for all three phases. The candidate
passed health with HTTP 200 but returned HTTP 503 at sign-in. Restoring the
previous configuration returned HTTP 200 for sign-in and session identity
in 2.247 seconds from rejection. The rehearsal containers were removed.
