// Function to load and display history with search capability
function loadHistoryWithSearch() {
    const input = document.getElementById('history-search');
    const query = input.value.trim();

    // If no search, show all histories (or recent ones)
    if (!query) {
        fetch(`${serverUrl}/history?limit=10`, { headers: { 'X-Client-Id': clientId } })
            .then(r => r.json())
            .then(d => {
                const historyList = document.getElementById('history-list');
                historyList.innerHTML = '';
                (d.messages || []).forEach(m => {
                    addHistoryItem(m, m.timestamp);
                });
                updateHistoryDisplay();
            })
            .catch(e => alert(`Error loading histories: ${e.message}`));
        return;
    }

    // If search query exists, filter by it
    fetch(`${serverUrl}/history?query=${encodeURIComponent(query)}&limit=10`, { headers: { 'X-Client-Id': clientId } })
        .then(r => r.json())
        .then(d => {
            const historyList = document.getElementById('history-list');
            historyList.innerHTML = '';
            if (d.messages && d.messages.length > 0) {
                d.messages.forEach(m => {
                    addHistoryItem(m, m.timestamp);
                });
            } else {
                alert("No matching histories found.");
            }
        })
        .catch(e => alert(`Error searching histories: ${e.message}`));
}

// Helper to create a history list item
function addHistoryItem(messageObj, timestamp) {
    const historyList = document.getElementById('history-list');
    
    // Create clickable li element with load confirmation dialog
    const li = document.createElement('li');
    li.className = 'history-item';
    li.innerHTML = `
        <span class="timestamp">${new Date(timestamp).toLocaleString()}</span>
        ${messageObj.content ? messageObj.content.slice(0, 120) + (messageObj.content.length > 120 ? "..." : "") : ""}
    `;
    
    // Add click event to confirm load
    li.addEventListener('click', () => {
        if (confirm(`Load history "${li.textContent.substring(0, Math.min(li.textContent.length, 50))}"?`)) {
            const id = messageObj.id; 

            fetch(`${serverUrl}/history?id=${id}`, { headers: { 'X-Client-Id': clientId } })
                .then(r => r.json())
                .then(d => {
                    if (d.messages) {
                        const chatList = document.getElementById('chat-list');
                        chatList.innerHTML = '';
                        d.messages.forEach(m => {
                            addMsg(m.role === 'user' ? 'user' : m.role === 'ai' || m.role === 'assistant' ? 'ai' : 'system', m.content);
                        });
                    }
                })
                .catch(e => alert(`Failed to load history: ${e.message}`));
        }
    });

    // Add it
    historyList.appendChild(li);
}

// Update the display when new histories are loaded or changed
function updateHistoryDisplay() {
    const list = document.getElementById('history-list');
    if (list && list.children.length > 0) {
        const container = list.closest('.panel');
        container.style.display = 'block';
    }
}