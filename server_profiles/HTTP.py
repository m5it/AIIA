"""HTTP SSE Server Profile — default AIIA server."""

import sys
import json, os, threading, base64, mimetypes, time, uuid
from http.server import HTTPServer, BaseHTTPRequestHandler
from socketserver import ThreadingMixIn
from server_profiles._ServerBase import ServerProfile
from src.functions import *
from src.EventBus import EventBus


class ThreadedHTTPServer(ThreadingMixIn, HTTPServer):
	allow_reuse_address = True


class OurAIServer():
	"""HTTP SSE server that wraps the AIIA Handle."""
	
	def __init__(self, host, port, Options):
		self.host = host
		self.port = port
		self.Options = Options
		self.handle = None
		self._lock = threading.Lock()
		self._ai_lock = threading.Lock()
		self.global_auth_enabled = Options.get("SERVER_AUTH_ENABLED", False)
		self.global_username = Options.get("SERVER_USERNAME", "admin")
		self.global_password = Options.get("SERVER_PASSWORD", "aiia")
		self.project_root = Options.get("working_dir", os.getcwd())
		self.event_bus = EventBus()
		self._clients = {}  # client_id -> {name, type, connected_at, last_seen}
	
	def _current_root(self):
		"""Get current project root — prefers live handle working_dir over init project_root."""
		if getattr(self, 'handle', None) and getattr(self.handle, 'Options', None):
			return self.handle.Options.get('working_dir', self.project_root) or self.project_root
		return self.project_root

	def _get_safe_path(self, requested_path, root=None):
		"""Get safe absolute path within project root."""
		base_root = root if root else self._current_root()
		
		if requested_path.startswith('/'):
			requested_path = requested_path[1:]
		
		full_path = os.path.abspath(os.path.join(base_root, requested_path))
		
		if not full_path.startswith(os.path.abspath(base_root)):
			return None
		
		return full_path
	
	def _file_to_dict(self, full_path, rel_path):
		"""Convert file info to dict for API response."""
		try:
			stat = os.stat(full_path)
			is_dir = os.path.isdir(full_path)
			return {
				"path": rel_path,
				"name": os.path.basename(full_path),
				"is_directory": is_dir,
				"size": stat.st_size if not is_dir else None,
				"modified": stat.st_mtime,
				"mime_type": mimetypes.guess_type(full_path)[0] if not is_dir else None
			}
		except (OSError, IOError):
			return None
	
	def list_files(self, path="", recursive=False, root=None):
		"""List files in project directory."""
		effective_root = root if root else self._current_root()
		
		safe_path = self._get_safe_path(path or ".", root=root)
		if safe_path is None or not os.path.exists(safe_path):
			return {"error": "Path not found"}
		
		if not os.path.isdir(safe_path):
			return {"error": "Not a directory"}
		
		files = []
		
		try:
			items = os.listdir(safe_path)
			for item in sorted(items):
				if item.startswith('.'):
					continue
				full = os.path.join(safe_path, item)
				rel = os.path.relpath(full, effective_root)
				info = self._file_to_dict(full, rel)
				if info:
					files.append(info)
		except (OSError, IOError) as e:
			return {"error": str(e)}
		
		return {"success": True, "entries": files, "path": path or ".", "project_root": effective_root}
	
	def read_file(self, path, root=None):
		"""Read file content."""
		safe_path = self._get_safe_path(path, root=root)
		if safe_path is None:
			return {"error": "Access denied", "success": False}
		
		if not os.path.exists(safe_path):
			return {"error": "File not found", "success": False}
		
		if os.path.isdir(safe_path):
			return {"error": "Is a directory", "success": False}
		
		try:
			with open(safe_path, 'r', encoding='utf-8', errors='replace') as f:
				content = f.read()
			
			return {
				"success": True,
				"content": content,
				"path": path,
				"size": len(content),
				"language": "text"
			}
		except (OSError, IOError) as e:
			return {"error": str(e), "success": False}
	
	def write_file(self, path, content, root=None):
		"""Write content to a file."""
		safe_path = self._get_safe_path(path, root=root)
		if safe_path is None:
			return {"error": "Access denied", "success": False}
		try:
			os.makedirs(os.path.dirname(safe_path), exist_ok=True)
			with open(safe_path, 'w', encoding='utf-8') as f:
				f.write(content)
			return {"success": True, "path": path, "size": len(content)}
		except (OSError, IOError) as e:
			return {"error": str(e), "success": False}
	
	def append_file(self, path, content, root=None):
		"""Append content to a file."""
		safe_path = self._get_safe_path(path, root=root)
		if safe_path is None:
			return {"error": "Access denied", "success": False}
		try:
			os.makedirs(os.path.dirname(safe_path), exist_ok=True)
			with open(safe_path, 'a', encoding='utf-8') as f:
				f.write(content)
			size = os.path.getsize(safe_path)
			return {"success": True, "path": path, "size": size}
		except (OSError, IOError) as e:
			return {"error": str(e), "success": False}
	
	def replace_lines(self, path, from_line, to_line, replacement, root=None):
		"""Replace specific line range in a file."""
		safe_path = self._get_safe_path(path, root=root)
		if safe_path is None:
			return {"error": "Access denied", "success": False}
		if not os.path.exists(safe_path):
			return {"error": "File not found", "success": False}
		try:
			with open(safe_path, 'r', encoding='utf-8', errors='replace') as f:
				lines = f.readlines()
			total = len(lines)
			f_idx = max(0, from_line - 1)
			t_idx = min(total, to_line)
			new_lines = replacement.split('\n')
			if new_lines and new_lines[-1] == '':
				new_lines = new_lines[:-1]
			result_lines = lines[:f_idx] + [l + '\n' for l in new_lines] + lines[t_idx:]
			with open(safe_path, 'w', encoding='utf-8') as f:
				f.writelines(result_lines)
			return {"success": True, "path": path, "lines_replaced": t_idx - f_idx, "new_total": len(result_lines)}
		except (OSError, IOError) as e:
			return {"error": str(e), "success": False}
	
	def delete_file(self, path, root=None):
		"""Delete a file."""
		safe_path = self._get_safe_path(path, root=root)
		if safe_path is None:
			return {"error": "Access denied", "success": False}
		if not os.path.exists(safe_path):
			return {"error": "File not found", "success": False}
		try:
			if os.path.isdir(safe_path):
				import shutil
				shutil.rmtree(safe_path)
			else:
				os.remove(safe_path)
			return {"success": True, "path": path, "deleted": True}
		except (OSError, IOError) as e:
			return {"error": str(e), "success": False}
	
	def execute_tool(self, tool_xml):
		"""Execute a tool invocation from XML string."""
		handle = self.handle
		if handle is None:
			return {"error": "Handle not initialized", "success": False}
		with self._lock:
			try:
				invocations = handle.hTP.ParseTextToolInvocation(tool_xml)
				if not invocations:
					return {"error": "No tool invocation found in XML", "success": False}
				handle.hTP.FireToolInvocation(invocations)
				return {"success": True}
			except Exception as e:
				return {"error": str(e), "success": False}

	def register_client(self, client_name="", client_type="unknown"):
		"""Register a new client, returns client_id."""
		client_id = "client_{}".format(uuid.uuid4().hex[:8])
		session_id = "sess_{}".format(uuid.uuid4().hex[:8])
		with self._lock:
			self._clients[client_id] = {
				"name": client_name or client_id,
				"type": client_type,
				"connected_at": time.time(),
				"last_seen": time.time(),
				"session_id": session_id,
			}
		self.event_bus.publish({
			"type": "client_joined",
			"client_id": client_id,
			"client_name": client_name,
			"client_type": client_type,
		})
		return client_id

	def unregister_client(self, client_id):
		"""Remove a client."""
		info = None
		with self._lock:
			info = self._clients.pop(client_id, None)
		self.event_bus.unsubscribe(client_id)
		if info:
			self.event_bus.publish({
				"type": "client_left",
				"client_id": client_id,
				"client_name": info.get("name", client_id),
			})

	def get_clients(self):
		"""Return list of connected clients."""
		with self._lock:
			return dict(self._clients)

	def get_history(self, limit=100):
		"""Return conversation history from Handle."""
		if self.handle is None:
			return []
		msgs = self.handle.hHM.msgs
		result = []
		for msg in msgs[-limit:]:
			entry = {"role": msg.get("role", "unknown")}
			content = msg.get("content", "")
			if isinstance(content, str):
				entry["content"] = content[:2000]
			elif isinstance(content, list):
				entry["content"] = content
			result.append(entry)
		return result

	def list_personas(self):
		"""Return available personas and current selection."""
		if self.handle is None or not hasattr(self.handle, 'hIM'):
			return {"personas": [], "current": "", "error": "Handle not ready"}
		try:
			self.handle.hIM.Update()
			personas = self.handle.hIM.available or []
		except Exception:
			personas = []
		current = self.handle.Options.get('INSTRUCT_CLASS', '') if self.handle else ''
		return {"personas": personas, "current": current}

	def switch_persona(self, name):
		"""Switch persona by name, mirroring CMD_INSTRUCT_SWITCH."""
		if self.handle is None:
			return {"error": "Handle not initialized", "success": False}
		if not name:
			return {"error": "Missing persona name", "success": False}
		if not self.handle.hIM.Exists(name):
			return {"error": "Persona '{}' not found".format(name), "success": False}
		try:
			self.handle.Options['INSTRUCT_CLASS'] = name
			self.handle.hIM.ApplyPersonaModel(name)
			mode = self.handle.Options.get('MODE', 'build')
			try:
				system_content = self.handle.hPP._get_mode_instructions(mode)
				self.handle._replace_system_prompt(system_content)
			except Exception:
				pass
			self.event_bus.publish({
				"type": "persona_switched",
				"persona": name,
				"mode": mode,
			})
			return {"success": True, "persona": name, "mode": mode}
		except Exception as e:
			return {"error": str(e), "success": False}

	def _mask_secret(self, key, val):
		"""Mask secrets like CMD_STATS does."""
		if isinstance(val, str) and val and any(s in key.upper() for s in ('API_KEY', 'TOKEN', 'SECRET', 'PASSWORD')):
			return val[:4] + '...' if len(val) > 4 else '***'
		return val

	def _serializable(self, v):
		"""Convert sets/tuples/lists to JSON-safe, handle PathApprover and unknown objects."""
		if isinstance(v, set):
			return sorted(list(v))
		if isinstance(v, tuple):
			return list(v)
		# PathApprover -> structured dict
		try:
			# avoid circular import at module load
			from src.PathApprover import PathApprover as _PA
			if isinstance(v, _PA):
				return {
					"working_dir": v.working_dir,
					"approved_dirs": sorted(list(v.approved_dirs)),
					"approved_files": sorted(list(v.approved_files)),
					"denied_paths": sorted(list(v.denied_paths)),
					"_type": "PathApprover",
				}
		except Exception:
			pass
		# Generic non-serializable fallback
		if v is None or isinstance(v, (str, int, float, bool, list, dict)):
			return v
		# try JSON dump test
		try:
			json.dumps(v)
			return v
		except Exception:
			# fallback to string representation
			try:
				return str(v)
			except Exception:
				return "<unserializable {}>".format(type(v).__name__)

	def get_stats(self):
		"""Return stats like !STATS as JSON."""
		if self.handle is None:
			return {"error": "Handle not initialized"}
		h = self.handle
		opts = h.Options
		# estimate tokens
		try:
			_limit = opts.get('AI_CONTEXT_LIMIT', 262144)
			_estimate = h._estimate_tokens(h.hHM.msgs) if hasattr(h, '_estimate_tokens') else 0
			_pct = (_estimate / _limit * 100) if _limit else 0
		except Exception:
			_limit = opts.get('AI_CONTEXT_LIMIT', 0)
			_estimate = 0
			_pct = 0
		# display name
		_alias = ""
		try:
			_fname = opts.get('AI_FILE_HISTORY', '')
			if _fname:
				_key = _fname[:-4] if _fname.endswith('.dbk') else _fname
				if hasattr(h.hHM, 'get_name'):
					_alias = h.hHM.get_name(_key) or ""
		except Exception:
			pass
		# history file
		try:
			history_file = str(getattr(h.hHM, 'history', '') or opts.get('AI_FILE_HISTORY', ''))
		except Exception:
			history_file = ""
		stats = {
			"history_len": len(h.hHM.msgs) if hasattr(h.hHM, 'msgs') else 0,
			"row_id": opts.get('AI_ROW_ID', 0),
			"sess_id": "{}_{}".format(opts.get('AI_SESS_PREFIX', ''), opts.get('AI_SESS_ID', '')),
			"sess_prefix": opts.get('AI_SESS_PREFIX', ''),
			"sess_num": opts.get('AI_SESS_ID', 0),
			"history_file": history_file,
			"display_name": _alias,
			"user_history": opts.get('AI_USER_HISTORY', ''),
			"available_history": len(getattr(h.hHM, 'available', [])) if hasattr(h.hHM, 'available') else 0,
			"available_tools": len(getattr(h.hTC, 'available', [])) if hasattr(h.hTC, 'available') else 0,
			"imported_tools": len(getattr(h.hTC, 'prepared', [])) if hasattr(h.hTC, 'prepared') else 0,
			"tokens": {
				"last_prompt": opts.get('NUM_LAST_PROMPT_TOKENS', 0),
				"last_response": opts.get('NUM_LAST_RESPONSE_TOKENS', 0),
				"total_prompt": opts.get('NUM_PROMPT_TOKENS', 0),
				"total_response": opts.get('NUM_RESPONSE_TOKENS', 0),
				"estimate": _estimate,
				"limit": _limit,
				"pct": round(_pct, 1),
			},
			"mode": opts.get('MODE', ''),
			"model": opts.get('AI_MODEL', ''),
			"backend": opts.get('AI_BACKEND', ''),
			"persona": opts.get('INSTRUCT_CLASS', ''),
			"version": opts.get('VERSION', ''),
		}
		return stats

	def get_config(self):
		"""Return all Options masked and serializable."""
		if self.handle is None:
			return {"error": "Handle not initialized", "options": {}}
		opts = self.handle.Options
		out = {}
		for k in sorted(opts.keys()):
			try:
				v = self._mask_secret(k, opts[k])
				v = self._serializable(v)
				# handle nested dicts
				if isinstance(v, dict):
					# mask inner secrets too
					nv = {}
					for kk, vv in v.items():
						try:
							nv[kk] = self._mask_secret(kk, self._serializable(vv))
						except Exception:
							nv[kk] = str(vv)
					v = nv
				# final JSON check — if still not serializable, stringify
				try:
					json.dumps(v)
				except Exception:
					v = str(v)
				out[k] = v
			except Exception as e:
				out[k] = "<error: {}>".format(e)
		return {"options": out, "count": len(out)}

	def set_config(self, key, value):
		"""Set config key like !SET, with persistence and side-effects."""
		if self.handle is None:
			return {"error": "Handle not initialized", "success": False}
		h = self.handle
		# alias map
		_SET_ALIASES = {'AI_STREAM_TIMEOUT': 'STREAM_CHUNK_TIMEOUT'}
		_SET_NO_PERSIST = {'used_models', 'AI_FREEZE_HISTORY', 'AI_FREEZE_LOOP'}
		readonly = {
			'VERSION', 'VERSION_NAME', 'AI_FILE_STATE', 'AI_FILE_HISTORY',
			'AI_SESS_ID', 'AI_ROW_ID', 'path', 'tools_path',
			'NUM_PROMPT_TOKENS', 'NUM_RESPONSE_TOKENS',
			'NUM_LAST_PROMPT_TOKENS', 'NUM_LAST_RESPONSE_TOKENS',
			'DRAFT_CONTENT', 'BACKGROUND_LOG',
			'path_approver', 'hPA', 'handle',
		}
		if key in readonly:
			return {"error": "Cannot set read-only key '{}'".format(key), "success": False}
		# alias
		if key in _SET_ALIASES:
			key = _SET_ALIASES[key]
		# Special handling for MODE
		if key == 'MODE':
			val_str = str(value).lower().strip()
			if val_str not in ('plan', 'build'):
				return {"error": "Invalid MODE '{}' — must be plan or build".format(value), "success": False}
			# use existing CMD_MODE logic if available via Commands
			old = h.Options.get('MODE', '')
			if val_str == old:
				return {"success": True, "key": key, "value": val_str, "message": "Already in {} mode".format(val_str)}
			# persist and set
			h.Options['MODE'] = val_str
			try:
				h._write_state({'mode': val_str})
			except Exception:
				pass
			try:
				h._set_mode_instructions(val_str)
			except Exception:
				pass
			# tool training plan injection if needed
			if val_str == 'plan' and h.Options.get('TOOL_TRAINING_PLAN', True):
				try:
					h.Response('user', {'content': "[Tool Training — Plan Mode]\nYou are now in PLAN mode. List all tools available to you in plan mode. Use <GetTip> to retrieve your core instructions and important tips, then demonstrate at least 3 read-only tools with complete XML examples showing the required parameters (e.g. TreeView, ReadFile, and listTools)."})
					h._train_skip_you = True
				except Exception:
					pass
			self.event_bus.publish({"type": "config_updated", "key": key, "value": val_str})
			self.event_bus.publish({"type": "mode_changed", "mode": val_str})
			return {"success": True, "key": key, "value": val_str}
		# Special handling for BACKEND
		if key == 'AI_BACKEND':
			val_str = str(value).lower().strip()
			if val_str not in ('ollama', 'vllm'):
				return {"error": "Invalid AI_BACKEND '{}' — must be ollama or vllm".format(value), "success": False}
			old = h.Options.get('AI_BACKEND', 'ollama')
			if val_str == old:
				return {"success": True, "key": key, "value": val_str, "message": "Already using {}".format(val_str)}
			h.Options['AI_BACKEND'] = val_str
			try:
				h._write_state({'backend': val_str})
			except Exception:
				pass
			try:
				h.hBackend = None
				backend = h._get_backend()
				# optionally list models
				backend.list_models()
			except Exception:
				pass
			self.event_bus.publish({"type": "config_updated", "key": key, "value": val_str})
			return {"success": True, "key": key, "value": val_str}
		# Special handling for MODEL
		if key == 'AI_MODEL':
			new_model = str(value).strip()
			if not new_model:
				return {"error": "Missing model name", "success": False}
			old = h.Options.get('AI_MODEL', '')
			if new_model == old:
				return {"success": True, "key": key, "value": new_model, "message": "Already using {}".format(old)}
			h.Options['AI_MODEL'] = new_model
			try:
				h._write_state({'model': new_model})
			except Exception:
				pass
			# used_models
			try:
				models = h.Options.get('used_models', [])
				if new_model not in models:
					models.append(new_model)
					if hasattr(h, '_save_used_models'):
						h._save_used_models(models)
					else:
						h.Options['used_models'] = models
			except Exception:
				pass
			# apply registry
			try:
				from src.ModelRegistry import apply as apply_registry
				apply_registry(h.Options, new_model)
			except Exception:
				pass
			# free GPU memory if ollama
			if not h._get_backend().is_vllm:
				try:
					import subprocess
					r = subprocess.run(['ollama', 'ps'], capture_output=True, text=True, timeout=10)
					if r.returncode == 0:
						for line in r.stdout.strip().split('\n')[1:]:
							parts = line.split()
							if parts and parts[0] and parts[0] != new_model:
								subprocess.run(['ollama', 'stop', parts[0]], capture_output=True, timeout=10)
				except Exception:
					pass
			self.event_bus.publish({"type": "config_updated", "key": key, "value": new_model})
			return {"success": True, "key": key, "value": new_model}
		# AI_OPTIONS dict merge
		if key == 'AI_OPTIONS':
			if not isinstance(value, dict):
				return {"error": "AI_OPTIONS requires a JSON dict", "success": False}
			try:
				h.Options['AI_OPTIONS'].update(value)
			except Exception as e:
				return {"error": str(e), "success": False}
			if key not in _SET_NO_PERSIST:
				try:
					h._write_state({'config': {key: h.Options['AI_OPTIONS']}})
				except Exception:
					pass
			self.event_bus.publish({"type": "config_updated", "key": key, "value": h.Options['AI_OPTIONS']})
			return {"success": True, "key": key, "value": h.Options['AI_OPTIONS']}
		# Generic
		h.Options[key] = value
		if key == 'WWW_USER_AGENT':
			try:
				h._write_state({'WWW_USER_AGENT': value, 'config': {key: value}})
			except Exception:
				pass
		elif key not in _SET_NO_PERSIST:
			try:
				persist_val = h.Options['AI_OPTIONS'] if key == 'AI_OPTIONS' else value
				# sets may need conversion to list for JSON
				if isinstance(persist_val, set):
					persist_val = list(persist_val)
				h._write_state({'config': {key: persist_val}})
			except Exception:
				pass
		self.event_bus.publish({"type": "config_updated", "key": key, "value": value})
		return {"success": True, "key": key, "value": self._serializable(value)}
	
	def start(self):
		"""Start the server."""
		from src.Handle import Handle
		self.Options['AI_QUICK'] = True
		self.handle = initmodule(importmodule("Handle",True,{'path':'src'}),"Handle", self.Options)
		self.handle.Init()
		self.handle.hPP.Prepare()
		
		_SSEHandler.ai_server = self
		server = ThreadedHTTPServer((self.host, self.port), _SSEHandler)
		
		print("\n" + "="*60, file=sys.stderr)
		print("  AIIA server listening on http://{}:{}".format(self.host, self.port), file=sys.stderr)
		print("  Project root: {}".format(self.project_root), file=sys.stderr)
		print("="*60 + "\n", file=sys.stderr)
		
		try:
			server.serve_forever()
		except KeyboardInterrupt:
			print("\nServer shutting down.", file=sys.stderr)
			server.shutdown()


class _SSEHandler(BaseHTTPRequestHandler):
	ai_server = None
	
	def log_message(self, format, *args):
		ts = time.strftime('%H:%M:%S')
		print('[{}] {}'.format(ts, format % args), file=sys.stderr)
	
	def _log_err(self, msg):
		ts = time.strftime('%H:%M:%S')
		print('[{}] {}'.format(ts, msg), file=sys.stderr)
	
	def do_GET(self):
		try:
			self._do_GET_impl()
		except Exception as e:
			self._log_err("ERROR in do_GET: {}".format(e))
			import traceback
			traceback.print_exc(file=sys.stderr)
			try:
				self.send_response(500)
				self.end_headers()
			except:
				pass
	
	def _do_GET_impl(self):
		if not self._check_auth():
			self._send_json(401, {'error': 'Unauthorized'})
			return
		
		if self.path == '/health':
			resp = {"status": "ok", "project_root": self.ai_server.project_root}
			try:
				from config import Options as _Opts
				resp["version"] = _Opts.get("VERSION", "unknown")
			except Exception:
				pass
			self._send_json(200, resp)
			return
		
		if self.path.startswith('/api/files/list'):
			self._handle_file_list()
			return
		
		if self.path.startswith('/api/files/read'):
			self._handle_file_read()
			return
		
		if self.path.startswith('/events'):
			self._handle_events()
			return
		
		if self.path.startswith('/history'):
			self._handle_history()
			return
		
		if self.path.startswith('/sessions'):
			self._handle_sessions()
			return

		if self.path.startswith('/api/personas') or self.path.startswith('/api/persona'):
			self._handle_personas()
			return

		if self.path.startswith('/api/stats'):
			self._handle_stats()
			return

		if self.path.startswith('/api/config'):
			self._handle_config_get()
			return

		if self.path.startswith('/api/models'):
			self._handle_models()
			return
		
		self.send_response(404)
		self.end_headers()
	
	def do_POST(self):
		"""Handle POST requests."""
		try:
			self._do_POST_impl()
		except Exception as e:
			self._log_err("ERROR in do_POST: {}".format(e))
			import traceback
			traceback.print_exc(file=sys.stderr)
			try:
				self.send_response(500)
				self.end_headers()
			except:
				pass
	
	def do_OPTIONS(self):
		"""Handle CORS preflight."""
		self.send_response(204)
		self.send_header('Access-Control-Allow-Origin', '*')
		self.send_header('Access-Control-Allow-Methods', 'GET, POST, DELETE, OPTIONS')
		self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization, X-Project-Path, X-Client-Id')
		self.end_headers()
	
	def do_DELETE(self):
		"""Handle DELETE requests."""
		try:
			self._do_DELETE_impl()
		except Exception as e:
			self._log_err("ERROR in do_DELETE: {}".format(e))
			import traceback
			traceback.print_exc(file=sys.stderr)
			try:
				self.send_response(500)
				self.end_headers()
			except:
				pass
	
	def _do_POST_impl(self):
		"""Implementation of POST handling."""
		if not self._check_auth():
			self._send_json(401, {'error': 'Unauthorized'})
			return
		
		content_len = int(self.headers.get('Content-Length', 0))
		body = self.rfile.read(content_len).decode('utf-8') if content_len > 0 else '{}'
		
		try:
			data = json.loads(body)
		except json.JSONDecodeError:
			self._send_json(400, {'error': 'Invalid JSON'})
			return
		
		if self.path == '/chat' or self.path.startswith('/chat'):
			self._handle_chat(data)
		elif self.path.startswith('/api/persona') or self.path.startswith('/api/personas'):
			self._handle_persona_switch(data)
		elif self.path.startswith('/api/config'):
			self._handle_config_set(data)
		elif self.path.startswith('/api/stats'):
			# GET-like via POST fallback
			self._handle_stats()
			return
		elif self.path == '/api/files/write':
			self._handle_file_write(data)
		elif self.path == '/api/files/append':
			self._handle_file_append(data)
		elif self.path == '/api/files/replace':
			self._handle_file_replace(data)
		elif self.path == '/execute':
			self._handle_execute(data)
		elif self.path == '/register':
			self._handle_register(data)
		elif self.path == '/unregister':
			self._handle_unregister(data)
		elif self.path == '/history/clear':
			self._handle_history_clear(data)
		else:
			self._send_json(404, {'error': 'Unknown endpoint'})
	
	def _handle_chat(self, data):
		"""Handle chat requests with SSE streaming."""
		try:
			message = data.get('message', '')
			client_id = data.get('client_id', '')
			if not message:
				self._send_json(400, {'error': 'Missing message'})
				return
			
			# Broadcast chat_started
			if client_id:
				self.ai_server.event_bus.publish({
					"type": "chat_started",
					"client_id": client_id,
					"message": message[:200],
				})
			
			# Bang-commands (!HELP, !STATS, !SET, !MODE, !COMMANDS, etc.)
			# Execute locally and stream captured output instead of calling the LLM.
			if isinstance(message, str) and message.lstrip().startswith('!'):
				self._handle_chat_command(message, client_id)
				return
			# Also support !COMMANDS prefix without "!" when routed via /chat by mistake
			# Stream response
			self._send_sse_stream(message, client_id=client_id)
				
		except Exception as e:
			self._log_err("ERROR in _handle_chat: {}".format(e))
			self._send_json(500, {'error': str(e)})

	def _handle_chat_command(self, message, client_id=""):
		"""Execute a %-command via Handle.You() and stream captured stdout as SSE.

		Mimics the terminal Chat() loop's handling of %-commands: match against
		``handle.cmds.cmds`` registry, invoke the bound ``CMD_*`` handler, capture
		print() output via redirect_stdout, and stream it as token events.
		"""
		self.send_response(200)
		self.send_header('Content-Type', 'text/event-stream')
		self.send_header('Cache-Control', 'no-cache')
		self.send_header('Access-Control-Allow-Origin', '*')
		self.end_headers()

		handle = self.ai_server.handle
		if handle is None:
			try:
				self.wfile.write('data: {}\n\n'.format(json.dumps({'type': 'error', 'message': 'Handle not initialized'})).encode('utf-8'))
				self.wfile.flush()
			except Exception:
				pass
			return

		def sse_write(event):
			try:
				self.wfile.write('data: {}\n\n'.format(json.dumps(event)).encode('utf-8'))
				self.wfile.flush()
			except Exception:
				pass

		# Snapshot keys that should trigger event_bus notifications when changed
		_TRACK_KEYS = ('MODE', 'AI_BACKEND', 'AI_MODEL', 'INSTRUCT_CLASS')
		old_vals = {}
		try:
			for k in _TRACK_KEYS:
				old_vals[k] = handle.Options.get(k)
		except Exception:
			pass

		def _is_known_command(inp):
			"""True when inp matches any registered command regex."""
			try:
				cmds = getattr(getattr(handle, 'cmds', None), 'cmds', None) or {}
				for k in cmds:
					pat = cmds[k].get('regex', '')
					if not pat:
						continue
					try:
						import re as _re
						if _re.search(pat, inp, _re.IGNORECASE | _re.MULTILINE):
							return True
					except Exception:
						continue
			except Exception:
				pass
			return False

		import io, contextlib, sys as _sys2
		def _web_user_input(*a, **kw):
			raise RuntimeError('Interactive input not supported via web — supply arguments inline (e.g. !PH 42, !UH 3 new text, !PROJECT ADD DIR /path)')
		# Patch every loaded module that exposes user_input (HandleChat, Commands*, functions, etc.)
		# so a %‑command that tries to prompt doesn't hang the server thread.
		saved = []
		for _mod in list(_sys2.modules.values()):
			if _mod and hasattr(_mod, 'user_input'):
				try:
					saved.append((_mod, 'user_input', getattr(_mod, 'user_input')))
					setattr(_mod, 'user_input', _web_user_input)
				except Exception:
					pass
		# Belt-and-braces: also patch builtins.input
		import builtins as _builtins
		try:
			saved.append((_builtins, 'input', getattr(_builtins, 'input')))
			_builtins.input = lambda *a, **kw: (_ for _ in ()).throw(RuntimeError('Interactive input not supported via web'))
		except Exception:
			pass

		try:
			with self.ai_server._ai_lock:
				buf = io.StringIO()
				rc = None
				with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
					try:
						rc = handle.You(data=message)
						if rc == 5:
							# StartBuild requested — execute now and capture its echo too
							try:
								handle.StartBuild()
							except Exception as e:
								print('StartBuild error: {}'.format(e))
						elif rc == 6:
							# New session requested via web — do lightweight reset, not a full restart
							try:
								handle.cmds.CMD_NEW_SESSION('')
							except Exception as e:
								print('New session error: {}'.format(e))
						elif rc == 4:
							try:
								handle.cmds.CMD_UPDATE_HANDLE('')
							except Exception as e:
								print('Update handle error: {}'.format(e))
					except RuntimeError as e:
						# interactive-input guard
						print(str(e))
					except SystemExit as e:
						# !QUIT raises sys.exit — don't kill the server
						print('Command requested exit (ignored in web mode): {}'.format(e))
					except Exception as e:
						import traceback as _tb
						print('Command error: {}'.format(e))
						_tb.print_exc(file=buf)

				output = buf.getvalue()
				# Strip ANSI colors for web display
				try:
					import re as _reansi
					output = _reansi.sub(r'\x1b\[[0-9;]*m', '', output)
				except Exception:
					pass
				# Unknown command: no handler matched and nothing printed
				if (not output.strip()) and not _is_known_command(message.strip()):
					short = message.strip().split(None, 1)[0][:40]
					output = "Unknown command '{}' — use !HELP to list commands or !STATS / !SET / !GET for config.".format(short)
				if not output.strip():
					# Known command produced no output (e.g. silent !SET) — acknowledge
					output = "(command completed)"
				# Stream as a single burst — client concatenates token chunks
				sse_write({'type': 'token', 'text': output})
				# Flush pending tool-notice if StartBuild left one
				# Publish change events so the studio tabs auto-refresh
				try:
					for k in _TRACK_KEYS:
						new_v = handle.Options.get(k)
						if old_vals.get(k) != new_v:
							if k == 'MODE':
								self.ai_server.event_bus.publish({'type': 'mode_changed', 'mode': new_v})
							self.ai_server.event_bus.publish({'type': 'config_updated', 'key': k, 'value': new_v})
							if k == 'INSTRUCT_CLASS':
								# Mirror /api/persona switch so the Persona tab refreshes
								try:
									mode = handle.Options.get('MODE', 'build')
									self.ai_server.event_bus.publish({'type': 'persona_switched', 'persona': new_v, 'mode': mode})
								except Exception:
									pass
					# Best-effort: if any option changed, broadcast a stats refresh hint
					if rc == 2 and any(handle.Options.get(k) != old_vals.get(k) for k in _TRACK_KEYS):
						pass
				except Exception:
					pass
				sse_write({'type': 'done'})
				if client_id:
					self.ai_server.event_bus.publish({'type': 'chat_done', 'client_id': client_id})
		except BrokenPipeError:
			pass
		except Exception as e:
			self._log_err("ERROR in _handle_chat_command: {}".format(e))
			try:
				sse_write({'type': 'error', 'message': str(e)})
			except Exception:
				pass
		finally:
			for mod, attr, orig in saved:
				try:
					setattr(mod, attr, orig)
				except Exception:
					pass
	
	def _handle_file_write(self, data):
		"""Handle file write requests."""
		try:
			path = data.get('path', '')
			content = data.get('content', '')
			client_id = data.get('client_id', '')
			if not path:
				self._send_json(400, {'error': 'Missing path'})
				return
			root_override = self.headers.get('X-Project-Path')
			result = self.ai_server.write_file(path, content, root=root_override)
			success = result.get('success', False)

			# Broadcast file_written
			if success and client_id:
				self.ai_server.event_bus.publish({
					"type": "file_written",
					"client_id": client_id,
					"path": path,
					"size": len(content),
				})

			self._send_json(200 if success else 500, result)
		except Exception as e:
			self._log_err("ERROR in _handle_file_write: {}".format(e))
			self._send_json(500, {'error': str(e)})
	
	def _handle_file_append(self, data):
		"""Handle file append requests."""
		try:
			path = data.get('path', '')
			content = data.get('content', '')
			client_id = data.get('client_id', '')
			if not path:
				self._send_json(400, {'error': 'Missing path'})
				return
			root_override = self.headers.get('X-Project-Path')
			result = self.ai_server.append_file(path, content, root=root_override)
			success = result.get('success', False)

			if success and client_id:
				self.ai_server.event_bus.publish({
					"type": "file_appended",
					"client_id": client_id,
					"path": path,
					"size": len(content),
				})

			self._send_json(200 if success else 500, result)
		except Exception as e:
			self._log_err("ERROR in _handle_file_append: {}".format(e))
			self._send_json(500, {'error': str(e)})
	
	def _handle_file_replace(self, data):
		"""Handle line-range replace requests. Accepts both formats:
		  {"path": "...", "from_line": N, "to_line": M, "content": "..."}
		  {"path": "...", "lines": [N, M], "content": "..."}
		"""
		try:
			path = data.get('path', '')
			replacement = data.get('content', '')
			client_id = data.get('client_id', '')
			if not path:
				self._send_json(400, {'error': 'Missing path'})
				return
			# Accept lines array or separate from_line/to_line
			lines = data.get('lines')
			if lines and isinstance(lines, list) and len(lines) >= 2:
				from_line = int(lines[0])
				to_line = int(lines[1])
			else:
				from_line = int(data.get('from_line', 1))
				to_line = int(data.get('to_line', from_line))
			root_override = self.headers.get('X-Project-Path')
			result = self.ai_server.replace_lines(path, from_line, to_line, replacement, root=root_override)
			success = result.get('success', False)
			# Add operation field for editor compatibility
			if 'success' in result:
				result['operation'] = 'replaced' if success else 'failed'

			if success and client_id:
				self.ai_server.event_bus.publish({
					"type": "file_replaced",
					"client_id": client_id,
					"path": path,
					"from_line": from_line,
					"to_line": to_line,
				})

			self._send_json(200 if success else 500, result)
		except Exception as e:
			self._log_err("ERROR in _handle_file_replace: {}".format(e))
			self._send_json(500, {'error': str(e)})
	
	def _handle_history_clear(self, data):
		"""Clear conversation history."""
		try:
			if not data.get("confirmed"):
				return self._send_json(400, {'error': 'Confirmation required (confirmed=true)'})
			if self.ai_server.handle:
				self.ai_server.handle.hHM.msgs = []
			self._send_json(200, {"success": True, "message": "History cleared"})
		except Exception as e:
			self._send_json(500, {'error': str(e)})
	
	def _do_DELETE_impl(self):
		"""Handle DELETE requests."""
		if not self._check_auth():
			self._send_json(401, {'error': 'Unauthorized'})
			return
		
		if self.path.startswith('/api/files/delete'):
			self._handle_file_delete()
		else:
			self.send_response(404)
			self.end_headers()
	
	def _handle_file_delete(self):
		"""Handle file delete requests."""
		try:
			from urllib.parse import urlparse, parse_qs
			parsed = urlparse(self.path)
			params = parse_qs(parsed.query)
			path = params.get('path', [''])[0]
			if not path:
				self._send_json(400, {'error': 'Missing path parameter'})
				return
			root_override = self.headers.get('X-Project-Path')
			result = self.ai_server.delete_file(path, root=root_override)
			self._send_json(200 if result.get('success') else 500, result)
		except Exception as e:
			self._log_err("ERROR in _handle_file_delete: {}".format(e))
			self._send_json(500, {'error': str(e)})
	
	def _handle_execute(self, data):
		"""Handle tool execution requests."""
		try:
			tool_xml = data.get('tool', '')
			client_id = data.get('client_id', '')
			if not tool_xml:
				self._send_json(400, {'error': 'Missing tool XML'})
				return

			# Broadcast tool_started
			if client_id:
				self.ai_server.event_bus.publish({
					"type": "tool_started",
					"client_id": client_id,
					"tool_xml": tool_xml[:500],
				})

			result = self.ai_server.execute_tool(tool_xml)
			success = result.get('success', False)

			# Broadcast tool_completed
			if client_id:
				self.ai_server.event_bus.publish({
					"type": "tool_completed",
					"client_id": client_id,
					"success": success,
				})

			self._send_json(200 if success else 500, result)
		except Exception as e:
			self._log_err("ERROR in _handle_execute: {}".format(e))
			self._send_json(500, {'error': str(e)})
	
	def _send_sse_stream(self, message, client_id=""):
		"""Send SSE streaming response via Handle AI."""
		self.send_response(200)
		self.send_header('Content-Type', 'text/event-stream')
		self.send_header('Cache-Control', 'no-cache')
		self.send_header('Access-Control-Allow-Origin', '*')
		self.end_headers()
		
		handle = self.ai_server.handle
		if handle is None:
			self._send_json(503, {'error': 'Handle not initialized'})
			return
		
		def sse_write(event):
			try:
				self.wfile.write('data: {}\n\n'.format(json.dumps(event)).encode('utf-8'))
				self.wfile.flush()
			except Exception:
				pass

		def broadcast_or_sse(event):
			sse_write(event)
			if client_id:
				# Broadcast to other subscribers (not back to sender via bus)
				self.ai_server.event_bus.publish(event)
		
		try:
			with self.ai_server._ai_lock:
				handle.Response('user', {'content': message})
				handle.AI(opts={'stream_callback': broadcast_or_sse})
			sse_write({'type': 'done'})
			if client_id:
				self.ai_server.event_bus.publish({
					"type": "chat_done",
					"client_id": client_id,
				})
		except BrokenPipeError:
			pass
		except Exception as e:
			self._log_err("ERROR in SSE stream: {}".format(e))
			sse_write({'type': 'error', 'message': str(e)})
	
	def _handle_events(self):
		"""Handle persistent SSE event stream for a client."""
		from urllib.parse import urlparse, parse_qs
		parsed = urlparse(self.path)
		params = parse_qs(parsed.query)
		client_id = params.get('client_id', [''])[0]
		
		if not client_id:
			self._send_json(400, {'error': 'Missing client_id parameter'})
			return
		
		# Send headers
		self.send_response(200)
		self.send_header('Content-Type', 'text/event-stream')
		self.send_header('Cache-Control', 'no-cache')
		self.send_header('Access-Control-Allow-Origin', '*')
		self.end_headers()
		
		def sse_write(event):
			try:
				self.wfile.write('data: {}\n\n'.format(json.dumps(event)).encode('utf-8'))
				self.wfile.flush()
			except Exception:
				pass
		
		# Subscribe to event bus
		q = self.ai_server.event_bus.subscribe(client_id)
		
		# Send recent history first
		history = self.ai_server.event_bus.get_history(limit=20)
		for event in history:
			sse_write(event)
		
		# Keep connection alive, forwarding events
		try:
			while True:
				try:
					event = q.get(timeout=30)
					sse_write(event)
				except Exception:
					# Send keepalive comment
					self.wfile.write(b': keepalive\n\n')
					self.wfile.flush()
		except (BrokenPipeError, ConnectionResetError):
			pass
		finally:
			self.ai_server.event_bus.unsubscribe(client_id, q)

	def _handle_history(self):
		"""Return conversation history."""
		from urllib.parse import urlparse, parse_qs
		parsed = urlparse(self.path)
		params = parse_qs(parsed.query)
		limit = int(params.get('limit', ['100'])[0])
		offset = int(params.get('offset', ['0'])[0])
		result = self.ai_server.get_history(limit=limit)
		total = len(result)
		# Apply offset
		result = result[offset:offset + limit] if offset else result
		self._send_json(200, {"messages": result, "total": total, "limit": limit, "offset": offset})

	def _handle_sessions(self):
		"""Return active sessions info."""
		clients = self.ai_server.get_clients()
		result = {
			"clients": clients,
			"client_count": len(clients),
			"subscriber_count": self.ai_server.event_bus.get_subscriber_count(),
		}
		self._send_json(200, result)

	def _handle_register(self, data):
		"""Register a new client."""
		client_name = data.get('name', '')
		client_type = data.get('type', 'unknown')
		client_id = self.ai_server.register_client(client_name, client_type)
		client_info = self.ai_server._clients.get(client_id, {})
		self._send_json(200, {
			"client_id": client_id,
			"name": client_name or client_id,
			"type": client_type,
			"session_id": client_info.get("session_id", ""),
		})

	def _handle_unregister(self, data):
		"""Unregister a client."""
		client_id = data.get('client_id', '')
		if not client_id:
			self._send_json(400, {'error': 'Missing client_id'})
			return
		self.ai_server.unregister_client(client_id)
		self._send_json(200, {"status": "unregistered"})
	
	def _check_auth(self):
		"""Check Basic auth header."""
		if not self.ai_server.global_auth_enabled:
			return True
		auth = self.headers.get('Authorization', '')
		if not auth:
			return False
		expected = 'Basic {}'.format(base64.b64encode(
			'{}:{}'.format(self.ai_server.global_username,
			               self.ai_server.global_password).encode()
		).decode())
		return auth == expected
	
	def _send_json(self, status_code, data):
		self.send_response(status_code)
		self.send_header('Content-Type', 'application/json; charset=UTF-8')
		self.send_header('Access-Control-Allow-Origin', '*')
		self.end_headers()
		self.wfile.write(json.dumps(data).encode('utf-8'))
	
	def _handle_file_list(self):
		try:
			from urllib.parse import urlparse, parse_qs
			parsed = urlparse(self.path)
			params = parse_qs(parsed.query)
			
			path = params.get('path', [''])[0]
			recursive = params.get('recursive', ['false'])[0].lower() == 'true'
			root_override = self.headers.get('X-Project-Path')
			
			result = self.ai_server.list_files(path, recursive, root=root_override)
			
			if "error" in result:
				self._send_json(404, result)
			else:
				self._send_json(200, result)
				
		except Exception as e:
			self._log_err("ERROR in _handle_file_list: {}".format(e))
			import traceback
			traceback.print_exc(file=sys.stderr)
			self._send_json(500, {"error": str(e)})
	
	def _handle_file_read(self):
		try:
			from urllib.parse import urlparse, parse_qs
			parsed = urlparse(self.path)
			params = parse_qs(parsed.query)
			
			path = params.get('path', [''])[0]
			if not path:
				self._send_json(400, {"error": "Missing path parameter"})
				return
			
			root_override = self.headers.get('X-Project-Path')
			result = self.ai_server.read_file(path, root=root_override)
			
			if not result.get("success"):
				self._send_json(404, result)
			else:
				self._send_json(200, result)
				
		except Exception as e:
			self._log_err("ERROR in _handle_file_read: {}".format(e))
			self._send_json(500, {"error": str(e)})

	def _handle_personas(self):
		"""GET /api/personas and /api/persona — list or current persona."""
		try:
			result = self.ai_server.list_personas()
			self._send_json(200, result)
		except Exception as e:
			self._log_err("ERROR in _handle_personas: {}".format(e))
			self._send_json(500, {"error": str(e)})

	def _handle_persona_switch(self, data):
		"""POST /api/persona — switch persona. Body: {name: str} or {persona: str}."""
		try:
			name = data.get('name') or data.get('persona') or data.get('instruct') or ''
			if not name:
				self._send_json(400, {"error": "Missing persona name (use {name: ...})"})
				return
			result = self.ai_server.switch_persona(name)
			code = 200 if result.get('success') else 404 if 'not found' in result.get('error','').lower() else 500
			self._send_json(code, result)
		except Exception as e:
			self._log_err("ERROR in _handle_persona_switch: {}".format(e))
			self._send_json(500, {"error": str(e)})

	def _handle_stats(self):
		"""GET /api/stats — stats like !STATS."""
		try:
			result = self.ai_server.get_stats()
			self._send_json(200, result)
		except Exception as e:
			self._log_err("ERROR in _handle_stats: {}".format(e))
			self._send_json(500, {"error": str(e)})

	def _handle_config_get(self):
		"""GET /api/config — all Options, optionally ?key=..."""
		try:
			from urllib.parse import urlparse, parse_qs
			parsed = urlparse(self.path)
			params = parse_qs(parsed.query)
			key = params.get('key', [None])[0]
			if key:
				# single key
				val = self.ai_server.handle.Options.get(key) if self.ai_server.handle else None
				if val is None and key not in (self.ai_server.handle.Options if self.ai_server.handle else {}):
					self._send_json(404, {"error": "Unknown key '{}'".format(key)})
					return
				masked = self.ai_server._mask_secret(key, val)
				masked = self.ai_server._serializable(masked)
				if isinstance(masked, dict):
					nv = {}
					for kk, vv in masked.items():
						nv[kk] = self.ai_server._mask_secret(kk, self.ai_server._serializable(vv))
					masked = nv
				self._send_json(200, {"key": key, "value": masked, "raw_type": type(val).__name__ if val is not None else "None"})
				return
			result = self.ai_server.get_config()
			self._send_json(200, result)
		except Exception as e:
			self._log_err("ERROR in _handle_config_get: {}".format(e))
			self._send_json(500, {"error": str(e)})

	def _handle_config_set(self, data):
		"""POST /api/config — {key, value} or {key: value}."""
		try:
			# support {key, value} or {AI_MODEL: "x"} style
			key = data.get('key')
			value = data.get('value')
			if not key:
				# try to infer single-key dict like {"AI_MODEL": "foo"}
				# ignore client_id etc
				candidates = [k for k in data.keys() if k not in ('client_id', 'clientId', 'key', 'value')]
				if len(candidates) == 1:
					key = candidates[0]
					value = data[key]
				else:
					self._send_json(400, {"error": "Missing key (use {key:..., value:...})"})
					return
			result = self.ai_server.set_config(key, value)
			code = 200 if result.get('success') else 400
			self._send_json(code, result)
		except Exception as e:
			self._log_err("ERROR in _handle_config_set: {}".format(e))
			self._send_json(500, {"error": str(e)})

	def _handle_models(self):
		"""GET /api/models — list available models."""
		try:
			if self.ai_server.handle is None:
				self._send_json(500, {"error": "Handle not initialized"})
				return
			backend = self.ai_server.handle._get_backend()
			models = backend.list_models() if hasattr(backend, 'list_models') else []
			used = self.ai_server.handle.Options.get('used_models', [])
			current = self.ai_server.handle.Options.get('AI_MODEL', '')
			self._send_json(200, {"models": models, "used": used, "current": current, "backend": backend.name if hasattr(backend, 'name') else ""})
		except Exception as e:
			self._log_err("ERROR in _handle_models: {}".format(e))
			self._send_json(500, {"error": str(e)})


class HTTPServerWrapper:
	"""Wrapper for serve_forever interface."""
	
	def __init__(self, our_server):
		self.our_server = our_server
		self._thread = None
		self._running = False
		
	def serve_forever(self):
		import threading
		self._running = True
		self._thread = threading.Thread(target=self._run_server, daemon=True)
		self._thread.start()
		import time
		try:
			while self._running:
				time.sleep(0.1)
		except KeyboardInterrupt:
			pass
		
	def _run_server(self):
		try:
			self.our_server.start()
		except Exception as e:
			print("[HTTP] ERROR in server thread: {}".format(e), file=sys.stderr)
			import traceback
			traceback.print_exc(file=sys.stderr)
		finally:
			self._running = False
		
	def shutdown(self):
		self._running = False


class HTTP(ServerProfile):
	"""HTTP Server Profile for AIIA."""
	
	name = "HTTP"
	description = "HTTP SSE server for AIIA editor clients"
	default_port = 9877
	
	@classmethod
	def create_server(cls, host, port, Options):
		server = OurAIServer(host, port, Options)
		return HTTPServerWrapper(server)
	
	def run(self, host, port, Options):
		server = OurAIServer(host, port, Options)
		server.start()
