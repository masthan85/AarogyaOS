# Configuration

All backend settings are defined once, in `services/api/app/core/config.py`, as environment variables with the prefix `AAROGYA_`. The API also reads a `.env` file from the directory it is started in (for the standard setup, `services/api/.env`). The table below was generated from that file, so it matches the code; `.env.example` in the repository root is a starting template that shows the most common settings but not all of them.

Two behaviours are worth knowing before you start. If a variable is absent, its default applies. If it is present but empty, the empty value applies. That matters for `AAROGYA_FIELD_ENCRYPTION_KEY`: with no variable at all, development uses a built-in key, but an explicitly empty value makes the API refuse to start. The example file now keeps both secrets commented out for that reason. Second, `AAROGYA_ENVIRONMENT=production` switches on strict validation (see "Production rules").

## Core and security

| Variable | Default | Meaning |
|---|---|---|
| `AAROGYA_ENVIRONMENT` | `development` | `development`, `test`, `staging` or `production`. Production changes validation, disables `/docs`, enables HSTS and refuses development providers. Staging is a test server on the internet for invented patients (see "Staging rules") |
| `AAROGYA_TEST_DATA_ONLY` | `false` | Staging only, and required there: `true` confirms that only invented patients will be entered |
| `AAROGYA_DEMO_PASSWORD` | empty | Staging only: the password `python -m app.cli demo-seed` gives the demo accounts (12 or more characters, not the published development password). Empty: the seed refuses to run on staging |
| `AAROGYA_DATABASE_URL` | `postgresql+psycopg://aarogya_app:aarogya_app@localhost:5432/aarogya` | SQLAlchemy URL. Must connect as a non-superuser role |
| `AAROGYA_JWT_SECRET` | development constant | Signs access tokens. At least 32 random characters in production |
| `AAROGYA_JWT_ALGORITHM` | `HS256` | Token signing algorithm |
| `AAROGYA_FIELD_ENCRYPTION_KEY` | development constant | Base64 of 32 random bytes. Encrypts patient identifiers, keys their lookup index, and, unless `AAROGYA_SEAL_KEYS` is set, keys the prescription seal. Back it up |
| `AAROGYA_FIELD_ENCRYPTION_PREVIOUS_KEYS` | empty | Comma-separated older keys, kept while data is re-encrypted after rotation and while old prescription seals must stay verifiable |
| `AAROGYA_SEAL_KEYS` | empty | Optional dedicated keys for the prescription seal: base64 of 32 random bytes each, comma separated. The first signs new seals; all are accepted when checking, together with keys derived from the field encryption key, so existing seals keep verifying. Set it before rotating the field key if you want seals to survive the rotation |
| `AAROGYA_ACCESS_TOKEN_MINUTES` | 15 | Access token lifetime, 1 to 60 |
| `AAROGYA_REFRESH_TOKEN_DAYS` | 14 | Refresh token lifetime, 1 to 90 |
| `AAROGYA_MAX_FAILED_LOGINS` | 5 | Failed attempts before an account locks (minimum 3) |
| `AAROGYA_LOCKOUT_MINUTES` | 15 | Lock duration |
| `AAROGYA_CORS_ORIGINS` | `[]` | JSON list of allowed origins. A wildcard is refused in production |
| `AAROGYA_REDIS_URL` | empty | Redis shared by every API process, for example `redis://redis:6379/0`: login and search rate limits, the live partial transcript line, and the one-connection-per-session claim. Empty keeps all of these in each process and only one process may serve recordings. If Redis cannot be reached, requests are allowed, partial lines are skipped and a warning is logged |
| `AAROGYA_LOGIN_ATTEMPTS_PER_MINUTE_PER_IP` | 60 | Per worker process; 0 turns the limit off |
| `AAROGYA_PATIENT_SEARCHES_PER_MINUTE_PER_USER` | 60 | Per worker process; 0 turns the limit off |
| `AAROGYA_MAX_REQUEST_BYTES` | 5000000 | Request body cap, 10 000 to 50 000 000 |
| `AAROGYA_LOG_LEVEL` | `INFO` | Python log level |
| `AAROGYA_METRICS_TOKEN` | empty | Bearer token for `/metrics`. Empty: open in development, disabled (404) in production |

## Speech

| Variable | Default | Meaning |
|---|---|---|
| `AAROGYA_SPEECH_PROVIDER` | empty (becomes `development` outside production) | `sarvam` or `development`. Production must choose explicitly |
| `AAROGYA_MEDASR_URL` | empty | Google Health's MedASR on your server, for evaluating dictation (`python -m app.speech.batch_eval`). Not used for consultation recordings. https, or http on a private network |
| `AAROGYA_SPEECH_FALLBACK_PROVIDER` | empty | Provider to try if the first is unavailable. In production it must also be an approved provider |
| `AAROGYA_PATIENT_DATA_PROVIDERS` | `[]` | JSON list of vendors with a signed data-processing agreement. Production refuses to start if any configured speech, model, embedding, translation or read-aloud provider is not listed |
| `AAROGYA_SINGLE_INSTANCE_GUARD` | on in production without Redis | Holds a database advisory lock so only one process serves recordings; any other reports `standby` on `/ready`. Off by default when `AAROGYA_REDIS_URL` is set, because live state is then shared |
| `AAROGYA_SARVAM_API_KEY` | empty | Registers the Sarvam provider. Also used for Sarvam translation, text-to-speech and chat |
| `AAROGYA_SARVAM_MODEL` | `saaras:v4` | Speech-to-text model |
| `AAROGYA_SARVAM_MODE` | `transcribe` | `transcribe`, `verbatim`, `translit` or `codemix` |
| `AAROGYA_SARVAM_USE_LANGUAGE_HINT` | false | Send the patient's language as a hint. Off because auto-detect did better in a live test |
| `AAROGYA_SARVAM_URL` | `wss://api.sarvam.ai/speech-to-text/ws` | Must be `wss://` in production |
| `AAROGYA_SARVAM_REST_URL` | `https://api.sarvam.ai` | Must be `https://` in production |
| `AAROGYA_SPEECH_MONITOR_INTERVAL_SECONDS` | 2 | How often the gateway re-checks consent and session state |
| `AAROGYA_SPEECH_MAX_SESSION_SECONDS` | 3600 | Hard limit on one recording, 60 to 14 400 |
| `AAROGYA_AUDIO_STORE` | `local` | Where retained audio is kept: `local` (encrypted files under the path below) or `s3` (encrypted objects in S3-compatible storage). Audio is always encrypted with the field key before it leaves the API |
| `AAROGYA_AUDIO_STORE_PATH` | `/tmp/aarogya-audio` | The local store; with `s3`, where an open recording is spooled before upload and where a failed upload waits to be retried. Use a persistent volume |
| `AAROGYA_AUDIO_S3_BUCKET` | empty | Bucket for `s3`; required with it |
| `AAROGYA_AUDIO_S3_PREFIX` | `audio/` | Prefix for object names |
| `AAROGYA_AUDIO_S3_ENDPOINT_URL` | empty | For S3-compatible services other than AWS; empty means AWS |
| `AAROGYA_AUDIO_S3_REGION` | empty | Region, for example `ap-south-1` |
| `AAROGYA_AUDIO_S3_SERVER_SIDE_ENCRYPTION` | empty | `AES256` or `aws:kms`: the service's own encryption, in addition to the API's |
| `AAROGYA_AUDIO_S3_KMS_KEY_ID` | empty | KMS key for `aws:kms` |

Storage credentials are never settings: the S3 client reads the standard AWS chain (`AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` from a secret manager, or better a role attached to the container).

## Language model, translation and read-aloud

| Variable | Default | Meaning |
|---|---|---|
| `AAROGYA_LLM_PROVIDER` | empty (becomes `development` outside production) | `sarvam`, `anthropic`, `self_hosted` or `development` |
| `AAROGYA_ANTHROPIC_API_KEY` | empty | Registers the Anthropic provider |
| `AAROGYA_ANTHROPIC_MODEL` | `claude-opus-5-5` | Model identifier sent to the API |
| `AAROGYA_SARVAM_LLM_MODEL` | `sarvam-105b` | Model used when the provider is `sarvam` |
| `AAROGYA_SELF_HOSTED_LLM_URL` | empty | OpenAI-compatible server (vLLM, Ollama). Checked at startup; a model name is then required |
| `AAROGYA_DOCUMENT_EXTRACTOR` | empty (off) | Reading outside reports: `medical_data_toolkit` (Google Health's Medical Data Toolkit, run as a service you host) or `development` (invents a report and never reads the file; refused in production). In production the value must also be in `AAROGYA_PATIENT_DATA_PROVIDERS` |
| `AAROGYA_DOCUMENT_EXTRACTOR_URL` | empty | The toolkit's address, for example `http://10.0.0.5:8080`. https, or plain http only on a private network or this machine |
| `AAROGYA_SELF_HOSTED_LLM_MODEL` | empty | Model name on that server |
| `AAROGYA_SELF_HOSTED_LLM_API_KEY` | empty | Optional key for that server |
| `AAROGYA_SELF_HOSTED_LLM_JSON_MODE` | false | Set true only if the server supports `response_format: json_object` |
| `AAROGYA_SELF_HOSTED_LLM_THINKING` | false | Lets a reasoning model (MedGemma 2, Gemma 4) reason before answering. Only the final answer is used; reasoning is never stored. Slower: raise `AAROGYA_LLM_TIMEOUT_SECONDS` |
| `AAROGYA_SELF_HOSTED_LLM_EXTRA_BODY` | `{}` | Server-specific request options as JSON, e.g. `{"top_p": 0.95}`. May not set `model`, `messages`, `stream` or `n` (refused at start-up) |
| `AAROGYA_EMBEDDING_PROVIDER` | empty (becomes `development` outside production) | Embeddings for reference search; only a development stand-in exists |
| `AAROGYA_LLM_TIMEOUT_SECONDS` | 60 | Per model call, up to 120 |
| `AAROGYA_AI_ANALYSES_PER_MINUTE` | 6 | Analysis runs per user; counted from database rows so correct across replicas |
| `AAROGYA_TRANSLATION_PROVIDER` | empty | `sarvam` or off |
| `AAROGYA_TTS_PROVIDER` | empty | `sarvam` or off |

Per-organisation switches (recording, AI, suggestions, audio retention, enabled languages, guardian age) are stored in the organisation's settings and edited in the app under Administration; they sit on top of these process-level settings.

## Production rules

With `AAROGYA_ENVIRONMENT=production` the API refuses to start unless: the JWT secret is not the development constant and is at least 32 characters; the field encryption key is not the development constant; the database URL does not use the development password; CORS origins do not include `*`; the Sarvam URLs use TLS. In addition, the development speech, language-model and embedding providers are refused, so a real provider must be chosen deliberately. `/docs` is disabled, HSTS is sent, and `/metrics` is disabled until a token is set.

## Staging rules

`AAROGYA_ENVIRONMENT=staging` is for a test server on the internet, where doctors try the app with invented patients (`docs/STAGING-CLOUDFLARE.md`). It applies production's security rules: the same checks on the JWT secret, field encryption key, database password, CORS and TLS, with `/docs` off, HSTS on, `/metrics` off without a token and the one-instance guard on unless Redis is set. It differs from production in three ways. It will not start without `AAROGYA_TEST_DATA_ONLY=true`. No provider is defaulted, but the development stand-ins may be chosen. Real providers do not need to be in `AAROGYA_PATIENT_DATA_PROVIDERS`, because no patient data may be entered, which is also why a staging server must never hold a real patient's details, voice or reports. `demo-seed` runs on staging only with `AAROGYA_DEMO_PASSWORD`.

## Docker Compose variables

These are read by `infrastructure/docker-compose.yml` (and the staging file `infrastructure/staging/docker-compose.yml`, which adds `CLOUDFLARE_TUNNEL_TOKEN` and documents its own variables in `staging.env.example`), not by the API directly: `POSTGRES_SUPERUSER_PASSWORD` and `AAROGYA_APP_DB_PASSWORD` (the second becomes the password of the `aarogya_app` role created by `infrastructure/postgres/init-app-role.sh`), plus pass-through of the `AAROGYA_*` values for the secrets and providers listed above. Compose also accepts `SARVAM_API_KEY` as an alias for `AAROGYA_SARVAM_API_KEY`. `infrastructure/dev.env` contains development-only values.

## Variables read by helper scripts

The scripts in `services/api/scripts` that call Sarvam (`sarvam_hello.py`, `sarvam_services_check.py`, `extraction_live_check.py`) read the key from an unprefixed `SARVAM_API_KEY` in the environment or in a `.env` at the repository root. `scripts/smoke_recording.py` and `loadtest.py` take a server URL as an argument and need `AAROGYA_DATABASE_URL` for seeding.

## Test configuration

`AAROGYA_TEST_ADMIN_URL` (default `postgresql+psycopg://postgres@localhost:5432/postgres`) must point at a PostgreSQL superuser. The test suite uses it to create an isolated `aarogya_test` database and a non-superuser role that the application connects as.

## Mobile app

| Variable | Meaning |
|---|---|
| `EXPO_PUBLIC_API_URL` | Base URL of the API. `http://10.0.2.2:8000` reaches the host from an Android emulator |
| `EXPO_PUBLIC_USE_MICROPHONE` | `1` uses the real microphone in a development or release build. Never run on a device yet |
| `EXPO_PUBLIC_SIMULATED_AUDIO` | `1` forces the scripted sample conversation in non-development builds |
| `EXPO_PUBLIC_TEST_SYSTEM` | `1` marks a build for the staging test server: a strip on every screen says to use invented patients only, and the build stops unless `EXPO_PUBLIC_API_URL` is an https:// address that is not a placeholder (`app.config.js`) |
| `EXPO_WEB_OUTPUT` | `single` exports the web app as a single page, for Cloudflare Pages (`scripts/build-pages.sh`). Unset keeps the static export the browser tests use |

Everything named `EXPO_PUBLIC_*` is compiled into the app and visible to anyone who has it. App identity (bundle and package id `in.aarogyaos.app`, scheme `aarogyaos`) is in `apps/mobile/app.json`; build-time checks are in `apps/mobile/app.config.js` and the test-build profiles in `apps/mobile/eas.json`.

## Secrets handling

Never commit real values. `.env` is ignored by git at every level. Generate secrets locally with the commands in `05-INSTALLATION-SETUP.md`, keep the field encryption key in a secret manager with an offline copy, and keep vendor keys out of the mobile app entirely: it never holds them.
