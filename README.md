# Translator LE — On-Prem Translation Tool for Law Enforcement

> **Primary documentation (English).** Czech version: [README.cs.md](README.cs.md)

Translator LE is a self-hosted web application for translating police, legal, and court documents. It is designed for **offline / on-prem deployment**: the application, the AI model, and the documents stay inside your own infrastructure. No document content is sent to public cloud services when you use a local inference server.

The UI is localized (35 European languages) and includes text translation, document translation (TXT, PDF, DOC, DOCX, Markdown), OCR for scanned PDFs, and configurable AI provider/model settings.

---

## Table of contents

- [Security and data handling](#security-and-data-handling)
- [System overview](#system-overview)
- [Requirements](#requirements)
- [Quick start (local)](#quick-start-local)
- [Set up a local AI inference server (required)](#set-up-a-local-ai-inference-server-required)
- [Recommended models for translation](#recommended-models-for-translation)
- [Model and inference settings for law-enforcement translation](#model-and-inference-settings-for-law-enforcement-translation)
- [Run the application](#run-the-application)
- [Docker deployment](#docker-deployment)
- [Configuration reference](#configuration-reference)
- [Operations and troubleshooting](#operations-and-troubleshooting)
- [API reference](#api-reference)
- [Sources and references](#sources-and-references)

---

## Security and data handling

This tool is intended for sensitive operational documents (police reports, interview records, legal files, court materials). Use it accordingly:

- **Run the AI model locally** on approved hardware/network. Do not point production deployments at public AI APIs unless your policy explicitly allows it.
- **Keep Redis, the app, and the model server inside the trusted network.**
- **Do not commit secrets.** Use `.env` (ignored by git) for local configuration; see `.env.example`.
- **Review logs before sharing.** Logs may contain operational metadata.
- **Verify translations before official use.** Machine translation is an assistive tool; a qualified human must review legally relevant output.
- **Scanned PDFs / OCR:** OCR is also performed through the configured local model endpoint when using a vision-capable model.

---

## System overview

| Component | Purpose |
|---|---|
| Flask web app (`run.py`, `app/`) | UI + API for text/file translation |
| Local LLM inference server | OpenAI-compatible `/v1` endpoint used for translation/OCR |
| Redis | Broker/result backend for async file translation tasks |
| Celery worker (`python run.py --worker`) | Processes async document translation jobs |

Supported document formats: `TXT`, `PDF`, `DOC`, `DOCX`, `MD`.

Supported UI languages: 35 European languages (switchable in the header).

Supported translation languages: configured in `config.py` (`SUPPORTED_LANGUAGES`).

---

## Requirements

- **Python 3.12** (recommended)
- **Docker** (recommended for Redis; also for full Docker deployment)
- **A local OpenAI-compatible AI inference server** (required)
- Enough RAM/VRAM for the selected model (see model notes below)
- Linux recommended for deployment; Windows/macOS possible for local testing

---

## Quick start (local)

```bash
# 1) Clone / open the project
cd translator

# 2) Create Python environment
python3.12 -m venv .venv
source .venv/bin/activate
# Windows: .venv\Scripts\activate

# 3) Install dependencies
pip install --upgrade pip
pip install -r requirements.txt

# 4) Configure environment
cp .env.example .env
# Edit .env (at minimum set LLM_BASE_URL / LLM_MODEL if needed)

# 5) Start Redis (required for async file translation)
docker start translation-redis 2>/dev/null || docker run -d -p 6379:6379 --name translation-redis redis:7

# 6) Start the local AI inference server (see next section)
# Example: llama.cpp server on port 1234

# 7) Start the web app
python run.py

# 8) Start a Celery worker in a second terminal (for file translation)
python run.py --worker
```

Open: <http://localhost:5000>

---

## Set up a local AI inference server (required)

The application **does not bundle a model**. It sends translation requests to an **OpenAI-compatible** inference server. For law-enforcement use, run this server locally.

### Recommended local inference servers

| Server | Good for | Notes |
|---|---|---|
| [llama.cpp](https://github.com/ggml-org/llama.cpp) (`llama-server`) | GGUF models, CPU/GPU, production-friendly local serving | Very flexible; supports OpenAI-compatible API, quantized GGUF models, GPU offload. |
| [Strata](https://github.com/stratalab/strata-inference) | Pure-Rust local inference experiments | Lightweight Rust engine; evaluate model/format compatibility before operational use. |
| [LM Studio](https://lmstudio.ai/) | Desktop/local GUI + local server | Easy model download and OpenAI-compatible local endpoint. |
| [Ollama](https://ollama.com/) | Simple local model management | Convenient for local testing; verify OpenAI endpoint/model name settings. |
| [vLLM](https://github.com/vllm-project/vllm) | GPU server deployments | Good for higher-throughput GPU environments. |
| [LocalAI](https://localai.io/) | OpenAI-compatible local API gateway | Useful when you need a local drop-in API layer. |

The app defaults to:

```text
LLM_BASE_URL=http://127.0.0.1:1234/v1
LLM_MODEL=gemma4-27B-A4B
```

### Example: llama.cpp

```bash
# Build or download llama.cpp, then run an OpenAI-compatible server
./llama-server \
  -m /path/to/model.gguf \
  --host 127.0.0.1 \
  --port 1234 \
  -c 8192 \
  -ngl 99
```

Then point the app to it:

```bash
python run.py --llm-base-url http://127.0.0.1:1234/v1 --llm-model your-model-name
```

Or set in `.env`:

```env
LLM_BASE_URL=http://127.0.0.1:1234/v1
LLM_MODEL=your-model-name
LLM_API_KEY=
```

The UI also allows selecting/changing the provider base URL, API key, and model at runtime (Advanced/provider settings).

---

## Recommended models for translation

For law-enforcement document translation, prefer models that are **strong at multilingual translation**, especially for European and marginal languages, and stable under quantization.

### Recommended

- **Gemma 4 26B-A4B (MoE)** — strong general multilingual model with good translation quality/size tradeoff. The 26B-A4B variant is a Mixture-of-Experts model (26B total / ~3.8B active parameters), which gives good quality with practical local performance.
  - We tested a **4-bit imatrix GGUF quantization from Unsloth** with **excellent translation results** and no significant quality loss for our translation use case.
  - Good starting point: Unsloth Gemma 4 GGUF builds (including QAT/imatrix variants). See sources below.
- **Hunyuan MT models (HY-MT / HY-MT2, specialized translation models)** — purpose-built translation models. Consider these when you want a translation-specialized model; evaluate on your target language pairs and document types.
  - HY-MT1.5 provides 1.8B/7B translation models.
  - HY-MT2 provides 1.8B/7B/30B-A3B translation-focused models (including GGUF/quantized releases).

### Use with caution for translation

General coding/agentic models can be excellent for programming, but they are often **weaker for translation of marginal languages**, especially when aggressively quantized. This includes (depending on version/quantization) models primarily optimized for coding/agents such as Qwen-coder/agentic variants, Flint, Inkling-style small agent models, etc. Always evaluate on real police/legal texts in your target languages.

### Practical model selection advice

- Prefer a **translation-strong multilingual model** over a coding-specialized model.
- Prefer **Q4/Q5 imatrix or QAT** quantizations for a quality/size balance; test before deployment.
- For sensitive legal/police text, prioritize **fidelity and terminology consistency** over creative phrasing.
- Keep enough VRAM/RAM headroom for context (see next section).
- Validate on your real documents: Czech <-> Slovak/Polish/German/English/Ukrainian/Romanian/Hungarian/etc., names, addresses, legal terms, and quotes.

---

## Model and inference settings for law-enforcement translation

### Leave context for reasoning

If you use a reasoning/thinking-capable model, **leave enough context window for reasoning tokens** in addition to the source text and translation output. If the context is too small, the model may truncate reasoning or output, degrading quality.

Practical rule:
- reserve input space for the source chunk,
- reserve output space for the translated chunk,
- reserve extra headroom for model reasoning/internal tokens (especially with thinking-enabled models),
- do not run at the absolute maximum context limit.

### Optional finetune for lower reasoning overhead

For Gemma 4 26B-A4B, this Czech community finetune is worth evaluating if you want to reduce reasoning-token overhead with minimal quality loss:

- [bottlecapai/ThinkingCap-gemma-4-26B-A4B-it-GGUF](https://huggingface.co/bottlecapai/ThinkingCap-gemma-4-26B-A4B-it-GGUF)

Evaluate it on your own legal/police corpus before operational use.

### Recommended translation parameters (starting point)

Use conservative, deterministic-leaning settings for legal/police translations. The goal is **faithful, non-artificial, non-creative** output.

| Parameter | Recommended starting value | Why |
|---|---:|---|
| Temperature | 0.1–0.3 (default 0.25) | Lower randomness; more consistent terminology. |
| Top-p | 0.8–0.95 (default 0.9) | Limits unlikely token choices. |
| Top-k | 20–40 (default 40) | Keeps output focused. |
| Min-p | 0.0–0.05 (default 0.05) | Filters low-probability noise. |
| Repetition penalty | 1.0–1.1 (default 1.05) | Mildly reduces loops without distorting text. |
| Presence/frequency penalty | 0.0 | Usually best for faithful translation. |
| Max tokens | large enough for output chunk | Avoid truncation of translated text. |

Avoid "creative writing" settings (high temperature/top-p) for official documents. Always preserve names, numbers, dates, identifiers, and quoted statements exactly unless the target language requires grammatical adaptation.

---

## Run the application

### Web app

```bash
python run.py
```

Useful options:

```bash
python run.py --host 127.0.0.1 --port 5000
python run.py --env production --no-debug
python run.py --llm-base-url http://127.0.0.1:1234/v1 --llm-model gemma4-26B-A4B
python run.py --max-text-length 10000 --max-file-size 100
```

### Celery worker (required for async file translation)

```bash
python run.py --worker
python run.py --worker --concurrency 2
python run.py --worker --beat
```

### Health check

```bash
curl http://localhost:5000/api/health
```

---

## Docker deployment

The repository includes `Dockerfile` and `docker-compose.yml`.

```bash
docker compose up --build
```

Services typically include:
- web app (Gunicorn)
- worker
- beat
- flower (`http://localhost:5555`)
- Redis

Pass LLM settings via `.env` or environment variables. For an LLM server running on the host machine, use a reachable host address from inside containers (e.g. `host.docker.internal` on Docker Desktop, or the host LAN IP).

---

## Configuration reference

Main settings are in `config.py` and can be set via `.env`:

| Variable | Default | Description |
|---|---|---|
| `LLM_BASE_URL` | `http://127.0.0.1:1234/v1` | OpenAI-compatible LLM endpoint |
| `LLM_MODEL` | `gemma4-27B-A4B` | Model name/id exposed by the server |
| `LLM_API_KEY` | empty/not-needed | API key if required by your server |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis connection |
| `MAX_FILE_SIZE_MB` | `100` | Max upload size |
| `MAX_TEXT_LENGTH` | `5000` | Max text input length |
| `CHUNK_TOKEN_LIMIT` | `2048` | Chunk size for long documents |
| `TEMPERATURE` | `0.25` | Generation temperature |
| `OCR_MODEL` | `gemma4-27B-A4B` | OCR/vision model for scanned PDFs |
| `LOG_LEVEL` | `INFO` | Logging level |

See `.env.example` for the full list.

---

## Operations and troubleshooting

### Translation fails / LLM connection error

- Check the inference server is running.
- Verify model name matches what the server exposes:

```bash
curl http://127.0.0.1:1234/v1/models
```

- Verify `LLM_BASE_URL` is reachable from the app container/process.

### Async file translation never completes

- Redis must be running.
- A Celery worker must be running:

```bash
docker start translation-redis
python run.py --worker
```

### Poor translation quality

- Switch to a translation-strong multilingual model (e.g. Gemma 4 26B-A4B or HY-MT family).
- Lower temperature (0.1–0.25).
- Increase context window on the inference server.
- Leave reasoning headroom for thinking models.
- Use a better quantization (e.g. Q4 imatrix/QAT) instead of very aggressive low-bit quant.

### Scanned PDF gives poor text

- Enable OCR mode in the UI.
- Use a vision-capable OCR model.
- Ensure PDF rendering/OCR settings are adequate for the document quality.

---

## API reference

See:
- [docs/api_endpoints.md](docs/api_endpoints.md)
- [docs/manual.md](docs/manual.md)

Main endpoints:
- `GET /` — web UI
- `POST /api/translate` — sync text/file translation
- `POST /api/translate/text` — async text translation task
- `POST /api/translate/docx` — async DOCX translation task
- `POST /api/translate/pdf` — async PDF translation task
- `GET /api/task/<id>/status` — task status
- `GET /api/task/<id>/download` — download translated result
- `GET /api/health` — health check

---

## Sources and references

### Local inference servers
- llama.cpp: <https://github.com/ggml-org/llama.cpp>
- Strata inference engine: <https://github.com/stratalab/strata-inference>
- LM Studio: <https://lmstudio.ai/>
- Ollama: <https://ollama.com/>
- vLLM: <https://github.com/vllm-project/vllm>
- LocalAI: <https://localai.io/>

### Models / model releases
- Gemma 4 (Google): <https://ai.google.dev/gemma/docs/gemma-4>
- Unsloth Gemma 4 guide: <https://unsloth.ai/docs/models/gemma-4>
- Unsloth Gemma 4 26B-A4B QAT GGUF: <https://huggingface.co/unsloth/gemma-4-26B-A4B-it-qat-GGUF>
- Unsloth Gemma 4 blog: <https://unsloth.ai/docs/models/gemma-4>
- Hunyuan-MT (official repo): <https://github.com/Tencent-Hunyuan/HY-MT>
- HY-MT1.5 GGUF (example): <https://huggingface.co/tencent/HY-MT1.5-7B-GGUF>
- HY-MT2 announcement/models: <https://huggingface.co/tencent/Hy-MT2-30B-A3B>

### Fine-tune / reasoning optimization
- ThinkingCap Gemma 4 26B-A4B GGUF (Czech finetune): <https://huggingface.co/bottlecapai/ThinkingCap-gemma-4-26B-A4B-it-GGUF>

### GGUF / quantization background
- GGUF format (llama.cpp): <https://github.com/ggml-org/llama.cpp/blob/master/gguf-py/README.md>
- Unsloth dynamic quantization docs: <https://unsloth.ai/docs/basics/unsloth-dynamic-2.0-ggufs>
