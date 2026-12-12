
# AIIA Web Studio

A dark-themed browser interface for controlling the AIIA AI agent.
Chat, browse files, execute tools, and monitor SSE events — all in your browser.

## Architecture

```
Browser  ←HTTP→  Web Studio (8080)  ←proxy→  AIIA HTTP SSE Server (9877)
```

The Web Studio is a **reverse proxy + static file server**.
It serves the UI and forwards all API calls (`/chat`, `/execute`,
`/events`, `/api/files/*`, `/history`) to the running AIIA server.
No Python imports of AIIA modules are required in this server.

## File Layout

```
web_studio/
├── README.md
├── server.py           # Proxy + static file server
└── static/
    ├── index.html      # Single-page UI
    └── style.css       # Dark-theme styles
```

## Prerequisites

The AIIA framework must be installed:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-ollama.txt
```

## Usage

### 1. Start AIIA in server mode

```bash
# From the AIIA root directory
python run.py -S 0.0.0.0:9877
```

The AIIA server will print:
```
AIIA server listening on http://127.0.0.1:9877
```

### 2. Start Web Studio

```bash
python web_studio/server.py
```

Defaults: Studio on `:8080`, proxying to AIIA on `127.0.0.1:9877`.

### 3. Open the browser

Navigate to **http://localhost:8080**.

The page auto-connects to the AIIA server via SSE on load.

### Custom ports

```bash
python web_studio/server.py --port 9000 --aiia-host 192.168.1.50 --aiia-port 9999
```

## Interface

| Panel | What it does |
|-------|-------------|
| **Connection** | Set AIIA server URL, Connect / Disconnect |
| **Chat** | Send messages to the AI, view streaming responses, tool logs |
| **Files** | List / Read / Write / Append / Delete files in the project |
| **Output** | JSON results from file ops and tool execution |
| **Tool XML** | Paste raw AIIA tool XML and execute |

Press **Enter** in the chat or tool-xml boxes to send.

## API (proxied to AIIA)

All endpoints below are **proxied** to the AIIA server.
The Web Studio adds `Access-Control-Allow-Origin: *`.

| Method | Path | Notes |
|--------|------|-------|
| GET | `/` | Serve `index.html` |
| GET | `/static/<path>` | Serve CSS / JS |
| GET | `/health` | Web Studio health check |
| GET | `/events?client_id=<id>` | SSE stream (proxied) |
| POST | `/chat` | Send a chat message |
| POST | `/execute` | Execute tool XML |
| POST | `/api/files/write` | Write a file |
| POST | `/api/files/append` | Append to a file |
| POST | `/api/files/replace` | Replace line range |
| GET | `/api/files/list?path=<p>` | List directory |
| GET | `/api/files/read?path=<p>` | Read file content |
| DELETE | `/api/files/delete?path=<p>` | Delete file/dir |
| GET | `/history?limit=N` | Chat history |
| POST | `/history/clear` | Clear history |
| POST | `/register` | Register client |
| POST | `/unregister` | Unregister client |

## SSE Event Types

The AIIA server emits events via the `/events` endpoint.
The Web Studio handles:

- `chat_started` / `chat_done`
- `tool_started` / `tool_completed` / `tool_error`
- `file_written` / `file_appended` / `file_replaced` / `file_error`
- `client_joined` / `client_left`
- `message` (AI text)
- `history` (full message list)

## Browser Support

- Chrome / Edge (recommended)
- Firefox
- Safari

## Development

### Adding a new panel

1. Add a `<div class="panel">` to `index.html`.
2. Add the corresponding CSS in `style.css`.
3. Add a `fetch()` call in the `<script>` block.
4. If the endpoint doesn't exist on the AIIA server, add a route
   to `server.py` under `do_GET` / `do_POST`.

### Adding a new proxy route

In `server.py`, inside `do_GET` / `do_POST` / `do_DELETE`:

```python
elif p in ("/new-endpoint",):
    self._proxy(method="GET")
```

## License

Part of the AIIA framework. See the root `LICENSE`.
