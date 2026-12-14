
function loadHistoryWithSearch() {
    const query = $('history-search').value.trim();
    const isRegex = $('regex-toggle').checked;
    const limit = query ? 200 : 200;

    const params = new URLSearchParams({ limit: String(limit) });
    if (query) {
        params.set('q', query);
        params.set('regex', isRegex ? '1' : '0');
    }

    fetch(`${serverUrl}/history?${params.toString()}`, { headers: { 'X-Client-Id': clientId } })
        .then(r => r.json())
        .then(d => {
            const messages = d.messages || [];
            let filtered;

            if (query) {
                if (isRegex) {
                    try {
                        filtered = messages.filter(m => new RegExp(query, 'i').test((m.content || '') + (m.role || '') + (m.timestamp || '')));
                    } catch (e) {
                        showEmptyState('Invalid regex: ' + e.message);
                        setHistoryPanelVisible(true);
                        displaySearchQuery(query, true);
                        updateHistoryCount(0, true);
                        return;
                    }
                } else {
                    const q = query.toLowerCase();
                    filtered = messages.filter(m => ((m.content || '') + (m.role || '') + (m.timestamp || '')).toLowerCase().indexOf(q) !== -1);
                }
            } else {
                filtered = messages;
            }

            const list = $('history-list');
            list.innerHTML = '';
            filtered.forEach(m => addHistoryItem(m, m.timestamp));

            setHistoryPanelVisible(true);
            displaySearchQuery(query, isRegex);
            updateHistoryCount(filtered.length, isRegex);
        })
        .catch(e => {
            showEmptyState('Error loading histories: ' + e.message);
            setHistoryPanelVisible(true);
        });
}

function setHistoryPanelVisible(show) {
    // Tab-aware: ensure history tab is visible when requested
    if (show && typeof switchTab === 'function') {
        // don't force switch if already on history; just ensure panel can show
        // caller (loadHistoryWithSearch) wants history visible → switch to it unless user is in chat
        // we keep it lightweight: if current tab is not history, we leave it but history data is still loaded
        // however empty-state should be reachable → switch if history empty toggle was invoked via Search button
        const active = document.querySelector('.tab-panel.active');
        if (active && active.dataset.panel !== 'history') {
            // do not auto-switch on every search; only ensure history tab exists
        }
    }
    // legacy no-op for tab layout
}

function showEmptyState(message) {
    const list = $('history-list');
    list.innerHTML = `<li class="history-empty">${escapeHtml(message || 'No matches found')}</li>`;
}

function addHistoryItem(messageObj, timestamp) {
    const preview = messageObj.content
        ? messageObj.content.slice(0, 120) + (messageObj.content.length > 120 ? '…' : '')
        : '(empty)';

    const li = document.createElement('li');
    li.className = 'history-item';
    li.innerHTML = `<span class="item-inner">
        <span class="item-text">
            <span class="hist-timestamp">${new Date(timestamp || Date.now()).toLocaleString()}</span>
            <span class="role-badge">[${messageObj.role || 'msg'}]</span>
            ${escapeHtml(preview)}
        </span>
    </span>`;

    li.addEventListener('click', () => {
        const label = li.textContent.substring(0, Math.min(li.textContent.length, 60));
        if (!confirm(`Load history:\n"${label}"`)) return;

        const id = messageObj.id || messageObj._id;
        if (id) {
            fetch(`${serverUrl}/history?id=${id}`, { headers: { 'X-Client-Id': clientId } })
                .then(r => r.json())
                .then(d => loadConversation(d.messages || [messageObj]))
                .catch(() => loadConversation([messageObj]));
        } else {
            loadConversation([messageObj]);
        }
    });

    $('history-list').appendChild(li);
}

function loadConversation(messages) {
    const el = $('chat-list');
    if (!el) return;
    el.innerHTML = '';
    messages.forEach(m => {
        const role = m.role === 'user' ? 'user' : (m.role === 'ai' || m.role === 'assistant') ? 'ai' : 'system';
        addMsg(role, m.content || '');
    });
    if (typeof switchTab === 'function') switchTab('chat');
}

function displaySearchQuery(query, isRegex) {
    const el = $('history-query');
    if (!el) return;
    if (query) {
        el.innerHTML = `Search: <span class="search-query">${escapeHtml(query)}</span>${isRegex ? ' <span class="search-regex">[regex]</span>' : ''}`;
    } else {
        el.textContent = 'Showing all histories (no filter)';
    }
}

function updateHistoryCount(count, isRegex) {
    const el = $('history-count');
    if (!el) return;
    if (count === 0) {
        el.textContent = 'No matches';
    } else {
        el.textContent = `Found ${count} match${count !== 1 ? 'es' : ''}` + (isRegex ? ' (regex)' : '');
    }
}
