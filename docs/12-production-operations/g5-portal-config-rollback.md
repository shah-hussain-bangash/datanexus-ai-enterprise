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

## Image-version rollback

Build two local images using the command above with distinct tags, then inspect
each image to get its immutable ID. Use a revision with request monitoring
for the known-good image and an earlier revision without it for the candidate.

```powershell
python -m scripts.rehearse_portal_config_rollback --image-id $knownGood --candidate-image-id $candidate
```

The three phases use the same synthetic account and loopback port. The probe
checks health, sign-in, session identity, and authenticated request metrics.
The candidate must pass health and sign-in and return HTTP 404 for metrics.
The known-good image must return HTTP 200 for metrics and report the probe routes.

On December 7, 2026, the local drill built the known-good image from revision
`ae665cf` and used `04a2a7f` for the candidate. Health, sign-in, and identity
returned HTTP 200 on both images. Metrics returned HTTP 200, 404, and 200
across the baseline, candidate, and restoration. Recovery took 1.688 seconds,
and the rehearsal containers were removed.
