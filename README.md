<div align="center">

# PYDDOS — ThreatPulse

**Near-Real-Time DDoS Threat Intelligence & Visualization Platform**

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-007ACC?style=for-the-badge&logo=typescript&logoColor=white)
![Vite](https://img.shields.io/badge/Vite-646CFF?style=for-the-badge&logo=vite&logoColor=white)
![WebSocket](https://img.shields.io/badge/WebSocket-010101?style=for-the-badge&logo=socket.io&logoColor=white)
![Three.js](https://img.shields.io/badge/Three.js-000000?style=for-the-badge&logo=threedotjs&logoColor=white)

</div>

![ThreatPulse dashboard](./Ddos.png)

---

## What this actually does

ThreatPulse is a stateless demo/portfolio dashboard that visualizes **publicly aggregated attack intelligence**:

1. **Cloudflare Radar (primary, near-real-time):** polls top origin→target country attack pairs (`/radar/attacks/layer{3,7}/top/attacks`) and top origin/target locations every `CLOUDFLARE_TOP_POLL_INTERVAL` seconds. Radar returns **top-N percentages over a time window** (not individual IP events, and no push stream). The backend checks `meta.lastUpdated`, diffs consecutive snapshots, and pushes only changed/new country corridors over WebSocket. Arcs expire after `ARC_TTL_SECONDS`, creating an animated live-corridor effect from aggregated data.
2. **AbuseIPDB (optional secondary, slow):** polls the blacklist of reported abusive IPs (`ATTACK_POLL_INTERVAL`, default 6h), geolocates them in bounded batches, and draws IP-reputation arcs. These are labeled `ABUSEIPDB`, not Cloudflare DDoS events.
3. **AI-assisted IP classifier (on demand):** enter any IP or select an AbuseIPDB threat → backend fetches real reputation evidence from AbuseIPDB `/api/v2/check` and asks the NVIDIA model (`NVIDIA_MODEL`, default `nvidia/nemotron-3.5-lightning-30b-a3b`) via `/v1/chat/completions` to return `{verdict, risk_score, reason}` in `MALICIOUS / SUSPICIOUS / UNKNOWN`. Results are cached in memory (30 min); on API failure it falls back to rule-based scoring. An IP is never called "safe/good" — absence of reports is `UNKNOWN`. Radar corridors have no IP, so classification is available for IPs only.

**Honest labeling:** the UI shows `RADAR AGGREGATED`, the Radar window and `lastUpdated` timestamp, and *"share of attacks"* for Radar intensity (not a per-IP maliciousness confidence). Cloudflare Radar does not expose attacker IPs; country-pair arcs are anchored at ISO-2 centroids. Real data only — no mock or simulated records.

**No user data is stored:** everything lives in bounded in-memory structures, with no database, cookies, sessions, or analytics.

---

## Features

- Interactive 3D Earth with animated origin→target arcs (Three.js / `three-globe`), bundled offline textures and country polygons.
- Snapshot-diff WebSocket stream (`arc_update`, `arc_expire`, `new_arc`, `stats_refresh`, `init`).
- Intensity-based severity coloring, threat selection, country→country HUD and feed.
- Layer 7 attack activity trend chart (1h / 24h / 7d) and Layer 3 protocol breakdown, cached server-side.

### Severity bands (intensity / confidence 0–100)

| Score | Level | Color |
| :---: | :--- | :--- |
| 85+ | CRITICAL | Red |
| 70–84 | HIGH | Orange |
| 45–69 | ELEVATED | Yellow |
| 0–44 | LOW | Cyan |

---

## Architecture

```text
Cloudflare Radar (top-N country %) ──poll + diff──┐
AbuseIPDB blacklist (reported IPs) ──poll─────────┤
                                                  ▼
                       FastAPI (bounded in-memory store, 1 worker)
                       REST + WebSocket (/ws)
                                                  │
                                                  ▼
                       React + TypeScript (3D Globe, feed, charts)
```

---

## Local development

### Backend
```bash
cd backend
cp .env.example .env        # fill in your keys
uv sync
uv run fastapi dev main.py
```

### Frontend
```bash
cd frontend
npm install
npm run dev                 # Vite proxies /api and /ws to 127.0.0.1:8000
```

- Dashboard: `http://localhost:5173`
- API docs: `http://127.0.0.1:8000/docs`
- Health: `http://127.0.0.1:8000/health`

### Environment variables (`backend/.env`)

| Variable | Purpose |
|---|---|
| `CLOUDFLARE_API_TOKEN` | Radar Read token (required for the live Radar stream) |
| `NVIDIA_API_KEY` | NVIDIA Build API key for on-demand IP classification |
| `NVIDIA_MODEL` | Chat model ID (default `nvidia/nemotron-3.5-lightning-30b-a3b`) |
| `ABUSEIPDB_API_KEY` | AbuseIPDB key (optional if `ENABLE_ABUSEIPDB=false`) |
| `CLOUDFLARE_TOP_POLL_INTERVAL` | Radar snapshot poll interval in seconds (default 120) |
| `CLOUDFLARE_TOP_WINDOW` | Radar window: `1d` or `7d` (default `1d`) |
| `CLOUDFLARE_TOP_LIMIT` | Top-N per endpoint (default 25) |
| `ARC_TTL_SECONDS` | Corridor lifetime before expiry (default 600) |
| `ATTACK_POLL_INTERVAL` | AbuseIPDB poll interval (default 21600) |
| `TRENDS_POLL_INTERVAL` | Server-side trends cache TTL (default 300) |
| `ENABLE_ABUSEIPDB` | Toggle secondary IP source |
| `CORS_ORIGINS` | Comma-separated browser origins |

Frontend overrides (optional): `VITE_API_BASE_URL`, `VITE_WS_URL` (see `frontend/.env.example`).

### API overview

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Health + mode |
| `GET` | `/api/attacks/arcs?limit=` | Active arcs, newest first |
| `GET` | `/api/attacks/stats` | Current statistics |
| `POST` | `/api/attacks/refresh` | Manual AbuseIPDB refresh (30s cooldown) |
| `POST` | `/api/classify/ip` | AI-assisted classification of a suspicious IP (`{"ip": "..."}`) |
| `GET` | `/api/trends/http?period=1h\|24h\|7d` | Cached L7 timeseries |
| `GET` | `/api/trends/layer3` | Cached L3 protocol summary |
| `GET` | `/api/radar/snapshot` | Radar metadata (`last_updated`, window, corridor count) |
| `WS` | `/ws` | Live stream (`init`, `arc_update`, `arc_expire`, `new_arc`, `stats_refresh`, `pong`) |

---

## Tests

```bash
cd backend && uv run python -m unittest discover -s tests -v
cd frontend && npm run lint && npm run build
```

---

## Deployment (Render)

Two services defined in [`render.yaml`](./render.yaml):

```text
Cloudflare Radar / AbuseIPDB ──▶ pyddos-backend (Docker Web Service, 1 worker, /health)
                                        │  REST + WS (/ws)
                                        ▼
                                pyddos-frontend (Static Site, Vite build)
```

**Blueprint (recommended):**

1. Push this repo to GitHub/GitLab.
2. In Render Dashboard: **New → Blueprint** → connect the repo → **Apply**.
3. When prompted, set `CLOUDFLARE_API_TOKEN` (required for live Radar data); `ABUSEIPDB_API_KEY` and `NVIDIA_API_KEY` are optional and can be left blank.
4. Open the `pyddos-frontend` URL. The Blueprint wires the two services automatically:
   - backend `CORS_ORIGINS` ← frontend's `RENDER_EXTERNAL_HOSTNAME`
   - frontend `VITE_API_BASE_URL` ← backend's `RENDER_EXTERNAL_HOSTNAME`
   - WebSocket URL derived as `wss://<backend-host>/ws`

**Manual setup** (Dashboard → New → Web Service / Static Site):

| Setting | Backend | Frontend |
|---|---|---|
| Root Directory | `backend` | `frontend` |
| Runtime | Docker (`Dockerfile`) | Static Site |
| Build Command | *(from Dockerfile)* | `npm ci && npm run build` |
| Publish Directory | — | `dist` |
| Health Check Path | `/health` | — |
| Env Vars | `CLOUDFLARE_API_TOKEN`, `CORS_ORIGINS=https://<frontend>.onrender.com`, optional `ABUSEIPDB_API_KEY`, `NVIDIA_API_KEY`, `ENABLE_ABUSEIPDB=false` | `NODE_VERSION=22`, `VITE_API_BASE_URL=https://<backend>.onrender.com` |

Notes:

- Create the backend first so you know its URL, then set `VITE_API_BASE_URL` and deploy the frontend. Frontend env vars are baked into the JS bundle at build time, so redeploy the frontend after changing them.
- `VITE_WS_URL` is optional; when unset it is derived from `VITE_API_BASE_URL` (`https://` → `wss://`, path `/ws`). Same-origin deployments (e.g. nginx) continue to use `window.location.host`.
- Keep **1 instance / 1 uvicorn worker**: all threat state lives in memory and would be split across instances.
- The `free` plan sleeps after inactivity and has slow cold starts. For a continuously live WebSocket stream, upgrade the backend to `0.5c-512mb` or higher in Render Dashboard.
- Secrets declared with `sync: false` are only prompted during Blueprint creation; change them later in the service's **Environment** tab.

---

## Deployment (Docker + Jenkins CI/CD with GitHub)

Single VM, one uvicorn worker (in-memory state must not be split across workers):

```text
GitHub push ──webhook──▶ Jenkins ──build/test + deploy──▶ VM (Docker Compose)
                                                            │
Internet ──HTTPS (Caddy in front, optional)──▶ Nginx ──/api, /ws──▶ backend:8000
```

1. Create `backend/.env` on the VM (`chmod 600`), or let Jenkins generate it from Credentials.
2. `docker compose up -d --build` → frontend on `${FRONTEND_PORT:-8080}`.
3. For HTTPS, put Caddy in front of `localhost:8080` (automatic TLS) with reverse_proxy.
4. Jenkins setup: install **GitHub Integration** + **Pipeline** plugins, create a Pipeline job "from SCM" pointing to the repo, add a GitHub webhook to `http://<jenkins>:8080/github-webhook/`, and store `cloudflare-radar-token` and `abuseipdb-api-key` in Jenkins Credentials. The included `Jenkinsfile` runs backend unit tests, frontend lint + build, Docker image build, and Compose deploy with a `/health` check.

---

## Disclaimer

Educational/portfolio visualization of aggregated third-party intelligence. Not a complete view of global DDoS activity and not a source of individual attacker IPs for Cloudflare Radar.
