#--
# class ToolXmlParser — parse XML tool invocations from AI responses
import re
class ToolXmlParser():
	# Tags whose inner content may contain HTML/XML that must NOT be mistaken for tools.
	_SENSITIVE_TAGS = ('replacement', 'contentOfFile', 'content')

	def _mask_sensitive_blocks(self, text):
		"""Mask angle brackets inside <replacement>/<contentOfFile>/<content> blocks
		so that HTML like <br/> or nested tool-like markup is not detected as a tool.
		Same length is preserved so indices stay aligned with the original text."""
		# Build pattern for sensitive blocks (case-insensitive, DOTALL)
		tags = '|'.join(self._SENSITIVE_TAGS)
		pat = re.compile(r'(<(?:' + tags + r')>)(.*?)(</(?:' + tags + r')>)', re.I | re.DOTALL)

		def _mask(m):
			open_tag = m.group(1)
			inner = m.group(2)
			close_tag = m.group(3)
			# Hide < and > inside — replaces them char-for-char so length is unchanged
			masked_inner = inner.replace('<', '_').replace('>', '_')
			return open_tag + masked_inner + close_tag

		return pat.sub(_mask, text)

	def ParseTextToolInvocation(self, text):
		# Parse XML-style tool invocations like: <ReadFile><fileName>test.txt</fileName></ReadFile>
		# Also handles self-closing tags: <listTools/>
		# Returns: [{'name':'ReadFile', 'parameters':{'fileName':'test.txt'}}, ...]
		#
		# Strip comments/think blocks first — they are NOT new tool invocations
		text = self._strip_ignored_xml(text)
		# Mask sensitive blocks to avoid false positives inside <replacement> etc.
		masked = self._mask_sensitive_blocks(text)
		masked_lower = masked.lower()
		#
		# First collect regular (open/close) tools on the masked text, tracking
		# their spans so self-closing tags inside them can be ignored (fixes <br/> inside replacement).
		outer_results = []
		outer_intervals = []  # (start, end) in masked/original coordinates (same length)
		i = 0
		while i < len(masked):
			open_match = re.search(r'<(\w+)>', masked[i:])
			if not open_match:
				break
			toolName = open_match.group(1)
			tool_start = i + open_match.start()
			inner_start = i + open_match.end()
			close_tag = '</{}>'.format(toolName)
			close_tag_lower = '</{}>'.format(toolName.lower())
			pos = masked_lower.find(close_tag_lower, inner_start)
			if pos == -1:
				pos = masked.find(close_tag, inner_start)
			if pos == -1:
				i = inner_start
				continue
			# Extract inner content from ORIGINAL text (so <br/> is preserved for the tool)
			inner_content = text[inner_start:pos]
			params = self._parse_inner_params(inner_content)
			outer_results.append({
				'name': toolName,
				'parameters': params
			})
			close_end = pos + len(close_tag)
			outer_intervals.append((tool_start, close_end))
			i = close_end
		#
		# Self-closing tags — run on masked text and skip those inside any outer tool.
		self_closing = []
		for m in re.finditer(r'<(\w+)\s*/>', masked):
			toolName = m.group(1)
			s, e = m.span()
			inside = any(s >= o_s and e <= o_e for o_s, o_e in outer_intervals)
			if inside:
				continue
			self_closing.append({
				'name': toolName,
				'parameters': {}
			})
		# Preserve original ordering: self-closing first (as before), then outer.
		return self_closing + outer_results

	def _strip_ignored_xml(self, text):
		# Strip HTML comments first — the model may regurgitate HISTORY.md which
		# contains old tool calls embedded in <!-- ... --> blocks. These are NOT
		# new tool invocations and should not be detected.
		text = re.sub(r'<!--.*?-->', '', text, flags=re.DOTALL)
		#
		# Strip <think>...</think> tags — the model may include these in the
		# content field (separate from the native thinking API).  They should
		# NOT be treated as tool calls.  Once <think> opens, everything until
		# </think> is concatenated into the buffer (nested <think> is data);
		# only the closing tag stops it.  Handles case variants, attributes,
		# orphan closers, and unclosed blocks at the end.
		text = re.sub(r'<think\b[^>]*>.*?</think\s*>', '', text, flags=re.I | re.DOTALL)
		text = re.sub(r'</think\s*>', '', text, flags=re.I)
		text = re.sub(r'<think\b[^>]*>.*', '', text, flags=re.I | re.DOTALL)
		return text

	def _parse_self_closing(self, text):
		# Find all self-closing tags: <TagName/>
		results = []
		self_closing_pattern = r'<(\w+)\s*/>'
		for match in re.finditer(self_closing_pattern, text):
			toolName = match.group(1)
			results.append({
				'name': toolName,
				'parameters': {}
			})
		return results

	# Canonical param names (lowercased -> canonical) for case-insensitive handling
	_PARAM_CANONICAL = {
		'filename': 'fileName',
		'fromline': 'fromLine',
		'toline': 'toLine',
		'replacement': 'replacement',
		'contentoffile': 'contentOfFile',
		'content': 'content',
		'pattern': 'pattern',
		'path': 'path',
		'depth': 'depth',
		'showhidden': 'showHidden',
		'file1': 'file1',
		'file2': 'file2',
		'unified': 'unified',
		'lines': 'lines',
		'offset': 'offset',
		'max_chars': 'max_chars',
		'maxchars': 'max_chars',
		'linenumbers': 'lineNumbers',
		'transient': 'transient',
		'confirmed': 'confirmed',
		'fromlinenumber': 'fromLineNumber',
		'frompagenumber': 'fromPage',
		'topage': 'toPage',
		'overwrite': 'overwrite',
		'inplace': 'inplace',
		'url': 'url',
		'js': 'js',
		'browser': 'browser',
		'text': 'text',
		'links': 'links',
		'source': 'source',
		'screenshot': 'screenshot',
		'wait': 'wait',
		'selector': 'selector',
		'sitescript': 'siteScript',
		'site': 'site',
		'script': 'script',
		'action': 'action',
		'params': 'params',
		'info': 'info',
		'title': 'title',
		'limit': 'limit',
		'full': 'full',
		'format': 'format',
		'timezone': 'timezone',
		'numeric': 'numeric',
		'reverse': 'reverse',
		'unique': 'unique',
		'recursive': 'recursive',
		'prompt': 'prompt',
		'operation': 'operation',
		'width': 'width',
		'height': 'height',
		'output': 'output',
		'arg1': 'arg1',
		'arg2': 'arg2',
		'arg3': 'arg3',
		'arg4': 'arg4',
		'arg5': 'arg5',
		'args': 'args',
		'model': 'model',
		'seed': 'seed',
		'steps': 'steps',
		'prompt_prefix': 'prompt_prefix',
	}

	def _normalize_param_name(self, raw_name):
		low = raw_name.lower()
		return self._PARAM_CANONICAL.get(low, raw_name)

	def _parse_inner_params(self, inner_content):
		params = {}
		for pm in re.finditer(r'<(\w+)>(.*?)</\1>', inner_content, re.DOTALL | re.IGNORECASE):
			raw_name = pm.group(1)
			raw = pm.group(2)
			canonical = self._normalize_param_name(raw_name)
			# Sensitive tags keep raw (no strip) — check case-insensitively
			is_sensitive = canonical.lower() in ('replacement', 'contentoffile', 'content')
			val = raw if is_sensitive else raw.strip('\n').rstrip('\r')
			params[canonical] = val
			if canonical != raw_name:
				params[raw_name] = val
			# Alias: <content> should also populate contentOfFile for file tools
			if canonical == 'content':
				params['contentOfFile'] = val
				if 'contentOfFile' not in params:
					pass
			if canonical == 'contentOfFile':
				# also expose as 'content' for tips etc where alias might be expected
				if 'content' not in params or params['content'] != val:
					# keep both, but prefer original mapping
					pass
		return params
	
	#
	def CheckJobDone(self, text):
		# Check if response contains <job_done/> or <job_done></job_done>
		pattern1 = r'<job_done\s*/?>'
		pattern2 = r'<job_done>.*?</job_done>'
		#
		if re.search(pattern1, text, re.IGNORECASE) or re.search(pattern2, text, re.IGNORECASE):
			return True
		return False
	
	#
	def ExtractToolResult(self, text):
		# Remove all tool invocations from text, return clean text
		# Used to get the actual response without XML tool calls
		#import re
		#
		# Remove self-closing tags
		text = re.sub(r'<\w+\s*/>', '', text)
		#
		# Remove opening and closing tags with content (greedy match to handle nested same-name tags)
		text = re.sub(r'<(\w+)>.*?</\1>', '', text, flags=re.DOTALL | re.IGNORECASE)
		# Remove any remaining orphaned closing tags
		text = re.sub(r'</\w+>', '', text)
		#
		return text.strip()
	
	#
	def _format_action(self, toolName, params):
		"""Return a human-readable action description for a tool invocation."""
		formatter = _ACTION_FORMATTERS.get(toolName)
		if formatter:
			return formatter(params)
		if toolName in _PLAN_TOOLS:
			title = params.get('title', params.get('instruction', ''))
			if title:
				return "{}: {}".format(toolName, title[:60])
			return "{}".format(toolName)
		params_str = ', '.join(['{}={}'.format(k, v) for k, v in params.items()])
		return "{} {}".format(toolName, params_str if params_str else '')

#

def _format_ReplaceLine(params):
	fileName = params.get('fileName', '?')
	fl = params.get('fromLine', '?')
	tl = params.get('toLine', fl)
	return "Editing '{}' lines {}-{}".format(fileName, fl, tl)

def _format_WriteFile(params):
	fileName = params.get('fileName', '?')
	content = params.get('contentOfFile', '')
	return "Writing {} bytes to '{}'".format(len(content), fileName)

def _format_AppendFile(params):
	fileName = params.get('fileName', '?')
	fl = params.get('fromLineNumber', '-1')
	if fl is None or fl == -1 or str(fl) == '-1':
		fl = 'end'
	elif str(fl) == '0':
		fl = 'start'
	else:
		fl = 'line {}'.format(fl)
	content = params.get('contentOfFile', '')
	return "Appending {} bytes to '{}' at {}".format(len(content), fileName, fl)

def _format_CreateFile(params):
	fileName = params.get('fileName', '?')
	return "Creating new file '{}'".format(fileName)

def _format_ReadFile(params):
	fileName = params.get('fileName', '?')
	return "Reading '{}'".format(fileName)

def _format_Terminal(params):
	args = [params.get('arg{}'.format(i), '') for i in range(1, 6)]
	args = [a for a in args if a]
	return "$ {}".format(' '.join(args)) if args else "Running terminal command"

def _format_WWW(params):
	url = params.get('url', '?')
	return "Fetching: {}".format(url)

def _format_Grep(params):
	pat = params.get('pattern', '?')
	fn = params.get('fileName', '')
	return "Searching '{}' in {}".format(pat, fn if fn else 'all files')

def _format_listTools(params):
	return "Listing available tools"

def _format_TreeView(params):
	path = params.get('path', '.')
	depth = params.get('depth', '3')
	return "Tree view of '{}' (depth={})".format(path, depth)

def _format_List(params):
	path = params.get('path', '.')
	return "Listing '{}'".format(path)

def _format_Find(params):
	pat = params.get('pattern', '*')
	path = params.get('path', '.')
	return "Finding '{}' in '{}'".format(pat, path)

def _format_ExecuteScript(params):
	fn = params.get('fileName', '?')
	args = params.get('args', '')
	return "Running script '{}' {}".format(fn, args)

def _format_Head(params):
	fn = params.get('fileName', '?')
	n = params.get('lines', '10')
	return "First {} lines of '{}'".format(n, fn)

def _format_Tail(params):
	fn = params.get('fileName', '?')
	n = params.get('lines', '10')
	return "Last {} lines of '{}'".format(n, fn)

def _format_Sed(params):
	pat = params.get('pattern', '?')
	fn = params.get('fileName', '?')
	return "Replacing '{}' in '{}'".format(pat, fn)

def _format_Diff(params):
	f1 = params.get('file1', '?')
	f2 = params.get('file2', '?')
	return "Comparing '{}' vs '{}'".format(f1, f2)

def _format_Sort(params):
	fn = params.get('fileName', '?')
	return "Sorting '{}'".format(fn)

def _format_SaveTip(params):
	title = params.get('title', '?')
	return "Saving tip '{}'".format(title)

def _format_GetTip(params):
	title = params.get('title', '?')
	return "Loading tip '{}'".format(title)

def _format_ListTips(params):
	return "Listing saved tips"

def _format_DeleteTip(params):
	title = params.get('title', '?')
	return "Deleting tip '{}'".format(title)

def _format_ReinsertTip(params):
	title = params.get('title', '?')
	return "Reinserting tip '{}' into context".format(title)

_ACTION_FORMATTERS = {
	'ReplaceLine'    : _format_ReplaceLine,
	'WriteFile'      : _format_WriteFile,
	'AppendFile'     : _format_AppendFile,
	'CreateFile'     : _format_CreateFile,
	'ReadFile'       : _format_ReadFile,
	'Terminal'       : _format_Terminal,
	'WWW'            : _format_WWW,
	'Grep'           : _format_Grep,
	'listTools'      : _format_listTools,
	'TreeView'       : _format_TreeView,
	'List'           : _format_List,
	'Find'           : _format_Find,
	'ExecuteScript'  : _format_ExecuteScript,
	'Head'           : _format_Head,
	'Tail'           : _format_Tail,
	'Sed'            : _format_Sed,
	'Diff'           : _format_Diff,
	'Sort'           : _format_Sort,
	'SaveTip'        : _format_SaveTip,
	'GetTip'         : _format_GetTip,
	'ListTips'       : _format_ListTips,
	'DeleteTip'      : _format_DeleteTip,
	'ReinsertTip'    : _format_ReinsertTip,
}

_PLAN_TOOLS = ('createTask', 'createPlan', 'deleteTask', 'deletePlan', 'deleteDraft',
	'deleteAllPlans', 'updateTask', 'viewTask', 'listTasks', 'nextTask',
	'jobDone', 'planDone', 'startBuild', 'LogProgress', 'CreatePlan', 'CreateTask', 'AppendTask')
	#
