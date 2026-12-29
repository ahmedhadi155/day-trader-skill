#!/usr/bin/env python3
"""PreToolUse hook: anything that approves or publishes asks the supervisor first.

A guardrail against an agent skipping the step, not a sandbox. The final gate
is the pull request that only the supervisor merges.
"""

import json
import re
import sys

COMMAND = re.compile(r"board\.py[\"']?\s+(approve|publish)\b|\bgit\b[^|;&]*\bpush\b|\bgh\s+(pr\s+merge|api|release)\b"
                     r"|((?<!\.claude/)skills/|board/tasks\.json)")
PROTECTED = re.compile(r"(^|/)(skills/(?!company/)|board/tasks\.json$|\.claude/(hooks/|settings))")


def reason(event):
    tool = event.get("tool_name", "")
    data = event.get("tool_input") or {}
    if tool == "Bash" and COMMAND.search(data.get("command", "")):
        return "هذا أمر موافقة أو نشر. وافق فقط إذا أنت طلبته."
    if tool in ("Write", "Edit") and PROTECTED.search(data.get("file_path", "").replace("\\", "/")):
        return "تعديل على المنشور أو على قفل الموافقة. وافق فقط إذا أنت طلبته."
    return None


def main():
    why = reason(json.load(sys.stdin))
    if why:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask",
                                                 "permissionDecisionReason": why}}))


if __name__ == "__main__":
    main()
