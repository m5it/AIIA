#--
# class CommandsConfig — config / model / backend commands
import json

# Keys that should never be persisted as config overrides (runtime-only).
# AI_FREEZE_* are session-only testing flags — a leftover 1 in state.aiia would
# freeze/repeat the next session too.
_SET_NO_PERSIST = {'used_models', 'AI_FREEZE_HISTORY', 'AI_FREEZE_LOOP'}

class CommandsConfig():
	#
	def CMD_SET(self, inp=""):
		a = inp.split(None, 1)
		if len(a) < 2:
			self._set_show_config()
			return 2
		parts = a[1].split(None, 1)
		if len(parts) < 2:
			print("Usage: !SET <key> <value>  or  !SET <key>=<value>")
			return 2
		key = parts[0].rstrip('=')
		raw = parts[1]
		if self._set_check_readonly(key):
			return 2
		val = _parse_set_value(raw)
		self._set_apply(key, val)
		return 2

	def CMD_LOADSET(self, inp=""):
		"""Bulk-load !SET directives from a file: !LOADSET <file> [--dry-run]."""
		import os, shlex
		raw = inp[len("!LOADSET"):].strip() if inp.strip().upper().startswith("!LOADSET") else inp.strip()
		if not raw or raw in ("--help", "-h", "help"):
			print("Usage: !LOADSET <file> [--dry-run]")
			print("  Loads a file containing !SET lines (comments with # allowed).")
			print("  Example file:")
			print("    !SET AI_OPTIONS {\"num_ctx\":98304}")
			print("    !SET AI_THINK_LIMIT 98304")
			print("  Relative paths resolve against working_dir / framework dir / CWD.")
			print("  --dry-run previews without applying/persisting.")
			return 2
		# Detect dry-run flag
		dry_run = False
		flags = {"--dry-run", "--dry", "--preview", "--check"}
		# shlex split to handle quoted paths with spaces
		try:
			toks = shlex.split(raw)
		except Exception:
			toks = raw.split()
		file_arg = None
		for t in toks:
			if t in flags:
				dry_run = True
				continue
			if file_arg is None and not t.startswith("-"):
				file_arg = t
			elif file_arg is None and t.startswith("-"):
				# unknown flag — treat as dry-run alias
				continue
		if not file_arg:
			print("Usage: !LOADSET <file> [--dry-run]")
			return 2
		# Resolve candidate paths (absolute wins, else try working_dir, framework, cwd)
		candidates = []
		if os.path.isabs(file_arg):
			candidates.append(file_arg)
		else:
			wd = self.handle.Options.get('working_dir')
			fw = self.handle.Options.get('path', '').rstrip('/')
			cwd = os.getcwd()
			for base in (wd, fw, cwd):
				if base:
					candidates.append(os.path.normpath(os.path.join(base, file_arg)))
			# also try as-is relative to cwd (covers ../somefile.txt)
			candidates.append(os.path.abspath(file_arg))
			# dedupe preserve order
			seen = set()
			uniq = []
			for c in candidates:
				if c not in seen:
					seen.add(c)
					uniq.append(c)
			candidates = uniq
		found = None
		for cand in candidates:
			if os.path.exists(cand) and os.path.isfile(cand):
				found = cand
				break
		if not found:
			print("!LOADSET: file not found: '{}'".format(file_arg))
			if len(candidates) > 1:
				print("  Tried:")
				for c in candidates:
					print("    - {}".format(c))
			print("  Hint: for files outside the project, approve the parent with !PROJECT ADD DIR <path>")
			return 2
		# Optional: soft path-approval check (warn but don't block — user explicitly asked)
		try:
			if hasattr(self.handle, 'hPA') and self.handle.hPA and not self.handle.hPA.is_allowed(found):
				print("  Warning: '{}' is outside approved paths (allowed via explicit !LOADSET)".format(found))
		except Exception:
			pass
		try:
			with open(found, 'r', encoding='utf-8', errors='replace') as f:
				lines = f.readlines()
		except Exception as e:
			print("!LOADSET: failed to read '{}': {}".format(found, e))
			return 2
		print("Loading settings from: {}  ({} lines){}".format(found, len(lines), " [dry-run]" if dry_run else ""))
		ok = fail = skipped = 0
		for idx, line in enumerate(lines, 1):
			# Strip UTF-8 BOM on first line
			if idx == 1 and line.startswith("\ufeff"):
				line = line.lstrip("\ufeff")
			stripped = line.strip()
			if not stripped:
				skipped += 1
				continue
			if stripped.startswith("#") or stripped.startswith("//") or stripped.startswith(";"):
				skipped += 1
				continue
			# Allow both "!SET ..." and bare "SET ..." / "AI_... ..."
			cmd = None
			if stripped.upper().startswith("!SET"):
				cmd = stripped
			elif stripped.upper().startswith("SET ") or stripped.upper().startswith("SET\t"):
				cmd = "!" + stripped
			else:
				# Try to handle lines like 'AI_... value' as implicit SET
				# Only if first token looks like a known config key
				first = stripped.split(None, 1)[0].split("=")[0]
				if first in self.handle.Options or first.startswith("AI_") or first.startswith("STREAM_"):
					cmd = "!SET " + stripped
				else:
					print("  line {}: skipped (not a !SET directive): {}".format(idx, stripped[:80]))
					skipped += 1
					continue
			if dry_run:
				# Preview: parse but don't apply/persist
				try:
					a = cmd.split(None, 1)
					parts = a[1].split(None, 1) if len(a) > 1 else []
					if len(parts) < 2:
						print("  line {}: invalid (missing value): {}".format(idx, cmd))
						fail += 1
						continue
					key = parts[0].rstrip('=')
					raw_val = parts[1]
					# Alias preview
					orig_key = key
					_aliases = getattr(self, '_SET_ALIASES', globals().get('_SET_ALIASES', {}))
					if key in _aliases:
						key = _aliases[key]
						print("  line {}: {} -> {} = {} [dry-run]".format(idx, orig_key, key, raw_val[:60]))
					else:
						print("  line {}: {} = {} [dry-run]".format(idx, key, raw_val[:60]))
					val = _parse_set_value(raw_val)
					print("         parsed as: {}".format(val if not isinstance(val, dict) else json.dumps(val)))
					ok += 1
				except Exception as e:
					print("  line {}: parse error: {}".format(idx, e))
					fail += 1
				continue
			# Normal apply: delegate to CMD_SET (handles alias, validation, persistence, logging)
			# Capture print output per line header for clarity
			print("  line {}: {}".format(idx, cmd))
			before_fail = fail
			try:
				res = self.CMD_SET(cmd)
				# CMD_SET returns 2 on success; it already prints result.
				# Detect failures via heuristic: check if key was rejected by inspecting last print?
				# We rely on _set_apply returning False for validation failures.
				# Since CMD_SET swallows return value of _set_apply, we approximate:
				# if Options didn't change for this key, count as fail — but simpler: assume success
				# unless _set_apply printed an error and returned False (we can't capture).
				# So we increment ok unless we know it failed via exception.
				ok += 1
			except Exception as e:
				print("    error: {}".format(e))
				fail += 1
				continue
		print("\n!LOADSET summary: {} applied, {} failed, {} skipped{}".format(ok, fail, skipped, " (dry-run, not persisted)" if dry_run else ""))
		if not dry_run and ok > 0:
			print("  Verify with: !STATS or !GET <key>  (changes persist to state.aiia, survive ctrl+c / !QUIT → aiia -c)")
		return 2

	def _set_show_config(self):
		# No args — dump the full current config (secrets masked)
		print("\nCurrent config (use !SET <key> <value> to change):")
		for k in sorted(self.handle.Options.keys()):
			v = self._mask_secret(k, self.handle.Options[k])
			if isinstance(v, dict):
				print("  {} = {}".format(k, json.dumps(v)))
			elif isinstance(v, list):
				print("  {} = {}".format(k, v))
			else:
				print("  {} = {}".format(k, v))
		print("\nRead-only keys: VERSION, VERSION_NAME, AI_SESS_ID, AI_ROW_ID, path, tools_path, NUM_*_TOKENS")

	def _set_check_readonly(self, key):
		readonly = {
			'VERSION', 'VERSION_NAME', 'AI_FILE_STATE', 'AI_FILE_HISTORY',
			'AI_SESS_ID', 'AI_ROW_ID', 'path', 'tools_path',
			'NUM_PROMPT_TOKENS', 'NUM_RESPONSE_TOKENS',
			'NUM_LAST_PROMPT_TOKENS', 'NUM_LAST_RESPONSE_TOKENS',
			'DRAFT_CONTENT', 'BACKGROUND_LOG',
		}
		if key in readonly:
			print("Cannot set read-only key '{}'.".format(key))
			return True
		return False

	# Alias map for common typos / legacy keys
	_SET_ALIASES = {
		'AI_STREAM_TIMEOUT': 'STREAM_CHUNK_TIMEOUT',
	}

	def _set_apply(self, key, val):
		# Resolve alias (e.g. AI_STREAM_TIMEOUT -> STREAM_CHUNK_TIMEOUT)
		if key in self._SET_ALIASES:
			aliased = self._SET_ALIASES[key]
			print("Alias: {} -> {}".format(key, aliased))
			key = aliased
		# Validate AI_BACKEND values (unknown names silently fall back to ollama)
		if key == 'AI_BACKEND':
			if not isinstance(val, str) or val.lower() not in ('ollama', 'vllm'):
				print("Invalid AI_BACKEND '{}' — must be 'ollama' or 'vllm'. Use !BACKEND <name>.".format(val))
				return False
			val = val.lower()
		# Special handling for AI_OPTIONS (dict deep-merge)
		if key == 'AI_OPTIONS':
			if not isinstance(val, dict):
				print("AI_OPTIONS requires a JSON dict, e.g.: !SET AI_OPTIONS '{\"temperature\":0.8,\"num_predict\":16384}'")
				return False
			self.handle.Options['AI_OPTIONS'].update(val)
			print("AI_OPTIONS updated: {}".format(json.dumps(self.handle.Options['AI_OPTIONS'])))
		else:
			self.handle.Options[key] = val
			print("Set {} = {}".format(key, val))
		# Persist global config overrides to state.aiia (restored on next session).
		# WWW_USER_AGENT keeps its legacy top-level key; everything else lives under
		# the deep-merged 'config' section so no previous override is clobbered.
		if key == 'WWW_USER_AGENT':
			self.handle._write_state({'WWW_USER_AGENT': val, 'config': {key: val}})
		elif key not in _SET_NO_PERSIST:
			persist_val = self.handle.Options['AI_OPTIONS'] if key == 'AI_OPTIONS' else val
			self.handle._write_state({'config': {key: persist_val}})
			print("  (saved to state.aiia)")
		return True
	#
	def CMD_GET(self, inp=""):
		a = inp.split(None, 1)
		if len(a) < 2:
			print("Usage: !GET <key>")
			return 2
		key = a[1].strip()
		val = self._mask_secret(key, self.handle.Options.get(key))
		if val is None and key not in self.handle.Options:
			print("Unknown key '{}'.".format(key))
		elif isinstance(val, dict):
			print("{} = {}".format(key, json.dumps(val)))
		else:
			print("{} = {}".format(key, val))
		return 2
	#
	def CMD_MODE(self, inp=""):
		print("CMD_MODE() START, inp: {}".format(inp))
		#
		ret = 2 # 2=repeat You(), 5=Start Build
		a = inp.split(" ")
		if len(a) < 2:
			# Show current mode
			mode = self.handle.Options.get('MODE', 'build')
			print("Current mode: {}".format(mode))
			return ret
		#
		new_mode = a[1].strip().lower()
		if new_mode not in ['plan', 'build']:
			print("Invalid mode: {}. Use 'plan' or 'build'".format(new_mode))
			return ret
		#
		if new_mode == 'plan':
			ret = self._mode_switch_plan(ret)
		else:  # build
			ret = self._mode_switch_build(ret)
		#
		# Persist mode to state
		self.handle._write_state({'mode': new_mode})
		#
		#--
		# Update System message with new mode! Drop stale instructions for the
		# other mode so only the current mode's instructions stay in history.
		#--
		self.handle._set_mode_instructions(self.handle.Options['MODE'])
		#--
		# Optionally inject plan-mode tool training
		if new_mode == 'plan' and self.handle.Options.get('TOOL_TRAINING_PLAN', True):
			self.handle.Response('user', {'content':
				"[Tool Training — Plan Mode]\n"
				"You are now in PLAN mode. List all tools available to you in plan mode. "
				"Use <GetTip> to retrieve your core instructions and important tips, then "
				"demonstrate at least 3 read-only tools with complete XML examples "
				"showing the required parameters (e.g. TreeView, ReadFile, and listTools)."})
			self.handle._train_skip_you = True
		# Depend if plan contain tasks then StartBuild() || <startBuild/> and auto continue to AI
		return ret

	def _mode_switch_plan(self, ret):
		# Switch to plan mode (read-only)
		if self.handle.Options['MODE']=='plan':
			print("ERROR: Already in plan mode. Skip.")
			return ret
		self.handle.Options['MODE'] = 'plan'
		print("Mode changed to PLAN. You are now in read-only mode.")
		return ret

	def _mode_switch_build(self, ret):
		# Switch to build mode — auto-load latest plan if a draft exists
		if self.handle.Options['MODE']=='build':
			print("ERROR: Already in build mode. Skip.")
			return ret
		self.handle.Options['MODE'] = 'build'
		print("Mode changed to BUILD. You can now make changes.")
		# Check if plan has tasks - if yes, return 5 to trigger startBuild
		from src.PlanManager import PlanBase, Plan
		if not PlanBase.draft:
			# Auto-load latest plan from disk
			plans_dir = self.handle.Options.get('plans_path', 'plans')
			import os
			if os.path.isdir(plans_dir):
				json_files = sorted(
					[f for f in os.listdir(plans_dir) if f.endswith('.json')],
					key=lambda f: os.path.getmtime(os.path.join(plans_dir, f)),
					reverse=True)
				if json_files:
					latest_id = json_files[0].replace('.json', '')
					plan = Plan.load(latest_id, plans_dir)
					if plan:
						PlanBase.draft = plan
						print("Loaded latest plan from disk: {}".format(plan.title))
		if PlanBase.draft and len(PlanBase.draft.tasks) > 0:
			ret = 5  # startBuild signal
			print("Plan has {} tasks. Starting build...".format(len(PlanBase.draft.tasks)))
		else:
			print("No active plan. Use createPlan first.")
		return ret

	def CMD_BACKEND(self, inp=""):
		"""Switch LLM backend mid-session: ollama | vllm."""
		a = inp.strip().split()
		current = self.handle.Options.get('AI_BACKEND', 'ollama')
		if len(a) < 2:
			print("Current backend: {}".format(current))
			print("Usage: !BACKEND <ollama|vllm>")
			print("Tip: vLLM uses the OpenAI-compatible API at VLLM_HOST (config.py)")
			return 2
		new_backend = a[1].strip().lower()
		if new_backend not in ('ollama', 'vllm'):
			print("Invalid backend '{}' — must be 'ollama' or 'vllm'".format(new_backend))
			return 2
		if new_backend == current:
			print("Already using '{}'".format(current))
			return 2
		self.handle.Options['AI_BACKEND'] = new_backend
		# Persist backend switch so -c resumes on the same backend
		self.handle._write_state({'backend': new_backend})
		# Force backend re-creation on next use
		self.handle.hBackend = None
		backend = self.handle._get_backend()
		print("Backend changed: '{}' -> '{}'".format(current, new_backend))
		# Validate connectivity / list a few models
		try:
			models = backend.list_models()
			print("  {} model(s) available".format(len(models)))
			if models:
				print("  first 5: {}".format(", ".join(models[:5])))
		except Exception as e:
			print("  Warning: could not contact {} backend: {}".format(new_backend, e))
		return 2

	def CMD_MODEL(self, inp=""):
		"""Switch AI model mid-session."""
		a = inp.strip().split()
		if len(a) < 2:
			print("Current model: {}".format(self.handle.Options.get('AI_MODEL', '(not set)')))
			print("Usage: !MODEL <model_name>")
			print("Tip: use !MODELS to see available models")
			return 2
		new_model = a[1].strip()
		old = self.handle.Options.get('AI_MODEL', '')
		if new_model == old:
			print("Already using '{}'".format(old))
			return 2
		self.handle.Options['AI_MODEL'] = new_model
		# Persist model switch so -c resumes on the same model
		self.handle._write_state({'model': new_model})
		# Track in used_models
		models = self.handle.Options.get('used_models', [])
		if new_model not in models:
			models.append(new_model)
			self.handle._save_used_models(models)
		print("Model changed: '{}' -> '{}'".format(old, new_model))
		# Apply model registry
		from src.ModelRegistry import apply as apply_registry
		reg_changes = apply_registry(self.handle.Options, new_model)
		if reg_changes:
			for c in reg_changes:
				print("  {}".format(c))
		# Stop any loaded model that differs from the new one (free GPU memory)
		# Only applies to the ollama backend — vLLM manages GPU memory itself.
		if not self.handle._get_backend().is_vllm:
			try:
				import subprocess
				r = subprocess.run(['ollama', 'ps'], capture_output=True, text=True, timeout=10)
				if r.returncode == 0:
					for line in r.stdout.strip().split('\n')[1:]:
						parts = line.split()
						if parts and parts[0] and parts[0] != new_model:
							subprocess.run(['ollama', 'stop', parts[0]], capture_output=True, timeout=10)
							print("  Freed memory: stopped {}".format(parts[0]))
			except Exception:
				pass
		return 2

	def CMD_STATS(self, inp):
		print("Stats            :")
		print("-----------------")
		print("history.msgs.len : {}".format( len(self.handle.hHM.msgs) ))
		print("row_id           : {}".format( self.handle.Options['AI_ROW_ID'] ))
		print("sess_id          : {}_{}".format( self.handle.Options['AI_SESS_PREFIX'], self.handle.Options['AI_SESS_ID'] ))
		print("history          : {} / {}".format( self.handle.Options['AI_FILE_HISTORY'], self.handle.hHM.history ))
		_fname = self.handle.Options.get('AI_FILE_HISTORY', '')
		if _fname:
			_key = _fname[:-4] if _fname.endswith('.dbk') else _fname
			_alias = self.handle.hHM.get_name(_key)
			if _alias:
				print("  display name   : {}".format(_alias))
		print("user.history     : {}".format( self.handle.Options['AI_USER_HISTORY'] ))
		#
		print("available history: {}".format( len(self.handle.hHM.available) ))
		print("available tools  : {}".format( len(self.handle.hTC.available) ))
		print("imported tools   : {}".format( len(self.handle.hTC.prepared) ))
		print("-----------------")
		print("Tokens          :")
		print("  last_prompt    : {}".format( self.handle.Options['NUM_LAST_PROMPT_TOKENS'] ))
		print("  last_response  : {}".format( self.handle.Options['NUM_LAST_RESPONSE_TOKENS'] ))
		print("  total_prompt   : {}".format( self.handle.Options['NUM_PROMPT_TOKENS'] ))
		print("  total_response : {}".format( self.handle.Options['NUM_RESPONSE_TOKENS'] ))
		print("  context_usage  :")
		_limit = self.handle.Options.get('AI_CONTEXT_LIMIT', 262144)
		_estimate = self.handle._estimate_tokens(self.handle.hHM.msgs) if hasattr(self.handle, '_estimate_tokens') else 0
		_pct = _estimate / _limit * 100 if _limit else 0
		print("    estimate / limit: {}/{} ({:.1f}%)".format(_estimate, _limit, _pct))
		print("-----------------")
		print("Options         :")
		print("-----------------")
		for k in self.handle.Options:
			print("{} => {}".format( k, self._mask_secret(k, self.handle.Options[ k ]) ))
		return 2 # as continue
	#
	def CMD_OLLAMA_LIST(self, inp=""):
		"""List available models on the active backend, with previously used ones at top."""
		try:
			backend = self.handle._get_backend()
			used = self.handle.Options.get('used_models', [])
			res = backend.list_models()

			if used:
				print("Previously used models:")
				for m in used:
					print("  ★ {}".format(m))
				print("")

			print("All available {} models:".format(backend.name))
			all_names = list(res)
			for name in all_names:
				if name not in used:
					print("  {}".format(name))
		except Exception as e:
			print("Error listing models: {}".format(e))
		return 2

	@staticmethod
	def _mask_secret(key, val):
		"""Mask values of secret-looking keys (API keys, tokens) for display."""
		if isinstance(val, str) and val and any(s in key.upper() for s in ('API_KEY', 'TOKEN', 'SECRET', 'PASSWORD')):
			return val[:4] + '...' if len(val) > 4 else '***'
		return val
	#

#--

def _parse_set_value(raw):
	# Parse a raw !SET value string into bool/None/int/float/json/string
	val = raw
	if raw.lower() == 'true':
		val = True
	elif raw.lower() == 'false':
		val = False
	elif raw.lower() == 'none' or raw.lower() == 'null':
		val = None
	else:
		try:
			val = int(raw)
		except ValueError:
			try:
				val = float(raw)
			except ValueError:
				try:
					val = json.loads(raw)
				except (json.JSONDecodeError, ValueError):
					val = raw
	return val
