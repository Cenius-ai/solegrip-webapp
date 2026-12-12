#!/usr/bin/env python3
"""SoleGrip - the bench tracker for resoling jobs, last sizes and leather gauges.

One file, standard library only (Python 3.9+). Everything is stored in a single
JSON document at $SOLEGRIP_HOME/store.json (default ~/.solegrip/store.json),
written atomically so an interrupted command can never leave a half-written
file behind. No network, no daemon, one process per command.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import hmac
import json
import os
import secrets
import sys
import tempfile
from collections.abc import Callable, Sequence
from datetime import date, datetime
from typing import Any

# ---------------------------------------------------------------------------
# Design tokens - the single source of truth for how SoleGrip looks.
# Direction: calm-precise / mono / compact / terminal-dark.
#   accent        oklch(0.58 0.12 194)  ==  #008f8f
#   rule          box-drawing, one record per aligned row
#   signal        status is always spelled out; colour is never the only cue
# ---------------------------------------------------------------------------
ACCENT_OKLCH = "oklch(0.58 0.12 194)"
ACCENT_HEX = "#008f8f"
RULE = "\u2500"  # box-drawing horizontal
ANSI_ACCENT = "\x1b[38;2;0;143;143m"
ANSI_MUTED = "\x1b[38;2;139;154;154m"
ANSI_RESET = "\x1b[0m"

VERSION = "1.0.0"
STORE_VERSION = 1

JOB_STATUSES: tuple[str, ...] = ("intake", "in-progress", "done", "picked-up")
OPEN_STATUSES: tuple[str, ...] = ("intake", "in-progress")
SIZE_SYSTEMS: tuple[str, ...] = ("UK", "US", "EU")
THICKNESS_MIN = 0.1
THICKNESS_MAX = 10.0
PBKDF2_ROUNDS = 120_000

EMPTY_JOBS = (
    'no jobs yet - add one with: solegrip.py jobs add '
    '--customer "Ana" --shoe "Red Wing 875" --due 2025-06-01'
)
EMPTY_LASTS = (
    "no lasts yet - add one with: solegrip.py sizes add "
    "--id LAST-A --system UK --size 9 --width E"
)
EMPTY_GAUGES = "no readings yet - log one with: solegrip.py gauges log --hide H7 --thick 1.4"
LOCK_UNSET = "lock: not set - writes are open; set one with: solegrip.py lock set --passcode ****"


class CliError(Exception):
    """A user error: printed as one line on stderr, exit code 2."""


# ---------------------------------------------------------------------------
# Store
# ---------------------------------------------------------------------------
def store_dir() -> str:
    """Directory holding store.json; $SOLEGRIP_HOME wins, else ~/.solegrip."""
    return os.path.expanduser(os.environ.get("SOLEGRIP_HOME") or "~/.solegrip")


def store_path() -> str:
    return os.path.join(store_dir(), "store.json")


def empty_store() -> dict[str, Any]:
    return {
        "meta": {
            "version": STORE_VERSION,
            "next_job_id": 1,
            "next_gauge_id": 1,
            "passcode_salt": None,
            "passcode_sha256": None,
            "lock_set_at": None,
        },
        "jobs": [],
        "lasts": [],
        "gauges": [],
    }


def _unreadable() -> CliError:
    return CliError("store file is unreadable")


def _normalise(raw: Any) -> dict[str, Any]:
    """Return a well-formed store or raise; never silently drop user data."""
    if not isinstance(raw, dict):
        raise _unreadable()
    raw_meta = raw.get("meta", {})
    if not isinstance(raw_meta, dict):
        raise _unreadable()
    store = empty_store()
    for key, value in raw_meta.items():
        if key in store["meta"]:
            store["meta"][key] = value
    for key in ("jobs", "lasts", "gauges"):
        rows = raw.get(key, [])
        if not isinstance(rows, list):
            raise _unreadable()
        if not all(isinstance(row, dict) for row in rows):
            raise _unreadable()
        store[key] = rows
    # Repair sequence counters left behind by a hand-edited store.
    job_ids = [row.get("id") for row in store["jobs"] if isinstance(row.get("id"), int)]
    gauge_ids = [row.get("id") for row in store["gauges"] if isinstance(row.get("id"), int)]
    next_job = store["meta"].get("next_job_id")
    if not isinstance(next_job, int) or next_job <= max(job_ids, default=0):
        store["meta"]["next_job_id"] = max(job_ids, default=0) + 1
    next_gauge = store["meta"].get("next_gauge_id")
    if not isinstance(next_gauge, int) or next_gauge <= max(gauge_ids, default=0):
        store["meta"]["next_gauge_id"] = max(gauge_ids, default=0) + 1
    return store


def load_store() -> dict[str, Any]:
    path = store_path()
    if not os.path.exists(path):
        return empty_store()
    try:
        with open(path, "r", encoding="utf-8") as handle:
            raw = json.load(handle)
    except (OSError, ValueError):
        raise _unreadable()
    return _normalise(raw)


def save_store(store: dict[str, Any]) -> None:
    """Atomic write: tempfile in the same directory, fsync, then os.replace."""
    directory = store_dir()
    tmp_name = ""
    try:
        os.makedirs(directory, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=directory, prefix=".store-",
            suffix=".json", delete=False,
        ) as handle:
            tmp_name = handle.name
            json.dump(store, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, store_path())
    except OSError:
        if tmp_name and os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise CliError("cannot write store file at %s" % store_path())


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat()


def pretty_time(stamp: str | None) -> str:
    if not stamp:
        return "unknown"
    try:
        return datetime.fromisoformat(stamp).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return str(stamp)


def require_text(value: str | None, flag: str) -> str:
    text = (value or "").strip()
    if not text:
        raise CliError("%s is required" % flag)
    return text


def parse_iso_date(value: str | None, flag: str) -> str:
    text = (value or "").strip()
    if len(text) == 10 and text[4] == "-" and text[7] == "-":
        try:
            return date.fromisoformat(text).isoformat()
        except ValueError:
            pass
    raise CliError("%s must be a date like 2025-06-01" % flag)


def parse_int(value: str | None, flag: str) -> int:
    text = (value or "").strip()
    if not text:
        raise CliError("%s is required" % flag)
    try:
        return int(text)
    except ValueError:
        raise CliError("%s must be a whole number" % flag)


def parse_thickness(value: str | None) -> float:
    text = (value or "").strip()
    if not text:
        raise CliError("--thick is required")
    try:
        number = float(text)
    except ValueError:
        raise CliError("--thick must be a number")
    if not THICKNESS_MIN <= number <= THICKNESS_MAX:
        raise CliError("--thick must be between 0.1 and 10.0 mm")
    return round(number, 2)


def parse_size(value: str | None) -> float:
    text = (value or "").strip()
    if not text:
        raise CliError("--size is required")
    try:
        return float(text)
    except ValueError:
        raise CliError("--size must be a number")


def format_decimal(number: float) -> str:
    """9.0 -> '9', 9.5 -> '9.5', 1.40 -> '1.4'."""
    text = ("%.2f" % float(number)).rstrip("0").rstrip(".")
    return text or "0"


def plural(count: int, one: str, many: str) -> str:
    return "%d %s" % (count, one if count == 1 else many)


def days_until(due: str, today: date) -> str:
    try:
        return str((date.fromisoformat(due) - today).days)
    except (TypeError, ValueError):
        return "?"


def _color_enabled() -> bool:
    return sys.stdout.isatty() and not os.environ.get("NO_COLOR")


def paint(text: str, tone: str) -> str:
    if not tone or not _color_enabled():
        return text
    code = ANSI_ACCENT if tone == "accent" else ANSI_MUTED
    return "%s%s%s" % (code, text, ANSI_RESET)


Cell = tuple[str, str]  # (text, tone) - tone is "", "accent" or "muted"


def cell(text: str, tone: str = "") -> Cell:
    return (text, tone)


def render_table(
    title: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[Cell]],
    aligns: Sequence[str],
) -> str:
    """Fixed-column table: title, header row, box-drawing rule, one row per record."""
    widths: list[int] = [len(head) for head in headers]
    for row in rows:
        for index, (text, _tone) in enumerate(row):
            widths[index] = max(widths[index], len(text))

    def pad(text: str, index: int) -> str:
        if aligns[index] == "right":
            return text.rjust(widths[index])
        return text.ljust(widths[index])

    lines = [paint(title, "accent")]
    lines.append("  ".join(pad(head, index) for index, head in enumerate(headers)).rstrip())
    lines.append("  ".join(RULE * widths[index] for index in range(len(headers))))
    for row in rows:
        rendered = "  ".join(
            paint(pad(text, index), tone) for index, (text, tone) in enumerate(row)
        )
        lines.append(rendered.rstrip())
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Owner passcode
# ---------------------------------------------------------------------------
def hash_passcode(passcode: str, salt_hex: str) -> str:
    salt = bytes.fromhex(salt_hex)
    return hashlib.pbkdf2_hmac("sha256", passcode.encode("utf-8"), salt, PBKDF2_ROUNDS).hex()


def verify_passcode(meta: dict[str, Any], supplied: str) -> bool:
    salt = meta.get("passcode_salt")
    expected = meta.get("passcode_sha256")
    if not isinstance(salt, str) or not isinstance(expected, str):
        return False
    try:
        candidate = hash_passcode(supplied, salt)
    except ValueError:
        return False
    return hmac.compare_digest(candidate, expected)


def lock_is_set(store: dict[str, Any]) -> bool:
    return bool(store["meta"].get("passcode_sha256"))


def require_unlocked(store: dict[str, Any], args: argparse.Namespace) -> None:
    """Gate write commands once a passcode is set; reads stay open."""
    if not lock_is_set(store):
        return
    supplied = getattr(args, "passcode", None) or os.environ.get("SOLEGRIP_PASSCODE") or ""
    if not supplied:
        raise CliError("passcode required")
    if not verify_passcode(store["meta"], supplied):
        raise CliError("passcode does not match")


# ---------------------------------------------------------------------------
# jobs
# ---------------------------------------------------------------------------
def cmd_jobs_add(args: argparse.Namespace) -> int:
    store = load_store()
    require_unlocked(store, args)
    customer = require_text(args.customer, "--customer")
    shoe = require_text(args.shoe, "--shoe")
    due = parse_iso_date(args.due, "--due")
    job = {
        "id": int(store["meta"]["next_job_id"]),
        "customer": customer,
        "shoe": shoe,
        "due": due,
        "status": "intake",
        "created_at": now_iso(),
    }
    store["meta"]["next_job_id"] = job["id"] + 1
    store["jobs"].append(job)
    save_store(store)
    print(job["id"])
    return 0


def cmd_jobs_list(_args: argparse.Namespace) -> int:
    store = load_store()
    jobs = sorted(store["jobs"], key=lambda job: job.get("id", 0))
    if not jobs:
        print(EMPTY_JOBS)
        return 0
    today = date.today()
    rows: list[list[Cell]] = []
    for job in jobs:
        status = str(job.get("status", "intake"))
        is_open = status in OPEN_STATUSES
        rows.append([
            cell(str(job.get("id", "?"))),
            cell(str(job.get("customer", ""))),
            cell(str(job.get("shoe", ""))),
            cell(str(job.get("due", ""))),
            cell(days_until(str(job.get("due", "")), today) if is_open else ""),
            cell(status, "accent" if is_open else "muted"),
        ])
    open_count = sum(1 for job in jobs if job.get("status") in OPEN_STATUSES)
    title = "jobs - %d open, %d closed" % (open_count, len(jobs) - open_count)
    print(render_table(
        title,
        ("ID", "CUSTOMER", "SHOE", "DUE", "DAYS", "STATUS"),
        rows,
        ("right", "left", "left", "left", "right", "left"),
    ))
    return 0


def cmd_jobs_status(args: argparse.Namespace) -> int:
    store = load_store()
    require_unlocked(store, args)
    job_id = parse_int(args.id, "--id")
    wanted = (args.set or "").strip()
    if wanted not in JOB_STATUSES:
        raise CliError("status must be one of %s" % ", ".join(JOB_STATUSES))
    job = next((row for row in store["jobs"] if row.get("id") == job_id), None)
    if job is None:
        raise CliError("no job with id %d" % job_id)
    job["status"] = wanted
    save_store(store)
    print(wanted)
    return 0


# ---------------------------------------------------------------------------
# sizes
# ---------------------------------------------------------------------------
def cmd_sizes_add(args: argparse.Namespace) -> int:
    store = load_store()
    require_unlocked(store, args)
    last_id = require_text(args.id, "--id")
    system = (args.system or "").strip().upper()
    if system not in SIZE_SYSTEMS:
        raise CliError("--system must be one of %s" % ", ".join(SIZE_SYSTEMS))
    size = parse_size(args.size)
    width = require_text(args.width, "--width")
    if not 1 <= len(width) <= 3:
        raise CliError("--width must be 1-3 characters")
    existing = next((row for row in store["lasts"] if row.get("id") == last_id), None)
    if existing is not None and not args.update:
        raise CliError("last %s already exists - use --update to change it" % last_id)
    if existing is None and args.update:
        raise CliError("no last with id %s" % last_id)
    record = {
        "id": last_id,
        "system": system,
        "size": size,
        "width": width.upper(),
        "updated_at": now_iso(),
    }
    if existing is None:
        store["lasts"].append(record)
    else:
        existing.update(record)
    store["lasts"].sort(key=lambda row: str(row.get("id", "")))
    save_store(store)
    print(last_id)
    return 0


def cmd_sizes_list(_args: argparse.Namespace) -> int:
    store = load_store()
    lasts = sorted(store["lasts"], key=lambda row: str(row.get("id", "")))
    if not lasts:
        print(EMPTY_LASTS)
        return 0
    rows: list[list[Cell]] = []
    for last in lasts:
        updated = str(last.get("updated_at", ""))
        rows.append([
            cell(str(last.get("id", ""))),
            cell(str(last.get("system", ""))),
            cell(format_decimal(last.get("size", 0))),
            cell(str(last.get("width", ""))),
            cell(updated[:10]),
        ])
    print(render_table(
        "lasts - %s on the rack" % plural(len(lasts), "last", "lasts"),
        ("ID", "SYSTEM", "SIZE", "WIDTH", "UPDATED"),
        rows,
        ("left", "left", "right", "left", "left"),
    ))
    return 0


# ---------------------------------------------------------------------------
# gauges
# ---------------------------------------------------------------------------
def cmd_gauges_log(args: argparse.Namespace) -> int:
    store = load_store()
    require_unlocked(store, args)
    hide = require_text(args.hide, "--hide")
    thickness = parse_thickness(args.thick)
    reading_date = parse_iso_date(args.date, "--date") if args.date else date.today().isoformat()
    reading = {
        "id": int(store["meta"]["next_gauge_id"]),
        "hide": hide,
        "thickness_mm": thickness,
        "date": reading_date,
        "created_at": now_iso(),
    }
    store["meta"]["next_gauge_id"] = reading["id"] + 1
    store["gauges"].append(reading)
    save_store(store)
    print(reading["id"])
    return 0


def cmd_gauges_list(_args: argparse.Namespace) -> int:
    store = load_store()
    gauges = sorted(store["gauges"], key=lambda row: row.get("id", 0))
    if not gauges:
        print(EMPTY_GAUGES)
        return 0
    rows: list[list[Cell]] = []
    for reading in gauges:
        try:
            thickness = "%.1f mm" % float(reading.get("thickness_mm", 0))
        except (TypeError, ValueError):
            thickness = "? mm"
        rows.append([
            cell(str(reading.get("id", "?"))),
            cell(str(reading.get("hide", ""))),
            cell(thickness),
            cell(str(reading.get("date", ""))),
        ])
    print(render_table(
        "gauges - %s logged" % plural(len(gauges), "reading", "readings"),
        ("ID", "HIDE", "THICKNESS", "DATE"),
        rows,
        ("right", "left", "right", "left"),
    ))
    return 0


def cmd_gauges_delete(args: argparse.Namespace) -> int:
    store = load_store()
    require_unlocked(store, args)
    reading_id = parse_int(args.id, "--id")
    remaining = [row for row in store["gauges"] if row.get("id") != reading_id]
    if len(remaining) == len(store["gauges"]):
        raise CliError("no reading with id %d" % reading_id)
    store["gauges"] = remaining
    save_store(store)
    print("deleted reading %d" % reading_id)
    return 0


# ---------------------------------------------------------------------------
# lock
# ---------------------------------------------------------------------------
def cmd_lock_set(args: argparse.Namespace) -> int:
    store = load_store()
    if args.passcode is None:
        raise CliError("--passcode is required")
    new_passcode = args.passcode.strip()
    if not new_passcode:
        raise CliError("--passcode must not be blank")
    if lock_is_set(store):
        current = args.current or os.environ.get("SOLEGRIP_PASSCODE") or ""
        if not current:
            raise CliError("passcode required")
        if not verify_passcode(store["meta"], current):
            raise CliError("passcode does not match")
    salt = secrets.token_hex(16)
    store["meta"]["passcode_salt"] = salt
    store["meta"]["passcode_sha256"] = hash_passcode(new_passcode, salt)
    store["meta"]["lock_set_at"] = now_iso()
    save_store(store)
    print("lock: set - since %s" % pretty_time(store["meta"]["lock_set_at"]))
    return 0


def cmd_lock_status(_args: argparse.Namespace) -> int:
    store = load_store()
    if not lock_is_set(store):
        print(LOCK_UNSET)
        return 0
    print("lock: set - since %s" % pretty_time(store["meta"].get("lock_set_at")))
    return 0


# ---------------------------------------------------------------------------
# Command registry + argument specs
# ---------------------------------------------------------------------------
SUMMARIES: dict[tuple[str, str], str] = {
    ("jobs", "add"): "add a resoling job, printing its id",
    ("jobs", "list"): "list every job with its due date, days until due and status",
    ("jobs", "status"): "move a job through intake, in-progress, done or picked-up",
    ("sizes", "add"): "record a last, or change an existing one in place with --update",
    ("sizes", "list"): "list the last-size reference table",
    ("gauges", "log"): "log a leather thickness reading in millimetres",
    ("gauges", "list"): "list the leather thickness log",
    ("gauges", "delete"): "delete a thickness reading by id",
    ("lock", "set"): "set or change the owner passcode that gates write commands",
    ("lock", "status"): "report whether an owner passcode is set",
}

GROUP_SUMMARIES: dict[str, str] = {
    "jobs": "resoling queue: add, list, status",
    "sizes": "last-size reference table: add, list",
    "gauges": "leather thickness log: log, list, delete",
    "lock": "optional owner passcode: set, status",
}

PASSCODE_OPTION = (("--passcode",), {
    "metavar": "CODE",
    "default": None,
    "help": "owner passcode (or set SOLEGRIP_PASSCODE); needed once a lock is set",
})

OPTIONS: dict[tuple[str, str], list[tuple[tuple[str, ...], dict[str, Any]]]] = {
    ("jobs", "add"): [
        (("--customer",), {"metavar": "NAME", "help": "customer name (required)"}),
        (("--shoe",), {"metavar": "SHOE", "help": "the shoe or boot (required)"}),
        (("--due",), {"metavar": "YYYY-MM-DD", "help": "promised pickup date (required)"}),
        PASSCODE_OPTION,
    ],
    ("jobs", "list"): [],
    ("jobs", "status"): [
        (("--id",), {"metavar": "N", "help": "job id"}),
        (("--set",), {"metavar": "STATUS", "help": "one of " + ", ".join(JOB_STATUSES)}),
        PASSCODE_OPTION,
    ],
    ("sizes", "add"): [
        (("--id",), {"metavar": "ID", "help": "your own last id, e.g. LAST-A (required)"}),
        (("--system",), {"metavar": "UK|US|EU", "help": "sizing system (required)"}),
        (("--size",), {"metavar": "N", "help": "size, whole or half, e.g. 9 or 9.5 (required)"}),
        (("--width",), {"metavar": "CODE", "help": "fitting width, 1-3 characters, e.g. E (required)"}),
        (("--update",), {"action": "store_true", "help": "change an existing last in place"}),
        PASSCODE_OPTION,
    ],
    ("sizes", "list"): [],
    ("gauges", "log"): [
        (("--hide",), {"metavar": "CODE", "help": "hide or batch code, e.g. H7 (required)"}),
        (("--thick",), {"metavar": "MM", "help": "thickness in mm, 0.1 to 10.0 (required)"}),
        (("--date",), {"metavar": "YYYY-MM-DD", "help": "reading date, defaults to today"}),
        PASSCODE_OPTION,
    ],
    ("gauges", "list"): [],
    ("gauges", "delete"): [
        (("--id",), {"metavar": "N", "help": "reading id"}),
        PASSCODE_OPTION,
    ],
    ("lock", "set"): [
        (("--passcode",), {"metavar": "CODE", "default": None,
                           "help": "the new passcode (required, never stored in the clear)"}),
        (("--current",), {"metavar": "CODE", "default": None,
                          "help": "the passcode in force now, when changing an existing lock"}),
    ],
    ("lock", "status"): [],
}

HANDLERS: dict[tuple[str, str], Callable[[argparse.Namespace], int]] = {
    ("jobs", "add"): cmd_jobs_add,
    ("jobs", "list"): cmd_jobs_list,
    ("jobs", "status"): cmd_jobs_status,
    ("sizes", "add"): cmd_sizes_add,
    ("sizes", "list"): cmd_sizes_list,
    ("gauges", "log"): cmd_gauges_log,
    ("gauges", "list"): cmd_gauges_list,
    ("gauges", "delete"): cmd_gauges_delete,
    ("lock", "set"): cmd_lock_set,
    ("lock", "status"): cmd_lock_status,
}

EXAMPLES: tuple[str, ...] = (
    'solegrip.py jobs add --customer "Ana Ruiz" --shoe "Red Wing 875" --due 2025-06-01',
    "solegrip.py jobs list",
    "solegrip.py jobs status --id 1 --set in-progress",
    "solegrip.py sizes add --id LAST-A --system UK --size 9.5 --width E",
    "solegrip.py sizes list",
    "solegrip.py gauges log --hide H7 --thick 1.4",
    "solegrip.py gauges list",
    "solegrip.py gauges delete --id 1",
    "solegrip.py lock status",
)


class LeafParser(argparse.ArgumentParser):
    """argparse with SoleGrip's one-line error contract instead of a usage dump."""

    def error(self, message: str) -> None:  # type: ignore[override]
        raise CliError(message)


def build_parser(group: str, name: str) -> argparse.ArgumentParser:
    parser = LeafParser(
        prog="solegrip.py %s %s" % (group, name),
        description=SUMMARIES[(group, name)],
        epilog="\n".join(EXAMPLES[:2]),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    for flags, kwargs in OPTIONS[(group, name)]:
        parser.add_argument(*flags, **kwargs)
    return parser


def group_help(group: str) -> str:
    lines = ["usage: solegrip.py %s <command> [options]" % group, "", GROUP_SUMMARIES[group], "", "commands:"]
    for (summary_group, name), summary in SUMMARIES.items():
        if summary_group != group:
            continue
        lines.append("  %-8s %s" % (name, summary))
    lines.append("")
    lines.append("run 'solegrip.py %s <command> --help' for the flags" % group)
    return "\n".join(lines)


def root_help() -> str:
    lines = [
        "usage: solegrip.py <group> <command> [options]",
        "",
        "SoleGrip - the bench tracker for resoling jobs, last sizes and leather gauges.",
        "Everything lives in $SOLEGRIP_HOME/store.json (default ~/.solegrip/store.json).",
        "",
        "groups:",
    ]
    for group, summary in GROUP_SUMMARIES.items():
        lines.append("  %-8s %s" % (group, summary))
    lines.extend(["", "examples:"])
    lines.extend("  " + example for example in EXAMPLES)
    lines.extend([
        "",
        "exit codes:",
        "  0  success",
        "  2  user error - one line on stderr, nothing written",
        "",
        "run 'solegrip.py <group> --help' for the commands in a group",
    ])
    return "\n".join(lines)


def usage_summary() -> str:
    return "\n".join([
        "usage: solegrip.py <group> <command> [options]",
        "groups: jobs, sizes, gauges, lock",
        "run 'solegrip.py --help' for the full command list",
    ])


def fail(message: str) -> int:
    print("error: %s" % message, file=sys.stderr)
    return 2


def main(argv: Sequence[str] | None = None) -> int:
    args_in = list(sys.argv[1:] if argv is None else argv)
    if not args_in:
        print(usage_summary(), file=sys.stderr)
        return 2
    head = args_in[0]
    if head in ("-h", "--help", "help"):
        print(root_help())
        return 0
    if head in ("-V", "--version", "--version"):
        print("solegrip %s" % VERSION)
        return 0
    if head not in GROUP_SUMMARIES:
        return fail("unknown command '%s'" % head)
    if len(args_in) == 1:
        print(group_help(head), file=sys.stderr)
        return 2
    if args_in[1] in ("-h", "--help"):
        print(group_help(head))
        return 0
    name = args_in[1]
    if (head, name) not in HANDLERS:
        return fail("unknown command '%s %s'" % (head, name))
    try:
        parsed = build_parser(head, name).parse_args(args_in[2:])
        return HANDLERS[(head, name)](parsed)
    except CliError as exc:
        return fail(str(exc))
    except BrokenPipeError:
        # The reader went away (`| head`); close quietly instead of a traceback.
        with contextlib.suppress(OSError):
            sys.stdout.close()
        return 0


if __name__ == "__main__":
    sys.exit(main())
