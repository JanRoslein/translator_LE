# Translator LE — lokální překladový nástroj pro ozbrojené složky

> **Sekundární dokumentace (čeština).** Primární dokumentace: [README.md](README.md)

Translator LE je samostatně hostovaná webová aplikace pro překlad policejních, právních a soudních dokumentů. Je navržena pro **offline / on-premise nasazení**: aplikace, AI model i dokumenty zůstávají ve vaší infrastruktuře. Při použití lokálního inference serveru nejsou obsahy dokumentů odesílány do veřejných cloudových služeb.

UI je lokalizované (35 evropských jazyků) a podporuje překlad textu, překlad dokumentů (TXT, PDF, DOC, DOCX, Markdown), OCR pro skenované PDF a konfiguraci AI poskytovatele/modelu.

---

## Obsah

- [Bezpečnost a práce s daty](#bezpečnost-a-práce-s-daty)
- [Přehled systému](#přehled-systému)
- [Požadavky](#požadavky)
- [Rychlé spuštění (lokálně)](#rychlé-spuštění-lokálně)
- [Nastavení lokálního AI inference serveru (povinné)](#nastavení-lokálního-ai-inference-serveru-povinné)
- [Doporučené modely pro překlad](#doporučené-modely-pro-překlad)
- [Nastavení modelu a inference pro policejní/právní překlady](#nastavení-modelu-a-inference-pro-policejníprávní-překlady)
- [Spuštění aplikace](#spuštění-aplikace)
- [Nasazení přes Docker](#nasazení-přes-docker)
- [Konfigurace](#konfigurace)
- [Provoz a řešení problémů](#provoz-a-řešení-problémů)
- [API](#api)
- [Zdroje a odkazy](#zdroje-a-odkazy)

---

## Bezpečnost a práce s daty

Nástroj je určen pro citlivé provozní dokumenty (úřední záznamy, protokoly o výslechu, právní podklady, soudní materiály). Proto:

- **AI model spouštějte lokálně** na schváleném hardware v důvěryhodné síti. V produkci nenastavujte veřejná AI API, pokud to výslovně nepovolují interní pravidla.
- **Redis, aplikace i modelový server držte uvnitř důvěryhodné sítě.**
- **Necommitujte tajné údaje.** Používejte `.env` (ignorováno gitem), viz `.env.example`.
- **Před sdílením kontrolujte logy.** Logy mohou obsahovat provozní metadata.
- **Překlad vždy ověřte před úředním použitím.** Strojový překlad je pomocný nástroj; právně relevantní výstup musí zkontrolovat kvalifikovaná osoba.
- **Skenované PDF / OCR:** OCR běží přes nakonfigurovaný lokální model endpoint (u vision modelu).

---

## Přehled systému

| Komponenta | Účel |
|---|---|
| Flask webová aplikace (`run.py`, `app/`) | UI + API pro překlad textu/souborů |
| Lokální LLM inference server | OpenAI-kompatibilní `/v1` endpoint pro překlad/OCR |
| Redis | Broker/backend výsledků pro asynchronní úlohy |
| Celery worker (`python run.py --worker`) | Zpracování asynchronního překladu dokumentů |

Podporované formáty: `TXT`, `PDF`, `DOC`, `DOCX`, `MD`.

Jazyky UI: 35 evropských jazyků (přepínač v hlavičce).

Překladové jazyky: definované v `config.py` (`SUPPORTED_LANGUAGES`).

---

## Požadavky

- **Python 3.12** (doporučeno)
- **Docker** (doporučeno pro Redis; také pro plné Docker nasazení)
- **Lokální OpenAI-kompatibilní AI inference server** (povinné)
- Dostatek RAM/VRAM pro zvolený model
- Doporučený OS: Linux (Windows/macOS vhodné pro test)

---

## Rychlé spuštění (lokálně)

```bash
# 1) Otevřete projekt
cd translator

# 2) Vytvořte Python prostředí
python3.12 -m venv .venv
source .venv/bin/activate
# Windows: .venv\Scripts\activate

# 3) Nainstalujte závislosti
pip install --upgrade pip
pip install -r requirements.txt

# 4) Konfigurace
cp .env.example .env
# Upravte .env (minimálně LLM_BASE_URL / LLM_MODEL podle potřeby)

# 5) Spusťte Redis (povinné pro asynchronní překlad souborů)
docker start translation-redis 2>/dev/null || docker run -d -p 6379:6379 --name translation-redis redis:7

# 6) Spusťte lokální AI inference server (viz další sekce)

# 7) Spusťte webovou aplikaci
python run.py

# 8) Ve druhém terminálu spusťte Celery worker (pro překlad souborů)
python run.py --worker
```

Otevřete: <http://localhost:5000>

---

## Nastavení lokálního AI inference serveru (povinné)

Aplikace **neobsahuje vlastní model**. Překladové požadavky posílá na **OpenAI-kompatibilní** inference server. Pro použití v prostředí ozbrojených složek tento server provozujte lokálně.

### Doporučené lokální inference servery

| Server | Vhodné pro | Poznámka |
|---|---|---|
| [llama.cpp](https://github.com/ggml-org/llama.cpp) (`llama-server`) | GGUF modely, CPU/GPU, praktický lokální provoz | Flexibilní, OpenAI-kompatibilní API, kvantizované GGUF modely, GPU offload. |
| [Strata](https://github.com/stratalab/strata-inference) | Lehký Rust inference engine (experimentální/ověřit) | Před provozním nasazením ověřte kompatibilitu modelu/formátu. |
| [LM Studio](https://lmstudio.ai/) | Desktop GUI + lokální server | Jednoduché stažení modelů a lokální OpenAI endpoint. |
| [Ollama](https://ollama.com/) | Jednoduchá lokální správa modelů | Vhodné pro testování; ověřte název modelu a endpoint. |
| [vLLM](https://github.com/vllm-project/vllm) | GPU serverové nasazení | Vhodné pro vyšší výkon na GPU. |
| [LocalAI](https://localai.io/) | Lokální OpenAI-kompatibilní API vrstva | Užitečné jako lokální API gateway. |

Výchozí nastavení aplikace:

```text
LLM_BASE_URL=http://127.0.0.1:1234/v1
LLM_MODEL=gemma4-27B-A4B
```

### Příklad: llama.cpp

```bash
./llama-server \
  -m /cesta/k/modelu.gguf \
  --host 127.0.0.1 \
  --port 1234 \
  -c 8192 \
  -ngl 99
```

Nastavení aplikace:

```bash
python run.py --llm-base-url http://127.0.0.1:1234/v1 --llm-model nazev-modelu
```

Nebo v `.env`:

```env
LLM_BASE_URL=http://127.0.0.1:1234/v1
LLM_MODEL=nazev-modelu
LLM_API_KEY=
```

V UI lze také dočasně přenastavit Base URL, API klíč a model.

---

## Doporučené modely pro překlad

Pro policejní/právní překlady preferujte modely, které jsou **silné v vícejazyčném překladu** (včetně menších/marginálních jazyků) a drží kvalitu i po kvantizaci.

### Doporučeno

- **Gemma 4 26B-A4B (MoE)** — velmi dobrý poměr kvality a výkonu pro lokální překlad. Varianta 26B-A4B je Mixture-of-Experts (26B celkem / ~3.8B aktivních parametrů).
  - V praxi jsme testovali **4bit imatrix GGUF kvantizaci od Unsloth** s **výbornými výsledky** pro překlad bez významné ztráty kvality.
  - Dobré výchozí zdroje: Unsloth Gemma 4 GGUF (včetně QAT/imatrix variant), viz odkazy níže.
- **Hunyuan MT modely (HY-MT / HY-MT2, specializované na překlad)** — modely cíleně dělané pro překlad. Vhodné, když chcete překladově specializovaný model; vždy otestujte na vašich jazykových párech a typech dokumentů.
  - HY-MT1.5: 1.8B/7B.
  - HY-MT2: 1.8B/7B/30B-A3B (včetně GGUF/kvantizovaných variant).

### Na co si dát pozor

Obecné coding/agentní modely mohou být výborné pro programování, ale často jsou **slabší v překladu menších jazyků**, zejména po agresivní kvantizaci. Platí to (podle verze/kvantizace) i pro modely optimalizované primárně na kód/agentní úlohy (např. některé Qwen coding/agentic varianty, Flint, Inkling2-mini apod.). Vždy testujte na reálných policejních/právních textech.

### Praktická doporučení

- Preferujte **překladově silný vícejazyčný model** před coding-specializovaným modelem.
- Pro poměr kvalita/velikost začněte u **Q4/Q5 imatrix nebo QAT** kvantizace; před nasazením otestujte.
- U právních/policejních textů preferujte **věrnost a terminologickou konzistenci** před kreativním stylem.
- Nechte dost RAM/VRAM na kontext (viz níže).
- Ověřte na reálných dokumentech: CZ <-> SK/PL/DE/EN/UK/RO/HU atd., jména, adresy, identifikátory, právní pojmy, doslovné citace.

---

## Nastavení modelu a inference pro policejní/právní překlady

### Nechte prostor na reasoning

Pokud používáte reasoning/thinking model, **nechte dostatečný kontext i pro reasoning tokeny** (nejen pro vstup a výstup). Příliš malý kontext může vést k uříznutí odpovědi nebo horší kvalitě.

Praktické pravidlo:
- rezerva pro vstupní chunk,
- rezerva pro přeložený výstup,
- rezerva navíc pro reasoning/interní tokeny (zejména u thinking modelů),
- neběžit na absolutním maximu kontextu.

### Volitelný finetune pro nižší režii reasoning tokenů

Pro Gemma 4 26B-A4B je vhodné vyzkoušet český finetune, který může výrazně snížit množství reasoning tokenů bez výrazné ztráty kvality:

- [bottlecapai/ThinkingCap-gemma-4-26B-A4B-it-GGUF](https://huggingface.co/bottlecapai/ThinkingCap-gemma-4-26B-A4B-it-GGUF)

Před provozním nasazením vždy otestujte na vlastních právních/policejních textech.

### Doporučené parametry překladu (výchozí bod)

Používejte konzervativní, málo „kreativní“ nastavení. Cíl je **věrný, přirozený, neumělý a nekreativní** překlad.

| Parametr | Doporučený začátek | Důvod |
|---|---:|---|
| Temperature | 0.1–0.3 (výchozí 0.25) | Nižší náhodnost, konzistentnější terminologie. |
| Top-p | 0.8–0.95 (výchozí 0.9) | Omezení nepravděpodobných tokenů. |
| Top-k | 20–40 (výchozí 40) | Stabilnější výstup. |
| Min-p | 0.0–0.05 (výchozí 0.05) | Filtrace málo pravděpodobného šumu. |
| Repetition penalty | 1.0–1.1 (výchozí 1.05) | Mírné omezení smyček. |
| Presence/frequency penalty | 0.0 | Obvykle nejlepší pro věrný překlad. |
| Max tokens | dostatečné pro chunk | Zabrání uříznutí překladu. |

Vyhněte se „kreativním“ nastavením (vysoká temperature/top-p) u úředních dokumentů. Jména, čísla, data, identifikátory a doslovné citace musí zůstat zachované.

---

## Spuštění aplikace

### Webová aplikace

```bash
python run.py
```

Užitečné volby:

```bash
python run.py --host 127.0.0.1 --port 5000
python run.py --env production --no-debug
python run.py --llm-base-url http://127.0.0.1:1234/v1 --llm-model gemma4-26B-A4B
```

### Celery worker (povinné pro asynchronní překlad souborů)

```bash
python run.py --worker
python run.py --worker --concurrency 2
```

### Health check

```bash
curl http://localhost:5000/api/health
```

---

## Nasazení přes Docker

```bash
docker compose up --build
```

Služby: web (Gunicorn), worker, beat, flower (`http://localhost:5555`), Redis.

Pokud LLM server běží na hostiteli, nastavte `LLM_BASE_URL` na adresu dosažitelnou z kontejneru (např. `host.docker.internal` nebo LAN IP hostitele).

---

## Konfigurace

Hlavní proměnné (`.env` / prostředí):

| Proměnná | Výchozí | Popis |
|---|---|---|
| `LLM_BASE_URL` | `http://127.0.0.1:1234/v1` | OpenAI-kompatibilní LLM endpoint |
| `LLM_MODEL` | `gemma4-27B-A4B` | Název/ID modelu na serveru |
| `LLM_API_KEY` | prázdné | API klíč (pokud server vyžaduje) |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis připojení |
| `MAX_FILE_SIZE_MB` | `100` | Max velikost uploadu |
| `MAX_TEXT_LENGTH` | `5000` | Max délka textu |
| `CHUNK_TOKEN_LIMIT` | `2048` | Velikost chunku pro dlouhé dokumenty |
| `TEMPERATURE` | `0.25` | Teplota generování |
| `OCR_MODEL` | `gemma4-27B-A4B` | OCR/vision model pro skenované PDF |
| `LOG_LEVEL` | `INFO` | Úroveň logování |

Viz `.env.example`.

---

## Provoz a řešení problémů

### Chyba připojení k LLM

- Ověřte, že inference server běží.
- Ověřte dostupné modely:

```bash
curl http://127.0.0.1:1234/v1/models
```

- Ověřte, že `LLM_BASE_URL` je dosažitelná z procesu/kontejneru aplikace.

### Asynchronní překlad souboru se nikdy nedokončí

- Musí běžet Redis.
- Musí běžet Celery worker:

```bash
docker start translation-redis
python run.py --worker
```

### Nízká kvalita překladu

- Použijte překladově silný vícejazyčný model (např. Gemma 4 26B-A4B nebo HY-MT).
- Snižte temperature (0.1–0.25).
- Zvětšete context window na inference serveru.
- U thinking modelů nechte rezervu na reasoning.
- Použijte lepší kvantizaci (např. Q4 imatrix/QAT) místo příliš agresivní.

### Špatné OCR u skenovaného PDF

- Zapněte OCR režim v UI.
- Použijte vision-capable model.
- Zkontrolujte kvalitu skenu/DPI.

---

## API

Viz:
- [docs/api_endpoints.md](docs/api_endpoints.md)
- [docs/manual.md](docs/manual.md)

Hlavní endpointy:
- `GET /` — web UI
- `POST /api/translate` — synchronní překlad textu/souboru
- `POST /api/translate/text` — asynchronní překlad textu
- `POST /api/translate/docx` — asynchronní překlad DOCX
- `POST /api/translate/pdf` — asynchronní překlad PDF
- `GET /api/task/<id>/status` — stav úlohy
- `GET /api/task/<id>/download` — stažení výsledku
- `GET /api/health` — health check

---

## Zdroje a odkazy

### Lokální inference servery
- llama.cpp: <https://github.com/ggml-org/llama.cpp>
- Strata inference engine: <https://github.com/stratalab/strata-inference>
- LM Studio: <https://lmstudio.ai/>
- Ollama: <https://ollama.com/>
- vLLM: <https://github.com/vllm-project/vllm>
- LocalAI: <https://localai.io/>

### Modely
- Gemma 4 (Google): <https://ai.google.dev/gemma/docs/gemma-4>
- Unsloth Gemma 4 guide: <https://unsloth.ai/docs/models/gemma-4>
- Unsloth Gemma 4 26B-A4B QAT GGUF: <https://huggingface.co/unsloth/gemma-4-26B-A4B-it-qat-GGUF>
- Hunyuan-MT (oficiální repo): <https://github.com/Tencent-Hunyuan/HY-MT>
- HY-MT1.5 7B GGUF: <https://huggingface.co/tencent/HY-MT1.5-7B-GGUF>
- HY-MT2 30B-A3B: <https://huggingface.co/tencent/Hy-MT2-30B-A3B>

### Finetune / optimalizace reasoning režie
- ThinkingCap Gemma 4 26B-A4B GGUF (český finetune): <https://huggingface.co/bottlecapai/ThinkingCap-gemma-4-26B-A4B-it-GGUF>

### GGUF / kvantizace
- GGUF formát (llama.cpp): <https://github.com/ggml-org/llama.cpp/blob/master/gguf-py/README.md>
- Unsloth dynamic quantization: <https://unsloth.ai/docs/basics/unsloth-dynamic-2.0-ggufs>
