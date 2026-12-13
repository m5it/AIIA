// ── File helpers ─────────────────────────────────────────────────────
let currentFilePath = '';
let currentFileContent = '';

function fileInput() {
    const p = $('file-path').value.trim();
    if (!p) {
        alert('Enter a file path first.');
        return null;
    }
    return p;
}

function getFileExt(path) {
    const m = path.match(/\.([^.\/\\]+)$/);
    return m ? m[1].toLowerCase() : '';
}

function isHtmlFile(path) { return ['html','htm'].includes(getFileExt(path)); }
function isJsFile(path) { return ['js','mjs','ts','jsx','tsx'].includes(getFileExt(path)); }
function isCssFile(path) { return getFileExt(path) === 'css'; }
function isMdFile(path) { return ['md','markdown'].includes(getFileExt(path)); }
function isJsonFile(path) { return getFileExt(path) === 'json'; }
function isImageFile(path) { return ['png','jpg','jpeg','gif','svg','webp','ico'].includes(getFileExt(path)); }

function updatePreviewRadios() {
    const ext = getFileExt(currentFilePath);
    const radios = document.querySelectorAll('#preview-radios input');
    // Enable/disable preview based on type — for now keep all enabled, but highlight relevant
    // Could hide preview for non-renderable types in future
}

function updatePreview() {
    const mode = document.querySelector('input[name="preview-mode"]:checked')?.value || 'text';
    const preview = $('file-preview');
    const editor = $('file-editor');
    const iframe = $('file-iframe');
    const saveBtn = $('btn-save');

    preview.style.display = 'none';
    editor.style.display = 'none';
    iframe.style.display = 'none';
    saveBtn.style.display = 'none';
    preview.classList.remove('rendered');

    if (!currentFileContent && currentFilePath) {
        preview.style.display = 'block';
        preview.textContent = '(empty file)';
        return;
    }
    if (!currentFilePath) {
        preview.style.display = 'block';
        preview.textContent = 'Select a file to preview';
        return;
    }

    if (mode === 'edit') {
        editor.style.display = 'block';
        editor.value = currentFileContent;
        saveBtn.style.display = 'inline-flex';
        // Focus editor
        setTimeout(() => editor.focus(), 0);
    } else if (mode === 'preview') {
        const ext = getFileExt(currentFilePath);
        if (isHtmlFile(currentFilePath)) {
            iframe.style.display = 'block';
            // Use srcdoc for safe rendering
            iframe.srcdoc = currentFileContent;
        } else if (isMdFile(currentFilePath)) {
            preview.style.display = 'block';
            preview.classList.add('rendered');
            // Simple markdown rendering — headers, code, bold, italic, links
            let html = currentFileContent
                .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
                .replace(/^### (.*)$/gm, '<h3>$1</h3>')
                .replace(/^## (.*)$/gm, '<h2>$1</h2>')
                .replace(/^# (.*)$/gm, '<h1>$1</h1>')
                .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
                .replace(/\*(.*?)\*/g, '<em>$1</em>')
                .replace(/`(.*?)`/g, '<code>$1</code>')
                .replace(/\n/g, '<br>');
            preview.innerHTML = html;
        } else if (isImageFile(currentFilePath)) {
            preview.style.display = 'block';
            preview.classList.add('rendered');
            // For images, we can't get raw from text API — try to show via direct fetch
            preview.innerHTML = `<em>Image preview: ${currentFilePath} — use Read to fetch as base64 if needed</em>`;
            preview.textContent = currentFileContent.slice(0, 2000);
        } else if (isJsFile(currentFilePath) || isCssFile(currentFilePath) || isJsonFile(currentFilePath)) {
            preview.style.display = 'block';
            preview.classList.add('rendered');
            // For code, show with basic formatting — could add syntax highlight later
            preview.textContent = currentFileContent;
            // Try to pretty-print JSON
            if (isJsonFile(currentFilePath)) {
                try { preview.textContent = JSON.stringify(JSON.parse(currentFileContent), null, 2); } catch(e){}
            }
        } else {
            preview.style.display = 'block';
            preview.textContent = currentFileContent;
        }
    } else { // text
        preview.style.display = 'block';
        preview.textContent = currentFileContent;
    }
}

function setEditorFile(path, content) {
    currentFilePath = path;
    currentFileContent = content;
    $('editor-filename').textContent = path || 'No file selected';
    updatePreviewRadios();
    updatePreview();
    // Also update Output preview for backwards compat
    showPreview(content);
}

function listFiles() {
    const rel = $('file-path').value.trim();
    const path = rel || '.';
    fetch(`${serverUrl}/api/files/list?path=${encodeURIComponent(path)}`, { headers: { 'X-Client-Id': clientId } })
    .then(r => r.json())
    .then(d => {
        if (d.error) { addMsg('error', `⚠️ ${d.error}`); return; }
        const tree = $('file-tree');
        const entries = d.entries || [];
        const basePath = d.path && d.path !== '.' ? d.path : '';
        tree.innerHTML = entries.map(e => {
            const fullPath = basePath ? basePath + '/' + e.name : e.name;
            const isDir = e.is_directory;
            const icon = isDir ? '📁 ' : '📄 ';
            const cls = isDir ? 'dir' : 'file';
            // Click to navigate into dir or load file
            const onclick = isDir ? `onclick="navigateTo('${fullPath.replace(/'/g,"\\'")}')"` : `onclick="loadFileByPath('${fullPath.replace(/'/g,"\\'")}')"`;
            return `<span class="${cls}" ${onclick} style="cursor:pointer;display:block;padding:2px 4px;">${icon}${e.name}${isDir ? '/' : ''}</span>`;
        }).join('') || '<em>empty</em>';
        // Add parent nav if not root
        if (basePath && basePath !== '.') {
            const parent = basePath.split('/').slice(0,-1).join('/') || '.';
            tree.innerHTML = `<span class="dir" onclick="navigateTo('${parent.replace(/'/g,"\\'")}')" style="cursor:pointer;display:block;padding:2px 4px;color:var(--accent);">⬆️ .. (parent)</span>\n` + tree.innerHTML;
        }
    })
    .catch(e => addMsg('error', `⚠️ ${e.message}`));
}

function navigateTo(path) {
    $('file-path').value = path === '.' ? '' : path;
    listFiles();
}

function loadFileByPath(path) {
    $('file-path').value = path;
    readFile();
}

function readFile() {
    const path = fileInput();
    if (!path) return;
    fetch(`${serverUrl}/api/files/read?path=${encodeURIComponent(path)}`, { headers: { 'X-Client-Id': clientId } })
    .then(r => r.json())
    .then(d => {
        if (d.error) { addMsg('error', `📄 ${d.error}`); return; }
        setEditorFile(path, d.content);
        addMsg('success', `📄 Loaded ${path} (${d.content.length} chars)`);
    })
    .catch(e => addMsg('error', `⚠️ ${e.message}`));
}

function saveFile() {
    const path = currentFilePath;
    if (!path) { alert('No file loaded to save.'); return; }
    const mode = document.querySelector('input[name="preview-mode"]:checked')?.value;
    let content;
    if (mode === 'edit') {
        content = $('file-editor').value;
    } else {
        // If not in edit mode, switch to edit and save current
        content = currentFileContent;
        if ($('file-editor').style.display !== 'none') content = $('file-editor').value;
    }
    fetch(`${serverUrl}/api/files/write`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Client-Id': clientId },
        body: JSON.stringify({ path, content, client_id: clientId })
    })
    .then(r => r.json())
    .then(d => {
        if (d.error) addMsg('error', `📄 ${d.error}`);
        else {
            addMsg('success', `💾 Saved ${path} (${content.length} chars)`);
            currentFileContent = content;
            // Refresh preview if in text/preview mode
            updatePreview();
        }
    })
    .catch(e => addMsg('error', `⚠️ ${e.message}`));
}

function deleteFile() {
    const path = fileInput();
    if (!path) return;
    if (!confirm(`Delete ${path}?`)) return;
    fetch(`${serverUrl}/api/files/delete?path=${encodeURIComponent(path)}`, {
        method: 'DELETE',
        headers: { 'X-Client-Id': clientId }
    })
    .then(r => r.json())
    .then(d => {
        if (d.error) addMsg('error', `📄 ${d.error}`);
        else {
            addMsg('success', `🗑️ Deleted ${path}`);
            if (currentFilePath === path) {
                currentFilePath = '';
                currentFileContent = '';
                $('editor-filename').textContent = 'No file selected';
                $('file-preview').textContent = 'Select a file to preview';
                $('file-preview').style.display = 'block';
                $('file-editor').style.display = 'none';
                $('file-iframe').style.display = 'none';
                $('btn-save').style.display = 'none';
            }
            listFiles();
        }
    });
}

// ── Preview (Output panel fallback) ──────────────────────────────
function showPreview(data) {
    const el = $('preview');
    if (!el) return; // Output panel removed — no-op
    el.textContent = typeof data === 'string' ? data : JSON.stringify(data, null, 2);
    el.scrollTop = el.scrollHeight;
}

// ── Execute tool XML ─────────────────────────────────────────────────
function execTool() {
    const xml = $('tool-xml').value.trim();
    if (!xml) return;
    fetch(`${serverUrl}/execute`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ tool: xml, client_id: clientId })
    })
    .then(r => r.json())
    .then(d => {
        if (d.error) addMsg('error', `⚠️ ${d.error}`);
        else addMsg('success', `✅ Tool executed`);
    });
}
