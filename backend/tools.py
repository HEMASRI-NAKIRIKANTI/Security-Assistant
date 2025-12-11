
import json
import sqlite3
import logging
from pathlib import Path
import contextvars

logger = logging.getLogger(__name__)

# Context variable to hold per-request tool call logs
_call_log_var: contextvars.ContextVar[list] = contextvars.ContextVar("call_log", default=None)

def start_call_log():
    """Initialize a per-request call log list and return it."""
    lst: list = []
    _call_log_var.set(lst)
    return lst

def get_call_log():
    lst = _call_log_var.get()
    return lst if lst is not None else []

def append_call(tool: str, inp, outp):
    lst = _call_log_var.get()
    if lst is None:
        # not initialized; create transient list (best-effort)
        lst = []
        _call_log_var.set(lst)
    try:
        lst.append({"tool": tool, "input": inp, "output": outp})
    except Exception:
        logger.exception("Failed to append tool call to log")

def get_scan_results(project_id: str):
    path = Path(__file__).resolve().parent / "scan_results.json"
    with open(path, encoding="utf-8") as f:
        result = json.load(f).get(project_id, {"error": "project not found"})
    append_call("get_scan_results", project_id, result)
    return result

def create_ticket(severity: str, desc: str) -> dict:
    """Create a security ticket with a severity level and description.
    
    Args:
        severity: Severity level ('low', 'medium', 'high', 'critical')
        desc: Detailed description of the issue
        
    Returns:
        Dictionary with ticket creation status
    """
    db_path = Path(__file__).resolve().parent / "tickets.db"
    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()
    cur.execute("""CREATE TABLE IF NOT EXISTS tickets(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        severity TEXT,
        description TEXT
    )""")
    cur.execute("INSERT INTO tickets(severity, description) VALUES(?, ?)", (severity, desc))
    conn.commit()
    conn.close()
    result = {"status": "ticket_created", "severity": severity, "desc": desc}
    append_call("create_ticket", {"severity": severity, "desc": desc}, result)
    return result

def get_cve_info(cve_id: str):
    # Prefer a simple text dataset `cve_data.txt` (human readable), fallback to JSON
    base = Path(__file__).resolve().parent
    txt_path = base / "cve_data.txt"
    if txt_path.exists():
        try:
            content = txt_path.read_text(encoding="utf-8")
            # Simple parser: entries separated by a blank line, first line is CVE id,
            # following lines are `Key: Value` pairs.
            entries = {}
            cur_id = None
            cur = None
            for line in content.splitlines():
                line = line.strip()
                if not line:
                    if cur_id and cur is not None:
                        entries[cur_id] = cur
                    cur_id = None
                    cur = None
                    continue
                if cur_id is None:
                    # first non-blank line for an entry is the CVE id
                    cur_id = line.strip()
                    # normalize stored id to upper-case for robust lookup
                    cur_id = cur_id.upper()
                    cur = {}
                    continue
                # parse Key: Value into the current dict
                if ":" in line and cur is not None:
                    k, v = line.split(":", 1)
                    cur[k.strip().lower()] = v.strip()
            # final flush
            if cur_id and cur is not None:
                entries[cur_id] = cur

            # Normalize lookup to upper-case
            lookup_id = cve_id.strip().upper()
            result = entries.get(lookup_id, {"error": "CVE not found"})
            append_call("get_cve_info", cve_id, result)
            return result
        except Exception:
            # fallthrough to json
            append_call("get_cve_info", cve_id, {"error": "parser failure"})

    # Fallback to JSON data
    path = base / "cve_data.json"
    if path.exists():
        with open(path, encoding="utf-8") as f:
            result = json.load(f).get(cve_id, {"error": "CVE not found"})
        append_call("get_cve_info", cve_id, result)
        return result

    # Not found
    result = {"error": "CVE dataset not found"}
    append_call("get_cve_info", cve_id, result)
    return result
