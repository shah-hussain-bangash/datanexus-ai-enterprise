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

## Rollback through the web entry point

Build the Next.js image from `apps/web/Dockerfile` and an API image from
`apps/api/Dockerfile`. Inspect both images to obtain their immutable IDs.
Run the drill with a local Docker engine:

```powershell
python -m scripts.rehearse_portal_web_rollback --web-image-id $web --api-image-id $api
```

If Docker cannot allocate a bridge subnet from its default pools, pass
`--subnet` with an unused private IPv4 subnet.

One Next.js container stays available on loopback. The script signs in once
through the web endpoint, then replaces the API behind it with a configuration
that points to a missing event database. Session identity stays available.
The original configuration restores access to the read-only synthetic event
fixture. The test verifies the correct tenant and compares the retained session
cookie before and after restoration. The API publishes no host port.

On December 7, 2026, session identity and the overview endpoint returned HTTP 200
in all three phases. The configured event count was one before the failure,
unavailable during the candidate phase, and one again after 1.479
seconds. The session cookie was reused, and the test containers and bridge
network were removed. This exercise used local HTTP and synthetic data.

### Restore the event database from backup

The web drill now takes a SQLite backup before the configuration change and
restores it into a fresh directory. It runs SQLite's integrity check on the
backup and restored copy, mounts the restored copy read-only, and compares
the source backup checksum after recovery. The same signed-in Portal session
must retrieve the original event for its tenant through the event list.

In the December 7, 2026 storage drill, the backup checksum matched and the
restored Portal returned one event for the signed-in tenant. Recovery took
1.498 seconds from detecting unavailable data to verifying data and identity
through the web entry point. This drill uses synthetic SQLite data.

### HTTPS and session cookie rehearsal

For HTTPS, use a production-mode Next.js image. The Portal Dockerfile starts
in development mode by default. Build the web base and extend it for the drill.

```powershell
docker build --file apps/web/Dockerfile --tag datanexus-web-rollback:local .
@'
FROM datanexus-web-rollback:local
RUN npm run build
CMD ["npm","run","start"]
'@ | docker build --tag datanexus-web-rollback-prod:local -
docker pull nginx:alpine
$web = docker image inspect --format '{{.Id}}' datanexus-web-rollback-prod:local
$proxy = docker image inspect --format '{{.Id}}' nginx:alpine
```

Use a temporary loopback certificate and key for `127.0.0.1`, with the IP in
the certificate's subject alternative name. Supply the PEM files and image IDs
to the runner. The certificate is trusted only by this test client.

```powershell
python -m scripts.rehearse_portal_web_rollback --web-image-id $web --api-image-id $api --tls-proxy-image-id $proxy --tls-certificate local.crt --tls-key local.key
```

On December 7, 2026, the local HTTPS drill verified the certificate and
confirmed that sign-in set a `Secure`, `HttpOnly`, `SameSite=Strict` session
cookie. The same session read the restored tenant event in
1.452 seconds. Only the local HTTPS proxy had a published port.

The [Portal recovery rehearsal workflow](../../.github/workflows/portal-recovery.yml)
runs the configuration rollback and HTTPS database restore on relevant pull
requests. The HTTPS step checks the signed-in session and tenant data after
restoration. A final step checks that the rehearsal containers and network
were removed.

### Signed-out sessions after API replacement

The web drill mounts a temporary session store across API replacements.
After data recovery it signs out through the Portal and checks that the
client cookie was cleared. The drill then starts a fresh API container with
the same session store. On December 7, 2026, the original test session
returned HTTP 401 for both identity and the tenant event list after that
replacement. This checks the local single-host revocation store.

The drill also backs up the session store after sign-out and restores it into
a separate directory. It verifies SQLite integrity and checks that the backup
checksum stays unchanged. In the December 7, 2026 HTTPS run, the restored
store still rejected the signed-out session. A fresh sign-in could read the
expected tenant event.
