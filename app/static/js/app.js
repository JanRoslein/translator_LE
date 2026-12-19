/**
 * Translation Studio — main application script (vanilla JS).
 *
 * Features:
 * - Tab switching between text and file input
 * - Character counting with limit enforcement
 * - File selection, drag & drop and validation
 * - Language selector sync + swap
 * - Translation workflow (loading / result / error states)
 * - Copy, download and toast notifications
 * - Keyboard shortcuts
 */

// ============================================
// State & constants
// ============================================

const MAX_TEXT_LENGTH = 5000;

const AppState = {
    currentTab: 'text', // 'text' | 'file'
    translationInProgress: false,
    lastTranslation: null,
    languages: [],
    selectedFile: null,
    uploadedFileId: null, // server-side copy on the uploads volume (removed on removeFile)
};

const TOAST_STYLES = {
    success: 'bg-deep-green text-white',
    error: 'bg-error text-white',
    info: 'bg-primary text-white',
    warning: 'bg-coral text-primary',
};

// UI strings injected by the server (see base.html). Fallbacks keep the app usable.
const I18N = (typeof window !== 'undefined' && window.I18N) ? window.I18N : {};
function tr(key, fallback) {
    const v = I18N[key];
    if (v === undefined || v === null) return fallback !== undefined ? fallback : key;
    return v;
}

// ============================================
// DOM element cache
// ============================================

const Elements = {
    // Tabs
    textInputTab: null,
    fileInputTab: null,
    textInputSection: null,
    fileInputSection: null,

    // Text input
    sourceText: null,
    charCount: null,
    charWarning: null,

    // Language selectors (text tab)
    sourceLang: null,
    targetLang: null,
    swapLangs: null,

    // Language selectors (file tab)
    sourceLangFile: null,
    targetLangFile: null,
    swapLangsFile: null,

    // File input
    dropZone: null,
    fileInput: null,
    filePreview: null,
    fileName: null,
    fileSize: null,
    removeFile: null,

    // Actions
    translateBtn: null,
    translateBtnText: null,
    translateSpinner: null,
    copyBtn: null,
    downloadBtn: null,

    // Output
    translationPreviewNote: null,
    outputStatus: null,
    outputContainer: null,
    loadingOverlay: null,
    errorState: null,
    errorMessage: null,
    retryBtn: null,
    outputContent: null,
    translationText: null,
    wordCount: null,

    // AI provider settings
    providerSettings: null,
    providerSummary: null,
    llmProvider: null,
    llmBaseUrl: null,
    llmApiKey: null,
    llmApiKeyHint: null,
    llmModel: null,
    llmModelCustom: null,
    loadModelsBtn: null,
    loadModelsBtnText: null,
    providerStatus: null,
    resetProviderBtn: null,
    // advanced sampling
    llmTemperature: null,
    llmTopP: null,
    llmTopK: null,
    llmMinP: null,
    llmRepetitionPenalty: null,
    llmFrequencyPenalty: null,
    llmPresencePenalty: null,
    llmMaxTokens: null,
    llmSeed: null,
    llmExtra: null,

    // UI
    toastContainer: null,
};

const $ = (id) => document.getElementById(id);

function cacheDOMElements() {
    Elements.textInputTab = $('textInputTab');
    Elements.fileInputTab = $('fileInputTab');
    Elements.textInputSection = $('textInputSection');
    Elements.fileInputSection = $('fileInputSection');

    Elements.sourceText = $('sourceText');
    Elements.charCount = $('charCount');
    Elements.charWarning = $('charWarning');

    Elements.sourceLang = $('sourceLang');
    Elements.targetLang = $('targetLang');
    Elements.swapLangs = $('swapLangs');

    Elements.sourceLangFile = $('sourceLangFile');
    Elements.targetLangFile = $('targetLangFile');
    Elements.swapLangsFile = $('swapLangsFile');

    Elements.dropZone = $('dropZone');
    Elements.fileInput = $('fileInput');
    Elements.filePreview = $('filePreview');
    Elements.fileName = $('fileName');
    Elements.fileSize = $('fileSize');
    Elements.removeFile = $('removeFile');

    Elements.translateBtn = $('translateBtn');
    Elements.translateBtnText = $('translateBtnText');
    Elements.translateSpinner = $('translateSpinner');
    Elements.copyBtn = $('copyBtn');
    Elements.downloadBtn = $('downloadBtn');

    Elements.outputStatus = $('outputStatus');
    Elements.translationPreviewNote = $('translationPreviewNote');
    Elements.outputContainer = $('outputContainer');
    Elements.loadingOverlay = $('loadingOverlay');
    Elements.errorState = $('errorState');
    Elements.errorMessage = $('errorMessage');
    Elements.retryBtn = $('retryBtn');
    Elements.outputContent = $('outputContent');
    Elements.translationText = $('translationText');
    Elements.wordCount = $('wordCount');

    Elements.toastContainer = $('toastContainer');

    Elements.providerSettings = $('providerSettings');
    Elements.providerSummary = $('providerSummary');
    Elements.llmProvider = $('llmProvider');
    Elements.llmBaseUrl = $('llmBaseUrl');
    Elements.llmApiKey = $('llmApiKey');
    Elements.llmApiKeyHint = $('llmApiKeyHint');
    Elements.llmModel = $('llmModel');
    Elements.llmModelCustom = $('llmModelCustom');
    Elements.loadModelsBtn = $('loadModelsBtn');
    Elements.loadModelsBtnText = $('loadModelsBtnText');
    Elements.providerStatus = $('providerStatus');
    Elements.resetProviderBtn = $('resetProviderBtn');
    Elements.llmTemperature = $('llmTemperature');
    Elements.llmTopP = $('llmTopP');
    Elements.llmTopK = $('llmTopK');
    Elements.llmMinP = $('llmMinP');
    Elements.llmRepetitionPenalty = $('llmRepetitionPenalty');
    Elements.llmFrequencyPenalty = $('llmFrequencyPenalty');
    Elements.llmPresencePenalty = $('llmPresencePenalty');
    Elements.llmMaxTokens = $('llmMaxTokens');
    Elements.llmSeed = $('llmSeed');
    Elements.llmExtra = $('llmExtra');
}

// ============================================
// Initialization
// ============================================

function init() {
    cacheDOMElements();
    setupThemeToggle(); // header control exists on every page
    setupLanguageSwitcher();

    // Only the workspace page exposes the translation controls.
    if (!Elements.sourceText || !Elements.translateBtn) return;

    setupEventListeners();
    setupProviderSettings();
    fetchLanguages();
    updateButtonStates();
}

// ============================================
// Theme (light / dark)
// ============================================

const THEME_STORAGE_KEY = 'theme';

function applyTheme(dark) {
    document.documentElement.classList.toggle('dark', dark);
}

function setupLanguageSwitcher() {
    const sel = document.getElementById('uiLangSelect');
    if (!sel) return;
    sel.addEventListener('change', () => {
        const u = new URL(window.location.href);
        u.searchParams.set('lang', sel.value);
        window.location.href = u.toString();
    });
}

function setupThemeToggle() {
    const btn = document.getElementById('themeToggle');
    if (!btn) return;
    btn.addEventListener('click', () => {
        const dark = !document.documentElement.classList.contains('dark');
        applyTheme(dark);
        try { localStorage.setItem(THEME_STORAGE_KEY, dark ? 'dark' : 'light'); } catch (e) {}
    });
}

// ============================================
// Tabs
// ============================================

function setupTabSwitching() {
    Elements.textInputTab.addEventListener('click', () => switchTab('text'));
    Elements.fileInputTab.addEventListener('click', () => switchTab('file'));
}

function switchTab(tab) {
    if (tab === AppState.currentTab) return;
    AppState.currentTab = tab;

    const isText = tab === 'text';
    Elements.textInputSection.classList.toggle('hidden', !isText);
    Elements.fileInputSection.classList.toggle('hidden', isText);

    Elements.textInputTab.classList.toggle('bg-primary', isText);
    Elements.textInputTab.classList.toggle('text-white', isText);
    Elements.textInputTab.classList.toggle('text-slate', !isText);
    Elements.textInputTab.classList.toggle('hover:bg-stone', !isText);
    Elements.textInputTab.classList.toggle('hover:text-ink', !isText);
    Elements.textInputTab.setAttribute('aria-selected', String(isText));

    Elements.fileInputTab.classList.toggle('bg-primary', !isText);
    Elements.fileInputTab.classList.toggle('text-white', !isText);
    Elements.fileInputTab.classList.toggle('text-slate', isText);
    Elements.fileInputTab.classList.toggle('hover:bg-stone', isText);
    Elements.fileInputTab.classList.toggle('hover:text-ink', isText);
    Elements.fileInputTab.setAttribute('aria-selected', String(!isText));

    if (isText) Elements.sourceText.focus();
}

// ============================================
// Languages
// ============================================

function setupLanguageSelectors() {
    Elements.swapLangs.addEventListener('click', swapLanguages);
    Elements.swapLangsFile.addEventListener('click', swapLanguages);

    // Keep both tabs' selectors in sync.
    Elements.sourceLang.addEventListener('change', () => {
        Elements.sourceLangFile.value = Elements.sourceLang.value;
    });
    Elements.targetLang.addEventListener('change', () => {
        Elements.targetLangFile.value = Elements.targetLang.value;
    });
    Elements.sourceLangFile.addEventListener('change', () => {
        Elements.sourceLang.value = Elements.sourceLangFile.value;
    });
    Elements.targetLangFile.addEventListener('change', () => {
        Elements.targetLang.value = Elements.targetLangFile.value;
    });
}

function swapLanguages() {
    const temp = Elements.sourceLang.value;
    Elements.sourceLang.value = Elements.targetLang.value;
    Elements.targetLang.value = temp;

    Elements.sourceLangFile.value = Elements.sourceLang.value;
    Elements.targetLangFile.value = Elements.targetLang.value;

    showToast(tr('js_languages_swapped','Languages swapped'), 'info');
}

async function fetchLanguages() {
    try {
        const response = await fetch('/api/languages');
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const data = await response.json();
        if (Array.isArray(data.languages)) {
            AppState.languages = data.languages;
            updateLanguageOptions();
        }
    } catch (error) {
        console.error('Failed to fetch languages:', error);
        showToast(tr('js_load_languages_failed','Failed to load languages'), 'error');
    }
}

function updateLanguageOptions() {
    const selectors = [
        Elements.sourceLang,
        Elements.targetLang,
        Elements.sourceLangFile,
        Elements.targetLangFile,
    ];
    const previous = selectors.map((s) => (s ? s.value : null));
    const options = AppState.languages
        .map((lang) => `<option value="${escapeHtml(lang.code)}">${escapeHtml(lang.name)}</option>`)
        .join('');

    selectors.forEach((s) => {
        if (s) s.innerHTML = options;
    });
    selectors.forEach((s, i) => {
        if (s && AppState.languages.some((l) => l.code === previous[i])) {
            s.value = previous[i];
        }
    });
}

// ============================================
// AI provider settings
// ============================================

const PROVIDER_STORAGE_KEY = 'translator.llm_provider';
const MODEL_DEFAULT_VALUE = '';
const MODEL_CUSTOM_VALUE = '__custom__';

// Built-in presets for common OpenAI-compatible providers.
// `url: null` = use the server's configured default; `url: ''` = custom.
const PROVIDERS = [
    { id: 'server', label: 'Výchozí nastavení serveru', url: null },
    { id: 'lmstudio', label: 'LM Studio', url: 'http://127.0.0.1:1234/v1' },
    { id: 'ollama', label: 'Ollama', url: 'http://127.0.0.1:11434/v1' },
    { id: 'llamacpp', label: 'llama.cpp server', url: 'http://127.0.0.1:8080/v1' },
    { id: 'vllm', label: 'vLLM', url: 'http://127.0.0.1:8000/v1' },
    { id: 'openai', label: 'OpenAI', url: 'https://api.openai.com/v1' },
    { id: 'openrouter', label: 'OpenRouter', url: 'https://openrouter.ai/api/v1' },
    { id: 'custom', label: 'Vlastní ({IP}:{port}/v1)', url: '' },
];

function setupProviderSettings() {
    const el = Elements;
    if (!el.providerSettings || !el.llmProvider || !el.llmModel) return;

    // Provider presets
    el.llmProvider.innerHTML = PROVIDERS
        .map((p) => `<option value="${p.id}">${p.label}</option>`)
        .join('');

    // Server defaults (rendered by the backend into data attributes)
    const serverBaseUrl = el.providerSettings.dataset.serverBaseUrl || '';
    const serverModel = el.providerSettings.dataset.serverModel || '';
    const apiKeySet = el.providerSettings.dataset.apiKeySet === 'true';
    el.llmBaseUrl.placeholder = serverBaseUrl || 'http://127.0.0.1:1234/v1';
    el.llmApiKeyHint.textContent = apiKeySet
        ? tr('api_key_hint_set','A key is set on the server (not shown). Leave empty to use it.')
        : tr('api_key_hint_default','');

    resetProviderSettings(serverBaseUrl, serverModel);

    // Restore saved provider settings (API key is intentionally not persisted)
    try {
        const saved = JSON.parse(localStorage.getItem(PROVIDER_STORAGE_KEY) || 'null');
        if (saved && typeof saved === 'object') {
            if (saved.provider && PROVIDERS.some((p) => p.id === saved.provider)) {
                el.llmProvider.value = saved.provider;
            }
            if (typeof saved.baseUrl === 'string') el.llmBaseUrl.value = saved.baseUrl;
            if (typeof saved.model === 'string') setModelValue(saved.model);
            if (typeof saved.customModel === 'string') el.llmModelCustom.value = saved.customModel;
            restoreSampling(saved.sampling);
            toggleCustomModel();
        }
    } catch (e) { /* ignore corrupt storage */ }

    el.llmProvider.addEventListener('change', onProviderPresetChange);
    el.llmModel.addEventListener('change', toggleCustomModel);
    el.llmBaseUrl.addEventListener('change', saveProviderSettings);
    el.llmApiKey.addEventListener('change', updateProviderSummary);
    el.llmModel.addEventListener('change', saveProviderSettings);
    el.llmModelCustom.addEventListener('change', saveProviderSettings);
    el.loadModelsBtn.addEventListener('click', loadModels);

    // persist advanced sampling
    [
        el.llmTemperature, el.llmTopP, el.llmTopK, el.llmMinP,
        el.llmRepetitionPenalty, el.llmFrequencyPenalty, el.llmPresencePenalty,
        el.llmMaxTokens, el.llmSeed, el.llmExtra,
    ].forEach((input) => {
        if (input) input.addEventListener('change', saveProviderSettings);
    });
    el.resetProviderBtn.addEventListener('click', () => {
        resetProviderSettings(serverBaseUrl, serverModel);
        el.llmApiKey.value = '';
        saveProviderSettings();
        setProviderStatus('');
        showToast(tr('js_server_default_restored','Server defaults restored'), 'info');
    });

    updateProviderSummary();
}

function resetProviderSettings(serverBaseUrl, serverModel) {
    Elements.llmProvider.value = 'server';
    Elements.llmBaseUrl.value = serverBaseUrl || '';
    Elements.llmApiKey.value = '';
    Elements.llmModel.innerHTML = modelOptions(serverModel, serverModel ? [serverModel] : []);
    Elements.llmModelCustom.value = '';
    toggleCustomModel();
}

function modelOptions(selected, models) {
    const opts = [
        `<option value="${MODEL_DEFAULT_VALUE}">Výchozí model serveru</option>`,
    ];
    const seen = new Set();
    (models || []).forEach((m) => {
        if (!m || seen.has(m)) return;
        seen.add(m);
        opts.push(`<option value="${escapeHtml(m)}">${escapeHtml(m)}</option>`);
    });
    opts.push(`<option value="${MODEL_CUSTOM_VALUE}">Vlastní model…</option>`);
    const html = opts.join('');
    // mark selected
    return html.replace(
        `value="${escapeHtml(selected)}"`,
        `value="${escapeHtml(selected)}" selected`
    );
}

function setModelValue(model) {
    const el = Elements.llmModel;
    if (!model) {
        el.value = MODEL_DEFAULT_VALUE;
        return;
    }
    const has = Array.from(el.options).some((o) => o.value === model);
    if (has) {
        el.value = model;
    } else {
        // add temporarily
        const opt = document.createElement('option');
        opt.value = model;
        opt.textContent = model;
        el.insertBefore(opt, el.options[el.options.length - 1]);
        el.value = model;
    }
}

function toggleCustomModel() {
    const custom = Elements.llmModel.value === MODEL_CUSTOM_VALUE;
    Elements.llmModelCustom.classList.toggle('hidden', !custom);
    updateProviderSummary();
}

function onProviderPresetChange() {
    const preset = PROVIDERS.find((p) => p.id === Elements.llmProvider.value);
    if (!preset) return;
    if (preset.url !== null) {
        Elements.llmBaseUrl.value = preset.url;
    }
    saveProviderSettings();
    updateProviderSummary();
}

function escapeHtml(s) {
    return String(s)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
}

function setProviderStatus(message, isError = false) {
    if (!Elements.providerStatus) return;
    Elements.providerStatus.textContent = message || '';
    Elements.providerStatus.classList.toggle('text-error', Boolean(isError));
    Elements.providerStatus.classList.toggle('text-slate', !isError);
}

function currentProviderModel() {
    if (Elements.llmModel.value === MODEL_CUSTOM_VALUE) {
        return Elements.llmModelCustom.value.trim();
    }
    return Elements.llmModel.value || '';
}

function updateProviderSummary() {
    if (!Elements.providerSummary) return;
    const provider = PROVIDERS.find((p) => p.id === Elements.llmProvider.value);
    const base = Elements.llmBaseUrl.value.trim() ||
        (Elements.providerSettings.dataset.serverBaseUrl || '');
    const model = currentProviderModel() ||
        (Elements.providerSettings.dataset.serverModel || '');
    const providerLabel = provider && provider.id !== 'server' && provider.id !== 'custom'
        ? provider.label
        : (base || 'server');
    Elements.providerSummary.textContent =
        `${providerLabel} · ${model || '—'}`;
}

const SAMPLING_FIELDS = [
    ['llmTemperature', 'temperature'],
    ['llmTopP', 'top_p'],
    ['llmTopK', 'top_k'],
    ['llmMinP', 'min_p'],
    ['llmRepetitionPenalty', 'repetition_penalty'],
    ['llmFrequencyPenalty', 'frequency_penalty'],
    ['llmPresencePenalty', 'presence_penalty'],
    ['llmMaxTokens', 'max_tokens'],
    ['llmSeed', 'seed'],
    ['llmExtra', 'extra'],
];

function restoreSampling(saved) {
    if (!saved || typeof saved !== 'object') return;
    SAMPLING_FIELDS.forEach(([elKey]) => {
        const input = Elements[elKey];
        const key = SAMPLING_FIELDS.find(([k]) => k === elKey)[1];
        if (input && typeof saved[key] === 'string') input.value = saved[key];
    });
}

function readSamplingFields() {
    const out = {};
    SAMPLING_FIELDS.forEach(([elKey]) => {
        const input = Elements[elKey];
        out[SAMPLING_FIELDS.find(([k]) => k === elKey)[1]] = input ? input.value : '';
    });
    return out;
}

function saveProviderSettings() {
    try {
        localStorage.setItem(PROVIDER_STORAGE_KEY, JSON.stringify({
            provider: Elements.llmProvider.value,
            baseUrl: Elements.llmBaseUrl.value,
            model: Elements.llmModel.value === MODEL_CUSTOM_VALUE
                ? MODEL_CUSTOM_VALUE
                : Elements.llmModel.value,
            customModel: Elements.llmModelCustom.value,
            sampling: readSamplingFields(),
            // NOTE: API key is intentionally NOT persisted.
        }));
    } catch (e) { /* storage full / disabled */ }
    updateProviderSummary();
}

/** Optional per-request LLM provider overrides; empty fields fall back to server config. */
function getLlmOverrides() {
    const out = {};
    if (!Elements.llmBaseUrl) return out;
    const baseUrl = Elements.llmBaseUrl.value.trim();
    const apiKey = Elements.llmApiKey.value.trim();
    const model = currentProviderModel();
    if (baseUrl) out.llm_base_url = baseUrl;
    if (apiKey) out.llm_api_key = apiKey;
    if (model) out.llm_model = model;

    // advanced sampling (empty => server predefined defaults)
    const numeric = [
        [Elements.llmTemperature, 'llm_temperature', false],
        [Elements.llmTopP, 'llm_top_p', false],
        [Elements.llmTopK, 'llm_top_k', true],
        [Elements.llmMinP, 'llm_min_p', false],
        [Elements.llmRepetitionPenalty, 'llm_repetition_penalty', false],
        [Elements.llmFrequencyPenalty, 'llm_frequency_penalty', false],
        [Elements.llmPresencePenalty, 'llm_presence_penalty', false],
        [Elements.llmMaxTokens, 'llm_max_tokens', true],
        [Elements.llmSeed, 'llm_seed', true],
    ];
    numeric.forEach(([input, key, integer]) => {
        if (!input) return;
        const raw = input.value.trim();
        if (raw === '') return; // use predefined default
        const n = integer ? parseInt(raw, 10) : parseFloat(raw);
        if (!Number.isNaN(n)) out[key] = n;
    });

    // arbitrary extra params (JSON object)
    const extraRaw = Elements.llmExtra ? Elements.llmExtra.value.trim() : '';
    if (extraRaw) {
        let extra;
        try {
            extra = JSON.parse(extraRaw);
        } catch (e) {
            throw new Error('Další parametry musí být platné JSON.');
        }
        if (extra && typeof extra === 'object' && !Array.isArray(extra)) {
            out.llm_extra = extra;
        } else {
            throw new Error('Další parametry musí být JSON objekt.');
        }
    }
    return out;
}

/** Fetch the model list from the configured provider (GET {base}/models). */
async function loadModels() {
    const btn = Elements.loadModelsBtn;
    const prevSelected = currentProviderModel();
    btn.disabled = true;
    Elements.loadModelsBtnText.textContent = tr('js_loading','Loading…');
    setProviderStatus(tr('js_models_loading','Loading models…'));

    try {
        const params = new URLSearchParams();
        const baseUrl = Elements.llmBaseUrl.value.trim();
        const apiKey = Elements.llmApiKey.value.trim();
        if (baseUrl) params.set('base_url', baseUrl);
        if (apiKey) params.set('api_key', apiKey);
        if (prevSelected) params.set('model', prevSelected);

        const response = await fetch(`/api/models?${params.toString()}`);
        const data = await response.json();

        if (!data.success) throw new Error(data.error || 'Připojení selhalo');

        const models = Array.isArray(data.models) ? data.models : [];
        const selected = prevSelected && models.includes(prevSelected)
            ? prevSelected
            : (models.includes(data.current) ? data.current : MODEL_DEFAULT_VALUE);

        Elements.llmModel.innerHTML = modelOptions(selected, models);
        setModelValue(selected);
        toggleCustomModel();

        setProviderStatus(
            models.length
                ? `Připojení OK — ${models.length} ${models.length === 1 ? 'model' : 'modelů'} k dispozici.`
                : 'Připojení OK, ale server nevrátil žádné modely.'
        );
        showToast(tr('js_models_loaded','Models loaded'), 'success');
        saveProviderSettings();
    } catch (error) {
        console.error('Failed to load models:', error);
        setProviderStatus(`Nepodařilo se připojit: ${error.message}`, true);
        showToast(tr('js_models_load_failed','Failed to load models'), 'error');
    } finally {
        btn.disabled = false;
        Elements.loadModelsBtnText.textContent = tr('load_models','Load models');
    }
}

// ============================================
// Text input
// ============================================

function setupTextInput() {
    Elements.sourceText.addEventListener('input', updateCharCount);
}

function updateCharCount() {
    if (Elements.sourceText.value.length > MAX_TEXT_LENGTH) {
        Elements.sourceText.value = Elements.sourceText.value.slice(0, MAX_TEXT_LENGTH);
    }
    const count = Elements.sourceText.value.length;
    const nearLimit = count > MAX_TEXT_LENGTH * 0.9;

    Elements.charCount.textContent = `${count} / ${MAX_TEXT_LENGTH}`;
    Elements.charCount.classList.toggle('text-error', nearLimit);
    Elements.charCount.classList.toggle('text-muted', !nearLimit);

    const overLimit = count >= MAX_TEXT_LENGTH;
    Elements.charWarning.classList.toggle('hidden', !overLimit);
}

// ============================================
// File input
// ============================================

const ALLOWED_EXTENSIONS = ['.txt', '.pdf', '.doc', '.docx', '.md'];
const MAX_FILE_BYTES = 100 * 1024 * 1024;

function setupFileInput() {
    Elements.dropZone.addEventListener('click', () => Elements.fileInput.click());
    Elements.fileInput.addEventListener('change', handleFileSelect);

    Elements.dropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        Elements.dropZone.classList.add('border-primary', 'bg-stone');
    });
    Elements.dropZone.addEventListener('dragleave', () => {
        Elements.dropZone.classList.remove('border-primary', 'bg-stone');
    });
    Elements.dropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        Elements.dropZone.classList.remove('border-primary', 'bg-stone');
        if (e.dataTransfer.files.length > 0) {
            handleFile(e.dataTransfer.files[0]);
        }
    });

    Elements.removeFile.addEventListener('click', removeFile);
}

function handleFileSelect(e) {
    const file = e.target.files[0];
    if (file) handleFile(file);
}

function handleFile(file) {
    const extension = '.' + file.name.split('.').pop().toLowerCase();

    if (!ALLOWED_EXTENSIONS.includes(extension)) {
        showToast(tr('js_invalid_file_type'), 'error');
        return;
    }
    if (file.size > MAX_FILE_BYTES) {
        showToast(tr('js_file_too_large'), 'error');
        return;
    }

    Elements.filePreview.classList.remove('hidden');
    Elements.fileName.textContent = file.name;
    Elements.fileSize.textContent = formatFileSize(file.size);
    AppState.selectedFile = file;
    Elements.fileInput.value = '';
    uploadFileToServer(file);
}

// Store a server-side copy on the uploads volume so it can be removed
// when the user removes the file. Translation itself still uses base64.
async function uploadFileToServer(file) {
    try {
        const fd = new FormData();
        fd.append('file', file);
        fd.append('filename', file.name);
        const resp = await fetch('/api/uploads', { method: 'POST', body: fd });
        const data = await resp.json();
        if (data.success && AppState.selectedFile === file) {
            AppState.uploadedFileId = data.file_id;
        }
    } catch (e) { /* offline / not supported: translation still works */ }
}

function formatFileSize(bytes) {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function removeFile() {
    Elements.filePreview.classList.add('hidden');
    Elements.fileName.textContent = '';
    Elements.fileSize.textContent = '';
    Elements.fileInput.value = '';
    AppState.selectedFile = null;
    removeFileFromServer();
}

// Delete the server-side copy from the uploads volume so it doesn't persist.
function removeFileFromServer() {
    const id = AppState.uploadedFileId;
    AppState.uploadedFileId = null;
    if (!id) return;
    fetch(`/api/uploads/${id}`, { method: 'DELETE' }).catch(() => {});
}

// ============================================
// Translation workflow
// ============================================

function setupTranslation() {
    Elements.translateBtn.addEventListener('click', performTranslation);
    Elements.copyBtn.addEventListener('click', copyTranslation);
    Elements.downloadBtn.addEventListener('click', downloadTranslation);
    Elements.retryBtn.addEventListener('click', performTranslation);
}

async function performTranslation() {
    if (AppState.translationInProgress) return;
    if (!validateInput()) return;

    AppState.translationInProgress = true;
    showLoadingState();

    try {
        const response = await fetch('/api/translate', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(await getTranslationData()),
        });
        const result = await response.json();

        if (result.success) {
            AppState.lastTranslation = result;
            displayTranslation(result);
            showToast(tr('js_translation_done','Done'), 'success');
        } else {
            showError(result.error || 'Překlad selhal');
        }
    } catch (error) {
        console.error('Translation error:', error);
        showError(error && error.message ? error.message : tr('js_network_error','Network error.'));
    } finally {
        AppState.translationInProgress = false;
        updateButtonStates();
    }
}

function validateInput() {
    if (AppState.currentTab === 'text') {
        const text = Elements.sourceText.value.trim();
        if (!text) {
            showToast(tr('js_enter_text'), 'error');
            Elements.sourceText.focus();
            return false;
        }
    } else if (Elements.filePreview.classList.contains('hidden')) {
        showToast(tr('js_upload_file'), 'error');
        return false;
    }

    if (Elements.sourceLang.value === Elements.targetLang.value) {
        showToast(tr('js_langs_must_differ'), 'error');
        return false;
    }
    return true;
}

function readFileAsBase64(file) {
    return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => {
            const result = String(reader.result || '');
            resolve(result.split(',')[1] || result);
        };
        reader.onerror = () => reject(reader.error);
        reader.readAsDataURL(file);
    });
}

async function getTranslationData() {
    const llm = getLlmOverrides();
    if (AppState.currentTab === 'text') {
        return {
            type: 'text',
            source_text: Elements.sourceText.value,
            source_lang: Elements.sourceLang.value,
            target_lang: Elements.targetLang.value,
            ...llm,
        };
    }
    const file = AppState.selectedFile;
    return {
        type: 'file',
        source_file: {
            name: file ? file.name : Elements.fileName.textContent || 'document.txt',
            content: file ? await readFileAsBase64(file) : '',
        },
        source_lang: Elements.sourceLangFile.value,
        target_lang: Elements.targetLangFile.value,
        ocr: isScannedPdf(),
        ...ocrOverrides(),
        ...llm,
    };
}

function ocrOverrides() {
    const out = {};
    const el = document.getElementById('ocrModel');
    if (isScannedPdf() && el && el.value.trim()) out.ocr_model = el.value.trim();
    return out;
}

function isScannedPdf() {
    const el = document.getElementById('scannedPdf');
    return Boolean(el && el.checked);
}

function showLoadingState() {
    setTranslateButtonLoading(true);

    Elements.outputContainer.classList.add('hidden');
    Elements.outputContent.classList.add('hidden');
    Elements.errorState.classList.add('hidden');
    Elements.loadingOverlay.classList.remove('hidden');
    Elements.outputStatus.textContent = tr('status_translating','Translating…');
}

// Only a portion is rendered in the page; the full translation is kept in
// memory (AppState.lastTranslation) and available via download.
const TRANSLATION_PREVIEW_CHARS = 1500;

function fullTranslationText() {
    return (AppState.lastTranslation && AppState.lastTranslation.translation) || '';
}

function displayTranslation(result) {
    Elements.loadingOverlay.classList.add('hidden');
    Elements.errorState.classList.add('hidden');

    const full = result.translation || '';
    const truncated = full.length > TRANSLATION_PREVIEW_CHARS;
    Elements.translationText.textContent = truncated
        ? full.slice(0, TRANSLATION_PREVIEW_CHARS) + '\u2026'
        : full;
    if (Elements.translationPreviewNote) {
        Elements.translationPreviewNote.classList.toggle('hidden', !truncated);
    }

    Elements.outputContent.classList.remove('hidden');
    Elements.outputContainer.classList.add('hidden');
    Elements.outputStatus.textContent = truncated ? tr('status_done_preview','Done (preview)') : tr('status_done','Done');

    const words = full.trim().split(/\s+/).filter(Boolean).length;
    const tokens = Math.ceil(words / 0.75); // ~4 chars/token ~ 0.75 words/token
    const wf = I18N.js_words || ['word','words','words'];
    const wordLabel = (Array.isArray(wf) ? czechPlural(words, wf) : wf);
    Elements.wordCount.textContent =
        `${words} ${wordLabel} · ~${tokens} ${tr('js_tokens_suffix','tokens')}`;
    Elements.wordCount.classList.remove('hidden');

    updateButtonStates();
}

function showError(message) {
    Elements.loadingOverlay.classList.add('hidden');
    Elements.outputContent.classList.add('hidden');

    Elements.errorMessage.textContent = message;
    Elements.errorState.classList.remove('hidden');
    Elements.outputStatus.textContent = tr('status_error','Error');
}

function setTranslateButtonLoading(loading) {
    if (!Elements.translateBtnText || !Elements.translateSpinner) return;
    Elements.translateBtnText.classList.toggle('hidden', loading);
    Elements.translateSpinner.classList.toggle('hidden', !loading);
}

function updateButtonStates() {
    const hasTranslation = fullTranslationText().length > 0;
    Elements.copyBtn.disabled = !hasTranslation;
    Elements.downloadBtn.disabled = !hasTranslation;
    const inProgress = AppState.translationInProgress;
    Elements.translateBtn.disabled = inProgress;
    setTranslateButtonLoading(inProgress);
}

// ============================================
// Output actions
// ============================================

function copyTranslation() {
    navigator.clipboard.writeText(fullTranslationText()).then(
        () => showToast(tr('js_copied','Copied'), 'success'),
        () => showToast(tr('js_copy_failed','Copy failed'), 'error')
    );
}

function downloadTranslation() {
    // full output, not just the rendered preview
    const text = fullTranslationText();
    const blob = new Blob([text], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);

    const link = document.createElement('a');
    link.href = url;
    link.download = `preklad_${new Date().toISOString().slice(0, 10)}.txt`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);

    showToast(tr('js_download_started','Download started'), 'success');
}

// ============================================
// Utilities
// ============================================

/**
 * Czech pluralization: 1 -> "slovo", 2-4 -> "slova", 5+ -> "slov".
 * @param {number} n
 * @param {[string, string, string]} forms
 * @returns {string}
 */
function czechPlural(n, forms) {
    const abs = Math.abs(n);
    if (abs === 1) return forms[0];
    if (abs >= 2 && abs <= 4) return forms[1];
    return forms[2];
}

function showToast(message, type = 'info') {
    if (!Elements.toastContainer) return;

    const toast = document.createElement('div');
    toast.setAttribute('role', 'status');
    toast.className =
        'px-4 py-2.5 rounded-full text-sm font-medium shadow-sm transition-all duration-300 ' +
        'transform translate-y-2 opacity-0 ' +
        (TOAST_STYLES[type] || TOAST_STYLES.info);
    toast.textContent = message;

    Elements.toastContainer.appendChild(toast);

    requestAnimationFrame(() => {
        requestAnimationFrame(() => {
            toast.classList.remove('translate-y-2', 'opacity-0');
        });
    });

    setTimeout(() => {
        toast.classList.add('translate-y-2', 'opacity-0');
        setTimeout(() => toast.remove(), 300);
    }, 3200);
}

function clearAllInputs() {
    Elements.sourceText.value = '';
    updateCharCount();
    removeFile();
    Elements.outputContent.classList.add('hidden');
    Elements.outputContainer.classList.remove('hidden');
    Elements.wordCount.classList.add('hidden');
    Elements.outputStatus.textContent = 'Připraveno';
    AppState.lastTranslation = null;
}

// ============================================
// Keyboard shortcuts
// ============================================

function setupKeyboardShortcuts() {
    document.addEventListener('keydown', (e) => {
        // Ctrl/Cmd + Enter -> translate
        if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
            e.preventDefault();
            if (!AppState.translationInProgress) performTranslation();
            return;
        }

        // Ctrl/Cmd + K -> focus the text input
        if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
            e.preventDefault();
            if (AppState.currentTab === 'text') Elements.sourceText.focus();
            return;
        }

        // Escape -> clear inputs
        if (e.key === 'Escape') {
            e.preventDefault();
            clearAllInputs();
        }
    });
}

// ============================================
// Event wiring
// ============================================

function setupEventListeners() {
    setupTabSwitching();
    setupLanguageSelectors();
    setupTextInput();
    setupFileInput();
    setupTranslation();
    setupKeyboardShortcuts();
}

document.addEventListener('DOMContentLoaded', init);
