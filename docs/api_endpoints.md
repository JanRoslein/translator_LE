# Translation Pro API Documentation

## Base URL
```
http://localhost:5000
```

## Authentication
All endpoints are currently open. For production, implement authentication
tokens and ensure a strong `SECRET_KEY` is set.

---

## 1. Text Translation (Synchronous Fast-Path)

### Endpoint
```
POST /api/translate
```

### Description
Translate raw text (or a small file payload) and get the result directly. This
makes a real LLM call and blocks until it completes.

### Request Body (JSON)
```json
{
  "type": "text",
  "source_text": "Hello, world!",
  "source_lang": "en",
  "target_lang": "es"
}
```

### Example Request
```bash
curl -X POST http://localhost:5000/api/translate \
  -H "Content-Type: application/json" \
  -d '{
    "type": "text",
    "source_text": "Hello, world!",
    "source_lang": "en",
    "target_lang": "es"
  }'
```

### Response
```json
{
  "success": true,
  "translation": "¡Hola, mundo!",
  "source_lang": "en",
  "target_lang": "es",
  "stats": {
    "input_length": 13,
    "output_length": 14,
    "duration_ms": 1234
  }
}
```

---

## 2. Text Translation (Asynchronous)

### Endpoint
```
POST /api/translate/text
```

### Description
Submit a text translation task to the Celery queue. Returns a `task_id`
immediately; poll `/api/task/<task_id>/status` (or stream events) for progress.

### Request Body (JSON)
```json
{
  "source_text": "Hello, world!",
  "source_lang": "en",
  "target_lang": "es"
}
```

### Example Request
```bash
curl -X POST http://localhost:5000/api/translate/text \
  -H "Content-Type: application/json" \
  -d '{"source_text": "Hello, world!", "source_lang": "en", "target_lang": "es"}'
```

### Response
```json
{
  "success": true,
  "task_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "pending",
  "message": "Text translation submitted",
  "estimated_time": "5-10 seconds"
}
```

---

## 3. DOCX Translation (Asynchronous)

### Endpoint
```
POST /api/translate/docx
```

### Description
Upload and translate a DOCX document via a Celery task.

### Request Body (multipart/form-data)
```
source_file: file (DOCX)
source_lang: string (e.g., 'en')
target_lang: string (e.g., 'fr')
```

### Example Request
```bash
curl -X POST http://localhost:5000/api/translate/docx \
  -F "source_file=@document.docx" \
  -F "source_lang=en" \
  -F "target_lang=fr"
```

### Response
```json
{
  "success": true,
  "task_id": "660e8400-e29b-41d4-a716-446655440001",
  "filename": "document.docx",
  "status": "pending",
  "message": "DOCX translation submitted",
  "estimated_time": "20-40 seconds"
}
```

---

## 4. PDF Translation (Asynchronous)

### Endpoint
```
POST /api/translate/pdf
```

### Description
Upload and translate a PDF document via a Celery task.

### Request Body (multipart/form-data)
```
source_file: file (PDF)
source_lang: string (e.g., 'en')
target_lang: string (e.g., 'de')
```

### Example Request
```bash
curl -X POST http://localhost:5000/api/translate/pdf \
  -F "source_file=@document.pdf" \
  -F "source_lang=en" \
  -F "target_lang=de"
```

### Response
```json
{
  "success": true,
  "task_id": "770e8400-e29b-41d4-a716-446655440002",
  "filename": "document.pdf",
  "status": "pending",
  "message": "PDF translation submitted",
  "estimated_time": "20-40 seconds"
}
```

---

## 5. Check Task Status

### Endpoint
```
GET /api/task/<task_id>/status
```

### Example Request
```bash
curl http://localhost:5000/api/task/550e8400-e29b-41d4-a716-446655440000/status
```

### Response (Completed)
```json
{
  "task_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "completed",
  "successful": true,
  "translation": "--- Translation Result ---\n...",
  "source_lang": "en",
  "target_lang": "es",
  "output_path": "/path/to/translation.txt",
  "timestamp": "2026-08-07T12:00:00"
}
```

### Response (Processing)
```json
{
  "task_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "processing",
  "successful": null,
  "state": "STARTED"
}
```

### Response (Pending)
```json
{
  "task_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "pending",
  "successful": null,
  "state": "PENDING"
}
```

### Response (Failed)
```json
{
  "task_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "failed",
  "successful": false,
  "error": "LLM connection error"
}
```

---

## 6. Stream Task Progress (SSE)

### Endpoint
```
GET /api/task/<task_id>/stream
```

### Description
Stream task progress as Server-Sent Events until completion or timeout.

### Example Request
```bash
curl -N http://localhost:5000/api/task/550e8400-e29b-41d4-a716-446655440000/stream
```

### Example Stream
```
data: {"status": "pending", "task_id": "550e8400-..."}

data: {"status": "processing", "task_id": "550e8400-...", "state": "STARTED"}

data: {"status": "completed", "task_id": "550e8400-...", "translation": "..."}

data: [DONE]
```

---

## 7. Download Translation

### Endpoint
```
GET /api/task/<task_id>/download
```

### Description
Download the translated output as a text file. Only available once the task is
`completed`.

### Example Request
```bash
curl -O http://localhost:5000/api/task/550e8400-e29b-41d4-a716-446655440000/download
```

### Response
- Returns the translated file as an attachment (e.g., `translation_....txt`)
- 400 if the task is not complete yet; 404 if the output file is missing

---

## 8. Get Available Languages

### Endpoint
```
GET /api/languages
```

### Example Request
```bash
curl http://localhost:5000/api/languages
```

### Response
```json
{
  "languages": [
    {"code": "en", "name": "English"},
    {"code": "es", "name": "Spanish"},
    {"code": "fr", "name": "French"},
    {"code": "de", "name": "German"},
    {"code": "it", "name": "Italian"},
    {"code": "pt", "name": "Portuguese"},
    {"code": "ru", "name": "Russian"},
    {"code": "zh", "name": "Chinese"},
    {"code": "ja", "name": "Japanese"},
    {"code": "ko", "name": "Korean"}
  ],
  "count": 10
}
```

---

## 9. System Health Check

### Endpoint
```
GET /api/health
```

### Example Request
```bash
curl http://localhost:5000/api/health
```

### Response
```json
{
  "status": "healthy",
  "service": "translation-app",
  "redis_connected": true,
  "workers_available": 2,
  "llm_base_url": "http://127.0.0.1:1234/v1",
  "llm_model": "gemma4-27B-A4B"
}
```

Returns HTTP 503 with `"status": "degraded"` when Redis is unreachable.

---

## 10. Get System Statistics

### Endpoint
```
GET /api/stats
```

### Example Request
```bash
curl http://localhost:5000/api/stats
```

### Response
```json
{
  "statistics": {
    "supported_languages": 10,
    "max_text_length": 5000,
    "max_file_size_mb": 10,
    "cache": {
      "hits": 3,
      "misses": 1,
      "size": 2,
      "backend": "memory"
    }
  }
}
```

---

## Error Responses

### 400 Bad Request
```json
{
  "success": false,
  "error": "Invalid source language"
}
```

### 404 Not Found
```json
{
  "success": false,
  "error": "Output file not found"
}
```

### 502 Bad Gateway
```json
{
  "success": false,
  "error": "LLM connection error"
}
```

---

## Error Codes

| Code | Description |
|------|-------------|
| 400 | Bad request, invalid input |
| 404 | Resource not found |
| 413 | File size exceeds limit |
| 502 | LLM/upstream error |
| 503 | Task queue unavailable |

---

## LLM Provider Selection

Every translation endpoint (sync `/api/translate`, async `/api/translate/text`,
`/api/translate/docx`, `/api/translate/pdf`) accepts optional per-request
overrides for any OpenAI-compatible provider. All fields are optional; when
omitted, server configuration (`LLM_BASE_URL` / `LLM_MODEL` / `LLM_API_KEY`,
or `run.py --llm-*` flags) applies. The web UI exposes the same settings
under "AI poskytovatel".

| Field | Meaning |
|-------|---------|
| `llm_base_url` | `{IP}:{port}/v1` or full `http(s)://host:port[/path]/v1`. `http://` is added if the scheme is missing and `/v1` is appended if no `/vN` segment is present. (alias: `base_url`) |
| `llm_api_key` | Provider API key. Sent as `Authorization: Bearer`. (alias: `api_key`) |
| `llm_model` | Model name to use. (alias: `model`) |

A nested object works too: `"llm": {"base_url": ..., "api_key": ..., "model": ...}`.
For multipart file endpoints pass the same names as form fields. For async
tasks the overrides travel with the Celery task; nothing is logged with keys.
Translation cache keys include provider + model.

```bash
curl -X POST http://localhost:5000/api/translate \
  -H "Content-Type: application/json" \
  -d '{
    "type": "text", "source_text": "Hello", "source_lang": "en", "target_lang": "es",
    "llm_base_url": "http://192.168.1.10:1234/v1",
    "llm_api_key": "sk-...",
    "llm_model": "my-model"
  }'
```

## OCR for scanned PDFs

For PDFs **without a text layer** (scans), enable OCR. Pages are rendered to
PNG at `OCR_DPI` (default 200, good quality) and transcribed by a separate
local **vision-language model** (default `OCR_MODEL=lfm3-vl-2b`, e.g. LM
Studio `lfm3-vl-2b` on the same OpenAI-compatible server), then the extracted
text is translated with your translation model. In the web UI use the
"Skenovaný PDF — použít OCR" toggle in the file tab.

- Sync `POST /api/translate` (type `file`, `.pdf`): `"ocr": true` (aliases
  `scanned` / `scanned_pdf`) + optional `"ocr_model"`. 
- Async `POST /api/translate/pdf`: form fields `ocr=true` + `ocr_model`.
- Provider reused from `llm_base_url`/`llm_api_key`; OCR provider can be
  separate via `OCR_BASE_URL`/`OCR_API_KEY`. `OCR_MAX_PAGES` caps pages.

A scanned PDF without OCR returns a clear "No text could be extracted… enable
OCR" error.


### Reaching the LLM when the app runs in a container

`http://localhost` / `http://127.0.0.1` inside a container points at the
container, not your host. If your LLM server (LM Studio / Ollama / llama.cpp
/ vLLM) runs on the host and listens only on `127.0.0.1`, choose one:

1. Make the server BROADCAST on its IP / listen on `0.0.0.0`
   (LM Studio: "Serve on Local Network"; Ollama: `OLLAMA_HOST=0.0.0.0`),
   open the firewall port, then target `http://HOST_IP:PORT/v1` and use `http://host.docker.internal:PORT/v1`
   (the compose files map `host.docker.internal` → `host-gateway` on Linux).
2. Use host networking: `docker compose `   the provided host-networked compose`, keep `http://127.0.0.1:PORT/v1`.
3. Run the app on the host (not in a container): `http://localhost:PORT/v1`.

The same applies to `GET /api/models` — "refresh models" needs the provider
reachable; errors include a connectivity hint. Invalid/empty results never
silently fall back; check base URL, port, `/v1`, and any API key.

### Sampling parameters

Predefined defaults are applied and can be overridden per request (all
optional; same keys inside a nested `llm` object; `llm_*` aliases work):

| Field | Default | Notes |
|-------|---------|-------|
| `temperature` | `0.25` | env `TEMPERATURE` |
| `top_p` | `0.9` | env `TOP_P` |
| `top_k` | `40` | env `TOP_K`; sent in `extra_body` |
| `min_p` | `0.05` | env `MIN_P`; sent in `extra_body` |
| `repetition_penalty` | `1.05` | env `REPETITION_PENALTY`; `repeat_penalty` alias; sent in `extra_body` |
| `frequency_penalty` | `0.0` | env `FREQUENCY_PENALTY` |
| `presence_penalty` | `0.0` | env `PRESENCE_PENALTY` |
| `max_tokens` | `32768` | env `LLM_MAX_TOKENS` |
| `min_tokens` | – | sent in `extra_body` |
| `seed` | – | env `LLM_SEED` |
| `stop` | – | string or list; env `LLM_STOP` (comma-separated) |
| `extended_sampling` | `true` | env `LLM_EXTENDED_SAMPLING`; sends `top_k`/`min_p`/`repetition_penalty` in `extra_body` (set false for strict OpenAI) |
| `extra_body` / `llm_extra` | `{}` | arbitrary extra parameters merged into `extra_body` ("and others") |

Also exposed in the web UI under "Pokročilé parametry generování". Current
predefined values are returned (non-secret) by `GET /api/llm/config`.

### GET /api/models

List models exposed by a provider (`GET {base_url}/models`). Query params:
`base_url`, `api_key`, `model` (echoed as `current`; also `llm_*` aliases).
Server defaults are used for anything omitted.

```bash
curl "http://localhost:5000/api/models?base_url=http://192.168.1.10:1234/v1&api_key=sk-..."
# {"success": true, "models": ["model-a", "model-b"], "count": 2, ...}
```

Returns `400` for an invalid base URL and `502` when the provider cannot be
reached or errors.

### GET /api/llm/config

Current server-side provider: `{"base_url", "model", "api_key_set"}`. The API
key itself is never exposed.

---

## File Size Limits

- **Text**: Maximum 5,000 characters
- **Files**: Maximum 100 MB (configurable via `MAX_FILE_SIZE_MB`)

---

## Supported Languages

107 languages (ISO 639-1); full list via `GET /api/languages`. Includes
Czech (cs), English (en), Spanish (es), French (fr), German (de), Italian (it),
Portuguese (pt), Russian (ru), Chinese (zh), Japanese (ja), Korean (ko),
Slovak, Polish, Ukrainian, Bulgarian, Serbian, Croatian, Slovenian, Romanian,
Hungarian, Greek, Albanian, Dutch, Danish, Swedish, Norwegian, Finnish,
Estonian, Latvian, Lithuanian, Icelandic, Irish, Welsh, Basque, Catalan,
Galician, Turkish, Persian, Kurdish, Hebrew, Arabic, Hindi, Bengali, Tamil,
Telugu, Urdu, Thai, Vietnamese, Indonesian, Malay, Tagalog, Swahili, Amharic,
and many more (e.g. Hausa, Yoruba, Igbo, Zulu, Esperanto, Latin…).
Actual quality depends on the chosen LLM.

---

## Best Practices

1. **Check Task Status**: Always check task status before downloading
2. **Poll or Stream**: Use `/status` polling or the `/stream` SSE endpoint
3. **Monitor Queue**: Use `/api/stats` to monitor queue health
4. **Error Handling**: Handle 502 (LLM down) and 503 (queue down) gracefully

---

For more information, see:
- [Quick Start Guide](../QUICK_START.md)
- [Operations Manual](./manual.md)
- [Security Guide](../SECURITY_README.md)
