// ── Tabs ───────────────────────────────────────────────────────────
const TABS = ['chat','persona','stats','history','files','tools'];
const LS_KEY = 'aiia_active_tab';

function switchTab(name, opts={}) {
    if (!TABS.includes(name)) name = 'chat';
    const pushHash = opts.pushHash !== false;
    // buttons
    document.querySelectorAll('.tab-btn').forEach(b => {
        const on = b.dataset.tab === name;
        b.classList.toggle('active', on);
        b.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    // panels
    document.querySelectorAll('.tab-panel').forEach(p => {
        p.classList.toggle('active', p.dataset.panel === name);
    });
    try { localStorage.setItem(LS_KEY, name); } catch(e){}
    if (pushHash) {
        const h = '#' + name;
        if (location.hash !== h) history.replaceState(null, '', h);
    }
    // lazy refresh hooks
    if (name === 'stats') {
        if (typeof fetchStats === 'function') fetchStats();
        if (typeof fetchConfig === 'function' && (!document.getElementById('config-list') || document.getElementById('config-list').children.length === 0)) fetchConfig();
    } else if (name === 'persona') {
        if (typeof fetchPersonas === 'function') fetchPersonas();
    } else if (name === 'history') {
        // keep current list, don't auto-clear
    } else if (name === 'files') {
        // optionally auto-list root once
        const tree = document.getElementById('file-tree');
        if (tree && !tree.dataset.loaded) {
            tree.dataset.loaded = '1';
            if (typeof listFiles === 'function') {
                // don't disturb current path; list root if empty
                const inp = document.getElementById('file-path');
                if (inp && !inp.value.trim()) listFiles();
            }
        }
    }
}

function initTabs() {
    let initial = 'chat';
    const hash = (location.hash || '').replace(/^#/, '').trim();
    if (TABS.includes(hash)) initial = hash;
    else {
        try {
            const saved = localStorage.getItem(LS_KEY);
            if (saved && TABS.includes(saved)) initial = saved;
        } catch(e){}
    }
    switchTab(initial, {pushHash: false});
    // hashchange
    window.addEventListener('hashchange', () => {
        const h = location.hash.replace(/^#/, '').trim();
        if (TABS.includes(h)) switchTab(h, {pushHash:false});
    });
    // keyboard: Ctrl+1..6
    document.addEventListener('keydown', (e) => {
        if ((e.ctrlKey || e.metaKey) && e.key >= '1' && e.key <= '6') {
            const idx = parseInt(e.key, 10) - 1;
            if (idx >= 0 && idx < TABS.length) {
                e.preventDefault();
                switchTab(TABS[idx]);
            }
        }
    });
}

document.addEventListener('DOMContentLoaded', initTabs);
// re-init if injected late
if (document.readyState !== 'loading') {
    // ensure tabs initialized even if DOMContentLoaded already fired (script loaded after)
    try { if (!document.querySelector('.tab-btn.active')) initTabs(); } catch(e){}
}
