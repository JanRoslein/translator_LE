"""
LLM client for the consolidated Translation App.

Wraps the OpenAI SDK against any OpenAI-compatible endpoint
(e.g. llama.cpp, LM Studio, vLLM) so the inference server URL, model and
optional API key can be injected at runtime (CLI args, env vars, Docker).

Exposes both a synchronous client (for Flask sync requests and Celery
workers) and an asynchronous client (for asyncio-native paths such as SSE
and async endpoints).
"""

import logging
import os
import re
from typing import Dict, List, Optional
from urllib.parse import urlsplit

from openai import OpenAI, AsyncOpenAI

from config import Config

logger = logging.getLogger(__name__)


class LLMError(RuntimeError):
    """Raised when the LLM inference call fails."""


_SCHEME_RE = re.compile(r'^[a-zA-Z][a-zA-Z0-9+.\-]*://')
_VERSION_SEGMENT_RE = re.compile(r'(^|/)v\d+(/|$)')

# Per-request provider overrides accepted by API routes and Celery tasks.
# Canonical key -> accepted aliases (a `llm_`-prefixed variant always works).

# String settings
STRING_OVERRIDES = {
    'base_url': ('llm_base_url', 'base_url', 'llm_url', 'endpoint'),
    'api_key': ('llm_api_key', 'api_key', 'key'),
    'model': ('llm_model', 'model'),
    'stop': ('llm_stop', 'stop'),  # comma-separated string or list
}

# Float sampling settings
FLOAT_OVERRIDES = {
    'temperature': ('llm_temperature', 'temperature'),
    'top_p': ('llm_top_p', 'top_p'),
    'min_p': ('llm_min_p', 'min_p'),
    'repetition_penalty': ('llm_repetition_penalty', 'repetition_penalty', 'repeat_penalty'),
    'frequency_penalty': ('llm_frequency_penalty', 'frequency_penalty'),
    'presence_penalty': ('llm_presence_penalty', 'presence_penalty'),
    'timeout': ('llm_timeout', 'timeout'),
}

# Integer sampling settings
INT_OVERRIDES = {
    'top_k': ('llm_top_k', 'top_k'),
    'max_tokens': ('llm_max_tokens', 'max_tokens'),
    'min_tokens': ('llm_min_tokens', 'min_tokens'),
    'seed': ('llm_seed', 'seed'),
    'max_retries': ('llm_max_retries', 'max_retries'),
}

# Boolean settings
BOOL_OVERRIDES = {
    'extended_sampling': ('llm_extended_sampling', 'extended_sampling'),
}

# Arbitrary extra parameters merged into the request `extra_body`
EXTRA_OVERRIDES = ('llm_extra', 'extra_body', 'extra_params', 'extra')

# Backwards-compatible alias
LLM_OVERRIDE_ALIASES = STRING_OVERRIDES

_CONTAINER_MARKERS = ('/.dockerenv', '/run/.containerenv')


def _in_container() -> bool:
    """Best-effort detection of running inside a container."""
    try:
        return any(os.path.exists(m) for m in _CONTAINER_MARKERS)
    except Exception:
        return False


def _connectivity_hint(base_url: str) -> str:
    """Human hint for connection failures, esp. localhost-from-container."""
    low = (base_url or '').lower()
    local = any(h in low for h in ('127.0.0.1', 'localhost', '::1'))
    if local and _in_container():
        return (
            "The app runs in a container: 'localhost'/'127.0.0.1' points at "
            "the container, not your host. Use http://host.docker.internal:PORT/v1 "
            "(needs LM Studio/Ollama to listen on 0.0.0.0 / 'Serve on Local Network'), "
            "or run with network_mode: host (the shipped docker-compose.yml already does), or run "
            "the app on the host."
        )
    if 'host.docker.internal' in low:
        return (
            "host.docker.internal reached no service on that port. Check the "
            "port, that your LLM server is running, and that it listens on "
            "0.0.0.0 (not only 127.0.0.1); on Linux use network_mode: host."
        )
    return (
        "Check the base URL (host, port, /v1), that the LLM server is running, "
        "and any API key."
    )

# Override keys -> LLMClient.__init__ parameter names (all accepted by from_overrides)
_OVERRIDE_TO_INIT_KEYS = (
    'base_url', 'api_key', 'model',
    'temperature', 'top_p', 'top_k', 'min_p', 'repetition_penalty',
    'frequency_penalty', 'presence_penalty', 'seed', 'min_tokens', 'stop',
    'extended_sampling', 'extra_body',
    'timeout', 'max_tokens', 'max_retries',
)


def _coerce_float(canonical, value):
    if isinstance(value, bool):
        raise ValueError(f"'{canonical}' must be a number")
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str) and value.strip():
        try:
            return float(value.strip())
        except ValueError as e:
            raise ValueError(f"'{canonical}' must be a number, got {value!r}") from e
    raise ValueError(f"'{canonical}' must be a number, got {value!r}")


def _coerce_int(canonical, value):
    if isinstance(value, bool):
        raise ValueError(f"'{canonical}' must be an integer")
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and value.strip():
        try:
            return int(value.strip())
        except ValueError as e:
            raise ValueError(f"'{canonical}' must be an integer, got {value!r}") from e
    raise ValueError(f"'{canonical}' must be an integer, got {value!r}")


def _coerce_bool(canonical, value):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        v = value.strip().lower()
        if v in ('1', 'true', 'yes', 'on'):
            return True
        if v in ('0', 'false', 'no', 'off'):
            return False
    raise ValueError(f"'{canonical}' must be a boolean, got {value!r}")


def _normalize_stop(stop):
    """Normalize a stop setting to a list of strings or None."""
    if stop is None:
        return None
    if isinstance(stop, str):
        s = stop.strip()
        return [s] if s else None
    if isinstance(stop, (list, tuple)):
        cleaned = [str(v).strip() for v in stop if str(v).strip()]
        return cleaned or None
    return [str(stop)]


def _present(value) -> bool:
    """True if the user actually supplied a value (not None / empty string)."""
    if value is None:
        return False
    if isinstance(value, str) and not value.strip():
        return False
    return True


def _is_blocked_host(hostname: str) -> bool:
    """Block obvious SSRF targets (cloud metadata / link-local / unspecified)."""
    import ipaddress
    host = (hostname or '').strip().lower().rstrip('.')
    if not host:
        return True
    # Block common metadata hostnames
    if host in {'metadata', 'metadata.google.internal', 'metadata.google', 'instance-data'}:
        return True
    if host.endswith('.internal') or host.endswith('.localdomain'):
        # allow host.docker.internal (explicitly useful) but block other internal names
        if host != 'host.docker.internal':
            return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False  # regular hostname; DNS rebinding is a separate concern
    # Block metadata/link-local/multicast/unspecified/reserved (except loopback,
    # which is the common local LLM case).
    if ip.is_loopback:
        return False
    if ip.is_unspecified or ip.is_link_local or ip.is_multicast or ip.is_reserved:
        return True
    # explicit metadata IPs
    if str(ip) in {'169.254.169.254', '100.100.100.200'}:
        return True
    return False


def _same_origin_base_url(a: str, b: str) -> bool:
    """Return True when two normalized base URLs point to the same origin."""
    try:
        pa, pb = urlsplit(normalize_base_url(a)), urlsplit(normalize_base_url(b))
    except Exception:
        return False
    return (pa.scheme, pa.hostname, pa.port) == (pb.scheme, pb.hostname, pb.port)


def normalize_base_url(url: str) -> str:
    """Normalize an OpenAI-compatible base URL.

    Accepts ``IP:port``, ``host/v1``, full ``http(s)://host:port[/path]/v1``
    forms. Adds ``http://`` when the scheme is missing, strips trailing
    slashes and appends ``/v1`` when no ``/vN`` version segment is present.
    Raises ValueError for empty / non-HTTP / unsafe URLs.
    """
    if not url or not isinstance(url, str):
        raise ValueError("LLM base URL must be a non-empty string")
    url = url.strip()
    if not url:
        raise ValueError("LLM base URL must be a non-empty string")
    if not _SCHEME_RE.match(url):
        url = 'http://' + url
    url = url.rstrip('/')
    parsed = urlsplit(url)
    if parsed.scheme not in ('http', 'https'):
        raise ValueError("LLM base URL scheme must be http or https")
    if not parsed.netloc:
        raise ValueError(f"Invalid LLM base URL: {url}")
    if parsed.username or parsed.password:
        raise ValueError("LLM base URL must not contain embedded credentials")
    hostname = (parsed.hostname or '').strip().lower()
    if _is_blocked_host(hostname):
        raise ValueError("LLM base URL host is not allowed")
    path = parsed.path or ''
    if not _VERSION_SEGMENT_RE.search(path):
        url = url + '/v1'
    return url


def extract_llm_overrides(source: Optional[Dict]) -> Dict:
    """Extract optional provider/model/sampling overrides from a payload.

    Accepts canonical keys, `llm_*` aliases, a nested ``llm`` /
    ``provider_config`` object; top-level keys win. Empty values are ignored
    so callers fall back to server configuration. Numeric settings are
    coerced (and validated); ``llm_extra``/``extra_body`` dicts are passed
    through as arbitrary extra request parameters. Raises ValueError on
    invalid values or base URL.
    """
    if not source or not isinstance(source, dict):
        return {}
    merged = {}
    for nest_key in ('llm', 'provider_config'):
        nested = source.get(nest_key)
        if isinstance(nested, dict):
            merged.update(nested)
    merged.update({k: v for k, v in source.items() if k not in ('llm', 'provider_config')})

    overrides: Dict = {}

    # string settings
    for canonical, aliases in STRING_OVERRIDES.items():
        for name in aliases:
            value = merged.get(name)
            if canonical == 'stop':
                if isinstance(value, list) and value:
                    overrides['stop'] = [str(v) for v in value]
                    break
                if isinstance(value, str) and value.strip():
                    overrides['stop'] = value.strip()
                    break
            elif _present(value) and isinstance(value, str) and value.strip():
                overrides[canonical] = value.strip()
                break
            elif canonical == 'api_key' and _present(value):
                # allow non-string keys defensively; always stringify
                overrides[canonical] = str(value).strip()
                break

    # numeric settings
    for canonical, aliases in FLOAT_OVERRIDES.items():
        for name in aliases:
            value = merged.get(name)
            if _present(value):
                overrides[canonical] = _coerce_float(canonical, value)
                break
    for canonical, aliases in INT_OVERRIDES.items():
        for name in aliases:
            value = merged.get(name)
            if _present(value):
                overrides[canonical] = _coerce_int(canonical, value)
                break

    # Clamp user-supplied operational limits to safe bounds.
    if 'timeout' in overrides:
        overrides['timeout'] = max(1.0, min(float(overrides['timeout']), 300.0))
    if 'max_tokens' in overrides:
        overrides['max_tokens'] = max(1, min(int(overrides['max_tokens']), 131072))
    if 'max_retries' in overrides:
        overrides['max_retries'] = max(0, min(int(overrides['max_retries']), 5))
    if 'top_k' in overrides:
        overrides['top_k'] = max(0, min(int(overrides['top_k']), 1000))

    # boolean settings
    for canonical, aliases in BOOL_OVERRIDES.items():
        for name in aliases:
            value = merged.get(name)
            if _present(value):
                overrides[canonical] = _coerce_bool(canonical, value)
                break

    # arbitrary extra request params
    for name in EXTRA_OVERRIDES:
        value = merged.get(name)
        if isinstance(value, dict) and value:
            overrides.setdefault('extra_body', {}).update(value)

    if 'base_url' in overrides:
        overrides['base_url'] = normalize_base_url(overrides['base_url'])
    return overrides


SYSTEM_PROMPT_TEMPLATE = (
    "You are a professional legal translator working for Czech law "
    "enforcement (police). Translate the provided text from "
    "{source_language} to {target_language}.\n\n"
    "Context: the source is typically a legal or police document — "
    "statutes, judgments, procedural rulings, protocols, interrogation "
    "transcripts, witness statements, confessions, evidence lists, official "
    "correspondence, or expert reports. Direct citations of what a person "
"said (e.g. in interrogations or testimony) must be rendered faithfully: "
"do NOT clean up, sanitize, shorten, or editorialize what speakers said; "
"do not add or remove words; preserve their register, including vulgarity, "
"and render what was said correctly in the target language. Keep speech "
"marks and attribution intact.\n\n"
    "Instructions:\n"
    "- Translate accurately and completely; do NOT summarize, omit, or add "
    "content; do NOT add explanations, comments, notes, or headings.\n"
    "- Your own output must be flawless in the target language: correct "
    "grammar, spelling, punctuation, inflection and style, EVEN WHEN the "
    "input is grammatically wrong, misspelled, informal, or broken. You fix "
    "the form of YOUR translation, never the content.\n"
    "- Preserve the exact meaning, facts, tone and register of the source. "
    "Keep vulgarity, slang, rudeness and informal phrasing exactly as used; "
    "do NOT sanitize, polish, or rewrite profanity; do NOT convert vulgar "
    "language into formal/'police'/academic language, and do NOT make clean "
    "language vulgar. Tone and register stay unchanged.\n"
    "- Keep names of persons, places, organizations, roles and titles; case, "
    "file and document numbers; dates, times, amounts; statutory and legal "
    "references; abbreviations; verbatim, untranslated.\n"
    "- Maintain original formatting: headings, lists, numbering, paragraphs, "
    "quotation marks, line breaks.\n\n"
    "Output ONLY the translation, nothing else. Do NOT include any "
    "reasoning, analysis, thinking, planning, preamble, meta-commentary, "
    "notes, or self-correction. Do NOT explain what you are doing. Begin "
    "directly with the translated text in the target language."
)


# English language names for the LLM prompt. Kept separate from the UI
# display names (Config.SUPPORTED_LANGUAGES, localized) so the model
# always receives unambiguous English language identifiers.
_PROMPT_LANGUAGE_NAMES = {
    'cs': 'Czech',
    'en': 'English',
    'es': 'Spanish',
    'fr': 'French',
    'de': 'German',
    'it': 'Italian',
    'pt': 'Portuguese',
    'ru': 'Russian',
    'zh': 'Chinese',
    'ja': 'Japanese',
    'ko': 'Korean',
    'sk': 'Slovak',
    'pl': 'Polish',
    'uk': 'Ukrainian',
    'be': 'Belarusian',
    'bg': 'Bulgarian',
    'sr': 'Serbian',
    'hr': 'Croatian',
    'bs': 'Bosnian',
    'sl': 'Slovenian',
    'mk': 'Macedonian',
    'ro': 'Romanian',
    'mo': 'Moldovan',
    'hu': 'Hungarian',
    'el': 'Greek',
    'sq': 'Albanian',
    'nl': 'Dutch',
    'da': 'Danish',
    'sv': 'Swedish',
    'no': 'Norwegian',
    'nb': 'Norwegian Bokmål',
    'nn': 'Norwegian Nynorsk',
    'fi': 'Finnish',
    'et': 'Estonian',
    'lv': 'Latvian',
    'lt': 'Lithuanian',
    'is': 'Icelandic',
    'ga': 'Irish',
    'gd': 'Scottish Gaelic',
    'cy': 'Welsh',
    'mt': 'Maltese',
    'eu': 'Basque',
    'ca': 'Catalan',
    'gl': 'Galician',
    'oc': 'Occitan',
    'rm': 'Romansh',
    'lb': 'Luxembourgish',
    'fy': 'Frisian',
    'af': 'Afrikaans',
    'hy': 'Armenian',
    'ka': 'Georgian',
    'az': 'Azerbaijani',
    'kk': 'Kazakh',
    'ky': 'Kyrgyz',
    'uz': 'Uzbek',
    'tk': 'Turkmen',
    'tt': 'Tatar',
    'ba': 'Bashkir',
    'mn': 'Mongolian',
    'tr': 'Turkish',
    'fa': 'Persian',
    'ps': 'Pashto',
    'ku': 'Kurdish',
    'ckb': 'Kurdish Sorani',
    'he': 'Hebrew',
    'yi': 'Yiddish',
    'ar': 'Arabic',
    'hi': 'Hindi',
    'bn': 'Bengali',
    'pa': 'Punjabi',
    'gu': 'Gujarati',
    'mr': 'Marathi',
    'ta': 'Tamil',
    'te': 'Telugu',
    'kn': 'Kannada',
    'ml': 'Malayalam',
    'or': 'Odia',
    'as': 'Assamese',
    'ne': 'Nepali',
    'si': 'Sinhala',
    'ur': 'Urdu',
    'sd': 'Sindhi',
    'th': 'Thai',
    'lo': 'Lao',
    'my': 'Burmese',
    'km': 'Khmer',
    'vi': 'Vietnamese',
    'id': 'Indonesian',
    'ms': 'Malay',
    'jv': 'Javanese',
    'su': 'Sundanese',
    'tl': 'Tagalog',
    'sw': 'Swahili',
    'am': 'Amharic',
    'ha': 'Hausa',
    'yo': 'Yoruba',
    'ig': 'Igbo',
    'zu': 'Zulu',
    'xh': 'Xhosa',
    'st': 'Southern Sotho',
    'sn': 'Shona',
    'rw': 'Kinyarwanda',
    'so': 'Somali',
    'om': 'Oromo',
    'mg': 'Malagasy',
    'eo': 'Esperanto',
    'la': 'Latin',
}


def _language_name(code: str) -> str:
    """Map an ISO code to an English display name for the prompt."""
    return _PROMPT_LANGUAGE_NAMES.get(code.lower(), code)


_THINK_TAG_RE = re.compile(
    r'<(think|thinking|reasoning)\b[^>]*>.*?</\1\s*>',
    re.DOTALL | re.IGNORECASE,
)
_THINK_OPEN_RE = re.compile(
    r'<(think|thinking|reasoning)\b[^>]*>.*?$',
    re.DOTALL | re.IGNORECASE,
)


def strip_thinking_blocks(text: str) -> str:
    """Remove reasoning/thinking segments from model output.

    Not just tag-stripping: providers are asked to disable thinking; this is
    a safety net. Removes <think>/<thinking>/<reasoning> blocks (closed, and
    unclosed up to end). Content/final translation outside them is preserved.
    """
    if not text:
        return text
    prev = None
    cur = text
    # iterate to collapse nested/sequential blocks
    while prev != cur:
        prev = cur
        cur = _THINK_TAG_RE.sub('', cur)
    # unclosed opening tag -> drop everything after it
    cur = _THINK_OPEN_RE.sub('', cur)
    return cur


def _part_text(part) -> str:
    """Text from a content part (object or dict)."""
    if part is None:
        return ''
    if isinstance(part, str):
        return part
    if isinstance(part, dict):
        return part.get('text') or part.get('content') or ''
    return getattr(part, 'text', None) or getattr(part, 'content', '') or ''


def _extract_message_text(message) -> str:
    """Extract the final translation text from an OpenAI-style chat message.

    Uses `message.content`, handling string OR list-of-parts (vision servers).
    Reasoning output is never returned: `reasoning_content`/`reasoning` are
    ignored, and <think>/<thinking>/<reasoning> blocks are stripped. Falls
    back to `output_text`/`text`. Returns '' if nothing usable.
    """
    if message is None:
        return ''

    content = getattr(message, 'content', None)
    if content is None and isinstance(message, dict):
        content = message.get('content')

    if isinstance(content, str) and content.strip():
        cleaned = strip_thinking_blocks(content).strip()
        if cleaned:
            return cleaned
    if isinstance(content, list):
        joined = "".join(_part_text(p) for p in content)
        cleaned = strip_thinking_blocks(joined).strip()
        if cleaned:
            return cleaned

    # non-standard NON-reasoning output fields (never reasoning fields)
    for attr in ('output_text', 'text'):
        value = getattr(message, attr, None)
        if value is None and isinstance(message, dict):
            value = message.get(attr)
        if isinstance(value, str) and value.strip():
            cleaned = strip_thinking_blocks(value).strip()
            if cleaned:
                return cleaned
        if isinstance(value, list):
            joined = "".join(_part_text(p) for p in value)
            cleaned = strip_thinking_blocks(joined).strip()
            if cleaned:
                return cleaned

    return ''


def _finish_reason(response):
    try:
        choices = getattr(response, 'choices', None)
        if choices is None and isinstance(response, dict):
            choices = response.get('choices')
        if not choices:
            return None
        first = choices[0]
        fr = getattr(first, 'finish_reason', None)
        if fr is None and isinstance(first, dict):
            fr = first.get('finish_reason')
        return fr
    except Exception:
        return None


def _first_message(response):
    """First chat message, or None if no choices."""
    try:
        choices = getattr(response, 'choices', None)
        if choices is None and isinstance(response, dict):
            choices = response.get('choices')
        if not choices:
            return None
        first = choices[0]
        msg = getattr(first, 'message', None)
        if msg is None and isinstance(first, dict):
            msg = first.get('message')
        return msg
    except Exception:
        return None


def _err_body(e):
    """Best-effort error body from an OpenAI APIError."""
    body = getattr(e, 'body', None)
    if body is not None:
        return body
    resp = getattr(e, 'response', None)
    try:
        return resp.text if resp is not None else None
    except Exception:
        return None


def _safe_raw(response):
    """Best-effort raw dump for diagnostics (no secrets in chat content)."""
    try:
        if hasattr(response, 'model_dump_json'):
            return response.model_dump_json()
        return str(response)
    except Exception:
        return '<unprintable response>'


class LLMClient:
    """OpenAI-compatible LLM client with sync and async interfaces."""

    def __init__(
        self,
        base_url: str = None,
        model: str = None,
        api_key: str = None,
        temperature: float = None,
        timeout: float = None,
        max_tokens: int = None,
        max_retries: int = None,
        # Sampling parameters (predefined defaults, user-overridable)
        top_p: float = None,
        top_k: int = None,
        min_p: float = None,
        repetition_penalty: float = None,
        frequency_penalty: float = None,
        presence_penalty: float = None,
        seed: int = None,
        min_tokens: int = None,
        stop=None,
        extended_sampling: bool = None,
        extra_body: Dict = None,
    ):
        self.base_url = normalize_base_url(base_url or Config.LLM_BASE_URL)
        self.model = model or Config.LLM_MODEL
        self.api_key = api_key or Config.LLM_API_KEY or 'not-needed'
        self.temperature = temperature if temperature is not None else Config.TEMPERATURE
        self.top_p = top_p if top_p is not None else Config.TOP_P
        self.top_k = top_k if top_k is not None else Config.TOP_K
        self.min_p = min_p if min_p is not None else Config.MIN_P
        self.repetition_penalty = (
            repetition_penalty if repetition_penalty is not None
            else Config.REPETITION_PENALTY
        )
        self.frequency_penalty = (
            frequency_penalty if frequency_penalty is not None
            else Config.FREQUENCY_PENALTY
        )
        self.presence_penalty = (
            presence_penalty if presence_penalty is not None
            else Config.PRESENCE_PENALTY
        )
        self.seed = seed if seed is not None else Config.LLM_SEED
        self.min_tokens = min_tokens
        self.stop = _normalize_stop(stop) if stop is not None else _normalize_stop(Config.LLM_STOP)
        self.extended_sampling = (
            extended_sampling if extended_sampling is not None
            else Config.LLM_EXTENDED_SAMPLING
        )
        self.extra_body = dict(extra_body or {})
        self.timeout = timeout or Config.LLM_TIMEOUT
        self.max_tokens = max_tokens if max_tokens is not None else Config.LLM_MAX_TOKENS
        self.max_retries = max_retries or Config.LLM_MAX_RETRIES

        common = dict(
            base_url=self.base_url,
            api_key=self.api_key,
            timeout=self.timeout,
            max_retries=self.max_retries,
        )
        self.client = OpenAI(**common)
        self.async_client = AsyncOpenAI(**common)

        logger.info(
            "LLM client initialized: model=%s base_url=%s api_key=%s",
            self.model, self.base_url, 'set' if self.api_key != 'not-needed' else 'not-needed',
        )

    # ------------------------------------------------------------------
    # Request construction
    # ------------------------------------------------------------------
    def request_kwargs(self, text: str, source_lang: str, target_lang: str) -> Dict:
        """Build kwargs for chat.completions.create with sampling parameters.

        OpenAI-standard params are passed directly; non-standard
        (top_k / min_p / repetition_penalty / min_tokens) go in `extra_body`
        when `extended_sampling` is enabled. `repetition_penalty` is sent
        under both `repetition_penalty` and `repeat_penalty` names since
        local servers differ; servers that don't recognize keys ignore them
        (or disable `extended_sampling` for strict OpenAI endpoints).
        """
        kwargs: Dict = {
            'model': self.model,
            'messages': self.build_messages(text, source_lang, target_lang),
            'temperature': self.temperature,
            'max_tokens': self.max_tokens,
            'top_p': self.top_p,
            'frequency_penalty': self.frequency_penalty,
            'presence_penalty': self.presence_penalty,
        }
        if self.seed is not None:
            kwargs['seed'] = self.seed
        if self.stop:
            kwargs['stop'] = self.stop

        extra: Dict = {}
        if self.extended_sampling:
            extra['top_k'] = self.top_k
            extra['min_p'] = self.min_p
            extra['repetition_penalty'] = self.repetition_penalty
            extra['repeat_penalty'] = self.repetition_penalty
            if self.min_tokens is not None:
                extra['min_tokens'] = self.min_tokens
        # user-supplied arbitrary params win
        extra.update(self.extra_body)
        if extra:
            kwargs['extra_body'] = extra
        return kwargs

    # ------------------------------------------------------------------
    # Prompt construction
    # ------------------------------------------------------------------
    def build_messages(self, text: str, source_lang: str, target_lang: str) -> list:
        """Build the chat messages for a translation request."""
        system_prompt = SYSTEM_PROMPT_TEMPLATE.format(
            source_language=_language_name(source_lang),
            target_language=_language_name(target_lang),
        )
        user_prompt = (
            f"Translate the following text from "
            f"{_language_name(source_lang)} to {_language_name(target_lang)}:\n\n{text}"
        )
        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

    # ------------------------------------------------------------------
    # Synchronous interface (Flask sync requests, Celery workers)
    # ------------------------------------------------------------------
    def translate(self, text: str, source_lang: str, target_lang: str) -> str:
        """Translate text synchronously."""
        try:
            kwargs = self.request_kwargs(text, source_lang, target_lang)
            response = self.client.chat.completions.create(**kwargs)
            content = _extract_message_text(_first_message(response))
            if not content.strip() and _finish_reason(response) == 'length':
                # token budget was consumed (e.g. by reasoning); retry bigger
                retry = dict(kwargs)
                retry['max_tokens'] = min(int(retry.get('max_tokens') or self.max_tokens) * 2, 32768)
                logger.warning("finish_reason=length; retrying with max_tokens=%s", retry['max_tokens'])
                response = self.client.chat.completions.create(**retry)
                content = _extract_message_text(_first_message(response))
            if not content.strip():
                logger.error("Empty response from LLM; raw=%s", _safe_raw(response))
                raise LLMError("Empty response from LLM")
            return content.strip()
        except LLMError:
            raise
        except Exception as e:
            logger.error("LLM sync call failed: %s | body=%s", e, _err_body(e))
            raise LLMError(f"Translation failed: {e}") from e

    # ------------------------------------------------------------------
    # Asynchronous interface (asyncio paths: SSE, async endpoints)
    # ------------------------------------------------------------------
    async def translate_async(
        self, text: str, source_lang: str, target_lang: str
    ) -> str:
        """Translate text asynchronously using AsyncOpenAI."""
        try:
            kwargs = self.request_kwargs(text, source_lang, target_lang)
            response = await self.async_client.chat.completions.create(**kwargs)
            content = _extract_message_text(_first_message(response))
            if not content.strip() and _finish_reason(response) == 'length':
                retry = dict(kwargs)
                retry['max_tokens'] = min(int(retry.get('max_tokens') or self.max_tokens) * 2, 32768)
                logger.warning("finish_reason=length; retrying with max_tokens=%s", retry['max_tokens'])
                response = await self.async_client.chat.completions.create(**retry)
                content = _extract_message_text(_first_message(response))
            if not content.strip():
                logger.error("Empty response from LLM; raw=%s", _safe_raw(response))
                raise LLMError("Empty response from LLM")
            return content.strip()
        except LLMError:
            raise
        except Exception as e:
            logger.error("LLM async call failed: %s", e)
            raise LLMError(f"Translation failed: {e}") from e

    # ------------------------------------------------------------------
    # Provider introspection
    # ------------------------------------------------------------------
    def list_models(self) -> List[str]:
        """List model IDs exposed by the OpenAI-compatible server (GET /models).

        Uses a short-lived client with no retries so an unreachable provider
        fails fast with a clear message instead of silently retrying.
        """
        try:
            client = OpenAI(
                base_url=self.base_url,
                api_key=self.api_key,
                timeout=min(float(self.timeout or 30), 30.0),
                max_retries=0,
            )
            response = client.models.list()
            ids = sorted({m.id for m in response.data if getattr(m, 'id', None)})
            return ids
        except Exception as e:
            logger.error("Listing models failed (base_url=%s): %s", self.base_url, e)
            hint = _connectivity_hint(self.base_url)
            raise LLMError(
                f"Could not list models from {self.base_url}: {e}. {hint}"
            ) from e

    @classmethod
    def from_overrides(cls, overrides: Optional[Dict[str, str]] = None,
                       **defaults) -> 'LLMClient':
        """Build a client from server defaults plus per-request overrides.

        Unknown keys are ignored; valid overrides come from
        `extract_llm_overrides`. Returns a fresh (uncached) client.

        Security: when a custom base_url is supplied without an explicit
        api_key, do NOT inherit the server-configured API key (prevents
        leaking server credentials to an attacker-controlled endpoint).
        """
        params = dict(defaults)
        for key in _OVERRIDE_TO_INIT_KEYS:
            if overrides and key in overrides:
                params[key] = overrides[key]

        # Prevent credential exfiltration via SSRF-like base_url override.
        if overrides and 'base_url' in overrides and 'api_key' not in overrides:
            server_base = defaults.get('base_url') or Config.LLM_BASE_URL
            if not _same_origin_base_url(overrides['base_url'], server_base):
                params['api_key'] = 'not-needed'
        return cls(**params)

    def describe(self) -> Dict[str, Optional[str]]:
        """Return a non-secret description of the configured endpoint."""
        return {
            'base_url': self.base_url,
            'model': self.model,
            'api_key_set': self.api_key not in ('not-needed', ''),
            'temperature': self.temperature,
            'top_p': self.top_p,
            'top_k': self.top_k,
            'min_p': self.min_p,
            'repetition_penalty': self.repetition_penalty,
            'frequency_penalty': self.frequency_penalty,
            'presence_penalty': self.presence_penalty,
            'seed': self.seed,
            'max_tokens': self.max_tokens,
            'min_tokens': self.min_tokens,
            'stop': self.stop,
            'extended_sampling': self.extended_sampling,
        }


_client_instance: Optional[LLMClient] = None


def get_llm_client(**overrides) -> LLMClient:
    """Return a (cached) LLM client, applying any runtime overrides."""
    global _client_instance
    if _client_instance is None or overrides:
        _client_instance = LLMClient(**overrides)
    return _client_instance
