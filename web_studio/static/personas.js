// ── Personas ──────────────────────────────────────────────────────────
let _personasCache = [];
let _currentPersona = '';

function fetchPersonas() {
    if (!serverUrl) return;
    fetch(`${serverUrl}/api/personas`, { headers: { 'X-Client-Id': clientId } })
        .then(r => r.json())
        .then(d => {
            if (d.error) {
                addMsg('error', `⚠️ Personas: ${d.error}`);
                return;
            }
            const list = d.personas || d.personas === 0 ? d.personas : d.personas || [];
            // Support both array of objects and array of strings
            _personasCache = list;
            _currentPersona = d.current || '';
            renderPersonaSelect();
        })
        .catch(e => {
            console.warn('[WS] fetchPersonas error', e);
            const sel = $('persona-select');
            if (sel && sel.options.length === 0) {
                sel.innerHTML = `<option value="">(offline)</option>`;
            }
        });
}

function renderPersonaSelect() {
    const sel = $('persona-select');
    const curEl = $('persona-current');
    const descEl = $('persona-desc');
    const metaEl = $('persona-meta');
    if (!sel) return;
    sel.innerHTML = '';
    // Group by category if available
    const groups = {};
    _personasCache.forEach(p => {
        const cat = p.category || 'other';
        if (!groups[cat]) groups[cat] = [];
        groups[cat].push(p);
    });
    const order = ['aiia', 'other'];
    // Ensure categories appear in order, plus any extras
    const cats = order.filter(c => groups[c]).concat(Object.keys(groups).filter(c => !order.includes(c)));
    cats.forEach(cat => {
        const og = document.createElement('optgroup');
        og.label = cat === 'aiia' ? 'AIIA instructs' : cat === 'other' ? 'OTHER instructs' : cat;
        groups[cat].forEach(p => {
            const opt = document.createElement('option');
            opt.value = p.class_name || p.name || p;
            opt.textContent = p.class_name || p.name || String(p);
            if ((p.class_name || p.name || p) === _currentPersona) opt.selected = true;
            og.appendChild(opt);
        });
        sel.appendChild(og);
    });
    // Fallback if no personas
    if (sel.options.length === 0) {
        const opt = document.createElement('option');
        opt.value = '';
        opt.textContent = '(no personas)';
        sel.appendChild(opt);
    }
    // Current display
    if (_currentPersona) {
        curEl.textContent = `Active: ${_currentPersona}`;
        // Find description
        const found = _personasCache.find(p => (p.class_name || p.name) === _currentPersona);
        if (found && found.description) {
            descEl.textContent = found.description;
            descEl.title = found.description;
        } else {
            descEl.textContent = '';
        }
        if (found && found.category) {
            metaEl.textContent = `category: ${found.category}`;
        } else {
            metaEl.textContent = '';
        }
    } else {
        curEl.textContent = 'No persona selected';
        descEl.textContent = '';
        metaEl.textContent = '';
    }
}

function switchPersona() {
    const sel = $('persona-select');
    if (!sel) return;
    const name = sel.value.trim();
    if (!name) {
        alert('Select a persona first.');
        return;
    }
    if (name === _currentPersona) {
        addMsg('system', `Persona already active: ${name}`);
        return;
    }
    const btn = $('btn-switch-persona');
    if (btn) btn.disabled = true;
    fetch(`${serverUrl}/api/persona`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Client-Id': clientId },
        body: JSON.stringify({ name, client_id: clientId })
    })
    .then(r => r.json().then(d => ({ ok: r.ok, status: r.status, d })))
    .then(({ ok, status, d }) => {
        if (!ok || d.error) {
            addMsg('error', `⚠️ Switch persona failed: ${d.error || status}`);
            return;
        }
        _currentPersona = d.persona || name;
        addMsg('success', `✅ Switched persona to ${d.persona || name} (mode: ${d.mode || 'unknown'})`);
        // Update UI
        renderPersonaSelect();
        // Refetch to ensure description updated
        fetchPersonas();
    })
    .catch(e => addMsg('error', `⚠️ ${e.message}`))
    .finally(() => { if (btn) btn.disabled = false; });
}

// Auto-fetch on connect — hook into existing connect flow
const _origConnect = typeof connect === 'function' ? connect : null;
const _origHandleSSE = typeof handleSSE === 'function' ? handleSSE : null;

// Patch after load: poll for serverUrl and fetch personas once connected
document.addEventListener('DOMContentLoaded', () => {
    // Delay initial fetch until connection.js has set serverUrl
    setTimeout(fetchPersonas, 800);
    // Also re-fetch when SSE connects
    const dot = document.getElementById('dot');
    if (dot) {
        const obs = new MutationObserver(() => {
            if (dot.classList.contains('connected')) {
                fetchPersonas();
            }
        });
        obs.observe(dot, { attributes: true, attributeFilter: ['class'] });
    }
});

// Listen for persona_switched SSE events
function handlePersonaEvent(data) {
    if (data.type === 'persona_switched' && data.persona) {
        _currentPersona = data.persona;
        addMsg('system', `👤 Persona switched to ${data.persona} (mode: ${data.mode || ''})`);
        renderPersonaSelect();
    }
}
