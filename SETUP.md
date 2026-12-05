# SignalMap setup guide (Windows, with local Qwen)

This guide takes a fresh Windows laptop to a running SignalMap with the local language model. Every step runs in **PowerShell** from the repository folder unless it says otherwise. macOS and Linux users can follow the same steps with the commands in [README.md](README.md#run-locally).

What you end up with:

| Part | Address | What it does |
|---|---|---|
| Web app (Next.js) | http://127.0.0.1:3000 | Search any company, see its outlook, evidence and report |
| API (FastAPI) | http://127.0.0.1:8010 | Collects public records, scores them, builds reports |
| Ollama + Qwen | http://localhost:11434 | Writes a description of each record and the outlook analysis, on your own GPU |

Nothing is sent to a hosted AI service and no API key is needed. If Ollama is not running, SignalMap still works and uses fixed-rule text instead.

## 1. Install the tools

1. **Python 3.12**: https://www.python.org/downloads/ (tick "Add python.exe to PATH" in the installer).
2. **Node.js 22.6 or later**: https://nodejs.org/
3. **Git**: https://git-scm.com/download/win
4. **NVIDIA driver**: keep it up to date through the NVIDIA App or https://www.nvidia.com/drivers so Ollama can use the GPU.
5. **Ollama**: https://ollama.com/download (Windows installer). It starts in the background and shows a llama icon in the system tray.

Check them in a new PowerShell window:

```powershell
python --version      # 3.12.x
node --version        # v22.6 or later
ollama --version
nvidia-smi --query-gpu=name,memory.total --format=csv
```

## 2. Download the Qwen model

The default model is `qwen2.5:14b-instruct-q6_K`: Qwen 2.5, 14 billion parameters, stored at 6-bit. It is a 12 GB download and uses about 13 to 14 GB of GPU memory (VRAM) while it runs, which fits a 16 GB laptop GPU such as the RTX 4090 Laptop with 2 to 3 GB spare.

```powershell
ollama pull qwen2.5:14b-instruct-q6_K
ollama run qwen2.5:14b-instruct-q6_K "Say hello in five words."
ollama ps
```

`ollama ps` should show the model with **PROCESSOR 100% GPU**. If it shows a CPU share, the model does not fit in VRAM; pick a smaller model from [Changing the Qwen model](#changing-the-qwen-model).

## 3. Get the code and install dependencies

```powershell
cd C:\Users\<you>\signalMap
git clone https://github.com/mosey11/signalmap.git
cd signalmap
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
npm.cmd ci
```

## 4. Check SignalMap can reach Qwen

```powershell
.\.venv\Scripts\python.exe -m scripts.check_llm
```

A working setup prints `OK in ...s:` and a one-sentence answer. The first call can take 10 to 30 seconds while Ollama loads the model into VRAM; later calls are faster. If it prints `FAILED`, see Troubleshooting.

## 5. Start SignalMap

```powershell
npm.cmd run dev
```

Open http://127.0.0.1:3000. Ctrl+C stops both the web app and the API. Ollama keeps running in the background; it unloads the model from VRAM after about 5 idle minutes.

- **Live mode** (default): an empty database collects public records in the background on first start.
- **Snapshot mode**, for an instant offline demo: `$env:SIGNALMAP_SNAPSHOT_MODE = "true"` then `npm.cmd run dev`. Set it back to `"false"` for live mode.

## 6. Use it

1. On the home page, type any company name (and optionally its website) into **Analyse company**. SignalMap adds it and starts collecting its public records.
2. The company page shows the outlook (possible upcoming project, likelihood, activity trend), the analysis with numbered citations, and every collected record.
3. Each record has a one-sentence description. When Qwen wrote it, the page says "Written by a local language model" and shows the record's own text and a link to the original underneath.
4. **Open outlook report** shows the full report as a web page. **Download PDF** and **Download Word** save the same report as a structured document (title, outlook, analysis, scoring, activity over time, every piece of evidence with links to the original records, and the disclaimer).

The first report for a company calls Qwen several times (up to 40 records described, 6 per call, plus the analysis), so it can take a minute or two. Opening it again is instant because answers are cached while the API runs.

## Changing the Qwen model

SignalMap works with any Qwen model Ollama can run. Bigger models and higher precision (more bits) write better descriptions and analysis, but need more GPU memory (VRAM) and are slower. Pick the row for your GPU, leaving 1 to 2 GB of VRAM spare for Windows and the browser.

| GPU memory (VRAM) | Recommended model | Download | VRAM while running | Notes |
|---|---|---|---|---|
| No GPU / under 4 GB | `qwen2.5:1.5b` | 1 GB | runs on the CPU | Slow and basic; fine for trying the app |
| 4 GB | `qwen2.5:3b` | 1.9 GB | about 3 GB | Short, simple descriptions |
| 6 GB | `qwen2.5:3b-instruct-q8_0` | 3.3 GB | about 4.5 GB | Same model at higher precision |
| 8 GB | `qwen2.5:7b` | 4.7 GB | about 6 GB | Good balance for 8 GB cards (RTX 4060 / 4070 Laptop) |
| 8 GB, alternative | `qwen3:8b` | 5.2 GB | about 6.5 GB | Newer; thinks before answering, so slower |
| 12 GB | `qwen2.5:7b-instruct-q8_0` | 8.1 GB | about 9.5 GB | 7B at near-full precision |
| 16 GB, lighter | `qwen2.5:14b` | 9 GB | about 10 to 11 GB | 14B at 4-bit, leaves about 5 GB spare |
| **16 GB (default)** | **`qwen2.5:14b-instruct-q6_K`** | **12 GB** | **about 13 to 14 GB** | **Best fit for the RTX 4090 Laptop** |
| 16 GB, alternative | `qwen3:14b` | 9.3 GB | about 11 GB | Newer; thinks before answering, so slower |
| 24 GB | `qwen2.5:32b` | 20 GB | about 22 GB | Desktop RTX 3090 / 4090 class |
| 24 GB, alternative | `qwen3:30b` | 19 GB | about 21 GB | Mixture-of-experts: fast for its size |

VRAM figures are approximate and grow with longer prompts. After switching, check the real figure with `ollama ps` while a report is being written.

To switch model:

1. Download it: `ollama pull qwen2.5:7b`
2. Check that SignalMap can use it, in the repository folder: `$env:SIGNALMAP_LLM_MODEL = "qwen2.5:7b"` then `.\.venv\Scripts\python.exe -m scripts.check_llm`
3. Start SignalMap from the same PowerShell window: `npm.cmd run dev`

`$env:` lasts only for that PowerShell window. To keep the choice for every new window, run `setx SIGNALMAP_LLM_MODEL "qwen2.5:7b"` once and open a new window. To go back to the default, run `setx SIGNALMAP_LLM_MODEL ""` (or remove it under Windows Settings > System > About > Advanced system settings > Environment Variables).

To free disk space from models you no longer use: `ollama list` shows them, and `ollama rm <name>` deletes one.

Reports already opened stay cached until the API restarts, so restart `npm.cmd run dev` after switching to see text from the new model.

## Settings

All are optional. Set them in the same PowerShell window before `npm.cmd run dev`, for example `$env:SIGNALMAP_LLM = "off"`.

| Variable | Default | Purpose |
|---|---|---|
| `SIGNALMAP_LLM` | on | `off` always uses fixed-rule text and never calls the model |
| `SIGNALMAP_LLM_MODEL` | `qwen2.5:14b-instruct-q6_K` | Ollama model name |
| `SIGNALMAP_LLM_BASE_URL` | `http://localhost:11434/v1` | `http://localhost:8080/v1` for llama.cpp, `http://localhost:1234/v1` for LM Studio |
| `SIGNALMAP_LLM_API_KEY` | none | Only for servers that require one; Ollama does not |
| `SIGNALMAP_LLM_TIMEOUT` | `120` | Seconds to wait for one model answer |
| `SIGNALMAP_LLM_MAX_CALLS` | `5000` | Cap on model calls per API run |
| `SIGNALMAP_SNAPSHOT_MODE` | `false` | `true` serves the cached General Motors snapshot |
| `SIGNALMAP_API_PORT` | `8010` | Change if port 8010 is taken |
| `SIGNALMAP_AUTO_COLLECT` | `true` | `false` stops automatic first-run collection |

## Troubleshooting

| Symptom | Fix |
|---|---|
| `check_llm` says connection refused | Ollama is not running. Start "Ollama" from the Start menu, or run `ollama serve`. |
| `check_llm` says `HTTP Error 404` | The model is not downloaded, or the name is misspelled. Run `ollama list`, then `ollama pull <name>`. |
| `ollama ps` shows a CPU share, or answers are very slow | The model is too big for free VRAM. Close other GPU apps (games, video editors) or switch to `qwen2.5:14b`. |
| Pages say "Written from fixed rules" | The API could not reach Ollama when the report was built. After fixing Ollama, wait a minute (SignalMap retries after 60 seconds) and reload. |
| `Python environment missing` from `npm.cmd run dev` | Step 3 was skipped: create `.venv` and install requirements. |
| Port 8010 already in use | `$env:SIGNALMAP_API_PORT = "8011"` then `npm.cmd run dev`. |
| A company shows 0 records | Live collection is still running or a source was unreachable. Use **Run live collection** on the company page and check the progress panel. |

## Checks before committing

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check .
npm.cmd run typecheck
npm.cmd run lint:web
npm.cmd --workspace apps/web test
npm.cmd run build
```

Tests use a fake model and never call Ollama or any public API, so they pass with or without Qwen installed.
