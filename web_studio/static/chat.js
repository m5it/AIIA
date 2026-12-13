
// ── Chat status ──────────────────────────────────────────────────────
function setChatStatus(on, text) {
    const pill = $('chat-status');
    const txt = $('chat-status-text');
    if (!pill) return;
    if (on) {
        if (text) txt.textContent = text;
        pill.classList.add('on');
    } else {
        pill.classList.remove('on');
    }
}

// ── Thinking content ─────────────────────────────────────────────────
function appendThinkingContent(text, source) {
    if (source !== 'init' && _isDuplicateToken(text) && _fetchActive && Date.now() - _lastTokenTs < 600) {
        const last = document.querySelector('.msg.thinking[data-streaming="true"]');
        if (last && last.querySelector('.content').textContent.endsWith(text)) return;
    }
    _markToken(text);
    const list = $('chat-list');
    let el = thinkingEl;
    if (!el || !document.contains(el) || el.dataset.streaming !== 'true') {
        const last = list.lastElementChild;
        if (last && last.dataset.role === 'thinking' && last.dataset.streaming === 'true') {
            el = last;
        } else {
            const div = document.createElement('div');
            div.className = 'msg thinking';
            div.dataset.role = 'thinking';
            div.dataset.streaming = 'true';
            div.innerHTML = `<div class="role">thinking <button class="toggle" onclick="const m=this.closest('.msg'); m.classList.toggle('collapsed'); this.textContent=m.classList.contains('collapsed')?'+':'–'" title="Toggle">–</button></div><div class="content"></div>`;
            list.appendChild(div);
            el = div;
        }
        thinkingEl = el;
    }
    el.querySelector('.content').textContent += text;
    list.scrollTop = list.scrollHeight;
}
function finalizeThinking() {
    if (thinkingEl && thinkingEl.dataset.streaming === 'true') {
        thinkingEl.dataset.streaming = 'false';
        if (thinkingEl.querySelector('.content').textContent.length > 400) {
            thinkingEl.classList.add('collapsed');
            const btn = thinkingEl.querySelector('.toggle');
            if (btn) btn.textContent = '+';
        }
    }
    thinkingEl = null;
}

// ── Message rendering ────────────────────────────────────────────────
function addMsg(role, content) {
    const el = $('chat-list');
    const div = document.createElement('div');
    div.className = `msg ${role}`;
    div.dataset.role = role;
    div.innerHTML = `<div class="role">${role}</div><div class="content">${escapeHtml(content)}</div>`;
    el.appendChild(div);
    el.scrollTop = el.scrollHeight;
    return div;
}

// ── AI content streaming ─────────────────────────────────────────────
function appendAiContent(text, source) {
    if (_isDuplicateToken(text) && source !== 'fetch-init') {
        const el = $('chat-list');
        const last = el.lastElementChild;
        if (last && last.dataset.role === 'ai') {
            const cur = last.querySelector('.content').textContent;
            if (cur.endsWith(text)) return;
        }
    }
    _markToken(text);
    if (source === 'fetch') _fetchTokenSeen = true;
    if (thinkingEl && thinkingEl.dataset.streaming === 'true') finalizeThinking();
    const el = $('chat-list');
    const last = el.lastElementChild;
    if (last && last.dataset.role === 'ai' && last.dataset.streaming === 'true') {
        last.querySelector('.content').textContent += text;
        el.scrollTop = el.scrollHeight;
        return;
    }
    const div = document.createElement('div');
    div.className = `msg ai`;
    div.dataset.role = 'ai';
    div.dataset.streaming = 'true';
    div.innerHTML = `<div class="role">ai</div><div class="content">${escapeHtml(text)}</div>`;
    el.appendChild(div);
    el.scrollTop = el.scrollHeight;
    setChatStatus(false);
}
function finalizeAiStream() {
    const el = $('chat-list');
    const last = el.lastElementChild;
    if (last && last.dataset.streaming === 'true') last.dataset.streaming = 'false';
    finalizeThinking();
    setChatStatus(false);
}

// ── Helpers ──────────────────────────────────────────────────────────
function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
function clearChat() { $('chat-list').innerHTML = ''; thinkingEl = null; setChatStatus(false); }

// ── Send chat ────────────────────────────────────────────────────────
function sendChat() {
    const input = $('chat-input');
    const msg = input.value.trim();
    if (!msg || aiStreaming) return;
    input.value = '';


    addMsg('user', msg);
    setChatStatus(true, 'Thinking…');
    aiStreaming = true;
    _fetchActive = true;
    _fetchTokenSeen = false;
    _lastToken = '';
    _lastTokenTs = 0;
    thinkingEl = null;
    $('btn-send').disabled = true;
    let fallbackTimer = setTimeout(() => {
        if (!_fetchTokenSeen && aiStreaming) {
            console.log('[WS] fetch fallback: no token via POST, relying on SSE');
            _fetchActive = false;
        }
    }, 2500);
    fetch(`${serverUrl}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: msg, client_id: clientId })
    })
    .then(response => {
        if (!response.ok) throw new Error('HTTP ' + response.status);
        const ctype = response.headers.get('Content-Type') || '';
        if (!ctype.includes('text/event-stream') && !response.body) {
            clearTimeout(fallbackTimer);
            return response.json().then(d => { if (d.error) throw new Error(d.error); });
        }
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = '';
        function processChunk(chunkText) {
            buffer += chunkText;
            let idx;
            while ((idx = buffer.indexOf('\n\n')) !== -1) {
                const line = buffer.substring(0, idx);
                buffer = buffer.substring(idx + 2);
                const datas = line.split('\n').filter(l => l.startsWith('data: '));
                for (const dl of datas) {
                    const payload = dl.substring(6);
                    if (payload.trim() === '') continue;
                    try {
                        const data = JSON.parse(payload);
                        handleChatStreamEvent(data);
                    } catch (e) { console.warn('chat parse', e, payload); }
                }
                if (datas.length === 0 && line.trim().startsWith('{')) {
                    try { handleChatStreamEvent(JSON.parse(line.trim())); } catch(e){}
                }
            }
        }
        (async () => {
            try {
                while (true) {
                    const { done, value } = await reader.read();
                    if (done) break;
                    processChunk(decoder.decode(value, { stream: true }));
                }
                if (buffer.trim()) {
                    let tmp = buffer.trim();
                    if (tmp.startsWith('data: ')) {
                        try { handleChatStreamEvent(JSON.parse(tmp.substring(6))); } catch(e){}
                    } else if (tmp.startsWith('{')) {
                        try { handleChatStreamEvent(JSON.parse(tmp)); } catch(e){}
                    }
                }
            } catch (e) {
                console.warn('fetch stream error', e);
                addMsg('error', `⚠️ Stream error: ${e.message}`);
            } finally {
                clearTimeout(fallbackTimer);
                _fetchActive = false;
                finalizeAiStream();
                aiStreaming = false;
                $('btn-send').disabled = false;
            }
        })();
    })
    .catch(e => {
        clearTimeout(fallbackTimer);
        _fetchActive = false;
        console.warn('fetch chat error', e);
        addMsg('error', `⚠️ Chat error: ${e.message}`);
        setTimeout(() => { if (aiStreaming) { aiStreaming = false; $('btn-send').disabled = false; } }, 3000);
    });
}

// ── Chat stream event handler (POST /chat SSE) ───────────────────────
function handleChatStreamEvent(data) {
    const type = data.type || '';
    if (type === 'thinking' || type === 'thought') {
        const c = data.text || data.content || data.thinking || data.thought || '';
        if (c) appendThinkingContent(c, 'fetch');
        return;
    }
    if (type === 'token' || type === 'text' || type === 'content') {
        const c = data.text || data.content || data.token || '';
        if (c) appendAiContent(c, 'fetch');
        return;
    }
    if (type === 'tool_start' || type === 'tool_started') {
        addMsg('tool', `🔧 ${data.tool || data.name || 'tool'} ${JSON.stringify(data.params || data.parameters || {})}`);
        return;
    }
    if (type === 'tool_result' || type === 'tool_completed') {
        addMsg(data.success ? 'success' : 'error',
            `✅ ${data.tool || data.name || 'tool'}: ${data.result || data.message || ''}`);
        if (data.result) showPreview(data.result);
        return;
    }
    if (type === 'done' || type === 'chat_done') {
        finalizeAiStream();
        aiStreaming = false;
        $('btn-send').disabled = false;
        return;
    }
    if (type === 'abort') {
        addMsg('system', `⚠ Aborted: ${data.reason || ''}`);
        return;
    }
    if (type === 'error') {
        addMsg('error', `❌ ${data.message || data.error || ''}`);
        finalizeAiStream();
        aiStreaming = false;
        $('btn-send').disabled = false;
        return;
    }
    if (data.content !== undefined && data.content !== '') {
        appendAiContent(data.content, 'fetch');
        return;
    }
    if (data.text !== undefined && data.text !== '') {
        appendAiContent(data.text, 'fetch');
        return;
    }
    showPreview(data);
}

// ── History loading ──────────────────────────────────────────────────
function loadHistory() {
    fetch(`${serverUrl}/history?limit=100`, { headers: { 'X-Client-Id': clientId } })
    .then(r => r.json())
    .then(d => {
        if (d.error) { addMsg('error', `⚠️ ${d.error}`); return; }
        $('chat-list').innerHTML = '';
        (d.messages || []).forEach(m => {
            const role = m.role === 'user' ? 'user' : (m.role === 'ai' || m.role === 'assistant') ? 'ai' : 'system';
            addMsg(role, m.content || '');
        });
    })
    .catch(e => addMsg('error', `⚠️ ${e.message}`));
}
function clearThinking() { finalizeThinking(); }
