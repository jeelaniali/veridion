# Deploying Veridion with Docker Compose

One image runs everything: the FastAPI backend serves the API at `/api` and the built React app at `/`.
Ollama (local Gemma explanations) and Caddy (HTTPS for LAN camera access) are optional add-ons.
Everything runs on CPU. The images build on both linux/amd64 (the lab Xeon) and linux/arm64 (a Mac M-series).

| Service | Profile | What it is |
|---|---|---|
| `veridion` | (always) | app on port 8000; SQLite + admin password in the volume `veridion_veridion-data` |
| `ollama`, `ollama-pull` | `llm` | Ollama server plus a one-shot model pull (`gemma3:1b` by default) |
| `caddy` | `https` | HTTPS reverse proxy with an internal (self-signed) CA |

## 1. Prerequisites

- **Windows 10 Pro lab machine:** Docker Desktop with the WSL2 backend. WSL2 gets 50% of host RAM by default (8 GB on a 16 GB box), which is enough for the app plus `gemma3:1b`. For `gemma3:4b`, raise it in `%UserProfile%\.wslconfig`, then run `wsl --shutdown` and restart Docker Desktop:
  ```ini
  [wsl2]
  memory=12GB
  ```
- **Mac (M-series):** Docker Desktop. Nothing else is needed.
- Free disk: about 3 GB for the app image and build cache. Add about 1 GB for `gemma3:1b`, or about 3.5 GB for `gemma3:4b`.
- Internet for the first build (pip, npm, model downloads). For an offline lab, see [Offline / pre-built image](#offline--pre-built-image).

All commands below are run from the **repo root**.

## 2. Fetch the models (required before building)

The face models (`*.onnx`, about 40 MB) are gitignored. The build **fails with a clear message** if they are missing.

```bash
sh deploy/fetch_models.sh                                    # macOS / Linux / WSL / Git Bash
powershell -ExecutionPolicy Bypass -File deploy\fetch_models.ps1   # Windows PowerShell
```

Both scripts skip files that are already present and verify SHA-256 checksums. `FORCE=1` / `-Force` re-downloads. `VERIFY=0` / `-NoVerify` skips the check.
`backend/models/sidtd_field_forgery.json` (+ `.meta.json`) is optional. It is baked into the image when present.

## 3. Configure

```bash
cp deploy/.env.example .env        # Windows: copy deploy\.env.example .env
```
Then edit `.env`. Set `VERIDION_ADMIN_USER` and `VERIDION_ADMIN_PASSWORD` at minimum. Every variable in `.env` is passed into the app container.

## 4. Run

```bash
docker compose up -d --build
docker compose ps            # wait for "healthy" (first start trains the risk model and seeds the DB)
docker compose logs -f veridion
```
Open <http://localhost:8000>. Health check: <http://localhost:8000/api/health>.
If port 8000 is taken, set `VERIDION_PORT=8010` in `.env`.

### Enable the local LLM (optional)

```bash
docker compose --profile llm up -d                    # starts ollama, and ollama-pull fetches VERIDION_LLM_MODEL
docker compose logs -f ollama-pull                    # watch the download
# or manually / another model:
docker compose exec ollama ollama pull gemma3:1b
```
The app re-checks Ollama every 30 s, so no restart is needed. `/api/health` shows `"llm": {"available": true, ...}` once the model is in place.
Without the `llm` profile, the app cannot resolve `ollama` within 1.5 s and **automatically uses the template explainer**: explanations show `source: "template"` and `fallback_reason: "LLM not running"`. Nothing breaks.

- `gemma3:1b` (default) needs about 1 GB of RAM and is usable on CPU. `gemma3:4b` gives better prose but needs about 4 GB and is slow on a CPU-only Xeon; raise `VERIDION_LLM_TIMEOUT` (for example to 90) if explanations keep falling back to the template.
- To use an Ollama already running on the host, set `VERIDION_OLLAMA_URL=http://host.docker.internal:11434` and skip the profile.
- To force template mode, set `VERIDION_LLM=off`.
- Once you have used `--profile llm`, keep passing it, or set `COMPOSE_PROFILES=llm` in `.env`. Otherwise `docker compose up`/`down` ignore the ollama containers.

### Dataset Lab (optional)

`./data/datasets` (or `VERIDION_DATASETS_DIR` in `.env`) is bind-mounted **read-only** at `/app/data/datasets`, which is what the app's `VERIDION_DATA` points to. Use the layout described in the main README (`lfw/`, `replay_axon/`, `selfie_id/`, `sidtd/`, `wilddeepfake/`, ...). If the folder is empty or missing, the Lab lists the datasets as unavailable. On Windows, an absolute path also works: `VERIDION_DATASETS_DIR=D:/datasets`.

## 5. Camera from another machine (HTTPS)

Browsers only allow `getUserMedia` (the webcam) on **HTTPS or `localhost`**. `http://192.168.x.x:8000` loads the app, but the camera step will fail. Options:

1. **Use the lab machine itself:** <http://localhost:8000> works.
2. **SSH tunnel** from the other machine. The page is then on its own `localhost`, so the camera works:
   ```bash
   ssh -L 8000:localhost:8000 user@lab-machine     # then open http://localhost:8000
   ```
   (Windows 10 has an OpenSSH *server* as an optional feature. A tunnel to any machine that can reach the lab PC also works.)
3. **Caddy HTTPS profile.** In `.env`:
   ```ini
   VERIDION_HOSTS=localhost, 192.168.1.50, lab-pc     # every name/IP people will type
   VERIDION_DEFAULT_SNI=192.168.1.50                  # if people browse to the bare IP
   ```
   ```bash
   docker compose --profile https up -d
   ```
   Open `https://192.168.1.50`. The certificate comes from Caddy's private CA, so the browser warns once. Click *Advanced, then Proceed*, and the page is a secure context and the camera works. To avoid the warning, install the root certificate on the client devices:
   ```bash
   docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt ./veridion-root.crt
   ```
   (Windows: double-click it, then *Install Certificate*, then *Local Machine*, then *Trusted Root Certification Authorities*.) Port 443 must be allowed through Windows Firewall. Change it with `HTTPS_PORT`.

## 6. Data: admin password, backup, reset

All mutable state is in the named volume **`veridion_veridion-data`**, mounted at `/app/backend/data`:
- `veridion.db`: the SQLite database (sessions, audit trail, seeded demo rows);
- `admin_password.txt`: if `VERIDION_ADMIN_PASSWORD` is blank, the app generates a random admin password on first start, prints it once in the log and saves it here:
  ```bash
  docker compose exec veridion cat /app/backend/data/admin_password.txt
  docker compose logs veridion | grep -i "admin login"
  ```
  If `VERIDION_ADMIN_PASSWORD` is set in `.env`, that value applies. After changing it, run `docker compose up -d` to recreate the container.
  Behind the `https` profile, you can also set `VERIDION_COOKIE_SECURE=1` so the login cookie is marked Secure. Plain `http://localhost` still works in Chrome and Firefox with this set, but plain HTTP on a LAN IP does not.

**Backup / restore** (stop first so SQLite is consistent):
```bash
docker compose stop veridion
docker run --rm -v veridion_veridion-data:/data -v "$PWD":/backup alpine tar czf /backup/veridion-data.tgz -C /data .
docker compose start veridion

# restore
docker compose stop veridion
docker run --rm -v veridion_veridion-data:/data -v "$PWD":/backup alpine sh -c "rm -rf /data/* && tar xzf /backup/veridion-data.tgz -C /data"
docker compose start veridion
```
In PowerShell, use `${PWD}` instead of `"$PWD"`. Quick copy of just the DB: `docker compose cp veridion:/app/backend/data/veridion.db ./veridion.db`.

**Reset / reseed the demo data:** `docker compose down -v` removes **all** volumes, including the Ollama models. To remove only the app data, run `docker compose down` and then `docker volume rm veridion_veridion-data`.

## 7. Updating

```bash
git pull
sh deploy/fetch_models.sh        # only if model files changed
docker compose up -d --build     # the volume (DB, password) is kept
docker image prune -f            # remove the old, now-dangling image
```
Update Ollama/Caddy images: `docker compose --profile llm --profile https pull`.

## Offline / pre-built image

Build on a machine with internet access, then carry the image over. From the Mac, build **amd64** for the lab Xeon. This is slower because it is emulated:
```bash
docker buildx build --platform linux/amd64 -t veridion:latest --load .
docker save veridion:latest | gzip > veridion-amd64.tar.gz
# optional extras
docker pull --platform linux/amd64 ollama/ollama:latest && docker save ollama/ollama:latest | gzip > ollama-amd64.tar.gz
```
On the lab machine, run `docker load -i veridion-amd64.tar.gz`, then `docker compose up -d` **without** `--build`. For Ollama models offline, copy a populated `ollama-models` volume with the tar backup recipe above.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Build fails: `required model file(s) missing` | Run the fetch script (section 2) from the repo root. |
| `Bind for 0.0.0.0:8000 failed: port is already allocated` | Another process (often a dev `run.bat`/uvicorn) uses 8000. Stop it or set `VERIDION_PORT=8010`. Find it with `netstat -ano \| findstr :8000` (Windows) or `lsof -i :8000` (Mac). |
| Camera does not start on another PC/phone | Non-localhost HTTP is not a secure context. Use the SSH tunnel or the `https` profile (section 5). |
| `fetch_models.sh`: `$'\r': command not found` / `set: Illegal option -` | Git on Windows converted the script to CRLF. Run `sed -i 's/\r$//' deploy/fetch_models.sh`, or use `fetch_models.ps1`. Long-term fix: add `*.sh text eol=lf` to `.gitattributes`. The Docker build itself runs no repo shell scripts, so it is not affected. |
| Container restarts / exit code 137 | Out of memory. Check `docker stats`. Raise `VERIDION_MEM_LIMIT` / `OLLAMA_MEM_LIMIT`, use `gemma3:1b`, or give WSL2 more RAM (section 1). |
| Explanations always say `source: template` with the llm profile on | Check that the model was pulled: `docker compose exec ollama ollama list`. On CPU, `gemma3:4b` can exceed the timeout, so raise `VERIDION_LLM_TIMEOUT` or use `gemma3:1b`. |
| `env_file ... required` error on `docker compose` | Compose is too old (it needs v2.24+). Update Docker Desktop. |
| Very slow first build on Windows | Expected: pip downloads onnxruntime, opencv, xgboost and scikit-learn. Later builds reuse the cached layers unless `requirements.txt` changes. |
| Dataset Lab shows nothing | Check `docker compose exec veridion ls /app/data/datasets`. On Windows, make sure Docker Desktop can access the drive and that the path in `VERIDION_DATASETS_DIR` uses forward slashes. |
