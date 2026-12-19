"""Tests for per-request LLM provider selection and model listing."""

import pytest
from unittest.mock import MagicMock, patch

from app import create_app
from app.services.llm_client import (
    LLMClient,
    LLMError,
    extract_llm_overrides,
    normalize_base_url,
)
from app.services.translation_service import TranslationService
from app.services.cache_manager import CacheManager


# ============================================
# normalize_base_url
# ============================================
class TestNormalizeBaseUrl:
    def test_ip_port_gets_scheme_and_v1(self):
        assert normalize_base_url('192.168.1.10:1234') == 'http://192.168.1.10:1234/v1'

    def test_ip_port_v1_unchanged(self):
        assert normalize_base_url('192.168.1.10:1234/v1') == 'http://192.168.1.10:1234/v1'

    def test_localhost_v1(self):
        assert normalize_base_url('http://127.0.0.1:1234/v1') == 'http://127.0.0.1:1234/v1'

    def test_trailing_slash_stripped(self):
        assert normalize_base_url('http://host:1234/v1/') == 'http://host:1234/v1'

    def test_host_only_appends_v1(self):
        assert normalize_base_url('http://host:1234') == 'http://host:1234/v1'

    def test_https_kept(self):
        assert normalize_base_url('https://api.openai.com/v1') == 'https://api.openai.com/v1'

    def test_https_host_appends_v1(self):
        assert normalize_base_url('https://api.openai.com') == 'https://api.openai.com/v1'

    def test_openrouter_api_v1_kept(self):
        assert normalize_base_url('https://openrouter.ai/api/v1') == 'https://openrouter.ai/api/v1'

    def test_custom_path_appends_v1(self):
        assert normalize_base_url('http://host:1234/api') == 'http://host:1234/api/v1'

    def test_rejects_non_http_scheme(self):
        with pytest.raises(ValueError):
            normalize_base_url('ftp://host/v1')

    def test_rejects_empty(self):
        with pytest.raises(ValueError):
            normalize_base_url('   ')

    def test_rejects_missing_host(self):
        with pytest.raises(ValueError):
            normalize_base_url('http:///v1')


# ============================================
# extract_llm_overrides
# ============================================
class TestExtractLlmOverrides:
    def test_empty(self):
        assert extract_llm_overrides({}) == {}
        assert extract_llm_overrides(None) == {}

    def test_canonical_keys(self):
        out = extract_llm_overrides({
            'llm_base_url': '10.0.0.5:8000',
            'llm_api_key': 'sk-secret',
            'llm_model': 'my-model',
        })
        assert out == {
            'base_url': 'http://10.0.0.5:8000/v1',
            'api_key': 'sk-secret',
            'model': 'my-model',
        }

    def test_aliases(self):
        out = extract_llm_overrides({'base_url': 'http://h:1/v1', 'api_key': 'k', 'model': 'm'})
        assert out == {'base_url': 'http://h:1/v1', 'api_key': 'k', 'model': 'm'}

    def test_nested_llm_object(self):
        out = extract_llm_overrides({'llm': {'base_url': 'http://h:1/v1', 'model': 'm'}})
        assert out['base_url'] == 'http://h:1/v1'
        assert out['model'] == 'm'

    def test_top_level_wins_over_nested(self):
        out = extract_llm_overrides({
            'llm': {'model': 'nested'},
            'llm_model': 'top',
        })
        assert out['model'] == 'top'

    def test_blank_values_ignored(self):
        out = extract_llm_overrides({'llm_base_url': '  ', 'llm_model': '', 'llm_api_key': None})
        assert out == {}

    def test_invalid_base_url_raises(self):
        with pytest.raises(ValueError):
            extract_llm_overrides({'llm_base_url': 'ftp://nope'})

    def test_api_key_not_returned_when_absent(self):
        assert 'api_key' not in extract_llm_overrides({'llm_model': 'm'})


# ============================================
# LLMClient.from_overrides
# ============================================
class TestFromOverrides:
    def test_applies_overrides(self):
        c = LLMClient.from_overrides({
            'base_url': 'http://1.2.3.4:9000',  # normalize applied
            'api_key': 'secret',
            'model': 'other-model',
        })
        assert c.base_url == 'http://1.2.3.4:9000/v1'
        assert c.api_key == 'secret'
        assert c.model == 'other-model'

    def test_unknown_keys_ignored(self):
        c = LLMClient.from_overrides({'nope': 'x', 'model': 'm'}, base_url='http://x/v1')
        assert c.model == 'm'

    def test_describe_hides_key(self):
        c = LLMClient(base_url='http://x/v1', model='m', api_key='topsecret')
        d = c.describe()
        assert d['api_key_set'] is True
        assert 'topsecret' not in str(d)


# ============================================
# list_models
# ============================================
class TestListModels:
    def test_lists_sorted_ids(self):
        c = LLMClient(base_url='http://x/v1', model='m', api_key='k')
        with patch('app.services.llm_client.OpenAI') as openai_cls:
            openai_cls.return_value.models.list.return_value = MagicMock(data=[
                MagicMock(id='zeta'), MagicMock(id='alpha'), MagicMock(id='alpha'),
            ])
            assert c.list_models() == ['alpha', 'zeta']

    def test_wraps_errors(self):
        c = LLMClient(base_url='http://x/v1', model='m', api_key='k')
        with patch('app.services.llm_client.OpenAI') as openai_cls:
            openai_cls.return_value.models.list.side_effect = Exception('conn refused')
            with pytest.raises(LLMError):
                c.list_models()


# ============================================
# Cache key includes provider + model
# ============================================
class TestCacheKeyProvider:
    def _service(self, base_url, model):
        llm = MagicMock()
        llm.base_url = base_url
        llm.model = model
        llm.translate.return_value = 'x'
        return TranslationService(llm_client=llm,
                                  cache=CacheManager(redis_url='redis://127.0.0.1:1/0'))

    def test_different_model_different_key(self):
        a = self._service('http://x/v1', 'm1')._cache_key('t', 'en', 'es')
        b = self._service('http://x/v1', 'm2')._cache_key('t', 'en', 'es')
        assert a != b

    def test_different_provider_different_key(self):
        a = self._service('http://x/v1', 'm')._cache_key('t', 'en', 'es')
        b = self._service('http://y/v1', 'm')._cache_key('t', 'en', 'es')
        assert a != b


# ============================================
# API routes
# ============================================
@pytest.fixture
def app():
    app = create_app('testing')
    app.config['TESTING'] = True
    app.config['UPLOAD_FOLDER'] = '/tmp/test_uploads'
    return app


@pytest.fixture
def client(app):
    return app.test_client()


class TestApiProviderOverrides:
    def test_translate_with_llm_overrides(self, client):
        with patch('app.routes.api.TranslationService') as svc_cls:
            svc = svc_cls.return_value
            svc.translate_text.return_value = 'hola'
            resp = client.post('/api/translate', json={
                'type': 'text',
                'source_text': 'hello',
                'source_lang': 'en',
                'target_lang': 'es',
                'llm_base_url': 'http://192.168.1.10:1234',  # no scheme-less; adds /v1
                'llm_api_key': 'sk-x',
                'llm_model': 'my-model',
            })
        assert resp.status_code == 200, resp.get_json()
        assert resp.json['success'] is True
        # service constructed with a per-request client
        kwargs = svc_cls.call_args.kwargs
        llm = kwargs['llm_client']
        assert isinstance(llm, LLMClient)
        assert llm.base_url == 'http://192.168.1.10:1234/v1'
        assert llm.api_key == 'sk-x'
        assert llm.model == 'my-model'

    def test_translate_without_overrides_uses_default_service(self, client):
        with patch('app.routes.api.TranslationService') as svc_cls:
            svc_cls.return_value.translate_text.return_value = 'hola'
            resp = client.post('/api/translate', json={
                'type': 'text', 'source_text': 'hello',
                'source_lang': 'en', 'target_lang': 'es',
            })
        assert resp.status_code == 200
        assert svc_cls.call_args.kwargs == {}

    def test_invalid_base_url_rejected(self, client):
        resp = client.post('/api/translate', json={
            'type': 'text', 'source_text': 'hello',
            'source_lang': 'en', 'target_lang': 'es',
            'llm_base_url': 'ftp://evil.example/v1',
        })
        assert resp.status_code == 400

    def test_nested_llm_object(self, client):
        with patch('app.routes.api.TranslationService') as svc_cls:
            svc_cls.return_value.translate_text.return_value = 'hola'
            resp = client.post('/api/translate', json={
                'type': 'text', 'source_text': 'hello',
                'source_lang': 'en', 'target_lang': 'es',
                'llm': {'base_url': 'http://h:1/v1', 'model': 'm', 'api_key': 'k'},
            })
        assert resp.status_code == 200
        assert svc_cls.call_args.kwargs['llm_client'].model == 'm'


class TestApiModels:
    def test_models_success(self, client):
        with patch.object(LLMClient, 'list_models', return_value=['a', 'b']):
            resp = client.get('/api/models?base_url=http://10.0.0.1:1234/v1&api_key=k')
        assert resp.status_code == 200
        data = resp.json
        assert data['success'] is True
        assert data['models'] == ['a', 'b']
        assert data['count'] == 2
        assert data['base_url'] == 'http://10.0.0.1:1234/v1'

    def test_models_provider_error_502(self, client):
        with patch.object(LLMClient, 'list_models', side_effect=LLMError('nope')):
            resp = client.get('/api/models?base_url=http://10.0.0.1:1234/v1')
        assert resp.status_code == 502

    def test_models_invalid_base_url_400(self, client):
        resp = client.get('/api/models?base_url=ftp://x/v1')
        assert resp.status_code == 400

    def test_llm_config_no_secrets(self, client):
        resp = client.get('/api/llm/config')
        assert resp.status_code == 200
        data = resp.json
        assert 'base_url' in data and 'model' in data and 'api_key_set' in data
        assert 'api_key' not in data


class TestSamplingParams:
    def test_predefined_defaults(self):
        c = LLMClient(base_url='http://x/v1', model='m', api_key='k')
        assert c.temperature == 0.25
        assert c.top_p == 0.9
        assert c.top_k == 40
        assert c.min_p == 0.05
        assert c.repetition_penalty == 1.05
        assert c.frequency_penalty == 0.0
        assert c.presence_penalty == 0.0
        assert c.max_tokens == 32768

    def test_request_kwargs_defaults(self):
        c = LLMClient(base_url='http://x/v1', model='m', api_key='k')
        kw = c.request_kwargs('hello', 'en', 'es')
        assert kw['temperature'] == 0.25
        assert kw['top_p'] == 0.9
        assert kw['frequency_penalty'] == 0.0
        assert kw['presence_penalty'] == 0.0
        extra = kw['extra_body']
        assert extra['top_k'] == 40
        assert extra['min_p'] == 0.05
        assert extra['repetition_penalty'] == 1.05
        assert extra['repeat_penalty'] == 1.05

    def test_zero_values_respected(self):
        c = LLMClient(base_url='http://x/v1', model='m', api_key='k',
                       temperature=0.0, top_p=1.0, top_k=0, min_p=0.0,
                       frequency_penalty=0.0, presence_penalty=0.0)
        kw = c.request_kwargs('hi', 'en', 'es')
        assert kw['temperature'] == 0.0
        assert kw['extra_body']['top_k'] == 0
        assert kw['extra_body']['min_p'] == 0.0

    def test_extended_sampling_disabled(self):
        c = LLMClient(base_url='http://x/v1', model='m', api_key='k', extended_sampling=False)
        kw = c.request_kwargs('hi', 'en', 'es')
        assert 'extra_body' not in kw or 'top_k' not in kw.get('extra_body', {})

    def test_extra_body_arbitrary_merged(self):
        c = LLMClient(base_url='http://x/v1', model='m', api_key='k', extra_body={'mirostat': 1})
        assert c.request_kwargs('hi', 'en', 'es')['extra_body']['mirostat'] == 1

    def test_seed_and_stop(self):
        c = LLMClient(base_url='http://x/v1', model='m', api_key='k', seed=7, stop=['X'])
        kw = c.request_kwargs('hi', 'en', 'es')
        assert kw['seed'] == 7 and kw['stop'] == ['X']

    def test_extract_numeric_overrides_coerced(self):
        out = extract_llm_overrides({
            'temperature': '0.5', 'top_p': 0.8, 'top_k': '20', 'min_p': 0,
            'repetition_penalty': '1.2', 'frequency_penalty': 0.1,
            'presence_penalty': '0.2', 'max_tokens': '4096', 'seed': '3',
        })
        assert out['temperature'] == 0.5 and out['top_p'] == 0.8
        assert out['top_k'] == 20 and out['min_p'] == 0
        assert out['repetition_penalty'] == 1.2
        assert out['frequency_penalty'] == 0.1 and out['presence_penalty'] == 0.2
        assert out['max_tokens'] == 4096 and out['seed'] == 3

    def test_llm_prefixed_sampling_aliases(self):
        out = extract_llm_overrides({'llm_top_p': 0.7, 'llm_top_k': 5, 'llm_min_p': 0.01,
                                     'llm_repetition_penalty': 1.1, 'llm_temperature': 0.3})
        assert out['top_p'] == 0.7 and out['top_k'] == 5 and out['min_p'] == 0.01
        assert out['repetition_penalty'] == 1.1 and out['temperature'] == 0.3

    def test_invalid_number_rejected(self):
        with pytest.raises(ValueError):
            extract_llm_overrides({'temperature': 'not-a-number'})
        with pytest.raises(ValueError):
            extract_llm_overrides({'top_k': 'x'})

    def test_extra_override_merged(self):
        out = extract_llm_overrides({'llm_extra': {'mirostat': 1, 'min_tokens': 5}})
        assert out['extra_body'] == {'mirostat': 1, 'min_tokens': 5}

    def test_from_overrides_sampling(self):
        c = LLMClient.from_overrides({'temperature': 0.1, 'top_k': 3, 'min_p': 0.0, 'model': 'm'},
                                     base_url='http://x/v1')
        assert c.temperature == 0.1 and c.top_k == 3 and c.min_p == 0.0

    def test_api_translate_with_sampling_overrides(self, client):
        with patch('app.routes.api.TranslationService') as svc_cls:
            svc_cls.return_value.translate_text.return_value = 'hola'
            resp = client.post('/api/translate', json={
                'type': 'text', 'source_text': 'hello', 'source_lang': 'en', 'target_lang': 'es',
                'llm_base_url': 'http://h:1/v1', 'llm_model': 'm',
                'temperature': 0.0, 'top_p': 1.0, 'top_k': 1, 'min_p': 0.0,
                'repetition_penalty': 1.0, 'frequency_penalty': 0.0, 'presence_penalty': 0.0,
                'max_tokens': 100, 'llm_extra': {'seed': 9},
            })
        assert resp.status_code == 200, resp.get_json()
        llm = svc_cls.call_args.kwargs['llm_client']
        assert llm.temperature == 0.0 and llm.top_k == 1 and llm.min_p == 0.0
        assert llm.max_tokens == 100 and llm.extra_body == {'seed': 9}

    def test_api_translate_invalid_sampling_rejected(self, client):
        resp = client.post('/api/translate', json={
            'type': 'text', 'source_text': 'hello', 'source_lang': 'en', 'target_lang': 'es',
            'temperature': 'abc',
        })
        assert resp.status_code == 400

    def test_llm_config_exposes_sampling_defaults(self, client):
        data = client.get('/api/llm/config').json
        for key in ('temperature', 'top_p', 'top_k', 'min_p', 'repetition_penalty',
                    'frequency_penalty', 'presence_penalty', 'max_tokens'):
            assert key in data


class TestNoReasoningLeak:
    def test_think_block_removed(self):
        from app.services.llm_client import strip_thinking_blocks, _extract_message_text
        assert strip_thinking_blocks("<think>reasoning</think>TRANSLATION") == "TRANSLATION"
        assert strip_thinking_blocks("<thinking>x</thinking>a<reasoning>y</reasoning>b") == "ab"
        assert _extract_message_text(MagicMock(content="<think>analysis</think>hola")) == "hola"

    def test_reasoning_content_never_returned(self):
        from app.services.llm_client import _extract_message_text
        m = MagicMock(content="", reasoning_content="the model is thinking...")
        assert _extract_message_text(m) == ""
        m2 = MagicMock(content="hola", reasoning_content="ANALYSIS")
        assert _extract_message_text(m2) == "hola"

    def test_reasoning_allowed_no_disable_kwargs(self):
        # model must be allowed to reason; no reasoning-off kwargs are sent
        c = LLMClient(base_url='http://x/v1', model='m', api_key='k')
        extra = c.request_kwargs('hi', 'cs', 'es').get('extra_body', {})
        assert 'enable_thinking' not in extra
        assert 'thinking' not in extra
        assert 'chat_template_kwargs' not in extra

    def test_prompt_forbids_reasoning(self):
        from app.services.llm_client import SYSTEM_PROMPT_TEMPLATE
        assert 'reasoning' in SYSTEM_PROMPT_TEMPLATE.lower()
        assert 'ONLY the translation' in SYSTEM_PROMPT_TEMPLATE


class TestPrompt:
    def test_prompt_correct_output_keep_tone_czech_police(self):
        from app.services.llm_client import SYSTEM_PROMPT_TEMPLATE
        p = SYSTEM_PROMPT_TEMPLATE
        assert 'Czech law enforcement' in p or 'police' in p.lower()
        assert 'grammar' in p.lower() and 'spelling' in p.lower()
        assert 'vulgar' in p.lower()
        assert 'NOT sanitize' in p or 'not sanitize' in p.lower() or 'do NOT sanitize' in p
        assert 'citation' in p.lower() or 'quotation' in p.lower() or 'quotes' in p.lower()
        assert 'do NOT clean up' in p.lower() or 'not clean up' in p.lower()
        assert 'ONLY the translation' in p


class TestCeleryOverrides:
    def test_extract_accepts_llm_names(self):
        out = extract_llm_overrides({
            'llm_base_url': 'http://h:1/v1', 'llm_api_key': 'k', 'llm_model': 'm',
        })
        assert out == {'base_url': 'http://h:1/v1', 'api_key': 'k', 'model': 'm'}
