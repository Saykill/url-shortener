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
