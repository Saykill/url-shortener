# Problems and Lessons Learned

A running log of problems hit during the project and how they were solved.

## Day 1 - Application

### 1. System Python too new for the dependency stack
- **Problem:** The only Python on the machine was 3.15. Packages with compiled parts (e.g. `pydantic-core`, used by FastAPI) often lack prebuilt wheels for a brand-new Python release, so `pip` would try to build them from source and fail.
- **Fix:** Installed Python 3.12 side by side (`py install 3.12`) and created the project virtual environment with it (`py -3.12 -m venv .venv`). The Docker image will use the same version (`python:3.12-slim`), so local and container runtimes match.
- **Lesson:** Pin the language runtime version, not just package versions, and keep it identical between local development, CI and the container.

### 2. `docker` command not found right after installing Docker Desktop
- **Problem:** After installing Docker Desktop, `docker --version` failed with "The term 'docker' is not recognized".
- **Cause:** Docker Desktop was installed per-user (`%LOCALAPPDATA%\Programs\DockerDesktop\resources\bin`), not in `C:\Program Files\Docker`, and the installer's `PATH` change is only seen by terminals opened after the install. The already-open terminal still had the old `PATH`.
- **Fix:** Start Docker Desktop once (to start the engine), then open a new terminal. Verified with `docker --version` (29.10.1), `docker compose version` (v5.8.1) and `docker info`.
- **Lesson:** After installing a CLI tool, open a fresh shell before concluding it is missing; check `docker info` to confirm the engine (not just the CLI) is running.

## Day 2 - Tests and repository

### 3. Deprecation warning from the FastAPI `TestClient`
- **Problem:** `pytest` passed but printed `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead`.
- **Fix:** Replaced `httpx` with `httpx2==2.18.0` in `requirements-dev.txt`; the tests run with no warnings.
- **Lesson:** Read test warnings, not only the pass/fail count; they announce breakages in future releases.

### 4. Windows line endings (CRLF)
- **Problem:** `git add` warned `LF will be replaced by CRLF`, because Git for Windows converts line endings by default (`core.autocrlf=true`).
- **Risk:** Shell scripts and config files run inside Linux containers and on the CI runner. With CRLF a script fails with `/bin/bash^M: bad interpreter`.
- **Fix:** Added `.gitattributes` with `* text=auto eol=lf`, so every text file is stored and checked out with LF on every machine.

## Day 3 - Docker

### 5. Docker CLI works but the engine is not running
- **Problem:** `docker pull` failed with `failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine ... The system cannot find the file specified`.
- **Cause:** The `docker` command is only a client. It talks to the Docker Engine, which on Windows runs inside Docker Desktop. Docker Desktop was closed, so there was no engine to answer.
- **Fix:** Started Docker Desktop and waited until `docker info` answered.

### 6. Unpinned sub-dependencies drifted between my machine and the image
- **Problem:** Only `fastapi` and `uvicorn` were pinned. The image build installed newer sub-dependencies than my local venv (`idna 3.21` vs `3.20`, `opentelemetry-api 1.46.1` vs `1.45.3`). The newer `opentelemetry-api` also brought a new `DeprecationWarning` into the test run.
- **Cause:** Pinning a package does not pin the packages it depends on; pip picks their newest compatible versions on every install.
- **Fix:** Pinned every runtime package in `requirements.txt` (direct and sub-dependencies). Kept `opentelemetry-api==1.45.3`, the version the tests passed with and without warnings. Verified with `pip check` locally and inside the image.
- **Lesson:** Reproducible builds need the full dependency set pinned, not only the top-level packages.

### 7. pip "Running pip as the 'root' user" warning during the image build
- **Cause:** `pip install` runs as root while the image is built. The warning is meant for shared machines; inside a container the image belongs to this one app, and the app itself later runs as the non-root `appuser`.
- **Fix:** Set `PIP_ROOT_USER_ACTION=ignore` in the Dockerfile.

### 8. Force-push did not remove an old commit from GitHub
- **Problem:** The first commit had unwanted metadata in its message (an extra co-author line), which GitHub showed in the repository's Contributors box. I amended the commit and force-pushed, but the old data stayed visible.
- **Cause:** A force-push only moves the branch to a new commit. GitHub keeps the old, now unreferenced commit on its servers (it was still reachable by its hash) and computes cached views such as Contributors from it until its own cleanup runs.
- **Fix:** Because the repository was new (no issues, stars or workflow history), I deleted it on GitHub, recreated it empty with the same name and pushed the clean local history again. The old commit hash then returned "not found".
- **Lesson:** Rewriting history does not erase what was already pushed. This is the main reason a leaked secret must be **revoked and rotated**, not just removed with a new commit or a force-push.

## Day 4 - CI/CD with GitHub Actions

No failures: the pipeline was green on its first run. Decisions that prevented common problems:
- **Same Python version everywhere:** `actions/setup-python` uses `3.12.16`, the version in the Docker image (checked first that GitHub provides it for `ubuntu-24.04`).
- **Pinned runner image:** `ubuntu-24.04` instead of `ubuntu-latest`, so the runner OS does not change under the pipeline.
- **Fully pinned dependencies** (see problem 6), so CI installs exactly what was tested locally.
- **Smoke test after `docker build`:** a successful build only proves the image was created; starting it and calling `/health` proves the app inside actually runs.

## Day 5 - Publishing the image to GHCR

No failures. Points that needed attention:
- **Image names must be lowercase.** The GitHub username is `Saykill`, but `ghcr.io/Saykill/...` is an invalid reference, so the workflow uses `ghcr.io/saykill/url-shortener`.
- **No stored credentials.** The push uses `secrets.GITHUB_TOKEN`, a token GitHub creates for each run and revokes when the run ends. It is passed with `--password-stdin` so it never appears on a command line, and only the `package` job gets `packages: write`.
- **Pull requests do not publish.** The push step only runs on `main`; a pull request still builds and smoke tests the image.
- **Package visibility.** The `org.opencontainers.image.source` label links the image to the repository. The package became public like the repository, verified by pulling it without logging in.

## Day 6 - Metrics and Prometheus

### 9. Label cardinality: raw URLs must not become label values
- **Risk:** Using the request path as the `endpoint` label would create one time series per short code (`/puAHC5`, `/x81kQz`, ...). The number of series grows with every link and slows Prometheus down.
- **Fix:** The middleware reads the matched route template from `request.scope["route"].path` (e.g. `/{code}`); paths that match no route share the label `unmatched`. A test checks that a real short code never appears as a label value.

### 10. p95 latency of a 1.5 s request was reported as about 2.4 s
- **Observation:** `/slow?seconds=1.5` always takes 1.5 s, but `histogram_quantile(0.95, ...)` returned ~2.4 s.
- **Cause:** A histogram only counts how many observations fall into each bucket; it does not keep the exact values. 1.5 s falls into the `1`-`2.5` s bucket, and `histogram_quantile` interpolates linearly inside that bucket.
- **Lesson:** Histogram quantiles are estimates whose precision depends on the bucket boundaries. Buckets should be placed around the latencies that matter (here: fast requests and the 1-5 s slow demo).

### 11. Container names depended on the folder name
- **Problem:** Compose named the containers after the folder (`software_deployment-app-1`), so a fresh clone into another folder would get different names.
- **Fix:** Set `name: url-shortener` at the top of `docker-compose.yml`.

### Decision: `/metrics` is excluded from metrics and logs
Prometheus calls `/metrics` every 5 s. Counting and logging those calls would only add noise to the request rate and to the logs, so the middleware skips that path.

## Day 7 - Grafana

No failures. Decisions and observations:
- **Provisioning instead of clicking:** the data source and dashboard are files in the repo, mounted read-only into the container. A fresh `docker compose up` produces the same Grafana every time, and the dashboard is reviewed in Git like code (`allowUiUpdates: false`).
- **Fixed data source uid:** the dashboard JSON refers to the data source by `uid: prometheus`, so it does not depend on an id Grafana generates at runtime.
- **Error rate shows 0 % instead of "No data":** while there are no 5xx responses, `sum(rate(http_requests_total{status=~"5.."}[1m]))` returns no series at all (not 0). The query uses `(... or vector(0)) / ...` so the panel shows 0 % in that case.
- **p95 vs. average:** with ~3 % slow requests, p95 stayed at ~5 ms while the average rose to ~30 ms. The average is pulled up by a few outliers; p95 shows what most users experience. Both are on the panel.
- **`increase()` is extrapolated:** "Requests (last 15 min)" returned 124.6 for about 125 requests, because `increase()` extrapolates to the window edges. The panel rounds to whole numbers.
- **No password in the repo:** Grafana credentials come from `.env` (git-ignored); `.env.example` only contains a placeholder.
- **Stat panels looked like alarms:** Grafana colours stat values red above 80 by default, so "Requests (last 15 min) = 307" showed in red. Both stat panels now use a fixed colour; red is kept for real problems.

## Day 8 - Alerting

No failures. Decisions and observations:
- **Alert on 5xx only:** 4xx responses are client mistakes (invalid URL, unknown code) and are around 10 % of the demo traffic even when the service is healthy. Alerting on them would fire all the time. 5xx means the service itself failed.
- **`for: 1m` prevents false alarms:** right after normal traffic, one 500 among a few requests can push the 5xx share above 5 % for a few seconds (the dashboard showed such a short 25 % spike). Requiring the condition for a full minute ignores those spikes. Normal traffic (5xx share ~1.3 %) left the alert *inactive*.
- **Verified lifecycle:** with `generate_traffic.sh --errors`, the 5xx share rose to ~49 %; the alert was *pending* immediately and *firing* exactly one minute later, with the measured value in its description.
- **Rules validated before deploying:** `promtool check config` (shipped in the Prometheus image) parses `prometheus.yml` and the rule file it references, so a YAML or PromQL mistake is caught before Prometheus restarts.
- **Scope:** Prometheus only evaluates the rule; sending notifications would need Alertmanager. The alert is visible in the Prometheus UI and in Grafana's alert list.

## Day 9 - Logging with Loki

### 13. The planned log shipper (Promtail) had reached end of life
- **Problem:** The plan named Promtail. Checking versions first showed that Promtail stopped at 3.6.11 while Loki was already at 3.7.11: Grafana Labs retired Promtail, so it gets no new releases or security fixes.
- **Fix:** Used **Grafana Alloy** (v1.22.1), the supported replacement. It does the same job (discover containers, read their logs, push to Loki) with its own config language.
- **Lesson:** Check a component's support status before adopting it. In a maintenance context, starting with an end-of-life tool creates migration work from day one.

### Notes
- **Distroless Loki image:** `docker run ... sh` failed with `exec: "sh": executable file not found`, because the Loki image has no shell. Its default config was copied out with `docker create` + `docker cp`, and the image user (`10001`) and data path (`/loki`) were read with `docker image inspect`.
- **Configs validated before starting:** `loki -verify-config` and `alloy fmt` checked both files first.
- **Only this project's app is collected:** Alloy keeps containers whose Compose project is `url-shortener` and service is `app`, so other Compose projects on the same machine (which may also have a service called `app`) are not mixed in.
- **Docker socket trade-off:** Alloy needs `/var/run/docker.sock` to discover containers. Even mounted read-only, the socket gives full access to the Docker API, which is acceptable for a local demo but not for a shared production host.
- **No level label needed:** `level` stays inside the JSON line and is extracted at query time with `| json`, so the only stream label is `service`. This keeps the number of Loki streams small.
- **Grafana reads provisioning only at startup:** after adding the Loki data source, Grafana had to be restarted (`docker compose restart grafana`).
- **Verified:** after 10 rounds of traffic, Loki held 103 info, 14 warning and 2 error lines, matching the requests sent (each 4xx/5xx request writes an event line and a request line).

## Day 10 - Logs on the dashboard

No failures. Decisions and observations:
- **Logs next to metrics:** a Loki logs panel was added to the same dashboard, so a spike on the error-rate panel can be checked against the matching log lines without leaving the page.
- **Two dashboard variables instead of several panels:** *Log level* (custom list `info,warning,error`, multi-select, "All" = `.*`) and *Search text* (textbox) are inserted into one query: `{service="app"} | json | level=~"$level" |= "$search"`. An empty search becomes `|= ""`, which matches every line.
- **Dashboard change needed a Grafana restart here:** the edited JSON was not picked up within about 25 seconds; `docker compose restart grafana` loaded it. The cause (file-change detection on a Windows bind mount, or the provider's rescan interval) was not investigated.
- **Verified through the Grafana API:** after 10 rounds of traffic the panel query returned 119 lines (103 info, 14 warning, 2 error); `level=error` returned the 2 error lines with `student_id`; `warning|error` returned 16; searching `unknown code` returned 5, one per 404 request sent.

## Day 11 - Architecture, README, reproducibility

### 14. A new Grafana password in `.env` was not applied
- **Problem:** In the fresh-clone test (`git clone`, `cp .env.example .env`, `docker compose up -d --build`), logging in to Grafana with the password from `.env` returned `401`; the old `admin` / `admin` login still worked.
- **Cause:** The fixed project name `url-shortener` means a second checkout reuses the same named volumes, and Grafana sets the admin password only when its database (in the `grafana-data` volume) is created. On later starts `GF_SECURITY_ADMIN_PASSWORD` is ignored.
- **Fix:** Documented in the README: after changing the password, run `docker compose down -v` once (this also deletes stored metrics and logs). On a machine that never ran the stack, the `.env` password works on the first start.
- **Lesson:** Settings that initialise stored data only apply once; a "fresh" test must also start from empty volumes to be truly fresh.

### Notes
- **Reproducibility test result:** from the fresh clone and the README steps alone, all five containers started, the app became healthy, the Prometheus target was `up`, the `HighErrorRate` rule was loaded, both Grafana data sources reported `OK`, the dashboard loaded with 6 panels, and the traffic script's log lines reached Loki (54 info, 6 warning for 5 rounds).
- **Diagram layout:** the first left-to-right diagram was about 4:1 and the top-to-bottom one about 1:2, both too small or too tall for a report page. Two subgraphs (CI/CD and Compose), each left-to-right and stacked, gave about 2:1. It is rendered with the `minlag/mermaid-cli:12.0.1` image, so no Node.js install is needed.
