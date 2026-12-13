# URL Shortener - ESOF401 Final Assignment

[![CI](https://github.com/Saykill/url-shortener/actions/workflows/ci.yml/badge.svg)](https://github.com/Saykill/url-shortener/actions/workflows/ci.yml)

**Student:** Tunahan Özdemir (20232022970)

A small URL shortener API built with Python and FastAPI. It is used to demonstrate
packaging, CI/CD, monitoring and logging for the ESOF401 (Software Deployment &
Maintenance) final assignment.

| Phase | Tool |
|-------|------|
| Packaging | Docker + Docker Compose |
| CI/CD | GitHub Actions (image pushed to GitHub Container Registry) |
| Monitoring | Prometheus + Grafana (dashboard and alert rule) |
| Logging (bonus) | Grafana Loki + Grafana Alloy |

## Architecture

```mermaid
flowchart TB
  subgraph cicd["CI/CD (GitHub)"]
    direction LR
    dev["Developer<br/>git push"] --> repo["GitHub repository<br/>Saykill/url-shortener"]
    repo --> ci["GitHub Actions<br/>build → test → package"]
    ci -->|"docker push<br/>(main only)"| ghcr[("GHCR image<br/>ghcr.io/saykill/url-shortener")]
  end

  subgraph compose["Docker Compose project: url-shortener (local)"]
    direction LR
    app["App: FastAPI<br/>HTTP API :8000"]
    prom["Prometheus :9090<br/>+ HighErrorRate alert"]
    alloy["Grafana Alloy :12345"]
    loki["Loki :3100"]
    graf["Grafana :3000<br/>dashboard"]
    app -->|"/metrics<br/>scraped every 5 s"| prom
    app -->|"JSON logs (stdout)<br/>via Docker socket"| alloy
    alloy -->|push| loki
    prom -->|PromQL| graf
    loki -->|LogQL| graf
  end

  cicd ~~~ compose
```

The same diagram as an image: [docs/architecture.png](docs/architecture.png)
(source: `docs/architecture.mmd`).

## Quick start

**Prerequisites:** Git, Docker Desktop (or Docker Engine) with Docker Compose v2, and
a bash shell for the traffic script (on Windows: Git Bash). Python 3.12 is only needed
to run the tests outside Docker. Ports 8000, 9090, 3000, 3100 and 12345 must be free.

```bash
git clone https://github.com/Saykill/url-shortener.git
cd url-shortener
cp .env.example .env              # then set your own GRAFANA_ADMIN_PASSWORD in .env
docker compose up -d --build      # app, Prometheus, Grafana, Loki, Alloy
docker compose ps                 # wait until app shows "(healthy)"
./scripts/generate_traffic.sh     # demo traffic (normal requests, 4xx/5xx, slow requests)
```

Then open the Grafana dashboard at http://localhost:3000 (user `admin`, password from
`.env`). Details for each part follow below.

## Endpoints

| Method | Path            | Description                                                   |
|--------|-----------------|---------------------------------------------------------------|
| POST   | `/shorten`      | Body `{"url": "https://..."}` -> `201` with a short code; `400` if the URL is invalid |
| GET    | `/{code}`       | `307` redirect to the original URL; `404` if the code is unknown |
| GET    | `/stats/{code}` | Click count and creation time for a code; `404` if unknown    |
| GET    | `/health`       | `{"status": "ok"}`                                            |
| GET    | `/slow?seconds=1` | Demo: waits 0-5 seconds (makes latency visible on dashboards) |
| GET    | `/error`        | Demo: simulated internal failure, returns `500` and logs an error |

Links are stored in memory, so they are lost when the app restarts.

## Logging

Every log line is a single JSON object written to stdout, for example:

```json
{"timestamp": "2026-12-03T22:43:36.709364+00:00", "level": "warning", "logger": "urlshortener", "message": "request completed", "student_id": "20232022970", "method": "GET", "path": "/nope12", "status": 404, "duration_ms": 0.6}
```

Request logs use level `info` for 2xx/3xx, `warning` for 4xx and `error` for 5xx.

| Environment variable | Default       | Purpose                          |
|----------------------|---------------|----------------------------------|
| `STUDENT_ID`         | `20232022970` | Added to every log line          |
| `LOG_LEVEL`          | `INFO`        | Minimum log level                |

## Run locally

Requires Python 3.12.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

Open http://localhost:8000/docs for interactive API docs, or use curl:

```bash
curl -X POST http://localhost:8000/shorten -H "Content-Type: application/json" -d '{"url":"https://example.com"}'
curl -i http://localhost:8000/<code>
curl http://localhost:8000/stats/<code>
```

## Run the full stack (Docker Compose)

Starts the app, Prometheus, Grafana, Loki and Grafana Alloy together.

```bash
cp .env.example .env            # set GRAFANA_ADMIN_PASSWORD; STUDENT_ID / LOG_LEVEL are optional
docker compose up -d --build
./scripts/generate_traffic.sh   # sends normal requests, 400/404/500 errors and slow requests
docker compose down             # stop (add -v to also delete stored metrics, logs and Grafana data)
```

Without a `.env` file the defaults in `docker-compose.yml` are used (Grafana login
`admin` / `admin`). Grafana applies the admin password only when its data volume is
created, so after changing it run `docker compose down -v` once.

| Service    | URL                            |
|------------|--------------------------------|
| App        | http://localhost:8000 (API docs: `/docs`, metrics: `/metrics`) |
| Prometheus | http://localhost:9090 (targets: *Status -> Target health*) |
| Grafana    | http://localhost:3000 (login from `.env`; `admin` / `admin` if no `.env`) |
| Loki       | http://localhost:3100 (API only; query logs in Grafana) |
| Alloy      | http://localhost:12345 (log pipeline status) |

On Windows, run the traffic script from Git Bash.

## Grafana dashboard

Grafana is configured from files in the repo (provisioning), so `docker compose up`
gives a ready dashboard without any clicks:

- `monitoring/grafana/provisioning/datasources/datasources.yml` - the Prometheus and Loki data sources
- `monitoring/grafana/provisioning/dashboards/dashboards.yml` - loads dashboards from a folder
- `monitoring/grafana/dashboards/urlshortener.json` - the dashboard
  **"URL Shortener - Tunahan Özdemir (20232022970)"** (folder *ESOF401*, also the home page)

| Panel | PromQL |
|-------|--------|
| Request rate by endpoint | `sum by (endpoint) (rate(http_requests_total[1m]))` |
| Response time p95 | `histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket[1m])))` |
| Response time average | `sum(rate(http_request_duration_seconds_sum[1m])) / sum(rate(http_request_duration_seconds_count[1m]))` |
| Error rate 4xx / 5xx | `(sum(rate(http_requests_total{status=~"4.."}[1m])) or vector(0)) / sum(rate(http_requests_total[1m]))` |
| Short links created | `sum(links_created_total)` |
| Requests (last 15 min) | `sum(increase(http_requests_total[15m]))` |
| Application logs (Loki, LogQL) | `{service="app"} \| json \| level=~"$level" \|= "$search"` |

The logs panel is filtered by the two controls at the top of the dashboard:
**Log level** (info / warning / error, multi-select) and **Search text** (free text).

## Metrics

The app exposes Prometheus metrics on `/metrics`; Prometheus scrapes it every 5 s
(`monitoring/prometheus.yml`).

| Metric | Type | Labels | Meaning |
|--------|------|--------|---------|
| `http_requests_total` | Counter | `method`, `endpoint`, `status` | Handled requests |
| `http_request_duration_seconds` | Histogram | `method`, `endpoint` | Request duration |
| `links_created_total` | Counter | - | Short links created |

`endpoint` is the route template (e.g. `/{code}`), not the raw URL, so the number of
time series stays small. Requests to `/metrics` itself are not counted or logged.

## Alerting

`monitoring/alert_rules.yml` defines one Prometheus alert:

| Alert | Fires when | Severity |
|-------|------------|----------|
| `HighErrorRate` | more than 5 % of requests return a 5xx status over the last minute, for at least 1 minute | critical |

4xx responses (invalid URL, unknown code) are client mistakes and do not count. To see it fire:

```bash
./scripts/generate_traffic.sh --errors 150   # ~50 % of requests return 500 for 150 s
```

The alert goes *pending* immediately and *firing* after one minute. Watch it on
http://localhost:9090/alerts or in Grafana under *Alerting -> Alert rules*
(data source-managed). Notifications (e-mail, Slack) would need Alertmanager, which is
out of scope for this project. Validate the rules with:

```bash
docker run --rm --entrypoint promtool -v "$PWD/monitoring:/etc/prometheus:ro" \
  prom/prometheus:v3.16.0 check config /etc/prometheus/prometheus.yml
```

## Logging (Loki + Grafana Alloy)

The app writes one JSON object per line to stdout. **Grafana Alloy** finds the `app`
container through the Docker socket, reads its logs and pushes them to **Loki**;
Grafana queries Loki (data source `Loki`, provisioned like Prometheus).

```
app (stdout, JSON) -> Docker -> Alloy -> Loki -> Grafana (Explore / logs panel)
```

- `monitoring/alloy-config.alloy` - discover containers, keep only this project's `app`
  service, label its logs `service="app"`, push to Loki
- `monitoring/loki-config.yml` - single-process Loki storing logs in the `loki-data` volume

Example queries (Grafana -> *Explore* -> *Loki*):

```logql
{service="app"}                                    # all app logs
{service="app"} |= "unknown code"                  # text search
{service="app"} | json | level="error"             # filter by log level
{service="app"} | json | student_id="20232022970"  # filter by any JSON field
```

Alloy replaces Promtail, which reached end of life. Its UI (pipeline graph, component
health) is at http://localhost:12345. Loki's API is at http://localhost:3100.

## Run with Docker

```bash
docker build -t url-shortener:local .
docker run -d --name url-shortener -p 8000:8000 -e STUDENT_ID=20232022970 url-shortener:local
curl http://localhost:8000/health
docker logs -f url-shortener          # JSON logs
docker rm -f url-shortener            # stop and remove
```

The image is based on `python:3.12.16-slim-trixie`, runs as a non-root user (`appuser`)
and has a `HEALTHCHECK` on `/health` (`docker ps` shows `healthy`).

## Run tests

```bash
python -m pytest -v
```

## CI/CD (GitHub Actions)

`.github/workflows/ci.yml` runs on every push and pull request to `main`
(and manually via *Actions -> CI -> Run workflow*). Jobs run in order; each starts only
if the previous one succeeded:

1. **Build** - install the pinned dependencies on Python 3.12.16, `pip check`, compile the sources
2. **Test** - run the pytest suite
3. **Package** - build the Docker image, smoke test its `/health` endpoint and, on `main`
   only, push it to GitHub Container Registry

The push uses the short-lived `GITHUB_TOKEN` that GitHub creates for each run
(`packages: write` is granted to the package job only); no credentials are stored in the repo.
Each image is tagged with the commit SHA and `latest`:

```bash
docker pull ghcr.io/saykill/url-shortener:latest
docker run -d -p 8000:8000 ghcr.io/saykill/url-shortener:latest
```

## Project structure

```
app/
  main.py            # FastAPI app and endpoints
  logging_config.py  # JSON log formatter
  metrics.py         # Prometheus metric definitions
monitoring/
  prometheus.yml     # Prometheus scrape configuration
  alert_rules.yml    # Prometheus alerting rules
  loki-config.yml    # Loki configuration
  alloy-config.alloy # Grafana Alloy: ships container logs to Loki
  grafana/
    provisioning/    # Grafana data source and dashboard provider
    dashboards/      # dashboard JSON
scripts/
  generate_traffic.sh # demo traffic: normal requests, errors, slow requests
tests/
  test_app.py        # pytest tests (TestClient)
docs/
  lessons_learned.md # problems hit during the project and their fixes
  architecture.mmd   # architecture diagram (Mermaid source)
  architecture.png   # architecture diagram (rendered image)
requirements.txt     # runtime dependencies, all pinned (used by the Docker image)
requirements-dev.txt # runtime + test dependencies
.github/workflows/
  ci.yml             # CI pipeline: build -> test -> package
Dockerfile           # container image for the app
.dockerignore        # files kept out of the Docker build context
docker-compose.yml   # app + monitoring stack
.env.example         # template for the git-ignored .env file
```
