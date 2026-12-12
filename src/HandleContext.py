import json, os, time
from datetime import date
from src.functions import fwrite
from src.PlanSaver import PlanSaver
#
class HandleContext():

	#

	def _estimate_tokens(self, msgs):
		"""Rough token estimate: ~4 chars per token on average.
		Image refs are counted as a small fixed cost (actual bytes only
		resolved transiently for the API call, not stored in history)."""
		total = 0
		for m in msgs:
			content = m.get('content', '')
			thinking = m.get('thinking', '')
			total += len(content) // 4
			total += len(thinking) // 4
			total += 8  # overhead per message (role label, newlines)
			# Lightweight image refs: count as small fixed overhead
			refs = m.get('image_refs', [])
			if refs:
				total += 50 * len(refs)  # ~50 "tokens" per image ref
			# Direct base64 images (legacy/fallback — shouldn't appear in stored history)
			for img_b64 in m.get('images', []):
				total += len(img_b64) // 3
		return total

	#

	def _rewrite_history(self, msgs):
		"""Rewrite the on-disk history files to match in-memory state."""
		main_path = "{}/{}".format("{}/history".format(self.Options.get('path', '')), self.Options['AI_FILE_HISTORY'])
		try:
			os.remove(main_path)
		except Exception:
			pass
		for m in msgs:
			fwrite(main_path, "{}\n".format(json.dumps(m)), False)

		framework_dir = self.Options.get('path', '').rstrip('/')
		proj_dir = self.Options.get('working_dir')
		if proj_dir and proj_dir != framework_dir:
			proj_history = os.path.join(proj_dir, 'HISTORY.md')
			PlanSaver.rebuild_history(proj_history, msgs)

	#

	def _archive_history(self, suffix):
		"""Copy current .dbk to an archive file before destructive operations.
		Archive is saved as {prefix}_{sid}.{suffix}.{timestamp}.dbk in the history dir.
		Returns the archive filename (or None if nothing was archived)."""
		main_path = "{}/{}".format("{}/history".format(self.Options.get('path', '')), self.Options['AI_FILE_HISTORY'])
		if not os.path.exists(main_path):
			return None
		try:
			with open(main_path) as f:
				lines = f.readlines()
			# Only archive if there's more than just a few messages
			if len(lines) <= 3:
				return None
		except Exception:
			return None

		ts = int(time.time())
		_prefix = self.Options.get('AI_SESS_PREFIX', '')
		sid = self.Options['AI_SESS_ID']
		archive_name = "{}_{}.{}.{}.dbk".format(_prefix, sid, suffix, ts)
		archive_path = "{}/{}".format("{}/history".format(self.Options.get('path', '')), archive_name)
		try:
			fwrite(archive_path, "".join(lines), True)
			self.hLG.echo("Archived history to {}".format(archive_name),
				{'color': True, 'colorValue': 'cyan'})
			return archive_name
		except Exception as e:
			self.hLG.echo("Failed to archive history: {}".format(e),
				{'color': True, 'colorValue': 'red'})
			return None

	#

	def _pb_anchor_indices(self, msgs):
		"""Return the indices of task-instruction anchors in history order:
		the first user message, then every injected plan/build instruction
		(planDone → 'Plan is ready!...' system msg, startBuild/mode-switch
		system msg, and each '<nextTask>' user msg). Anchors are detected by
		content marker so they survive pruning (indices shift) and restarts."""
		anchors = []
		for idx, m in enumerate(msgs):
			if not isinstance(m, dict):
				continue
			role = m.get('role')
			content = m.get('content', '')
			if role == 'user' and not anchors:
				anchors.append(idx)
			elif role == 'system' and content.startswith('Plan is ready! Starting first task.'):
				anchors.append(idx)
			elif role == 'system' and content.startswith('Mode changed to BUILD.'):
				anchors.append(idx)
			elif role == 'user' and content.startswith('<nextTask>\n\n'):
				anchors.append(idx)
		return anchors

	#

	def _is_nexttask_msg(self, m):
		"""True for a '<nextTask>' instruction user message (a task anchor)."""
		return (m.get('role') == 'user'
				and (m.get('content', '') or '').startswith('<nextTask>\n\n'))

	def _pb_log(self, msg, level="INFO"):
		"""Log an autoclean line to background.log if available."""
		cb = getattr(self, 'bg_log', None)
		if cb:
			try:
				cb(msg, level)
			except Exception:
				pass

	def _pb_autoclean(self):
		"""AI_PLANBUILD_AUTOCLEAN: prune finished plan/build task work from the
		model context. Cleaning is ONLY triggered by a '<nextTask>' transition
		(the just-completed task's block is dropped); planDone/startBuild never
		trigger it. On the FIRST nextTask the planning phase (plan-creation
		rows before 'Mode changed to BUILD.', including the first user message)
		is pruned as well. System messages are always kept. Only HISTORY.md is
		rewritten — the raw session .dbk in root/history/ keeps all rows, and
		'-c' continue restores the cleaned view. Returns True if a clean was
		performed."""
		msgs = getattr(self.hHM, 'msgs', None)
		if not msgs:
			self._pb_log("AUTOCLEAN: skip — no msgs")
			return False
		anchors = self._pb_anchor_indices(msgs)
		if len(anchors) < 2:
			self._pb_log("AUTOCLEAN: skip — fewer than 2 anchors ({})".format(len(anchors)))
			return False
		# Gate: the latest anchor must be a nextTask user message — the model
		# just completed a task, so its work block is the one to drop.
		last = msgs[anchors[-1]]
		if not self._is_nexttask_msg(last):
			self._pb_log("AUTOCLEAN: skip — latest anchor is not a nextTask")
			return False
		current = anchors[-1]
		previous = anchors[-2]
		next_anchor_count = sum(1 for i in anchors if self._is_nexttask_msg(msgs[i]))
		first_nexttask = (next_anchor_count == 1)
		# Locate the 'Mode changed to BUILD' anchor (marks the end of the
		# planning phase) — only needed for the first-nextTask plan cleanup.
		build_idx = None
		if first_nexttask:
			for idx in anchors:
				m = msgs[idx]
				if m.get('role') == 'system' and (m.get('content', '') or '').startswith('Mode changed to BUILD.'):
					build_idx = idx
					break
		remove = set()
		# Just-completed task block: non-system messages strictly between the
		# previous task anchor and the current nextTask anchor.
		for idx in range(previous + 1, current):
			if msgs[idx].get('role') != 'system':
				remove.add(idx)
		# First nextTask: also prune the planning phase (non-system rows before
		# the 'Mode changed to BUILD.' anchor, including the first user message).
		if build_idx is not None:
			for idx in range(0, build_idx):
				if msgs[idx].get('role') != 'system':
					remove.add(idx)
		if not remove:
			self._pb_log("AUTOCLEAN: fired on nextTask but nothing to remove (anchor {})".format(current))
			return False
		roles_removed = {}
		for i in sorted(remove):
			r = msgs[i].get('role', '?')
			roles_removed[r] = roles_removed.get(r, 0) + 1
		new_msgs = [m for i, m in enumerate(msgs) if i not in remove]
		# AI_PLANBUILD_AUTOCLEAN: drop the obsolete "Plan is ready!" anchor
		# when the build-switch anchor exists. The build-switch anchor stays in
		# its original position (start of the build phase) so it never becomes
		# a stale instruction placed after the current task work.
		plan_ready_idx = None
		build_switch_idx = None
		for idx, m in enumerate(new_msgs):
			if not isinstance(m, dict) or m.get('role') != 'system':
				continue
			c = (m.get('content') or '')
			if c.startswith('Plan is ready! Starting first task.'):
				plan_ready_idx = idx
			elif c.startswith('Mode changed to BUILD.'):
				build_switch_idx = idx
		# In build mode, the plan-ready anchor is superseded by the build
		# switch anchor. If both exist, remove the plan-ready one.
		if plan_ready_idx is not None and build_switch_idx is not None:
			new_msgs.pop(plan_ready_idx)
		self.hHM.msgs = new_msgs
		framework_dir = self.Options.get('path', '').rstrip('/')
		proj_dir = self.Options.get('working_dir')
		if proj_dir and proj_dir != framework_dir:
			proj_history = os.path.join(proj_dir, 'HISTORY.md')
			PlanSaver.rebuild_history(proj_history, new_msgs)
		sync = getattr(self, '_sync_row_id_and_tokens', None)
		if sync:
			sync()
		self._pb_log("AUTOCLEAN: pruned {} msg(s) ({}): prev_anchor={}, next_anchor={}, first_nextTask={}, msgs {}→{}".format(
			len(remove), roles_removed, previous, current, first_nexttask, len(msgs), len(new_msgs)))
		self.hLG.echo("Plan/build autoclean: removed {} message(s) for completed task".format(len(remove)),
			{'color': True, 'colorValue': 'cyan', 'debugOnly': False})
		return True

	#

	def _summarize_context(self, msgs, limit, threshold):
		"""Summarize older messages, keeping last 5 exchanges + all system prompts.
		Returns True if summarization was performed."""
		# Strip malformed entries and pick the older messages to summarize
		msgs, idx = self._collect_drop_indices(msgs)
		if not idx:
			return False
		prompt = self._build_summary_prompt(msgs, idx)
		summary = self._request_summary(prompt)
		if summary is None:
			return False
		keep = set(range(len(msgs))) - set(idx)
		new_msgs = self._insert_summary(msgs, keep, summary)
		return self._finalize_summarize(new_msgs, idx, summary)

	#

	def _collect_drop_indices(self, msgs):
		"""Strip malformed entries (no `role` key) that slipped into history.
		Collect indices of the older messages to drop.

		Default behavior (SUMMARIZE_LEAVE=0): keep the last 5 exchanges +
		all system prompts.

		When SUMMARIZE_LEAVE=N > 0: keep exactly the last N rows of history
		regardless of role, and summarize everything before them.

		Pinned rows (important:true via !IM) and problem-flagged rows
		(problem:true via !PM) are never dropped — they survive summarize even
		when outside the keep window.

		Returns (msgs, idx) where idx is the sorted list of indices to summarize away."""
		msgs = [m for m in msgs if isinstance(m, dict) and m.get('role')]
		leave = int(getattr(self, 'Options', {}).get('SUMMARIZE_LEAVE', 0))
		keep = set()
		if leave > 0:
			for i in range(max(0, len(msgs) - leave), len(msgs)):
				keep.add(i)
		else:
			exchange_count = 0
			for i in range(len(msgs) - 1, -1, -1):
				role = msgs[i]['role']
				if role == 'system':
					keep.add(i)
				elif exchange_count < 5 and role in ('user', 'assistant'):
					keep.add(i)
					if role == 'user':
						exchange_count += 1
		# Never drop pinned/important rows and problem-flagged rows
		for i, m in enumerate(msgs):
			if m.get('important') or m.get('problem'):
				keep.add(i)
		# System prompt always stays at index 0 — never drop the first system
		# message so summarize appends to it instead of recreating it.
		for i, m in enumerate(msgs):
			if m.get('role') == 'system':
				keep.add(i)
				break
		idx = sorted(i for i in range(len(msgs)) if i not in keep)
		return msgs, idx

	#

	def _build_summary_prompt(self, msgs, idx):
		"""Build the summarization prompt from the older messages."""
		build = []
		for i in idx:
			role = msgs[i]['role']
			content = msgs[i].get('content', '')
			build.append("[{}]: {}".format(role, content[:600]))
		to_summarize = "\n\n".join(build)
		return (
			"Summarize the key facts, decisions, file states, and progress "
			"from this conversation concisely. Focus on:\n"
			"- What has been built or changed\n"
			"- What decisions were made\n"
			"- Current state of files and code\n"
			"- What remains to be done\n\n"
			"Keep the summary under 500 words.\n\n"
			"---\n" + to_summarize
		)

	#

	def _request_summary(self, prompt):
		"""Ask the backend to summarize. Returns the summary string, or None
		on failure."""
		try:
			res = self._get_backend().chat(
				model=self.Options['AI_MODEL'],
				messages=[{'role': 'user', 'content': prompt}],
				options={'num_predict': 1024},
				stream=False,
				think=False,
			)
			summary = res.message.content.strip()
			if len(summary) > 3000:
				summary = summary[:3000] + "…"
			return summary
		except Exception as e:
			self.hLG.echo("Context summarization failed: {}".format(e),
				{'color': True, 'colorValue': 'red'})
			return None

	#

	def _insert_summary(self, msgs, keep, summary):
		"""Rebuild history: append the summary to the first system prompt.

		The first system message (standing mode/persona instructions) always
		stays at index 0 and is never duplicated. ``summary`` is appended as
		``\\n\\n[Context summary: ...]``. On the next summarize the previous
		appendix is replaced (merged with the new summary via the cap, newest
		kept, legacy standalone ``[Context summary:]`` rows collapsed) so the
		system prompt stays single and the summary stays fresh.

		Transient state updates (``Mode changed to BUILD.``,
		``Plan is ready! Starting first task.``) are folded into the summary
		so the current mode/task is not lost, but they are not kept as
		separate system messages that would duplicate or contradict the prompt."""
		from src.HandleChat import _merge_summary_content, _split_system_summary, _standalone_summary_inner
		new_msgs = [msgs[i] for i in sorted(keep)]
		cap = self.Options.get('CONTEXT_SUMMARY_CAP', 5000)

		TRANSIENT_PREFIXES = (
			'Mode changed to',
			'Plan is ready! Starting first task.',
		)

		# Find first system message — the standing prompt to receive the appendix.
		first_sys_idx = None
		for i, m in enumerate(new_msgs):
			if isinstance(m, dict) and m.get('role') == 'system':
				first_sys_idx = i
				break

		# Collect existing summary texts (embedded appendix + legacy standalone rows)
		# and the latest transient state.
		chunks = []
		transient_state = []
		if first_sys_idx is not None:
			c = new_msgs[first_sys_idx].get('content', '') or ''
			_, inner, _ = _split_system_summary(c)
			if inner is not None:
				chunks.append(inner)
		for m in new_msgs:
			if isinstance(m, dict) and m.get('role') == 'system':
				c = m.get('content', '') or ''
				# Standalone summary rows (legacy): only those that start with marker.
				# Embedded appendix rows do NOT start with marker (they have persona prefix)
				# so they are not double-counted here.
				standalone_inner = _standalone_summary_inner(c)
				if standalone_inner is not None:
					chunks.append(standalone_inner)
				elif any(c.startswith(p) for p in TRANSIENT_PREFIXES):
					transient_state.append(c)
		chunks.append(summary)
		if transient_state:
			chunks.append(transient_state[-1])

		merged = ''
		for chunk in chunks:
			merged = _merge_summary_content(merged, chunk, cap)

		if first_sys_idx is not None:
			# Strip old appendix from the first system prompt to obtain its base.
			c_old = new_msgs[first_sys_idx].get('content', '') or ''
			base_old, inner_old, _ = _split_system_summary(c_old)
			base_content = base_old if inner_old is not None else c_old
			new_msgs[first_sys_idx]['content'] = base_content.rstrip() + "\n\n" + merged
			# Drop legacy standalone summaries and transient rows; keep the first system.
			filtered = []
			for i, m in enumerate(new_msgs):
				if i == first_sys_idx:
					filtered.append(m)
					continue
				if isinstance(m, dict) and m.get('role') == 'system':
					c = m.get('content', '') or ''
					if _standalone_summary_inner(c) is not None or any(c.startswith(p) for p in TRANSIENT_PREFIXES):
						continue
				filtered.append(m)
			new_msgs = filtered
		else:
			# No system prompt — create one at the head with the summary.
			summary_msg = {
				'role': 'system',
				'content': merged,
				'sessionId': self.Options['AI_SESS_ID'],
				'rowId': self.Options.get('AI_ROW_ID', 0) + 1,
				'timestamp': time.time(),
				'date': str(date.today()),
			}
			filtered = [
				m for m in new_msgs
				if not (isinstance(m, dict) and m.get('role') == 'system'
						and (_standalone_summary_inner(m.get('content', '') or '') is not None
							 or any((m.get('content', '') or '').startswith(p) for p in TRANSIENT_PREFIXES)))
			]
			filtered.insert(0, summary_msg)
			new_msgs = filtered

		# Renumber rowIds so no duplicate/out-of-order IDs remain.
		for i, m in enumerate(new_msgs):
			if isinstance(m, dict):
				m['rowId'] = i
		return new_msgs

	#

	def _finalize_summarize(self, new_msgs, idx, summary):
		"""Archive raw history, swap in the summarized history, and report."""
		# Archive raw history before rewriting
		self._archive_history('summarized')
		self.hHM.msgs = new_msgs
		self._rewrite_history(new_msgs)
		self.hLG.echo(
			"Context summarized: {} messages replaced with summary ({} chars)".format(
				len(idx), len(summary)),
			{'color': True, 'colorValue': 'green'})
		return True

	#

	def _active_plan_text(self):
		"""Render the active plan to a text block, or '' when none is available.
		Uses PlanBase.draft when set; otherwise falls back to the most recently
		saved plan on disk (without mutating PlanBase.draft)."""
		try:
			from src.PlanManager import PlanBase, Plan
		except Exception:
			return ""
		plan = getattr(PlanBase, 'draft', None)
		if plan is None:
			try:
				plans_dir = self.Options.get('plans_path', 'plans')
				if os.path.isdir(plans_dir):
					json_files = sorted(
						[f for f in os.listdir(plans_dir) if f.endswith('.json')],
						key=lambda f: os.path.getmtime(os.path.join(plans_dir, f)),
						reverse=True)
					if json_files:
						plan = Plan.load(json_files[0].replace('.json', ''), plans_dir)
			except Exception:
				plan = None
		if plan is None:
			return ""
		return PlanSaver.plan_to_text(plan)

	def _build_continue_prompt(self, base="Continue with the task."):
		"""Build a user-message prompt for post-clear/post-summarize continuation.

		Includes the active mode, the active plan and cached file buffers so the
		model can pick up exactly where it left off, without inflating the
		system-prompt area."""
		mode = self.Options.get('MODE', 'plan')
		parts = ["Current mode: {}.\n".format(mode.upper())]
		parts.append(base)
		plan_text = self._active_plan_text()
		if plan_text:
			parts.append("\n\n[ACTIVE PLAN]\n" + plan_text.rstrip() + "\n")
		cache_section = self._file_cache_section()
		if cache_section:
			parts.append("\n\n" + cache_section)
		return "".join(parts)

	def _auto_clear(self):
		"""Keep only system messages, clear everything else.  Resets counters.

		This method is intentionally pure: it does NOT inject any new system,
		user, or tool messages.  Callers are responsible for adding the next
		appropriate turn so the conversation role alternation is preserved."""
		msg_count = len(self.hHM.msgs)
		archive_name = self._archive_history('cleared')
		if archive_name:
			self._save_clear_tip(archive_name, msg_count)
		system_msgs = [m for m in self.hHM.msgs if isinstance(m, dict) and m.get('role') == 'system']
		self.hHM.msgs = system_msgs[:]
		self._rewrite_history(system_msgs)
		self.Options['AI_ROW_ID'] = 0
		self.Options['NUM_PROMPT_TOKENS'] = 0
		self.Options['NUM_RESPONSE_TOKENS'] = 0
		self.Options['NUM_LAST_PROMPT_TOKENS'] = 0
		self.Options['NUM_LAST_RESPONSE_TOKENS'] = 0
		self._auto_clear_this_turn = True
		self.hLG.echo("Context limit reached — auto-cleared chat history",
			{'color': True, 'colorValue': 'orange', 'debugOnly': False})

	#

	def _file_cache_section(self):
		"""Build a '[CACHED FILE BUFFERS]' block from self.file_buffer_cache, or
		'' when disabled/empty.  Per-file content is capped at
		TOOL_FILE_CACHE_REINJECT_MAX chars; once the block reaches
		TOOL_FILE_CACHE_REINJECT_TOTAL chars, the remaining files are listed as
		one-line manifest entries (path + size) so the model can ReadFile them."""
		if not self.Options.get('TOOL_FILE_CACHE_REINJECT', True):
			return ''
		cache = getattr(self, 'file_buffer_cache', None)
		if not cache:
			return ''
		per_file = int(self.Options.get('TOOL_FILE_CACHE_REINJECT_MAX', 5000))
		total = int(self.Options.get('TOOL_FILE_CACHE_REINJECT_TOTAL', 30000))
		out = []
		used = 0
		items = list(cache.items())
		for i, (fileName, content) in enumerate(items):
			header = "### {} ({} chars)".format(fileName, len(content))
			trunc = len(content) > per_file
			body = content[:per_file] if trunc else content
			block_size = len(header) + len(body) + 2
			if used + block_size > total:
				for name, cnt in items[i:]:
					out.append("- {} ({} chars)".format(name, len(cnt)))
				break
			out.append(header)
			out.append(body)
			if trunc:
				out.append("... truncated ({} chars total, use <ReadFile>)".format(len(content)))
			used += block_size
		return "\n".join(["[CACHED FILE BUFFERS]"] + out)

	#

	def _show_context_usage(self, label=""):
		"""Print context usage: estimate / limit (percent%)."""
		limit = self.Options.get('AI_CONTEXT_LIMIT', 262144)
		threshold = self.Options.get('AI_CLEAR_THRESHOLD', 0.8)
		msgs = self.hHM.msgs
		if not msgs:
			return
		estimate = self._estimate_tokens(msgs)
		pct = estimate / limit * 100 if limit else 0
		max_allowed = int(limit * threshold)
		if pct < 70:
			color = 'green'
		elif pct < threshold * 100:
			color = 'yellow'
		else:
			color = 'red'
		self.hLG.echo(
			"{}[Context: {}/{} ({:.1f}%)]".format(
				"[{}] ".format(label) if label else "",
				estimate, limit, pct),
			{'color': True, 'colorValue': color, 'debugOnly': False})

	#

	def _manage_context(self):
		"""Check estimated token count against limit.  Summarize first, clear as
		fallback.  Called at the start of AI() before any model request."""
		# Drop expired transient read results first — frees context before the
		# next model call and can prevent summarization/auto-clear entirely.
		self._sweep_transient_rows()
		#
		# Prevent a cascade: once we auto-cleared this turn, trust the remaining
		# system messages + the user message we injected below.  Re-clearing
		# would wipe the user turn and produce assistant-after-system sequences.
		if getattr(self, '_auto_clear_this_turn', False):
			return

		limit = self.Options.get('AI_CONTEXT_LIMIT', 262144)
		threshold = self.Options.get('AI_CLEAR_THRESHOLD', 0.8)
		max_allowed = int(limit * threshold)

		msgs = self.hHM.msgs
		if not msgs:
			return

		estimate = self._estimate_tokens(msgs)
		if estimate <= max_allowed:
			return

		self.hLG.echo(
			"Context estimate {} exceeds limit {} (threshold {}), managing…".format(
				estimate, limit, threshold),
			{'color': True, 'colorValue': 'yellow'})

		if self._summarize_context(msgs, limit, threshold):
			# Re-check after summarization
			if self._estimate_tokens(self.hHM.msgs) <= max_allowed:
				return

		self._auto_clear()
		# Preserve the user→assistant turn order by inserting the continuation
		# prompt as a user message after the clear.
		self.Response('user', {'content': self._build_continue_prompt()})

	#

	def _sweep_transient_rows(self):
		"""Decrement the 'transient' step counter on history rows and remove the
		rows that reached zero (their content has been consumed).  Called before
		every model request so transient read results free context automatically."""
		msgs = getattr(self.hHM, 'msgs', None)
		if not msgs:
			return
		remove = []
		for i, m in enumerate(msgs):
			steps = m.get('transient')
			if steps is None or steps is False or steps == 0:
				continue
			try:
				steps = int(steps)
			except (ValueError, TypeError):
				m.pop('transient', None)
				continue
			if steps > 1:
				m['transient'] = steps - 1
			else:
				remove.append(i)
		if remove:
			for i in reversed(remove):
				del msgs[i]
			self._rewrite_history(msgs)
			self.hLG.echo("Transient results removed ({} row(s))".format(len(remove)),
				{'color': True, 'colorValue': 'green', 'debugOnly': False})
