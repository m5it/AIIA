#--
# class CommandsPlan — plan commands
import os, time
class CommandsPlan():
	#
	def CMD_PLAN_NEW(self, inp=""):
		"""Create a new plan from the user side: !PLAN NEW / !PLAN_CREATE <title> [:: instructions]."""
		import re
		from src.PlanManager import PlanBase
		from src.PlanSaver import PlanSaver
		plans_path = self.handle.Options.get('plans_path', 'plans')
		working_dir = self.handle.Options.get('working_dir')
		m = re.match(r'^!PLAN[_\s]+(?:NEW|CREATE)\s*(.*)$', inp, re.I | re.S)
		raw = (m.group(1) if m else '').strip() if m else ''
		# Also accept !CREATE_PLAN / !NEW_PLAN / !PLAN_CREATE aliases
		if not m or (m and raw == '' and 'CREATE' not in inp.upper() and 'NEW' not in inp.upper()):
			m2 = re.match(r'^!(?:CREATE_PLAN|NEW_PLAN|PLAN_CREATE|PLAN_NEW)\s*(.*)$', inp, re.I | re.S)
			if m2:
				raw = (m2.group(1) or '').strip()
		if not raw:
			print("Usage: !PLAN NEW <title> [:: instructions]")
			print("  Example: !PLAN NEW Build JWT auth :: Create login endpoint with JWT")
			print("  Delimiters for title/instructions:  ::  |  --")
			return 2
		title, instructions = _split_plan_title_instructions(raw)
		if not title:
			print("Title required. Usage: !PLAN NEW <title> [:: instructions]")
			return 2
		# If a draft already exists, replace it — user explicitly asked for NEW.
		if PlanBase.draft:
			old_id = PlanBase.draft.id
			old_title = PlanBase.draft.title
			try:
				PlanBase.Delete(old_id, plans_path)
			except Exception:
				pass
			PlanBase.draft = None
			print("Replaced existing draft '{}' ({}).".format(old_title or old_id, old_id))
		plan = PlanBase.Create(title, instructions, plans_path)
		PlanSaver.save_plan(plan, working_dir)
		print("\nPlan created: '{}'".format(plan.title))
		print("  ID: {}".format(plan.id))
		if instructions:
			print("  Goal: {}".format(instructions[:200] + ('...' if len(instructions) > 200 else '')))
		print("  Add tasks with:  !ADD <instruction>  or  !TASK ADD <title> :: <instruction>")
		print("  View with:       !PLAN VIEW")
		return 2

	def CMD_TASK_ADD(self, inp=""):
		"""Add a task to the current plan: !ADD / !TASK_ADD / !TASK ADD / !PLAN ADD <instruction>."""
		import re
		from src.PlanManager import PlanBase
		from src.PlanSaver import PlanSaver
		plans_path = self.handle.Options.get('plans_path', 'plans')
		working_dir = self.handle.Options.get('working_dir')
		# Strip the command prefix: !ADD | !TASK_ADD | !TASK ADD | !PLAN ADD | !PLAN_ADD
		m = re.match(r'^!(?:TASK[_\s]+ADD|PLAN[_\s]+ADD|ADD)\s*(.*)$', inp, re.I | re.S)
		raw = (m.group(1) if m else '').strip() if m else ''
		if not raw:
			print("Usage: !ADD <instruction>  |  !TASK ADD <title> :: <instruction>")
			print("  Examples:")
			print("    !ADD Implement login endpoint with JWT")
			print("    !TASK ADD Login :: Create POST /login that returns JWT")
			print("    !PLAN ADD Logout :: Destroy session and clear cookie")
			return 2
		if not PlanBase.draft:
			print("No active plan. Create one first: !PLAN NEW <title>")
			return 2
		title, instruction = _split_task_title_instruction(raw)
		if not instruction:
			print("Task instruction required.")
			return 2
		task = PlanBase.draft.createTask(instruction, title)
		PlanBase.draft.save(plans_path)
		PlanSaver.save_plan(PlanBase.draft, working_dir)
		short_inst = instruction[:80] + ('...' if len(instruction) > 80 else '')
		print("\nTask added to '{}':".format(PlanBase.draft.title or PlanBase.draft.id))
		print("  ID: {}".format(task.id))
		if title and title != instruction[:len(title)]:
			print("  Title: {}".format(title))
		print("  Instruction: {}".format(short_inst))
		print("  Total tasks: {}".format(len(PlanBase.draft.tasks)))
		return 2

	def CMD_START_BUILD(self, inp=""):
		from src.PlanManager import PlanBase, Plan
		parts = inp.strip().split()
		plan_id = parts[1] if len(parts) > 1 and not parts[1].startswith('!') else None
		if plan_id:
			self.handle.hLG.echo("Loading plan {} and starting build...".format(plan_id), {'color':True, 'colorValue':'cyan'})
		# Switch mode to build if currently in plan mode
		if self.handle.Options.get('MODE') == 'plan':
			self.handle.Options['MODE'] = 'build'
			self.handle._write_state({'mode': 'build'})
			self.handle._set_mode_instructions('build')
		self.handle.StartBuild(plan_id)
		return 0

	def CMD_PLAN(self, inp=""):
		plans_path = self.handle.Options.get('plans_path', 'plans')
		working_dir = self.handle.Options.get('working_dir')

		# Parse command
		parts = inp.strip().split()
		action = parts[1].upper() if len(parts) > 1 else 'PREVIEW'
		task_id = parts[2] if len(parts) > 2 else None

		if action == 'PREVIEW' or action == '':
			self._plan_preview()
		elif action == 'VIEW' or action == 'TASKS':
			self._plan_view()
		elif action == 'STATUS':
			self._plan_status()
		elif action == 'LIST':
			self._plan_list(plans_path)
		elif action == 'CLEAR':
			self._plan_clear(plans_path)
		elif action == 'DELETE' or action == 'RESET':
			self._plan_delete(plans_path)
		elif action == 'DONE':
			self._plan_done(plans_path, working_dir)
		elif action == 'NEXT':
			return self._plan_next(plans_path, working_dir)
		else:
			self._plan_usage()

		return 2

	def _plan_preview(self):
		from src.PlanManager import PlanBase
		# Show current plan overview
		if PlanBase.draft:
			plan = PlanBase.draft
			print("\n=== CURRENT PLAN ===")
			print("Plan ID: {}".format(plan.id))
			print("Title: {}".format(plan.title))
			print("Status: {}".format("DRAFT (in progress)" if plan.endTimestamp is None else "COMPLETED"))
			print("\n--- TASKS ---")
			pending = completed = blocked = 0
			for tid, task in plan.tasks.items():
				status = task.status
				if status == 'pending': pending += 1
				elif status == 'completed': completed += 1
				elif status == 'blocked': blocked += 1
			print("Pending: {} | Completed: {} | Blocked: {}".format(pending, completed, blocked))
			if pending > 0:
				for tid, task in plan.tasks.items():
					if task.status == 'pending':
						print("\nNEXT TASK:")
						print("  ID: {}".format(tid))
						print("  Instruction: {}".format(task.instruction[:100] + "..." if len(task.instruction) > 100 else task.instruction))
						break
		else:
			print("\nNo active plan.")
			print("Plans in history: {}".format(len(PlanBase.done)))

	def _plan_view(self):
		from src.PlanManager import PlanBase
		if PlanBase.draft:
			plan = PlanBase.draft
			print("\n=== PLAN TASKS ===")
			for tid, task in plan.tasks.items():
				status_icon = {'pending': '⏳', 'completed': '✓', 'blocked': '✗'}.get(task.status, '?')
				print("\n{} Task ID: {}".format(status_icon, tid))
				print("   Status: {}".format(task.status))
				print("   Instruction: {}".format(task.instruction[:80] + "..." if len(task.instruction) > 80 else task.instruction))
				if task.log:
					print("   Log entries: {}".format(len(task.log)))
		else:
			print("\nNo active plan.")

	def _plan_status(self):
		from src.PlanManager import PlanBase
		if PlanBase.draft:
			plan = PlanBase.draft
			print("\n=== PLAN STATUS ===")
			print("MODE: {}".format(self.handle.Options.get('MODE', 'build')))
			print("Plan ID: {}".format(plan.id))
			print("Tasks: {} total".format(len(plan.tasks)))
			for tid, task in plan.tasks.items():
				if task.status == 'pending':
					print("- [PENDING] {}".format(tid))
				elif task.status == 'completed':
					print("- [DONE] {}".format(tid))
				elif task.status == 'blocked':
					print("- [BLOCKED] {}".format(tid))
		else:
			print("\nNo active plan.")

	def _plan_list(self, plans_path):
		from datetime import datetime
		from src.PlanManager import PlanBase, Plan
		all_plans = []
		# Active draft
		_plan_add_draft(all_plans, datetime, PlanBase)
		# Completed plans from done dict
		_plan_add_done(all_plans, datetime, PlanBase)
		# Scan plans/ dir for any not in done dict
		_plan_add_disk(all_plans, datetime, plans_path, PlanBase, Plan)
		_plan_render(all_plans)

	def _plan_clear(self, plans_path):
		from src.PlanManager import PlanBase
		if PlanBase.draft:
			count = len(PlanBase.draft.tasks)
			PlanBase.draft.tasks = {}
			PlanBase.draft.save(plans_path)
			print("Cleared {} tasks from current plan.".format(count))
		else:
			print("No active plan.")

	def _plan_delete(self, plans_path):
		from src.PlanManager import PlanBase
		if PlanBase.draft:
			plan_id = PlanBase.draft.id
			PlanBase.draft = None
			PlanBase.Delete(plan_id, plans_path)
			print("Plan {} deleted.".format(plan_id))
		else:
			print("No active plan.")

	def _plan_done(self, plans_path, working_dir):
		from src.PlanManager import PlanBase
		from src.PlanSaver import PlanSaver
		if PlanBase.draft:
			plan = PlanBase.draft
			plan_id = plan.id
			plan.endTimestamp = time.time()
			PlanBase.done[str(plan_id)] = plan.to_dict()
			PlanBase.draft = None
			plan.save(plans_path)
			PlanSaver.save_plan(plan, working_dir)
			print("\nPlan '{}' marked as DONE and saved.".format(plan.title or plan_id))
		else:
			print("\nNo active plan to mark as done.")

	def _plan_next(self, plans_path, working_dir):
		from src.PlanManager import PlanBase
		if PlanBase.draft is None:
			print("No active plan.")
			return 2
		if self.handle.Options.get('MODE') != 'build':
			print("Plan not started. Use !START_BUILD first.")
			return 2
		if not any(t.status == 'in_progress' for t in PlanBase.draft.tasks.values()):
			print("No task in progress.")
			return 2

		# Let the model see the user triggered the command
		self.handle.Response('user', {
			'content': 'User called <nextTask>completed</nextTask>. Proceed to the next task.'
		})

		# Advance the plan via the existing tool handler
		result_str = self.handle.hTP.HandlePlanTool('nextTask', {'status': 'completed'})
		result_str = str(result_str) if result_str else ""

		# Replicate the normal nextTask prompt injection from HandleParse
		if result_str.startswith('NEXT_TASK|'):
			parts = result_str[10:].split('|', 1)
			if len(parts) == 2:
				task_id, next_instruction = parts
			else:
				task_id, next_instruction = parts[0] if parts else "", ""
			self.handle.Response('user', {
				'content': "<nextTask>\n\nTask ID: {}\nStatus: in_progress\n\nYour task:\n{}".format(task_id, next_instruction)
			})
			print("Advanced to next task: {}".format(task_id))
		elif result_str.startswith('ALL_COMPLETED:'):
			print(result_str)
		elif result_str.startswith('DONE_WITH_BLOCKED:'):
			print(result_str)

		if hasattr(self.handle, '_write_current_task'):
			self.handle._write_current_task()

		return 0

	def _plan_usage(self):
		print("\nUsage: !PLAN [PREVIEW|VIEW|TASKS|STATUS|LIST|NEXT|CLEAR|DELETE|RESET|DONE]")
		print("  PREVIEW  - Show plan overview (default)")
		print("  VIEW     - Show all tasks with details")
		print("  TASKS    - Same as VIEW")
		print("  STATUS   - Show quick status")
		print("  LIST     - Show all plans (active + completed)")
		print("  NEXT     - Manually advance to the next task (like <nextTask>completed</nextTask>)")
		print("  CLEAR    - Remove all tasks from current plan")
		print("  DELETE   - Delete current plan entirely")
		print("  RESET    - Same as DELETE")
		print("  DONE     - Mark current plan as completed and save (keeps plan)")
		print("\nCreate/add (also standalone):")
		print("  !PLAN NEW <title> [:: goal]  - Create new plan (aliases: !PLAN_CREATE, !CREATE_PLAN)")
		print("  !ADD <task>                  - Add task (aliases: !TASK ADD, !PLAN ADD, !TASK_ADD)")

#--

def _plan_add_draft(all_plans, datetime, PlanBase):
	# Active draft
	if not PlanBase.draft:
		return
	p = PlanBase.draft
	pending = sum(1 for t in p.tasks.values() if t.status == 'pending')
	completed = sum(1 for t in p.tasks.values() if t.status == 'completed')
	blocked = sum(1 for t in p.tasks.values() if t.status == 'blocked')
	in_prog = sum(1 for t in p.tasks.values() if t.status == 'in_progress')
	total = len(p.tasks)
	parts = []
	if completed: parts.append("{} done".format(completed))
	if in_prog: parts.append("{} active".format(in_prog))
	if pending: parts.append("{} pending".format(pending))
	if blocked: parts.append("{} blocked".format(blocked))
	counts = " ({} tasks: {})".format(total, ", ".join(parts)) if total else ""
	created = datetime.fromtimestamp(p.startTimestamp).strftime('%Y-%m-%d %H:%M') if p.startTimestamp else "?"
	all_plans.append(("draft", p.id, p.title or "(untitled)", counts, created, None))

#--

def _plan_add_done(all_plans, datetime, PlanBase):
	# Completed plans from done dict
	for pid, pdata in PlanBase.done.items():
		tasks = pdata.get("tasks", {})
		total = len(tasks)
		done_count = sum(1 for t in tasks.values() if t.get("status") == "completed")
		parts = ["{} done".format(done_count)] if done_count else []
		remaining = total - done_count
		if remaining: parts.append("{} other".format(remaining))
		counts = " ({} tasks: {})".format(total, ", ".join(parts)) if total else ""
		created = datetime.fromtimestamp(pdata.get("startTimestamp", 0)).strftime('%Y-%m-%d %H:%M') if pdata.get("startTimestamp") else "?"
		completed_at = datetime.fromtimestamp(pdata.get("endTimestamp", 0)).strftime('%Y-%m-%d %H:%M') if pdata.get("endTimestamp") else None
		all_plans.append(("done", pid, pdata.get("title", "(untitled)"), counts, created, completed_at))

#--

def _plan_add_disk(all_plans, datetime, plans_path, PlanBase, Plan):
	# Scan plans/ dir for any not in done dict
	if not os.path.exists(plans_path):
		return
	for f in os.listdir(plans_path):
		if not f.endswith(".json"):
			continue
		plan_id = f[:-5]
		if plan_id in PlanBase.done or (PlanBase.draft and PlanBase.draft.id == plan_id):
			continue
		try:
			plan = Plan.load(plan_id, plans_path)
			if not plan:
				continue
			tasks = plan.tasks
			total = len(tasks)
			done_count = sum(1 for t in tasks.values() if t.status == "completed")
			parts = ["{} done".format(done_count)] if done_count else []
			remaining = total - done_count
			if remaining: parts.append("{} other".format(remaining))
			counts = " ({} tasks: {})".format(total, ", ".join(parts)) if total else ""
			created = datetime.fromtimestamp(plan.startTimestamp).strftime('%Y-%m-%d %H:%M') if plan.startTimestamp else "?"
			status = "done" if plan.endTimestamp else "archived"
			all_plans.append((status, plan.id, plan.title or "(untitled)", counts, created, None))
		except Exception:
			pass

#--

def _split_plan_title_instructions(raw):
	"""Split 'title :: instructions' or 'title | goal' into (title, instructions)."""
	raw = (raw or '').strip()
	if not raw:
		return '', ''
	for sep in (' :: ', '::', ' | ', '|', ' -- '):
		if sep in raw:
			parts = raw.split(sep, 1)
			return parts[0].strip(), parts[1].strip()
	return raw, ''


def _split_task_title_instruction(raw):
	"""Split 'title :: instruction' into (title, instruction); fallback title from instruction."""
	raw = (raw or '').strip()
	if not raw:
		return '', ''
	for sep in (' :: ', '::', ' | ', '|', ' -- '):
		if sep in raw:
			parts = raw.split(sep, 1)
			title = parts[0].strip()
			inst = parts[1].strip()
			if title and inst:
				return title, inst
	# No delimiter — instruction is the whole text, title auto-generated
	inst = raw
	title = inst[:60] + ('...' if len(inst) > 60 else '')
	return title, inst


def _plan_render(all_plans):
	if not all_plans:
		print("\nNo plans found.")
		return
	print("\n=== ALL PLANS ({}) ===\n".format(len(all_plans)))
	G = '\033[1;32m'  # green
	C = '\033[1;36m'  # cyan
	Y = '\033[1;33m'  # yellow/orange
	R = '\033[0m'     # reset
	for status, pid, title, counts, created, completed_at in all_plans:
		if status == "draft":
			label = "{}[DRAFT]{}{}".format(C, R, title)
		elif status == "done":
			label = "{}[DONE]{}{}".format(G, R, title)
		else:
			label = "{}[{}]{}{}".format(Y, status.upper(), R, title)
		print("  {}{}".format(label, counts))
		date_str = "    Created: {}".format(created)
		if completed_at:
			date_str += " | Completed: {}".format(completed_at)
		print(date_str)
		print("    ID: {}".format(pid))
		print()
