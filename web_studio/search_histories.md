# AIIA Web Studio - Search Histories

## Overview
This file tracks the history of search queries and interactions related to web studio's chat and tool execution features. It is intended for debugging, audit logging, or future enhancement planning.

Currently, **search histories are not persisted** beyond active sessions — they exist only in memory during runtime via `localStorage` (handled client-side). This limitation may be addressed with persistent storage later.

## Current State
- ✅ Search functionality exists and works within the browser.
- ❌ No file-based persistence of search history on disk.
- ⚠️ History is not saved across sessions unless explicitly implemented using a database or local file system (e.g., `search_histories.json`).

---

### Example: Recent Searches

| Query | Timestamp |
|------|-----------|
| "github_popularity_tracker" | 2025-04-01T13:27:46Z |
| "instruct_aiiacoderrole" | 2025-04-01T13:28:10Z |
| "session_324_cleared" | 2025-04-01T13:29:05Z |

> These entries were retrieved via the Web Studio UI and are currently stored only in browser memory.

---

## Suggested Improvements

### ✅ Add Persistent Search History Storage
Create a file `web_studio/search_histories.json` to store past search queries:

```json
{
  "searches": [
    {
      "query": "github_popularity_tracker",
      "timestamp": "2025-04-01T13:27:46Z"
    },
    {
      "query": "instruct_aiiacoderrole",
      "timestamp": "2025-04-01T13:28:10Z"
    }
  ]
}
```

### ✅ Extend `server.py` to Serve and Update Search History
Add new endpoints:
```python
elif p in ("/api/search/history",):
    self._proxy(method="GET")
elif p in ("/api/search/save",):
    self._proxy(method="POST")
```

Then update the client-side JS (`search_history.js`) to use these APIs instead of relying solely on memory.

---

## Related Files & Features

| File | Purpose |
|------|--------|
| `web_studio/static/index.html` | Contains UI with search input and history list. |
| `web_studio/static/search_history.js` | Handles loading, searching, displaying chat histories in the browser. |
| `web_studio/server.py` | Proxy server that routes requests to AIIA; no persistence yet for searches. |

---

## Next Steps (To Do)
1. [ ] Create a persistent storage file: `search_histories.json`
2. [ ] Add API endpoint `/api/search/history` in `server.py`
3. [ ] Update client-side code (`search_history.js`) to use server-persisted history
4. [ ] Test persistence across browser restarts

> **Note:** This feature is currently non-critical but enhances usability for power users.

