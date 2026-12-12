#--
# Commands registry — command metadata dict (name → info).
# build_registry(self) receives the Commands instance so the func
# fields can reference bound methods (self.CMD_*). Registry stays
# public via Commands.cmds (consumed by HandleChat.py).
#
# Entries are grouped by owner mixin in the *_commands() helpers;
# each command's regex matches exactly one command, so the merged
# key order does not affect command routing (it only sets the
# display order in !HELP).
def build_registry(self):
	registry = {}
	registry.update(_base_commands(self))
	registry.update(_session_commands(self))
	registry.update(_config_commands(self))
	registry.update(_tips_commands(self))
	registry.update(_persona_commands(self))
	registry.update(_sites_commands(self))
	registry.update(_plan_commands(self))
	registry.update(_cache_commands(self))
	registry.update(_timers_commands(self))
	registry.update(_workers_commands(self))
	return registry

	#

def _base_commands(self):
	return {
		"HELP":{
			"name"       :"Help",
			"description":"Display help and available commands.",
			"regex"      :r"^!HELP$",
			"usage"      :"!HELP",
			"func"       :self.CMD_HELP,
		},
	}

	#

def _session_commands(self):
	return {
		"NEW_SESSION":{
			"name"       :"New Session",
			"description":"Reset everything and start fresh with Prepare().",
			"regex"      :r"^!NEW_SESSION$",
			"usage"      :"!NEW SESSION",
			"func"       :self.CMD_NEW_SESSION,
		},
		"CLEAR":{
			"name"       :"Clear History",
			"description":"Clear chat history but keep system prompt and persona.",
			"regex"      :r"^!CLEAR$",
			"usage"      :"!CLEAR",
			"func"       :self.CMD_CLEAR,
		},
		"REHEAT":{
			"name"       :"Reheat",
			"description":"Re-run the startup warm-up: refresh tool infos and reload saved tips.",
			"regex"      :r"^!REHEAT$",
			"usage"      :"!REHEAT",
			"func"       :self.CMD_REHEAT,
		},
		"REMOVE":{
			"name"       :"Remove Row",
			"description":"Remove a row, or a range of rows (inclusive), from chat history (use !PH to see row numbers).",
			"regex"      :r"^!RH\s+\d+(\s+\d+)?$",
			"usage"      :"!RH <row_num> | !RH <from_row> <to_row>",
			"func"       :self.CMD_REMOVE,
		},
		"MOVE_HISTORY":{
			"name"       :"Move History Row",
			"description":"Move a chat history row from one position to another (use !PH to see row numbers).",
			"regex"      :r"^!MH\s+\d+\s+\d+$",
			"usage"      :"!MH <from_row> <to_row>",
			"func"       :self.CMD_MOVE_HISTORY,
		},
		"SAVE_HISTORY":{
			"name"       :"Save History",
			"description":"Save current chat history as a reloadable .dbk-style file in history/ and the framework root.",
			"regex"      :r"^!SAVE_HISTORY(\s+\S+)?$",
			"usage"      :"!SAVE_HISTORY [filename]",
			"func"       :self.CMD_SAVE_HISTORY,
		},
		"SUMMARIZE":{
			"name"       :"Summarize",
			"description":"Clear chat history (keeps system messages), then warm up the model on available tools and tips.",
			"regex"      :r"^!SUMMARIZE$",
			"usage"      :"!SUMMARIZE",
			"func"       :self.CMD_SUMMARIZE,
		},
		"PREVIEW_HISTORY":{
			"name"       :"Preview History",
			"description":"Preview current chat history (optionally a specific row)",
			"regex"      :r"^!PH(\s+\d+)?$",
			"usage"      :"!PH [number]",
			"func"       :self.CMD_PREVIEW_HISTORY,
		},
		"SH":{
			"name"       :"Search History",
			"description":"Search chat history for a term; prints matching row numbers (use !PH <N> to view, !RH <N> to remove).",
			"regex"      :r"^!SH(\s+.+)?$",
			"usage"      :"!SH <term> | !SH -r <regex>",
			"func"       :self.CMD_SEARCH_HISTORY,
		},
		"NAME_HISTORY":{
			"name"       :"Name History",
			"description":"Give a human-readable name to the current history session.",
			"regex"      :r"^!NH\s+.+$",
			"usage"      :"!NH <name>",
			"func"       :self.CMD_NAME_HISTORY,
		},
		"VIEW_HISTORY":{
			"name"       :"Available History",
			"description":"List all available history files, or search by term (same as startup chooser search).",
			"regex"      :r"^!AH(\s+.+)?$",
			"usage"      :"!AH [search_term]",
			"func"       :self.CMD_VIEW_HISTORY,
		},
		"EXPORT_HISTORY":{
			"name"       :"Export History Row",
			"description":"Export a specific chat history row (or row range) to a file — raw content only (no header, imported as user message).",
			"regex"      :r"^!EH(\s+\S+.*)?$",
			"usage"      :"!EH <row> [filename] | !EH <from> <to> [filename]",
			"func"       :self.CMD_EXPORT_HISTORY,
		},
		"EXPORT_HISTORY_HEADER":{
			"name"       :"Export History Row (with header)",
			"description":"Export a specific chat history row (or row range) with markdown header and JSON metadata — importable via !IH.",
			"regex"      :r"^!EHH(\s+\S+.*)?$",
			"usage"      :"!EHH <row> [filename] | !EHH <from> <to> [filename]",
			"func"       :self.CMD_EXPORT_HISTORY_HEADER,
		},
		"IMPORT_HISTORY":{
			"name"       :"Import History Row",
			"description":"Import messages from a file (exported via !EH/!EHH or raw .txt/.md) into chat history.",
			"regex"      :r"^!(IH|IMPORT)(\s+\S+.*)?$",
			"usage"      :"!IH <filename> [row] [--replace] | !IMPORT <filename> [row] [--replace]",
			"func"       :self.CMD_IMPORT_HISTORY,
		},
		"IMPORTANT_MARK":{
			"name"       :"Mark Important Rows",
			"description":"Pin rows so !SUMMARIZE never removes them (per-message flag, ★ in !PH).",
			"regex"      :r"^!IM(\s+.*)?$",
			"usage"      :"!IM [rows] | !IM --clear [rows]  (rows: 10 12,15 17-20 — flexible)",
			"func"       :self.CMD_IMPORTANT,
		},
		"IMPORTANT_STAT":{
			"name"       :"Important Rows Status",
			"description":"Show which rows are pinned as important (★) and per-role counts.",
			"regex"      :r"^!IMSTAT$",
			"usage"      :"!IMSTAT",
			"func"       :self.CMD_IMSTAT,
		},
		"IMPORTANT_REMOVE":{
			"name"       :"Unpin Important Rows",
			"description":"Remove important flag from rows (shortcut for !IM --clear).",
			"regex"      :r"^!IR(\s+.*)?$",
			"usage"      :"!IR [rows] | !IR --all",
			"func"       :self.CMD_IR,
		},
		"PROBLEM_MARK":{
			"name"       :"Flag Problem Rows",
			"description":"Flag rows with a problem/bug for review (⚠ in !PH, kept by !SUMMARIZE). Optional note via :: .",
			"regex"      :r"^!(PM|PROBLEM|BUG|ISSUE)(\s+.*)?$",
			"usage"      :"!PM [rows] [:: note] | !PM --clear [rows]  (rows: 10 12,15 17-20 — flexible; note: :: \"hallucinated URL\")",
			"func"       :self.CMD_PROBLEM,
		},
		"PROBLEM_STAT":{
			"name"       :"Problem Rows Status",
			"description":"Show which rows are flagged as problem/have notices (⚠) and per-role counts.",
			"regex"      :r"^!(PMSTAT|PROBLEMSTAT|BUGSTAT)(\s*)?$",
			"usage"      :"!PMSTAT",
			"func"       :self.CMD_PROBLEM_STAT,
		},
		"PROBLEM_REMOVE":{
			"name"       :"Clear Problem Flag",
			"description":"Remove problem flag/notice from rows (shortcut for !PM --clear).",
			"regex"      :r"^!(PU|UNPROBLEM|UNBUG|RMBUG)(\s+.*)?$",
			"usage"      :"!PU [rows] | !PU --all",
			"func"       :self.CMD_UNPROBLEM,
		},
		"UPDATE_HISTORY":{
			"name"       :"Update History Row",
			"description":"Edit content of a history row (user/assistant). Shows row then prompts for new content (or use inline: !UH <row> <new_content>).",
			"regex"      :r"^!UH\s+\d+(\s+.*)?$",
			"usage"      :"!UH <row> [new_content]",
			"func"       :self.CMD_UPDATE_HISTORY,
		},
		"EXECUTE_HISTORY":{
			"name"       :"Execute History Row",
			"description":"Re-execute a history row: re-send a user message to the AI or re-run an assistant's tools.",
			"regex"      :r"^!XH\s+\d+$",
			"usage"      :"!XH <row>",
			"func"       :self.CMD_EXECUTE_HISTORY,
		},
		"UPDATE_HANDLE":{
			"name"       :"Update Handle",
			"description":"Reinit code of program. Used after program update so there is no need to stop the program.",
			"regex"      :r"^!UPDATE_HANDLE$",
			"usage"      :"!UPDATE HANDLE",
			"func"       :self.CMD_UPDATE_HANDLE,
		},
		"PWD":{
			"name"       :"Print Working Directory",
			"description":"Print current working directory (and project/framework dirs).",
			"regex"      :r"^!PWD$",
			"usage"      :"!PWD",
			"func"       :self.CMD_PWD,
		},
		"QUIT":{
			"name"       :"Quit",
			"description":"Quit the program.",
			"regex"      :r"^!QUIT$",
			"usage"      :"!QUIT",
			"func"       :self.CMD_QUIT,
		},
	}

	#

def _cache_commands(self):
	return {
		"CACHE":{
			"name"       :"File Buffer Cache",
			"description":"View / manage the write-tool file buffer cache (populated while a plan is active).",
			"regex"      :r"^!CACHE(\s+(SHOW|CLEAR)(\s+.+)?)?$",
			"usage"      :"!CACHE | !CACHE SHOW <file> | !CACHE CLEAR",
			"func"       :self.CMD_CACHE,
		},
	}

	#

def _config_commands(self):
	return {
		"STATS":{
			"name"       :"Stats",
			"description":"Display statistics for program",
			"regex"      :r"^!STATS$",
			"usage"      :"!STATS",
			"func"       :self.CMD_STATS,
		},
		"MODE":{
			"name"       :"Mode",
			"description":"Switch between plan and build mode. Shows current mode if no argument given.",
			"regex"      :r"^!MODE(\s+(plan|build))?$",
			"usage"      :"!MODE [plan|build]",
			"func"       :self.CMD_MODE,
		},
		"OLLAMA_LIST":{
			"name"       :"Models",
			"description":"List models on the active backend, with previously used ones at top.",
			"regex"      :r"^!MODELS$",
			"usage"      :"!MODELS",
			"func"       :self.CMD_OLLAMA_LIST,
		},
		"MODEL":{
			"name"       :"Model",
			"description":"Switch AI model. Shows current model if no argument.",
			"regex"      :r"^!MODEL(\s+\S+)?$",
			"usage"      :"!MODEL [model_name]",
			"func"       :self.CMD_MODEL,
		},
		"BACKEND":{
			"name"       :"Backend",
			"description":"Switch LLM backend (ollama|vllm). Shows current backend if no argument.",
			"regex"      :r"^!BACKEND(\s+\S+)?$",
			"usage"      :"!BACKEND [ollama|vllm]",
			"func"       :self.CMD_BACKEND,
		},
		"SET":{
			"name"       :"Set Config",
			"description":"Override any config option at runtime.",
			"regex"      :r"^!SET(\s+\S+.*)?$",
			"usage"      :"!SET <key> <value>  or  !SET (list all)",
			"func"       :self.CMD_SET,
		},
		"LOADSET":{
			"name"       :"Load Set File",
			"description":"Bulk-load !SET directives from a file (comments/# allowed, --dry-run to preview).",
			"regex"      :r"^!LOAD_?SET(\s+.*)?$",
			"usage"      :"!LOADSET <file> [--dry-run]",
			"func"       :self.CMD_LOADSET,
		},
		"GET":{
			"name"       :"Get Config",
			"description":"Show the value of a config option.",
			"regex"      :r"^!GET(\s+\S+.*)?$",
			"usage"      :"!GET <key>",
			"func"       :self.CMD_GET,
		},
	}

	#

def _tips_commands(self):
	return {
		"TIP_LIST":{
			"name"       :"Tip List",
			"description":"List all saved tip titles with entry counts.",
			"regex"      :r"^!TL(\s+(user|model))?$",
			"usage"      :"!TL [user|model]",
			"func"       :self.CMD_TIP_LIST,
		},
		"TIP_SAVE":{
			"name"       :"Tip Save",
			"description":"Save the last exchange or a specific history row as a tip under a title.",
			"regex"      :r"^!TS(\s+\d+)?\s+\S+$",
			"usage"      :"!TS [history_num] <title>",
			"func"       :self.CMD_TIP_SAVE,
		},
		"TIP_VIEW":{
			"name"       :"Tip View",
			"description":"View saved tip entries under a title.",
			"regex"      :r"^!TV\s+\S+$",
			"usage"      :"!TV <title>",
			"func"       :self.CMD_TIP_VIEW,
		},
		"TIP_REINSERT":{
			"name"       :"Tip Reinsert",
			"description":"Reinsert saved tip entries into current chat history.",
			"regex"      :r"^!TR\s+\S+$",
			"usage"      :"!TR <title>",
			"func"       :self.CMD_TIP_REINSERT,
		},
		"TIP_DELETE":{
			"name"       :"Tip Delete",
			"description":"Delete all entries under a tip title.",
			"regex"      :r"^!TD\s+\S+$",
			"usage"      :"!TD <title>",
			"func"       :self.CMD_TIP_DELETE,
		},
		"TIP_DELETE_ENTRY":{
			"name"       :"Tip Delete Entry",
			"description":"Delete a specific tip entry by number under a title.",
			"regex"      :r"^!TDR\s+\S+\s+\d+$",
			"usage"      :"!TDR <title> <entry_num>",
			"func"       :self.CMD_TIP_DELETE_ENTRY,
		},
		"TIP_DELETE_ALL":{
			"name"       :"Tip Delete All",
			"description":"Delete all saved tips (optionally by source).",
			"regex"      :r"^!TDA(\s+(user|model))?$",
			"usage"      :"!TDA [user|model]",
			"func"       :self.CMD_TIP_DELETE_ALL,
		},
		"CACHE_CLEAR":{
			"name"       :"Clear Cache",
			"description":"Clear all cached tool results.",
			"regex"      :r"^!CACHE_CLEAR$",
			"usage"      :"!CACHE_CLEAR",
			"func"       :self.CMD_CACHE_CLEAR,
		},
	}

	#

def _persona_commands(self):
	return {
		"INSTRUCT_LIST":{
			"name"       :"Instruct List",
			"description":"List available instruct personas.",
			"regex"      :r"^!INSTRUCT_LIST$",
			"usage"      :"!INSTRUCT_LIST",
			"func"       :self.CMD_INSTRUCT_LIST,
		},
		"INSTRUCT_SWITCH":{
			"name"       :"Instruct Switch",
			"description":"Switch to a different instruct persona without clearing history.",
			"regex"      :r"^!INSTRUCT_SWITCH\s+\S+$",
			"usage"      :"!INSTRUCT_SWITCH <persona_name>",
			"func"       :self.CMD_INSTRUCT_SWITCH,
		},
		"INSTALL_DEPS":{
			"name"       :"Install Persona Dependencies",
			"description":"Install missing dependencies for the current persona.",
			"regex"      :r"^!INSTALL_DEPS(\s+\S+)?$",
			"usage"      :"!INSTALL_DEPS [persona_name]",
			"func"       :self.CMD_INSTALL_DEPS,
		},
		"PROJECT":{
			"name"       :"Project",
			"description":"View or modify project path approvals (directories/files the model can access).",
			"regex"      :r"^!PROJECT(\s+(ADD|DENY|REMOVE|RESET)(\s+(DIR|FILE))?\s*.+)?$",
			"usage"      :"!PROJECT [ADD DIR|FILE <path>] [DENY <path>] [REMOVE DIR|FILE <path>] [RESET]",
			"func"       :self.CMD_PROJECT,
		},
		"BUILD_THINK":{
			"name"       :"Build Think",
			"description":"Enable or disable thinking in build mode.",
			"regex"      :r"^!BUILD_THINK(\s+(true|false))?$",
			"usage"      :"!BUILD_THINK [true|false]",
			"func"       :self.CMD_BUILD_THINK,
		},
		"AUTO_CONTINUE":{
			"name"       :"Auto Continue",
			"description":"Enable or disable auto-continue (re-enter AI loop when plan tasks remain)",
			"regex"      :r"^!AUTO_CONTINUE(\s+(true|false))?$",
			"usage"      :"!AUTO_CONTINUE [true|false]",
			"func"       :self.CMD_AUTO_CONTINUE,
		},
		"TOOLS":{
			"name"       :"Tools",
			"description":"Show tool allow/disallow status.",
			"regex"      :r"^!TOOLS(\s+(ALLOWED|DISALLOWED))?$",
			"usage"      :"!TOOLS [ALLOWED|DISALLOWED]",
			"func"       :self.CMD_TOOLS,
		},
		"TOOL":{
			"name"       :"Tool Allow/Disallow",
			"description":"Allow or disallow a specific tool.",
			"regex"      :r"^!TOOL\s+(ALLOW|DISALLOW)\s+(\S+)$",
			"usage"      :"!TOOL ALLOW|DISALLOW <toolName>",
			"func"       :self.CMD_TOOL,
		},
	}

	#

def _sites_commands(self):
	return {
		"SITE_LIST":{
			"name"       :"Site List",
			"description":"List all websites with available JS support scripts.",
			"regex"      :r"^!SITE_LIST$",
			"usage"      :"!SITE_LIST",
			"func"       :self.CMD_SITE_LIST,
		},
		"SITE":{
			"name"       :"Site Info",
			"description":"Show available scripts for a specific website domain. Usage: !SITE <domain> or !SITE <url>",
			"regex"      :r"^!SITE\s+.+$",
			"usage"      :"!SITE <domain>",
			"func"       :self.CMD_SITE,
		},
		"SITE_UPDATE":{
			"name"       :"Site Script Update",
			"description":"Create or update a JS support script for a website. Usage: !SITE_UPDATE <domain> <script_name> [content or reads clipboard/file]",
			"regex"      :r"^!SITE_UPDATE\s+.+$",
			"usage"      :"!SITE_UPDATE <domain> <script_name>",
			"func"       :self.CMD_SITE_UPDATE,
		},
	}

	#

def _plan_commands(self):
	return {
		"PLAN_NEW":{
			"name"       :"New Plan",
			"description":"Create a new plan. Supports :: or | to separate title and goal.",
			"regex"      :r"^!PLAN[_\s]+(NEW|CREATE)\b(\s+.*)?$",
			"usage"      :"!PLAN NEW <title> [:: goal] | !PLAN_CREATE <title> [:: goal]",
			"func"       :self.CMD_PLAN_NEW,
		},
		"PLAN_NEW_ALIAS":{
			"name"       :"New Plan (alias)",
			"description":"Create a new plan (alias).",
			"regex"      :r"^!(CREATE_PLAN|NEW_PLAN|PLAN_CREATE|PLAN_NEW)(\s+.*)?$",
			"usage"      :"!CREATE_PLAN <title> [:: goal]",
			"func"       :self.CMD_PLAN_NEW,
		},
		"PLAN_ADD":{
			"name"       :"Add Task (plan)",
			"description":"Add a task to the current plan.",
			"regex"      :r"^!PLAN[_\s]+ADD(\s+.*)?$",
			"usage"      :"!PLAN ADD <instruction> | !PLAN ADD <title> :: <instruction>",
			"func"       :self.CMD_TASK_ADD,
		},
		"TASK_ADD":{
			"name"       :"Add Task",
			"description":"Add a task to the current plan.",
			"regex"      :r"^!TASK[_\s]+ADD(\s+.*)?$",
			"usage"      :"!TASK ADD <instruction> | !TASK ADD <title> :: <instruction>",
			"func"       :self.CMD_TASK_ADD,
		},
		"ADD":{
			"name"       :"Add Task (short)",
			"description":"Add a task to the current plan (short alias).",
			"regex"      :r"^!ADD(\s+.*)?$",
			"usage"      :"!ADD <instruction> | !ADD <title> :: <instruction>",
			"func"       :self.CMD_TASK_ADD,
		},
		"PLAN":{
			"name"       :"Plan",
			"description":"View or modify plan status. Use NEXT to advance the current task, LIST to see all plans, CLEAR/DELETE/RESET to remove, DONE to finalize.",
			"regex"      :r"^!PLAN(\s+[A-Za-z]+)?(\s+[\d\.]+)?$",
			"usage"      :"!PLAN [PREVIEW|VIEW|TASKS|STATUS|LIST|NEXT|CLEAR|DELETE|RESET|DONE]",
			"func"       :self.CMD_PLAN,
		},
		"START_BUILD":{
			"name"       :"Start Build",
			"description":"Start building from current draft or specific plan by ID.",
			"regex"      :r"^!START_BUILD(\s+[\d\.]+)?$",
			"usage"      :"!START_BUILD [planId]",
			"func"       :self.CMD_START_BUILD,
		},
	}

	#

def _timers_commands(self):
	return {
		"TIMER_ONCE":{
			"name"       :"Timer Once",
			"description":"Set a one-shot timer. Fires after delay, injects text into chat.",
			"regex"      :r"^!TIMER_ONCE\s+\S+",
			"usage"      :"!TIMER_ONCE <time> [text after newline]",
			"func"       :self.CMD_TIMER_ONCE,
		},
		"TIMER_REPEAT":{
			"name"       :"Timer Repeat",
			"description":"Set a repeat timer. Fires N times at interval, injects text each time.",
			"regex"      :r"^!TIMER_REPEAT\s+\d+\s+\S+",
			"usage"      :"!TIMER_REPEAT <count> <interval> [text after newline]",
			"func"       :self.CMD_TIMER_REPEAT,
		},
		"TIMER_LOOP":{
			"name"       :"Timer Loop",
			"description":"Set a loop timer. Fires at interval until stopped.",
			"regex"      :r"^!TIMER_LOOP(\s+\S+(\s+\S+)?)?",
			"usage"      :"!TIMER_LOOP [delay] [duration] [text after newline]",
			"func"       :self.CMD_TIMER_LOOP,
		},
		"TIMER_STOP":{
			"name"       :"Timer Stop",
			"description":"Cancel a specific timer by index, or all if no index given.",
			"regex"      :r"^!TIMER_STOP(\s+\d+)?$",
			"usage"      :"!TIMER_STOP [index]",
			"func"       :self.CMD_TIMER_STOP,
		},
		"TIMER_LIST":{
			"name"       :"Timer List",
			"description":"List all active timers with details.",
			"regex"      :r"^!TIMER_LIST$",
			"usage"      :"!TIMER_LIST",
			"func"       :self.CMD_TIMER_LIST,
		},
	}

	#

def _workers_commands(self):
	return {
		"WORKERS":{
			"name"       :"Workers",
			"description":"List connected orchestra workers and their status.",
			"regex"      :r"^!WORKERS$",
			"usage"      :"!WORKERS",
			"func"       :self.CMD_WORKERS,
		},
		"DISPATCH":{
			"name"       :"Dispatch",
			"description":"Dispatch pending tasks to orchestra workers.",
			"regex"      :r"^!DISPATCH$",
			"usage"      :"!DISPATCH",
			"func"       :self.CMD_DISPATCH,
		},
		"PLAN_WORKER":{
			"name"       :"Plan Worker",
			"description":"Set or show which worker handles planning. Use 'off' to plan locally.",
			"regex"      :r"^!PLAN_WORKER(\s+\S+)?$",
			"usage"      :"!PLAN_WORKER <name|off>",
			"func"       :self.CMD_PLAN_WORKER,
		},
	}
