
// ── Globals ──────────────────────────────────────────────────────────
const $ = id => document.getElementById(id);
let eventSource = null;
let serverUrl = 'http://localhost:9877';
let clientId = 'web-studio-' + Math.random().toString(36).slice(2, 8);
let aiStreaming = false;
let _lastToken = '';
let _lastTokenTs = 0;
let _fetchActive = false;
let _fetchTokenSeen = false;
let thinkingEl = null;

function _isDuplicateToken(text) {
    const now = Date.now();
    if (text === _lastToken && (now - _lastTokenTs) < 900) return true;
    return false;
}
function _markToken(text) {
    _lastToken = text;
    _lastTokenTs = Date.now();
}

// ── Status ───────────────────────────────────────────────────────────
function setStatus(state, text) {
    const dot = $('dot');
    const isConnecting = text && String(text).toLowerCase().includes('connecting');
    dot.className = 'status-dot' + (isConnecting ? ' connecting' : state ? ' connected' : ' idle');
    $('status-text').textContent = text || (state ? 'Connected' : 'Idle');
}

// ── Connect / Disconnect ─────────────────────────────────────────────
function connect() {
    const input = $('server-url');
    serverUrl = input.value.replace(/\/$/, '');
    $('btn-connect').style.display = 'none';
    $('btn-disconnect').style.display = 'inline-flex';
    setStatus(true, 'Connecting…');
    const es = new EventSource(`${serverUrl}/events?client_id=${clientId}`);
    es.onopen = () => { setStatus(true, 'Connected'); };
    es.onmessage = e => {
        try { handleSSE(e.data); } catch (err) { console.warn('SSE parse:', err); }
    };
    es.onerror = () => {
        setStatus(false, 'Disconnected');
        es.close();
        eventSource = null;
        if (document.readyState === 'complete') { setTimeout(connect, 5000); }
    };
    eventSource = es;
}

function disconnect() {
    if (eventSource) eventSource.close();
    eventSource = null;
    setStatus(false, 'Idle');
    $('btn-disconnect').style.display = 'none';
    $('btn-connect').style.display = 'inline-flex';
}

// ── SSE event handler ────────────────────────────────────────────────
function handleSSE(raw) {
    const data = JSON.parse(raw);
    switch (data.type) {
        case 'chat_started':
            setChatStatus(true, `⏳ ${data.message ? data.message.slice(0,60) : 'Processing…'}`);
            break;
        case 'chat_done':
            setChatStatus(false);
            finalizeThinking();
            finalizeAiStream();
            aiStreaming = false;
            break;
        case 'token':
        case 'text':
        case 'content':
            {
                if (_fetchActive) break;
                const c = data.text || data.content || data.token || '';
                if (c) appendAiContent(c, 'sse');
            }
            break;
        case 'thinking':
        case 'thought':
            {
                if (_fetchActive) break;
                const c = data.text || data.content || data.thinking || data.thought || '';
                if (c) appendThinkingContent(c, 'sse');
            }
            break;
        case 'tool_started':
        case 'tool_start':
            addMsg('tool', `🔧 ${data.tool || data.tool_xml || 'unknown'}`);
            break;
        case 'tool_completed':
        case 'tool_result':
            addMsg(data.success ? 'success' : 'error',
                data.success ? `✅ ${data.tool || 'tool'} completed` :
                `❌ ${data.tool || 'tool'}: ${data.message || data.result || ''}`);
            if (data.result) showPreview(data.result);
            break;
        case 'file_written':
        case 'file_appended':
        case 'file_replaced':
            addMsg('success', `📄 ${data.type.replace('_',' ').toUpperCase()} → ${data.path}`);
            listFiles();
            break;
        case 'file_error':
            addMsg('error', `📄 ${data.message || ''}`);
            break;
        case 'client_joined':
            addMsg('system', `👤 ${data.client_name || data.client_id} joined`);
            break;
        case 'client_left':
            addMsg('system', `👋 ${data.client_name || data.client_id} left`);
            break;
        case 'persona_switched':
            if (typeof handlePersonaEvent === 'function') handlePersonaEvent(data);
            else addMsg('system', `👤 Persona switched to ${data.persona || ''}`);
            // Refresh persona selector if available
            if (typeof fetchPersonas === 'function') fetchPersonas();
            break;
        case 'config_updated':
        case 'mode_changed':
            if (typeof handleConfigEvent === 'function') handleConfigEvent(data);
            else addMsg('system', `⚙️ ${data.key || data.type} → ${data.value || data.mode || ''}`);
            if (typeof fetchStats === 'function') fetchStats();
            break;
        case 'history':
            $('chat-list').innerHTML = '';
            data.messages.forEach(m => {
                const role = m.role === 'user' ? 'user' : (m.role === 'ai' || m.role === 'assistant') ? 'ai' : 'system';
                addMsg(role, m.content || '');
            });
            break;
        default:
            if (data.text || data.content) {
                const c = data.text || data.content || '';
                if (c && data.type !== 'done' && data.type !== 'chat_done') appendAiContent(c);
                else showPreview(data);
            } else {
                showPreview(data);
            }
    }
}

// ── Init ─────────────────────────────────────────────────────────────
function initServerUrl() {
    const input = $('server-url');
    const isStudio = window.location.port && window.location.port !== '9877' && window.location.hostname !== '';
    const origin = window.location.origin;
    if (isStudio) {
        input.value = origin;
        $('proxy-info').textContent = origin + ' (studio proxy → ' + (origin.includes('8888') ? '9877' : 'AIIA') + ')';
    } else {
        input.value = 'http://localhost:9877';
        $('proxy-info').textContent = 'direct 9877';
    }
    try {
        if (window.location.port === '9877') {
            $('proxy-info').textContent += ' — tip: use http://localhost:8888 for studio';
        }
    } catch(e){}
}
window.addEventListener('load', () => {
    initServerUrl();
    connect();
});
window.addEventListener('pageshow', () => {
    if ($('server-url').value === '' || ($('server-url').value.includes('9877') && window.location.port !== '9877')) {
        initServerUrl();
    }
});
