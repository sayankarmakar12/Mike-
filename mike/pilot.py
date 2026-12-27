"""Pilot mode for Mike: Windows UI Automation driven by natural language commands.

Copyright (c) 2026 Sayan. All Rights Reserved.
"""

from __future__ import annotations

import logging
import re
import sys
import time
from typing import Any

from mike.tools import log_action, tool_open_app, tool_open_website

logger = logging.getLogger("mike.pilot")

STATE: dict[str, Any] = {"active": False, "status": "idle", "last_command": ""}

_CMD_RE = re.compile(
    r"^(?P<verb>open|click|type|press|scroll|wait|done)\b\s*(?P<rest>.*)$",
    re.I,
)
_QUOTED_RE = re.compile(r'"((?:[^"\\]|\\.)*)"')


def parse_command(line: str) -> tuple[str, str] | None:
    """Parse one Pilot instruction line into (verb, argument)."""
    clean = line.strip().strip("`").strip()
    m = _CMD_RE.match(clean)
    if not m:
        return None
    verb = m.group("verb").lower()
    rest = m.group("rest").strip()
    q = _QUOTED_RE.search(rest)
    arg = q.group(1).replace('\\"', '"') if q else rest
    return verb, arg


def list_active_controls(limit: int = 40) -> list[dict[str, str]]:
    """List visible controls in the foreground Windows window."""
    if sys.platform != "win32":
        return []
    try:
        import uiautomation as auto

        win = auto.GetForegroundControl()
        if not win:
            return []
        items: list[dict[str, str]] = []
        for ctrl, _depth in auto.WalkControl(win, maxDepth=4):
            name = (ctrl.Name or "").strip()
            ctype = (ctrl.ControlTypeName or "").replace("Control", "")
            if name and ctype in ("Button", "Edit", "MenuItem", "TabItem", "Hyperlink", "ListItem"):
                items.append({"type": ctype, "name": name[:80]})
            if len(items) >= limit:
                break
        return items
    except Exception as exc:
        logger.debug("Control scan failed: %s", exc)
        return []


def execute_command(line: str) -> str:
    """Execute one validated Pilot action on Windows."""
    parsed = parse_command(line)
    if not parsed:
        return f"Ignored unrecognized command: {line}"
    verb, arg = parsed
    STATE.update(status=f"{verb}: {arg[:40]}", last_command=line)

    if verb == "open":
        if "." in arg and " " not in arg:
            res = tool_open_website(arg)
        else:
            res = tool_open_app(arg)
    elif verb == "wait":
        ms = min(max(int(arg) if arg.isdigit() else 500, 100), 3000)
        time.sleep(ms / 1000.0)
        res = f"Waited {ms} ms."
    elif verb == "done":
        STATE["status"] = "idle"
        res = arg or "Done."
    elif sys.platform != "win32":
        res = "Interactive Pilot control requires Windows."
    else:
        try:
            import uiautomation as auto

            if verb == "click":
                ctrl = auto.GetForegroundControl().Control(Name=arg)
                if ctrl.Exists(1, 0.2):
                    ctrl.Click()
                    res = f"Clicked '{arg}'."
                else:
                    res = f"Control '{arg}' not found in active window."
            elif verb == "type":
                auto.SendKeys(arg)
                res = f"Typed text ({len(arg)} chars)."
            elif verb == "press":
                auto.SendKeys("{" + arg.upper() + "}")
                res = f"Pressed {arg}."
            elif verb == "scroll":
                if "up" in arg.lower():
                    auto.WheelUp(3)
                else:
                    auto.WheelDown(3)
                res = f"Scrolled {arg or 'down'}."
            else:
                res = f"Unsupported Pilot verb: {verb}"
        except Exception as exc:
            res = f"Pilot error: {exc}"

    log_action("pilot", {"command": line}, res)
    return res
