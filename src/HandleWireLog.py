import os, json, time, datetime
#
class HandleWireLog():
	#
	def _wire_enabled(self):
		"""True when WIRE_LOG is enabled."""
		return bool(self.Options.get('WIRE_LOG', False))
	#
	def _wire_path(self):
		"""Resolve the wire log file path."""
		custom = self.Options.get('WIRE_LOG_PATH')
		if custom:
			# Expand user and make relative paths relative to working_dir
			p = os.path.expanduser(custom)
			if not os.path.isabs(p):
				wd = self.Options.get('working_dir') or self.Options.get('path', '').rstrip('/')
				if wd:
					p = os.path.join(wd, p)
			return p
		# Auto path: workout/ai_wire_<sess_id>.log in project, else ~/.config/aiia/wire.log
		sid = self.Options.get('AI_SESS_ID', '?')
		prefix = self.Options.get('AI_SESS_PREFIX', 'aiia')
		wd = self.Options.get('working_dir')
		fw = self.Options.get('path', '').rstrip('/')
		if wd and wd != fw:
			return os.path.join(wd, 'workout', 'ai_wire_{}_{}.log'.format(prefix, sid))
		return os.path.expanduser('~/.config/aiia/wire.log')
	#
	def _wire_truncate(self, text, cap=None):
		"""Truncate text to cap chars for wire log (keeps head + tail)."""
		if cap is None:
			cap = self.Options.get('WIRE_LOG_TRUNCATE', 8000)
		if not cap or not isinstance(text, str):
			return text
		if len(text) <= cap:
			return text
		half = cap // 2
		return text[:half] + '\n... [truncated {} chars] ...\n'.format(len(text) - cap) + text[-half:]
	#
	def _wire_write(self, entry):
		"""Append an entry to the wire log file (with timestamp header)."""
		if not self._wire_enabled():
			return
		path = self._wire_path()
		try:
			dirn = os.path.dirname(path)
			if dirn and not os.path.exists(dirn):
				os.makedirs(dirn, exist_ok=True)
			ts = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
			with open(path, 'a', encoding='utf-8') as f:
				f.write(entry.rstrip() + '\n')
				f.flush()
		except Exception:
			pass
	#
	def _wire_log_request(self, chat_params):
		"""Log the outgoing LLM request (model, msg count, full messages)."""
		if not self._wire_enabled():
			return
		model = chat_params.get('model', '?')
		msgs = chat_params.get('messages', [])
		opts = chat_params.get('options', {})
		think = chat_params.get('think', False)
		ts = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
		# Build compact message summary + full dump
		lines = []
		lines.append('=' * 72)
		lines.append('[WIRE REQ {}] model={} msgs={} think={} opts={}'.format(ts, model, len(msgs), think, json.dumps(opts) if opts else '{}'))
		for i, m in enumerate(msgs):
			role = m.get('role', '?')
			content = m.get('content', '') or ''
			# Show thinking if present (assistant thinking)
			thinking = m.get('thinking', '')
			name = m.get('name', '')
			tag = ' ({})'.format(name) if name else ''
			preview = self._wire_truncate(content)
			lines.append('  [{:>2}] {} {}{}: {} chars'.format(i, role, tag, '', len(content)))
			# Full content (truncated) for wire log
			if content:
				lines.append('       content: {}'.format(json.dumps(preview, ensure_ascii=False)[:5000]))
			if thinking:
				lines.append('       thinking: {}'.format(json.dumps(self._wire_truncate(thinking), ensure_ascii=False)[:2000]))
		lines.append('-' * 72)
		# Also log raw messages JSON (truncated) for exact debugging
		try:
			raw = json.dumps(msgs, ensure_ascii=False)
			raw = self._wire_truncate(raw, 50000)
			lines.append('[RAW messages json] {}'.format(raw[:50000]))
		except Exception:
			pass
		entry = '\n'.join(lines)
		self._wire_write(entry)
		self.bg_log('WIRE REQ model={} msgs={} -> {}'.format(model, len(msgs), self._wire_path()), 'INFO')
	#
	def _wire_log_response(self, result, res=None):
		"""Log the incoming LLM response (content, thinking, tokens, tool invocations)."""
		if not self._wire_enabled():
			return
		ts = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
		lines = []
		lines.append('[WIRE RES {}]'.format(ts))
		if result is None:
			lines.append('  result=None (exception or context_cleared)')
		else:
			content = result.get('response', '') or result.get('content', '') or ''
			thinking = result.get('thinking', '') or ''
			inv = result.get('invocations', [])
			err = result.get('stream_error', '') or result.get('error', '') or ''
			prompt_tokens = result.get('prompt_tokens', 0) or (res.get('prompt_tokens', 0) if isinstance(res, dict) else 0)
			response_tokens = result.get('response_tokens', 0) or (res.get('response_tokens', 0) if isinstance(res, dict) else 0)
			lines.append('  content: {} chars'.format(len(content)))
			if content:
				lines.append('  content: {}'.format(json.dumps(self._wire_truncate(content), ensure_ascii=False)[:8000]))
			if thinking:
				lines.append('  thinking: {} chars'.format(len(thinking)))
				lines.append('  thinking: {}'.format(json.dumps(self._wire_truncate(thinking), ensure_ascii=False)[:8000]))
			if inv:
				lines.append('  invocations: {} ({})'.format(len(inv), ', '.join(i.get('name','?') for i in inv)))
				for i in inv:
					lines.append('    - {} params={}'.format(i.get('name','?'), json.dumps(i.get('parameters',{}), ensure_ascii=False)[:2000]))
			if err:
				lines.append('  stream_error: {}'.format(err))
			if result.get('plan_blocked'):
				lines.append('  plan_blocked: {}'.format(result.get('plan_blocked')))
			if result.get('plan_done'):
				lines.append('  plan_done: {}'.format(result.get('plan_done')))
			if prompt_tokens or response_tokens:
				lines.append('  tokens: {} prompt + {} response'.format(prompt_tokens, response_tokens))
		lines.append('=' * 72)
		entry = '\n'.join(lines)
		self._wire_write(entry)
		self.bg_log('WIRE RES -> {}'.format(self._wire_path()), 'INFO')
	#
	def _wire_log_stream_error(self, error_str, chunk_count=0, response_chars=0):
		"""Log a stream-level error (e.g. no user query, EOF, timeout)."""
		if not self._wire_enabled():
			return
		ts = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
		entry = '[WIRE ERR {}] {} (chunks={}, chars={})'.format(ts, error_str, chunk_count, response_chars)
		self._wire_write(entry)
		self.bg_log('WIRE ERR: {}'.format(error_str), 'WARN')
