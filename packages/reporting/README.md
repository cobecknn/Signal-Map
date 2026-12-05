# reporting - slice 6 (Phoenix)

Turns any company's public records into an outlook report: the possible upcoming project, estimated likelihood, activity trend, stage, what to watch for, every record with its timestamps, a plain-English description and the scoring. Every analysis paragraph cites numbered records, and every report carries the disclaimer.

```python
from packages.reporting.reporting import build_report, to_docx, to_html, to_pdf, writers_from_env

writer, describer = writers_from_env()
report = build_report(investigation, writer=writer, describer=describer)
html, pdf_bytes, word_bytes = to_html(report), to_pdf(report), to_docx(report)
```

- `build_report` takes a live or snapshot investigation. For a company with no grouped signal, `records_investigation` builds one from its collected records.
- **Language model (local Qwen):** a local Qwen model writes (1) a one-sentence description of each record, from that record's own fields only, and (2) the analysis: the cited outlook paragraphs. It is called through the OpenAI-compatible API that Ollama, llama.cpp `llama-server` and LM Studio all serve on localhost, so nothing leaves the machine and no API key is needed.
- **Fallback:** when the model server is not running, the first call fails at once, and the report uses the record's own text and the rule-based analysis (`descriptionMode` / `narrativeMode` say which was used). Model analysis is only accepted when every paragraph cites real record numbers; a description is dropped if it names a record that was not asked for or contains a link. The record's original text and link always stay next to the model's description.
- **API:** `POST /companies?name=...&domain=...` finds or adds any company and starts collecting it. `GET /companies/{id}/report?format=json|html|pdf|docx` (plus `markdown`) works for every company, with or without a signal. Reports that use the model run one at a time, so a single GPU is not overloaded.
- **Web:** the home page has an "Analyse company" box; each company page shows the outlook, the cited analysis and every record with its description.

## Running Qwen on a 16 GB laptop GPU (RTX 4090 Laptop) with Windows

The complete setup, from installing Python to troubleshooting, is in the repository's [SETUP.md](../../SETUP.md). In short:

1. Install Ollama for Windows from https://ollama.com/download. It runs in the background on `http://localhost:11434` and uses the NVIDIA GPU automatically (keep the NVIDIA driver up to date).
2. In PowerShell, check the GPU memory, download the model (about 12 GB on disk, 6-bit) and check it answers:
   ```powershell
   nvidia-smi --query-gpu=name,memory.total --format=csv
   ollama pull qwen2.5:14b-instruct-q6_K
   ollama run qwen2.5:14b-instruct-q6_K "Say hello in five words."
   ollama ps   # PROCESSOR should read 100% GPU
   ```
3. Start the API in the same way as before. With no settings it uses `http://localhost:11434/v1` and `qwen2.5:14b-instruct-q6_K`.
4. Open a company page. The analysis is labelled "Written by a local language model (Qwen)", and model-written descriptions show the record text underneath.

Model choice: see the VRAM table in [SETUP.md](../../SETUP.md#changing-the-qwen-model). The default `qwen2.5:14b-instruct-q6_K` uses about 13 to 14 GB, for a 16 GB laptop GPU.

Settings (all optional):

| Variable | Default | Purpose |
|---|---|---|
| `SIGNALMAP_LLM` | on | `off` always uses the rule-based text |
| `SIGNALMAP_LLM_BASE_URL` | `http://localhost:11434/v1` | e.g. `http://localhost:8080/v1` for llama.cpp, `http://localhost:1234/v1` for LM Studio |
| `SIGNALMAP_LLM_MODEL` | `qwen2.5:14b-instruct-q6_K` | model name as the server knows it |
| `SIGNALMAP_LLM_API_KEY` | none | only for servers that require one |
| `SIGNALMAP_LLM_TIMEOUT` | `120` | seconds per model request |
| `SIGNALMAP_LLM_MAX_CALLS` | `5000` | cap on model calls per API process; answers are cached per prompt |

In PowerShell, for example: `$env:SIGNALMAP_LLM_MODEL = "qwen2.5:7b"` before starting the API.

Each report describes up to 40 records (key records first, then the newest), six per model call, so a first report takes a few model calls; repeat views come from the cache.

Tests: `python -m pytest packages/reporting apps/api/tests/test_report_api.py` and `npm --workspace apps/web test`. Tests and CI use fake models and `SIGNALMAP_LLM=off`; they never call a real model.

PDF and Word downloads are built by `documents.py` from the same sections as the web report. The PDF uses Arial on Windows (DejaVu Sans on Linux) so non-English names print correctly; set `SIGNALMAP_PDF_FONT` to a `.ttf` path to use another font.
