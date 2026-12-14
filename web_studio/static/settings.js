// ── Stats / Settings ─────────────────────────────────────────────
let _configCache = {};
let _configCount = 0;
let _statsCache = null;

const READONLY_KEYS = new Set([
    'VERSION','VERSION_NAME','AI_FILE_STATE','AI_FILE_HISTORY',
    'AI_SESS_ID','AI_ROW_ID','path','tools_path',
    'NUM_PROMPT_TOKENS','NUM_RESPONSE_TOKENS',
    'NUM_LAST_PROMPT_TOKENS','NUM_LAST_RESPONSE_TOKENS',
    'DRAFT_CONTENT','BACKGROUND_LOG',
    'AI_SESS_PREFIX','AI_FILE_LOAD_HISTORY','AI_USER_HISTORY',
    'path_approver','hPA','handle'
]);

const BOOLEAN_KEYS = new Set([
    'DEBUG','QUIET','SPEAK','AI_LIVE','AI_QUICK','AI_THINK','AI_VISION_ENABLED',
    'LOAD_AGENTS_MD','TOOL_CACHE_ENABLED','TOOL_SHOW_LOAD','TOOL_FILE_CACHE',
    'TOOL_FILE_CACHE_ON_PLAN','TOOL_FILE_CACHE_REINJECT','TOOL_TRANSIENT_ENABLED',
    'TOOL_DEDUPLICATE_READS','REPLACELINE_ZERO_INDEXED','REPLACELINE_SIMPLE_MODE',
    'READFILE_LINENUMBERS','TOOL_RESULT_AS_SYSTEM','TOOL_RESULT_AS_USER','TOOL_CODE_VALIDATE',
    'AI_PLANBUILD_AUTOCLEAN','PLAN_COMPLETE_TEXT_SCAN','TOOL_TRAINING','TOOL_TRAINING_PLAN',
    'TIMER_INTERRUPT','PERSONA_AUTO_INSTALL_DEPS','CONTINUE','SERVER_AUTH_ENABLED',
    'BUILD_THINKING_DISABLED','AUTO_CONTINUE_TASKS','AUTO_CONTINUE_ALL_TASKS'
]);

const ENUM_MAP = {
    'MODE': ['plan','build'],
    'AI_BACKEND': ['ollama','vllm'],
    'AI_IMAGE_BACKEND': ['auto','ollama','vllm','local'],
    'AI_INSTRUCT_OPTION': ['1','2'],
    'SERVER_PROFILE': ['HTTP','HTTPS','WS','V1','V2'],
};

function isSecretKey(k) {
    const u = k.toUpperCase();
    return u.includes('API_KEY') || u.includes('TOKEN') || u.includes('SECRET') || u.includes('PASSWORD');
}

function fetchStats() {
    if (!serverUrl) return;
    fetch(`${serverUrl}/api/stats`, { headers: { 'X-Client-Id': clientId } })
        .then(r => r.json())
        .then(d => {
            if (d.error) { console.warn('stats error', d.error); return; }
            _statsCache = d;
            renderStats(d);
        })
        .catch(e => console.warn('[WS] fetchStats', e));
}

function fetchConfig() {
    if (!serverUrl) return;
    fetch(`${serverUrl}/api/config`, { headers: { 'X-Client-Id': clientId } })
        .then(r => r.json())
        .then(d => {
            if (d.error) { console.warn('config error', d.error); return; }
            _configCache = d.options || {};
            _configCount = d.count || Object.keys(_configCache).length;
            renderConfig(_configCache);
        })
        .catch(e => console.warn('[WS] fetchConfig', e));
}

function fetchModelsForSelect(selectEl) {
    fetch(`${serverUrl}/api/models`, { headers: { 'X-Client-Id': clientId } })
        .then(r => r.json())
        .then(d => {
            if (!d.models || !selectEl) return;
            const cur = selectEl.value;
            // prepend models as options
            const existing = new Set(Array.from(selectEl.options).map(o=>o.value));
            d.models.slice(0, 50).forEach(m => {
                if (!existing.has(m)) {
                    const opt = document.createElement('option');
                    opt.value = m;
                    opt.textContent = m + (d.used && d.used.includes(m) ? ' ★' : '');
                    selectEl.appendChild(opt);
                }
            });
            if (cur) selectEl.value = cur;
        })
        .catch(()=>{});
}

function renderStats(s) {
    const el = $('stats-summary');
    if (!el) return;
    const t = s.tokens || {};
    el.innerHTML = `
        <div class="stats-grid">
            <div class="stat-card"><span class="stat-label">History</span><span class="stat-value">${s.history_len||0}</span></div>
            <div class="stat-card"><span class="stat-label">Row ID</span><span class="stat-value">${s.row_id||0}</span></div>
            <div class="stat-card"><span class="stat-label">Session</span><span class="stat-value">${escapeHtml(s.sess_id||'')}</span></div>
            <div class="stat-card"><span class="stat-label">Mode</span><span class="stat-value mode-${s.mode||''}">${s.mode||''}</span></div>
            <div class="stat-card"><span class="stat-label">Model</span><span class="stat-value small">${escapeHtml((s.model||'').slice(0,32))}</span></div>
            <div class="stat-card"><span class="stat-label">Backend</span><span class="stat-value">${s.backend||''}</span></div>
            <div class="stat-card"><span class="stat-label">Persona</span><span class="stat-value small">${escapeHtml(s.persona||'')}</span></div>
            <div class="stat-card"><span class="stat-label">Version</span><span class="stat-value small">${escapeHtml(s.version||'')}</span></div>
        </div>
        <div class="tokens-bar">
            <div class="tok-row"><span>Last prompt</span><b>${t.last_prompt||0}</b><span>Last response</span><b>${t.last_response||0}</b></div>
            <div class="tok-row"><span>Total prompt</span><b>${t.total_prompt||0}</b><span>Total response</span><b>${t.total_response||0}</b></div>
            <div class="tok-progress"><div class="tok-fill" style="width:${Math.min(100, t.pct||0)}%"></div></div>
            <div class="tok-legend">${t.estimate||0} / ${t.limit||0} (${t.pct||0}%)</div>
        </div>
        <div class="stats-extras">
            <span>Available history: ${s.available_history||0}</span>
            <span>Tools: ${s.available_tools||0} / ${s.imported_tools||0}</span>
            ${s.history_file ? `<span class="hist-file" title="${escapeHtml(s.history_file)}">${escapeHtml(s.history_file.split('/').pop()||s.history_file)}</span>` : ''}
            ${s.display_name ? `<span class="display-name">“${escapeHtml(s.display_name)}”</span>` : ''}
        </div>
    `;
}

function renderConfig(options) {
    const container = $('config-list');
    if (!container) return;
    const filter = ($('config-search') ? $('config-search').value.trim().toLowerCase() : '');
    container.innerHTML = '';
    let keys = Object.keys(options).sort();
    if (filter) {
        keys = keys.filter(k => k.toLowerCase().includes(filter) || String(options[k]).toLowerCase().includes(filter));
    }
    // Group by prefix
    const groups = {};
    keys.forEach(k => {
        let prefix = k.split('_')[0] || 'OTHER';
        if (k.startsWith('AI_')) prefix = 'AI';
        else if (k.startsWith('TOOL_')) prefix = 'TOOL';
        else if (k.startsWith('SERVER_')) prefix = 'SERVER';
        else if (k.startsWith('NUM_')) prefix = 'TOKENS';
        else if (k === 'MODE' || k.startsWith('INSTRUCT') || k.startsWith('BUILD_')) prefix = 'MODE';
        if (!groups[prefix]) groups[prefix] = [];
        groups[prefix].push(k);
    });
    const order = ['AI','MODE','TOOL','SERVER','TOKENS','OTHER'];
    const groupKeys = order.filter(g=>groups[g]).concat(Object.keys(groups).filter(g=>!order.includes(g)));
    groupKeys.forEach(grp => {
        const header = document.createElement('div');
        header.className = 'config-group';
        header.textContent = grp;
        container.appendChild(header);
        groups[grp].forEach(k => {
            const row = createConfigRow(k, options[k]);
            container.appendChild(row);
        });
    });
    // count
    const cntEl = $('config-count');
    if (cntEl) cntEl.textContent = `${keys.length} / ${_configCount} shown`;
}

function createConfigRow(key, value) {
    const readonly = READONLY_KEYS.has(key);
    const div = document.createElement('div');
    div.className = 'config-row' + (readonly ? ' readonly' : '');
    div.dataset.key = key;

    const label = document.createElement('label');
    label.className = 'config-label';
    label.textContent = key;
    label.title = key + (readonly ? ' (read-only)' : '');
    if (isSecretKey(key)) {
        label.textContent += ' 🔒';
    }

    const controlWrap = document.createElement('div');
    controlWrap.className = 'config-control';

    const type = inferType(key, value);
    let inputEl = null;

    if (type === 'boolean') {
        inputEl = document.createElement('input');
        inputEl.type = 'checkbox';
        inputEl.checked = !!value;
        inputEl.disabled = readonly;
        inputEl.addEventListener('change', () => saveConfig(key, inputEl.checked, div));
        controlWrap.appendChild(inputEl);
        const span = document.createElement('span');
        span.className = 'bool-label';
        span.textContent = inputEl.checked ? 'true' : 'false';
        inputEl.addEventListener('change', ()=> span.textContent = inputEl.checked ? 'true' : 'false');
        controlWrap.appendChild(span);
    } else if (ENUM_MAP[key]) {
        // dropdown
        inputEl = document.createElement('select');
        inputEl.className = 'config-select';
        inputEl.disabled = readonly;
        ENUM_MAP[key].forEach(opt => {
            const o = document.createElement('option');
            o.value = opt;
            o.textContent = opt;
            if (String(value) === opt) o.selected = true;
            inputEl.appendChild(o);
        });
        // For MODE and BACKEND, allow also current value if not in enum
        if (!ENUM_MAP[key].includes(String(value))) {
            const o = document.createElement('option');
            o.value = String(value);
            o.textContent = String(value) + ' (current)';
            o.selected = true;
            inputEl.appendChild(o);
        }
        inputEl.addEventListener('change', () => {
            const v = inputEl.value;
            // boolean-like enums need bool?
            saveConfig(key, v, div);
        });
        controlWrap.appendChild(inputEl);
    } else if (key === 'AI_MODEL') {
        // special: text + models dropdown
        inputEl = document.createElement('div');
        inputEl.className = 'model-row';
        const text = document.createElement('input');
        text.type = 'text';
        text.className = 'config-input';
        text.value = value || '';
        text.placeholder = 'model name';
        text.disabled = readonly;
        const sel = document.createElement('select');
        sel.className = 'config-select small';
        sel.innerHTML = '<option value="">— pick —</option>';
        fetchModelsForSelect(sel);
        sel.addEventListener('change', () => { if (sel.value) text.value = sel.value; });
        const btn = document.createElement('button');
        btn.className = 'btn btn-sm';
        btn.textContent = 'Set';
        btn.disabled = readonly;
        btn.onclick = () => saveConfig(key, text.value, div);
        text.addEventListener('keydown', e => { if (e.key==='Enter') saveConfig(key, text.value, div); });
        inputEl.appendChild(text);
        inputEl.appendChild(sel);
        inputEl.appendChild(btn);
        controlWrap.appendChild(inputEl);
        // mark as handled to avoid double save button
        div._hasCustomSave = true;
    } else if (type === 'number') {
        inputEl = document.createElement('input');
        inputEl.type = 'number';
        inputEl.className = 'config-input';
        inputEl.value = value;
        inputEl.disabled = readonly;
        inputEl.addEventListener('keydown', e => { if (e.key==='Enter') saveConfig(key, parseNum(inputEl.value), div); });
        controlWrap.appendChild(inputEl);
    } else if (type === 'object' || type === 'array') {
        inputEl = document.createElement('textarea');
        inputEl.className = 'config-textarea';
        inputEl.value = JSON.stringify(value, null, 2);
        inputEl.rows = Math.min(6, Math.max(2, JSON.stringify(value).length / 40));
        inputEl.disabled = readonly;
        // auto-resize
        inputEl.addEventListener('input', () => {
            inputEl.style.height = 'auto';
            inputEl.style.height = Math.min(180, inputEl.scrollHeight) + 'px';
        });
        controlWrap.appendChild(inputEl);
    } else {
        // string
        inputEl = document.createElement('input');
        inputEl.type = isSecretKey(key) ? 'password' : 'text';
        inputEl.className = 'config-input';
        inputEl.value = value == null ? '' : String(value);
        inputEl.placeholder = key;
        inputEl.disabled = readonly;
        if (isSecretKey(key)) {
            const reveal = document.createElement('button');
            reveal.className = 'btn btn-sm';
            reveal.textContent = '👁';
            reveal.title = 'reveal';
            reveal.onclick = () => { inputEl.type = inputEl.type === 'password' ? 'text' : 'password'; };
            controlWrap.appendChild(inputEl);
            controlWrap.appendChild(reveal);
            inputEl = null; // already appended
        } else {
            inputEl.addEventListener('keydown', e => { if (e.key==='Enter') saveConfig(key, inputEl.value, div); });
            controlWrap.appendChild(inputEl);
        }
    }

    // Save button for generic types (except boolean checkbox which auto-saves)
    if (!readonly && !div._hasCustomSave && type !== 'boolean' && key !== 'AI_MODEL') {
        const btn = document.createElement('button');
        btn.className = 'btn btn-sm btn-primary';
        btn.textContent = 'Save';
        btn.onclick = () => {
            let v;
            if (type === 'number') v = parseNum(controlWrap.querySelector('input').value);
            else if (type === 'object' || type === 'array') {
                const ta = controlWrap.querySelector('textarea');
                try { v = JSON.parse(ta.value); } catch(e) { flashRow(div, 'Invalid JSON: '+e.message, 'error'); return; }
            } else {
                const inp = controlWrap.querySelector('input, select, textarea');
                v = inp ? inp.value : value;
                // try to infer boolean/number for string inputs if needed
                if (inp && inp.tagName === 'SELECT' && ENUM_MAP[key]) v = inp.value;
            }
            saveConfig(key, v, div);
        };
        controlWrap.appendChild(btn);
    }

    // meta: type + current
    const meta = document.createElement('div');
    meta.className = 'config-meta';
    meta.textContent = type;

    div.appendChild(label);
    div.appendChild(controlWrap);
    // append meta as title tooltip rather than visible to save space, but we have space
    // label already shows key, meta hidden
    return div;
}

function inferType(key, value) {
    if (typeof value === 'boolean') return 'boolean';
    if (typeof value === 'number') return 'number';
    if (Array.isArray(value)) return 'array';
    if (value !== null && typeof value === 'object') return 'object';
    // Also treat known boolean keys as boolean even if string
    if (BOOLEAN_KEYS.has(key)) return 'boolean';
    if (ENUM_MAP[key]) return 'enum';
    if (key === 'AI_MODEL') return 'string';
    if (typeof value === 'string') {
        // try to detect numeric string?
        return 'string';
    }
    return typeof value;
}

function parseNum(s) {
    if (s === '' || s == null) return 0;
    const n = Number(s);
    return isNaN(n) ? s : (s.includes('.') ? parseFloat(s) : parseInt(s,10));
}

function saveConfig(key, value, rowEl) {
    if (READONLY_KEYS.has(key)) {
        flashRow(rowEl, 'Read-only', 'error');
        return;
    }
    const btn = rowEl ? rowEl.querySelector('.btn-primary') : null;
    if (btn) { btn.disabled = true; btn.textContent = '…'; }
    fetch(`${serverUrl}/api/config`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Client-Id': clientId },
        body: JSON.stringify({ key, value, client_id: clientId })
    })
    .then(r => r.json().then(d=> ({ok:r.ok, status:r.status, d})))
    .then(({ok, status, d}) => {
        if (!ok || d.error) {
            const msg = d.error || ('HTTP '+status);
            flashRow(rowEl, msg, 'error');
            addMsg('error', `⚠️ ${key}: ${msg}`);
            return;
        }
        // update cache
        _configCache[key] = d.value !== undefined ? d.value : value;
        flashRow(rowEl, 'Saved', 'success');
        addMsg('success', `✅ ${key} = ${JSON.stringify(d.value !== undefined ? d.value : value).slice(0,120)}`);
        // refresh stats if relevant
        if (['MODE','AI_MODEL','AI_BACKEND','INSTRUCT_CLASS'].includes(key)) fetchStats();
        if (key === 'AI_MODEL' || key === 'AI_BACKEND') {
            // re-render to update enum if needed
            // no auto re-render whole list to avoid losing focus, just flash
        }
        // broadcast
        if (d.value !== undefined && typeof d.value !== 'object') {
            // update input to reflect server canonical value
            const inp = rowEl.querySelector('input[type=\"text\"], input[type=\"number\"], select, textarea');
            if (inp && inp.type !== 'checkbox' && d.value !== inp.value) {
                // leave as is to avoid flicker for dicts
            }
        }
    })
    .catch(e => {
        flashRow(rowEl, e.message, 'error');
        addMsg('error', `⚠️ ${key}: ${e.message}`);
    })
    .finally(()=> {
        if (btn) { btn.disabled = false; btn.textContent = 'Save'; }
    });
}

function flashRow(rowEl, msg, kind) {
    if (!rowEl) return;
    rowEl.classList.remove('flash-success','flash-error');
    void rowEl.offsetWidth;
    rowEl.classList.add(kind === 'error' ? 'flash-error' : 'flash-success');
    // tooltip
    let tip = rowEl.querySelector('.row-tip');
    if (!tip) {
        tip = document.createElement('span');
        tip.className = 'row-tip';
        rowEl.appendChild(tip);
    }
    tip.textContent = msg;
    tip.className = 'row-tip ' + (kind||'');
    setTimeout(()=> { rowEl.classList.remove('flash-success','flash-error'); if(tip) tip.textContent=''; }, 2000);
}

function refreshStats() { fetchStats(); addMsg('system','↻ Stats refreshed'); }
function refreshConfig() { fetchConfig(); addMsg('system','↻ Config reloaded'); }

// Filter live
document.addEventListener('DOMContentLoaded', () => {
    const inp = document.getElementById('config-search');
    if (inp) {
        inp.addEventListener('input', () => {
            if (_configCache) renderConfig(_configCache);
        });
    }
    // initial fetch after connection
    setTimeout(()=> { fetchStats(); fetchConfig(); }, 900);
    const dot = document.getElementById('dot');
    if (dot) {
        const obs = new MutationObserver(()=> {
            if (dot.classList.contains('connected')) {
                fetchStats(); fetchConfig();
            }
        });
        obs.observe(dot, {attributes:true, attributeFilter:['class']});
    }
    // periodic stats refresh every 10s when connected
    setInterval(()=> {
        const d = document.getElementById('dot');
        if (d && d.classList.contains('connected')) fetchStats();
    }, 10000);
});

// SSE handling for config/mode changes
function handleConfigEvent(data) {
    if (data.type === 'config_updated' && data.key) {
        _configCache[data.key] = data.value;
        // update single row if visible
        const row = document.querySelector(`.config-row[data-key=\"${CSS.escape(data.key)}\"]`);
        if (row) {
            const inp = row.querySelector('input, select, textarea');
            if (inp) {
                if (inp.type === 'checkbox') inp.checked = !!data.value;
                else if (inp.tagName === 'SELECT') inp.value = String(data.value);
                else if (inp.tagName !== 'TEXTAREA') inp.value = data.value == null ? '' : String(data.value);
            }
        }
        addMsg('system', `⚙️ ${data.key} = ${JSON.stringify(data.value).slice(0,80)}`);
    }
    if (data.type === 'mode_changed' && data.mode) {
        addMsg('system', `🔀 Mode → ${data.mode}`);
        fetchStats(); fetchConfig();
    }
}
