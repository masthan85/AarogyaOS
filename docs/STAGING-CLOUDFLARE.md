# Staging on Cloudflare: a test server for doctors

This sets up a test copy of AarogyaOS on the internet so that doctors can install the app on their phones, hold role-played consultations and see the live transcript and suggestions. It is not the production deployment in `11-DEPLOYMENT-GUIDE.md`, and it must never hold a real patient's details, voice or reports: there are no data-processing agreements with the speech or language-model vendors behind it. The API will not start in staging until you confirm that with `AAROGYA_TEST_DATA_ONLY=true`, and every screen of a test build says so.

## What runs where

```mermaid
flowchart LR
    PH["Phone app (test build)"] -->|HTTPS and WSS| CF["Cloudflare: api.your-domain.in"]
    WEB["Browser"] -->|HTTPS| PG["Cloudflare Pages: app.your-domain.in"]
    WEB -->|HTTPS| CF
    CF --> T["Cloudflare Tunnel"]
    subgraph VM["One small Linux server in India (no open ports)"]
      T --> API["API (one worker)"]
      API --> DB[("PostgreSQL")]
      API --> R[("Redis")]
      J["Scheduled jobs"] --> DB
    end
    API -.->|"only when you set the keys"| V["Sarvam (speech), Anthropic (suggestions)"]
```

| Part | Where | Notes |
|---|---|---|
| Domain, HTTPS, firewall | Cloudflare (free plan) | Your domain's DNS must be on Cloudflare |
| Web app | Cloudflare Pages | Desk roles and reviewing notes; it cannot record speech |
| API, database, jobs | One Linux server, run by `infrastructure/staging/docker-compose.yml` | Reached only through the tunnel; no port is opened |
| Phone app | Built by Expo's build service (EAS) | Android download link, or Google Play internal testing; iPhone through TestFlight |

The API cannot run on Cloudflare Workers: it is a Python server that needs PostgreSQL and WebSocket connections that stay open for a whole consultation, and it must run as exactly one process (`OPERATIONS.md`, "One live instance").

## 1. Accounts you need

- **Cloudflare**, with your domain added to it (Cloudflare can register one, or you point an existing domain's nameservers at Cloudflare).
- **A server provider** with an Indian region, for example AWS Lightsail (Mumbai) or DigitalOcean (Bangalore). A machine with 2 vCPUs, 4 GB of memory and 40 GB of disk is enough for a handful of testers. Check current prices with the provider.
- **Expo** (free) for building the phone app.
- Optional: **Google Play Console** (one-off fee) to invite testers through the Play Store, and the **Apple Developer Program** (yearly fee) for iPhones.
- For real speech and suggestions: a **Sarvam** API key and an **Anthropic** API key. Without them the server uses the stand-ins, which play no real speech.

Keep keys and passwords in the server's `.env` file only. Never put them in the app, in chat or in the repository.

## 2. Prepare the server

On a fresh Ubuntu 24.04 machine, signed in over SSH:

```bash
sudo apt-get update && sudo apt-get -y upgrade
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker "$USER"   # then sign out and back in
sudo ufw allow OpenSSH && sudo ufw --force enable   # SSH only; the tunnel needs no open port
git clone https://github.com/masthan85/AarogyaOS.git && cd AarogyaOS
```

For a private repository, give the server read access with a GitHub deploy key. Check out the branch you want to test (for example `main` once the staging work is merged).

## 3. Create the Cloudflare Tunnel

1. In the Cloudflare dashboard open **Zero Trust**, then **Networks**, **Tunnels**, **Create a tunnel**. Choose **Cloudflared** and name it `aarogya-staging`.
2. On the connector step, choose **Docker** and copy only the token (the long value after `--token`). It goes into `.env` as `CLOUDFLARE_TUNNEL_TOKEN`.
3. Add a **public hostname**: subdomain `api`, your domain, service type **HTTP**, URL **`api:8000`**. (`api` is the API container's name inside the compose network, which the tunnel container joins.)

WebSockets work through tunnels without extra settings. Do not put Cloudflare Access in front of `api.`: the phone app cannot pass an Access login.

## 4. Start the server

```bash
cd infrastructure/staging
cp staging.env.example .env
nano .env    # fill in every value; generate secrets with the commands at the top of the file
docker compose up -d --build
docker compose ps          # db, redis, api, jobs and tunnel should be Up; migrate exits after running
curl https://api.your-domain.in/ready    # {"status":"ready","migrations":"ok"}
```

Create the demo clinic. It uses `AAROGYA_DEMO_PASSWORD` for every demo account, never the published development password:

```bash
docker compose run --rm migrate python -m app.cli demo-seed
```

For real speech and suggestions, set in `.env`:

```
AAROGYA_SPEECH_PROVIDER=sarvam
AAROGYA_SARVAM_API_KEY=...
AAROGYA_LLM_PROVIDER=anthropic
AAROGYA_ANTHROPIC_API_KEY=...
```

then `docker compose up -d` again. Restarting interrupts any recording in progress.

## 5. Cloudflare settings for the domain

- **SSL/TLS**: mode Full. Turn on **Always Use HTTPS**.
- **Security, WAF, Rate limiting rules**: one rule for requests whose hostname is `api.your-domain.in` and path starts with `/api/v1/auth/login`, for example 5 requests per 10 seconds per IP, then block. The free plan allows one rule with a 10-second period and a 10-second block; the API also limits sign-in attempts and locks an account after repeated failures.
- If the phone app reports "Cannot reach the server" while the browser works, check **Security Events** for blocked app requests, and turn off Bot Fight Mode if it is the cause.

## 6. Web app on Cloudflare Pages

1. **Workers & Pages, Create, Pages, Connect to Git**, and choose the repository.
2. Build settings: root directory `apps/mobile`, build command `bash scripts/build-pages.sh`, output directory `dist`.
3. Environment variables: `EXPO_PUBLIC_API_URL` = `https://api.your-domain.in` (no `/api/v1` at the end) and `NODE_VERSION` = `22`.
4. Add a custom domain `app.your-domain.in`, then make sure `.env` on the server has `AAROGYA_CORS_ORIGINS=["https://app.your-domain.in"]` and run `docker compose up -d`.

The build adds headers that keep the app out of search engines and stop other sites framing it, and makes every address load the app. To limit who can even see the sign-in page, you can put Cloudflare Access (one-time PIN by email) in front of `app.` only.

## 7. The phone app

On your own computer, in `apps/mobile`:

```bash
npm install -g eas-cli
eas login
eas init        # links the app to your Expo account; commit the change it makes to app.json
```

Edit `eas.json` and replace `https://api.your-domain.in` with your API address. A test build refuses to build while it still points at a placeholder or at plain http.

**Android, by download link** (quickest):

```bash
eas build --platform android --profile staging
```

The build page gives a link and a QR code. A doctor opens it on an Android phone, downloads the app and allows the install when Android asks.

**Android, through Google Play internal testing** (no "unknown app" warning): create the app in Play Console, then

```bash
eas build --platform android --profile staging-store
eas submit --platform android --profile staging-store
```

The first upload to Play Console may have to be made by hand. Then add the doctors' Google accounts as internal testers and send them the opt-in link.

**iPhone**: `eas build --platform ios --profile staging-store`, then `eas submit --platform ios`, and invite the doctors in TestFlight. This needs the Apple Developer Program. Without it, test on Android first.

Every test build shows "Test system: use invented patients only" at the foot of each screen.

## 8. Accounts for the doctors

The demo accounts are enough for a first round: organisation `demo-clinic`, email `doctor@demo.example.com`, password = your `AAROGYA_DEMO_PASSWORD`, shared privately. For feedback you can attribute, sign in as `admin@demo.example.com`, open **Staff** and give each doctor their own account with the Doctor role. Give the testing guide, `DOCTOR-TEST-GUIDE.md`, to each doctor.

## 9. Updating, backups and switching off

- **Update**: `git pull`, then `docker compose up -d --build` in `infrastructure/staging`. Migrations run first; recordings in progress are interrupted.
- **Logs**: `docker compose logs -f api` (no patient content is logged; see `16-SECURITY.md`).
- **Backups** (test data, but still worth keeping between rounds), nightly from the server's crontab:

  ```
  15 2 * * * cd ~/AarogyaOS/infrastructure/staging && docker compose exec -T db pg_dump -U postgres -Fc aarogya | gpg --batch --symmetric --cipher-algo AES256 --passphrase-file ~/.backup-passphrase -o ~/backups/aarogya-$(date +\%F).dump.gpg
  ```

  Create `~/backups` and the passphrase file first, and keep a copy of `AAROGYA_FIELD_ENCRYPTION_KEY` away from the server.
- **Switch off**: `docker compose down` stops everything and keeps the data; `docker compose down -v` deletes the data too. Delete the tunnel in Cloudflare when the trial ends.

## 10. Troubleshooting

| Symptom | Check |
|---|---|
| `/ready` says `migrations_pending` | `docker compose logs migrate` |
| API container restarts | `docker compose logs api`: a missing or weak setting names itself (for example `AAROGYA_TEST_DATA_ONLY`) |
| Browser says it cannot reach the server | `AAROGYA_CORS_ORIGINS` must match the web address exactly, including `https://` |
| Phone app cannot reach the server | The build's `EXPO_PUBLIC_API_URL`, the tunnel's status in Zero Trust, and Cloudflare Security Events |
| Recording starts but no text appears | `AAROGYA_SPEECH_PROVIDER` and the Sarvam key; the patient's recording and transcription consents; the microphone permission on the phone |
| No suggestions | `AAROGYA_LLM_PROVIDER` and the Anthropic key; AI switched on in the clinic's policy; the patient's AI-processing consent |

## What has and has not been checked

The staging stack was started with Docker Compose in the development environment, without the tunnel. Checked there: migrations, `/ready`, `/docs` hidden, HSTS sent, CORS limited to the web address, the demo seed using the operator's password with the published one refused, the scheduled jobs, and the single-page web build signing in and opening patient pages against it. Not yet checked: the Cloudflare Tunnel and Pages themselves, an EAS build, and the microphone on a real phone (`DEVICE_TEST_PLAN.md`). Make the first doctor session a dry run with you.
