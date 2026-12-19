# Deployment

This guide is for running ExpertBridge AI for real users on one server in your own network. For development on your own computer, use the README instead. The two setups are separate: different Compose files, project names, volumes and secrets, so one never touches the other's data.

> The production setup was built in slice 6.12. It runs on one machine and has been checked on a local network. It has not been put on the public internet. Read [Security review](security-review.md) before you do that.

## What is different from development

| | Development (`docker-compose.yml`) | Production (`docker-compose.prod.yml`) |
|---|---|---|
| Address | `http://localhost:3000` | `https://SITE_ADDRESS`, through Caddy |
| Open ports | website, API and database, on this computer only | 80 and 443 (Caddy) only. The API, database, Redis, Chroma and MinIO have no published port |
| Secrets | in `.env` | one file per secret in `./secrets`, given to the containers as Docker secrets |
| Files | a Docker volume | MinIO, an S3-compatible store, in a private bucket |
| Database migrations | at every start | at every start |
| Backups | none | a compressed copy of the database every day, kept for 14 days |
| Demo accounts and data | yes | refused. The first administrator is created with a command |
| Images | with test tools | without test tools |
| Simulated AI answers | allowed | refused |

`APP_ENV=production` also turns on secure cookies, hides the API reference (`/docs`), and hides the parts list on the public health check.

## What you need

- A computer with Docker (Docker Desktop on Windows and macOS, Docker Engine with the Compose plugin on Linux), 8 GB of memory and 15 GB of free disk space.
- Python 3.11 or newer, for the script that creates the secrets.
- A name or address people use to open the site, for example `expertbridge.local`, or the computer's address on the network.
- A model server that people's questions may be sent to (see [The AI model](#the-ai-model)).

## Install

Run these in the project folder.

1. **Create the secrets.** This writes random values into `./secrets`, one file each: the session key, the database password and address, and the MinIO user and password. Existing files are kept, so it is safe to run again. The values are never printed.

   ```bash
   python scripts/prod_secrets.py
   ```

   The folder is in `.gitignore`. Keep a copy of it with your backups: without `secrets/postgres_password` and `secrets/secret_key`, a backup cannot be used.

2. **Write the settings.**

   ```bash
   cp .env.prod.example .env.prod
   ```

   Fill in `SITE_ADDRESS` and the AI model lines. Each line is explained in the file. Secrets never go into `.env.prod`.

3. **Start.**

   ```bash
   docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build --wait
   ```

   The first start downloads and builds a lot and can take 30 minutes. The `migrate` and `minio-init` containers run once and stop; that is expected.

4. **Create the first administrator.** Production refuses the demo accounts. The password is asked for twice and never appears on the command line:

   ```bash
   docker compose -f docker-compose.prod.yml --env-file .env.prod run --rm migrate \
       python -m app.create_admin --email admin@your-company.example --name "Your Name"
   ```

   Then sign in at `https://SITE_ADDRESS`, and invite everyone else under **People**. Each invitation is a single-use link that the administrator passes on (D22). Self-registration is off unless you switch it on.

5. **Check.** Open **System status** and press **Send test message**. The **Configuration** page shows which secrets are set (never their values), the AI model and the prompt version.

## HTTPS

Caddy serves the site over HTTPS and sends HTTP visitors to HTTPS.

- **On a company or home network** (`CADDY_TLS=internal`, the default), Caddy makes its own certificate. Browsers warn about it until they trust Caddy's root certificate once. To get the certificate:

  ```bash
  docker compose -f docker-compose.prod.yml cp caddy:/data/caddy/pki/authorities/local/root.crt caddy-root.crt
  ```

  Install `caddy-root.crt` as a trusted root certificate on each computer that opens the site (on Windows: double-click it, **Install certificate**, **Local machine**, **Trusted Root Certification Authorities**).

- **With a public domain name** that points to this server, put an email address in `CADDY_TLS`. Caddy then gets a Let's Encrypt certificate by itself. Ports 80 and 443 must be reachable from the internet for that.

If ports 80 or 443 are used by another program, set `HTTP_PORT` and `HTTPS_PORT`, and `HTTPS_PORT_SUFFIX=:8443` (with the new port) so that sign-in accepts the address.

## The AI model

The model runs outside these containers, as in development.

- **A model server on the same computer** (for example vLLM, Ollama or llama.cpp): `LOCAL_LLM_BASE_URL=http://host.docker.internal:PORT/v1`. `localhost` would mean the container itself.
- **A model server elsewhere on the network**, such as the college club server: `LOCAL_LLM_BASE_URL=http://ADDRESS:PORT/v1`. The server must accept connections from this computer. If it is reached through Tailscale, the computer running Docker must be on the same tailnet; the containers then reach it through the host.
- **A key for the model server** goes into `secrets/local_llm_api_key`, never into `.env.prod`.

Find the exact model name at `http://ADDRESS:PORT/v1/models`, and put it in `LOCAL_LLM_MODEL`.

### Switching to Google Gemini

Use this only if the organisation accepts that questions and company passages are then sent to Google.

1. Put the key into `secrets/gemini_api_key` (one line, nothing else).
2. In `.env.prod`: `LLM_PROVIDER=gemini` and `GEMINI_MODEL=` the model name, for example `gemini-2.5-flash`.
3. Restart: `docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --wait`.
4. Check on **System status** and **Configuration** that the provider changed.

To switch back, set `LLM_PROVIDER=local` and restart. Every AI answer stores the provider, model and prompt version it came from, so the **Organisation figures** page shows helpfulness for each one separately.

## Email

Optional. Without it, administrators pass invitation and reset links on by hand.

1. Run `python scripts/prod_secrets.py` again if you installed before Phase 7. It adds the empty file `secrets/smtp_password`, which Compose needs even when you do not use email.
2. Put the mail server's password into that file.
3. Set `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY`, `SMTP_USER` and `EMAIL_FROM` in `.env.prod`, and start again.

The **Configuration** page then shows "Email: on". Emails hold only what the notification says, never the text of replies, notes or reasons.

## Files

Uploaded documents, ticket attachments and profile pictures are kept in MinIO, in the private bucket `expertbridge`. MinIO has no published port and its web console is off. The application reads a file and passes it on only after its own access check, so nobody downloads from MinIO directly. For an operator, the file store can also make a signed link that works for five minutes (`S3FileStorage.signed_url`).

To use another S3-compatible store instead, set `S3_ENDPOINT_URL`, `S3_BUCKET` and `S3_REGION` in `.env.prod`, put its keys into `secrets/minio_user` and `secrets/minio_password`, and remove the `minio` and `minio-init` services.

## Backups

The `backup` container writes `backups/expertbridge-<time>.dump` every day, with a `.sha256` checksum beside it, and deletes copies older than `BACKUP_KEEP_DAYS` (14). Copy the `backups` folder, the `secrets` folder and a MinIO export to another disk regularly: a backup on the same disk does not survive a broken disk.

To make one now:

```bash
docker compose -f docker-compose.prod.yml exec backup sh -c 'pg_dump -Fc -f /backups/manual.dump'
```

**Restore** (this replaces the current database; stop the application first):

```bash
docker compose -f docker-compose.prod.yml stop backend worker frontend
docker compose -f docker-compose.prod.yml cp backups/expertbridge-XXXX.dump postgres:/tmp/restore.dump
docker compose -f docker-compose.prod.yml exec postgres \
    pg_restore -U expertbridge -d expertbridge --clean --if-exists /tmp/restore.dump
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --wait
```

Check the checksum first with `sha256sum -c expertbridge-XXXX.dump.sha256`. The search index (Chroma) is not backed up: it is rebuilt from the documents with `docker compose -f docker-compose.prod.yml exec backend python -m app.reindex`. Uploaded files are backed up with `mc mirror` from MinIO, or by copying the `minio` volume.

## Updates

```bash
git pull
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build --wait
```

Make a backup first. When you update from a version before Phase 7, run `python scripts/prod_secrets.py` before starting: it adds one new file and keeps the others. Migrations run at start and only add to the database.

## Privacy settings to choose

Before real use, an administrator decides on the **Privacy** page:

- How long conversations, notifications, finished tickets and audit entries are kept. All are kept for ever by default. The page shows how much a policy would remove before it is applied, and the job runs every night.
- Whether administrators may open private conversations (off by default, D17; every opening is audited when on).

## Sign-in limit

Caddy and the website's server pass the visitor's address on in `X-Forwarded-For`. The backend believes that header only from the private network of this setup (`TRUSTED_PROXIES`), so the per-address sign-in limit applies to each visitor and cannot be avoided by sending a made-up header.

## Stopping

```bash
docker compose -f docker-compose.prod.yml stop      # stop, keep everything
docker compose -f docker-compose.prod.yml down      # remove containers, keep data
```

`down --volumes` deletes the database, files and search index. Do not use it unless you mean to.
