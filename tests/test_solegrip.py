"""pytest suite for SoleGrip - one test per acceptance rule in the plan.

Every test drives the real CLI in a subprocess with its own throwaway
$SOLEGRIP_HOME, so the persistence and exit-code contract is exercised exactly
the way a cobbler drives it from the bench.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "solegrip.py"


def cli(home: Path, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    environment = dict(os.environ)
    environment["SOLEGRIP_HOME"] = str(home)
    environment["NO_COLOR"] = "1"
    environment.pop("SOLEGRIP_PASSCODE", None)
    if env:
        environment.update(env)
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        check=False,
        capture_output=True,
        text=True,
        env=environment,
        timeout=60,
    )


@pytest.fixture()
def home(tmp_path: Path) -> Path:
    return tmp_path / "solegrip-home"


def rows(stdout: str) -> list[str]:
    """Data rows of a rendered table (everything after the box-drawing rule)."""
    lines = [line for line in stdout.splitlines() if line.strip()]
    rule_index = next(
        (i for i, line in enumerate(lines) if line.strip() and set(line.replace(" ", "")) == {"\u2500"}),
        None,
    )
    if rule_index is None:
        return []
    return lines[rule_index + 1:]


def fields(line: str) -> list[str]:
    """Split a rendered row on the two-space column gaps."""
    return [part for part in re.split(r"\s{2,}", line.strip()) if part]


def store(home: Path) -> dict[str, object]:
    with (home / "store.json").open(encoding="utf-8") as handle:
        return json.load(handle)


def due_in(days: int) -> str:
    return (datetime.date.today() + datetime.timedelta(days=days)).isoformat()


# ---------------------------------------------------------------------------
# Skeleton: help, usage, unknown commands
# ---------------------------------------------------------------------------
def test_help_lists_every_group(home: Path) -> None:
    result = cli(home, "--help")
    assert result.returncode == 0
    for group in ("jobs", "sizes", "gauges", "lock"):
        assert group in result.stdout


def test_no_arguments_prints_usage_and_exits_2(home: Path) -> None:
    result = cli(home)
    assert result.returncode == 2
    assert "usage:" in result.stderr
    assert "Traceback" not in result.stderr


def test_unknown_command_is_one_line(home: Path) -> None:
    result = cli(home, "frobnicate")
    assert result.returncode == 2
    assert result.stderr.strip() == "error: unknown command 'frobnicate'"


def test_version_exits_zero(home: Path) -> None:
    result = cli(home, "--version")
    assert result.returncode == 0
    assert result.stdout.startswith("solegrip ")


def test_group_help_lists_commands(home: Path) -> None:
    result = cli(home, "jobs", "--help")
    assert result.returncode == 0
    for name in ("add", "list", "status"):
        assert name in result.stdout


def test_errors_go_to_stderr_not_stdout(home: Path) -> None:
    result = cli(home, "jobs", "add", "--shoe", "Derby", "--due", "2025-06-01")
    assert result.returncode == 2
    assert result.stdout == ""
    assert result.stderr.strip() == "error: --customer is required"


def test_corrupt_store_is_reported_not_raised(home: Path) -> None:
    home.mkdir(parents=True)
    (home / "store.json").write_text('{"meta": ', encoding="utf-8")
    result = cli(home, "jobs", "list")
    assert result.returncode == 2
    assert result.stderr.strip() == "error: store file is unreadable"
    assert "Traceback" not in result.stderr


# ---------------------------------------------------------------------------
# F1 - resoling job tracker
# ---------------------------------------------------------------------------
def test_jobs_empty_state_is_copy_pasteable(home: Path) -> None:
    result = cli(home, "jobs", "list")
    assert result.returncode == 0
    assert result.stdout.strip() == (
        'no jobs yet - add one with: solegrip.py jobs add '
        '--customer "Ana" --shoe "Red Wing 875" --due 2025-06-01'
    )


def test_jobs_add_prints_the_new_id(home: Path) -> None:
    result = cli(home, "jobs", "add", "--customer", "Ana Ruiz",
                 "--shoe", "Red Wing 875", "--due", "2025-06-01")
    assert result.returncode == 0
    assert result.stdout.strip() == "1"


def test_jobs_list_shows_the_row_and_days_until_due(home: Path) -> None:
    cli(home, "jobs", "add", "--customer", "Ana Ruiz",
        "--shoe", "Red Wing 875", "--due", due_in(5))
    result = cli(home, "jobs", "list")
    assert result.returncode == 0
    (row,) = rows(result.stdout)
    assert fields(row) == ["1", "Ana Ruiz", "Red Wing 875", due_in(5), "5", "intake"]


def test_jobs_add_requires_customer(home: Path) -> None:
    result = cli(home, "jobs", "add", "--shoe", "Red Wing 875", "--due", "2025-06-01")
    assert result.returncode == 2
    assert result.stderr.strip() == "error: --customer is required"
    assert cli(home, "jobs", "list").stdout.startswith("no jobs yet")


def test_jobs_add_requires_shoe(home: Path) -> None:
    result = cli(home, "jobs", "add", "--customer", "Ana", "--due", "2025-06-01")
    assert result.returncode == 2
    assert result.stderr.strip() == "error: --shoe is required"


def test_jobs_add_rejects_malformed_due_date(home: Path) -> None:
    result = cli(home, "jobs", "add", "--customer", "Ana",
                 "--shoe", "Red Wing 875", "--due", "06/01/2025")
    assert result.returncode == 2
    assert result.stderr.strip() == "error: --due must be a date like 2025-06-01"


def test_jobs_status_in_progress_stays_open(home: Path) -> None:
    cli(home, "jobs", "add", "--customer", "Ana Ruiz", "--shoe", "Derby", "--due", due_in(3))
    moved = cli(home, "jobs", "status", "--id", "1", "--set", "in-progress")
    assert moved.returncode == 0
    assert moved.stdout.strip() == "in-progress"
    (row,) = rows(cli(home, "jobs", "list").stdout)
    assert fields(row)[-2:] == ["3", "in-progress"]


def test_jobs_status_done_blanks_days_but_keeps_open_rows(home: Path) -> None:
    cli(home, "jobs", "add", "--customer", "Ana Ruiz", "--shoe", "Derby", "--due", due_in(4))
    cli(home, "jobs", "add", "--customer", "Ben Okafor", "--shoe", "Loafer", "--due", due_in(9))
    assert cli(home, "jobs", "status", "--id", "1", "--set", "done").returncode == 0
    listing = rows(cli(home, "jobs", "list").stdout)
    closed_row, open_row = listing
    # The closed row carries no days value: its status sits where the number was.
    assert fields(closed_row) == ["1", "Ana Ruiz", "Derby", due_in(4), "done"]
    assert fields(open_row) == ["2", "Ben Okafor", "Loafer", due_in(9), "9", "intake"]


def test_jobs_status_picked_up_blanks_days(home: Path) -> None:
    cli(home, "jobs", "add", "--customer", "Ana Ruiz", "--shoe", "Derby", "--due", due_in(2))
    cli(home, "jobs", "status", "--id", "1", "--set", "done")
    assert cli(home, "jobs", "status", "--id", "1", "--set", "picked-up").returncode == 0
    (row,) = rows(cli(home, "jobs", "list").stdout)
    assert fields(row) == ["1", "Ana Ruiz", "Derby", due_in(2), "picked-up"]


def test_jobs_status_rejects_unknown_status_and_keeps_previous(home: Path) -> None:
    cli(home, "jobs", "add", "--customer", "Ana Ruiz", "--shoe", "Derby", "--due", due_in(2))
    result = cli(home, "jobs", "status", "--id", "1", "--set", "shipped")
    assert result.returncode == 2
    assert result.stderr.strip() == (
        "error: status must be one of intake, in-progress, done, picked-up"
    )
    assert store(home)["jobs"][0]["status"] == "intake"


def test_jobs_status_unknown_id(home: Path) -> None:
    cli(home, "jobs", "add", "--customer", "Ana Ruiz", "--shoe", "Derby", "--due", due_in(2))
    result = cli(home, "jobs", "status", "--id", "99", "--set", "done")
    assert result.returncode == 2
    assert result.stderr.strip() == "error: no job with id 99"


def test_jobs_persist_across_processes(home: Path) -> None:
    cli(home, "jobs", "add", "--customer", "Ana Ruiz", "--shoe", "Red Wing 875",
        "--due", "2025-06-01")
    assert (home / "store.json").exists()
    result = cli(home, "jobs", "list")
    assert "Ana Ruiz" in result.stdout
    assert store(home)["meta"]["next_job_id"] == 2


def test_store_is_left_as_valid_json(home: Path) -> None:
    cli(home, "jobs", "add", "--customer", "Ana Ruiz", "--shoe", "Derby", "--due", due_in(1))
    payload = json.loads((home / "store.json").read_text(encoding="utf-8"))
    assert payload["meta"]["version"] == 1
    assert len(payload["jobs"]) == 1
    assert sorted(path.name for path in home.iterdir()) == ["store.json"]


# ---------------------------------------------------------------------------
# F2 - last-size reference table
# ---------------------------------------------------------------------------
def test_sizes_empty_state_is_copy_pasteable(home: Path) -> None:
    result = cli(home, "sizes", "list")
    assert result.returncode == 0
    assert result.stdout.strip() == (
        "no lasts yet - add one with: solegrip.py sizes add "
        "--id LAST-A --system UK --size 9 --width E"
    )


def test_sizes_add_then_list(home: Path) -> None:
    assert cli(home, "sizes", "add", "--id", "LAST-A", "--system", "UK",
               "--size", "9", "--width", "E").returncode == 0
    (row,) = rows(cli(home, "sizes", "list").stdout)
    assert fields(row) == ["LAST-A", "UK", "9", "E", datetime.date.today().isoformat()]


def test_sizes_duplicate_is_rejected(home: Path) -> None:
    cli(home, "sizes", "add", "--id", "LAST-A", "--system", "UK", "--size", "9", "--width", "E")
    result = cli(home, "sizes", "add", "--id", "LAST-A", "--system", "UK",
                 "--size", "9.5", "--width", "E")
    assert result.returncode == 2
    assert result.stderr.strip() == (
        "error: last LAST-A already exists - use --update to change it"
    )


def test_sizes_update_changes_in_place(home: Path) -> None:
    cli(home, "sizes", "add", "--id", "LAST-A", "--system", "UK", "--size", "9", "--width", "E")
    result = cli(home, "sizes", "add", "--id", "LAST-A", "--system", "UK",
                 "--size", "9.5", "--width", "E", "--update")
    assert result.returncode == 0
    listing = rows(cli(home, "sizes", "list").stdout)
    assert len(listing) == 1
    assert fields(listing[0])[:4] == ["LAST-A", "UK", "9.5", "E"]


def test_sizes_update_unknown_id(home: Path) -> None:
    result = cli(home, "sizes", "add", "--id", "NOPE", "--system", "UK",
                 "--size", "9", "--width", "E", "--update")
    assert result.returncode == 2
    assert result.stderr.strip() == "error: no last with id NOPE"


def test_sizes_rejects_unknown_system(home: Path) -> None:
    result = cli(home, "sizes", "add", "--id", "LAST-B", "--system", "XX",
                 "--size", "9", "--width", "E")
    assert result.returncode == 2
    assert result.stderr.strip() == "error: --system must be one of UK, US, EU"


def test_sizes_rejects_non_numeric_size(home: Path) -> None:
    result = cli(home, "sizes", "add", "--id", "LAST-B", "--system", "UK",
                 "--size", "nine", "--width", "E")
    assert result.returncode == 2
    assert result.stderr.strip() == "error: --size must be a number"


# ---------------------------------------------------------------------------
# F3 - leather thickness gauge log
# ---------------------------------------------------------------------------
def test_gauges_empty_state_is_copy_pasteable(home: Path) -> None:
    result = cli(home, "gauges", "list")
    assert result.returncode == 0
    assert result.stdout.strip() == (
        "no readings yet - log one with: solegrip.py gauges log --hide H7 --thick 1.4"
    )


def test_gauges_log_then_list(home: Path) -> None:
    result = cli(home, "gauges", "log", "--hide", "H7", "--thick", "1.4",
                 "--date", "2025-05-20")
    assert result.returncode == 0
    assert result.stdout.strip() == "1"
    (row,) = rows(cli(home, "gauges", "list").stdout)
    assert fields(row) == ["1", "H7", "1.4 mm", "2025-05-20"]


def test_gauges_log_defaults_date_to_today(home: Path) -> None:
    cli(home, "gauges", "log", "--hide", "H8", "--thick", "2.0")
    (row,) = rows(cli(home, "gauges", "list").stdout)
    assert fields(row) == ["1", "H8", "2.0 mm", datetime.date.today().isoformat()]


@pytest.mark.parametrize(
    "thick, message",
    [
        ("abc", "error: --thick must be a number"),
        ("0.05", "error: --thick must be between 0.1 and 10.0 mm"),
        ("10.1", "error: --thick must be between 0.1 and 10.0 mm"),
    ],
)
def test_gauges_reject_bad_thickness(home: Path, thick: str, message: str) -> None:
    result = cli(home, "gauges", "log", "--hide", "H7", "--thick", thick)
    assert result.returncode == 2
    assert result.stderr.strip() == message
    assert cli(home, "gauges", "list").stdout.startswith("no readings yet")


def test_gauges_delete(home: Path) -> None:
    cli(home, "gauges", "log", "--hide", "H7", "--thick", "1.4")
    result = cli(home, "gauges", "delete", "--id", "1")
    assert result.returncode == 0
    assert result.stdout.strip() == "deleted reading 1"
    assert cli(home, "gauges", "list").stdout.startswith("no readings yet")


def test_gauges_delete_unknown_id(home: Path) -> None:
    result = cli(home, "gauges", "delete", "--id", "999")
    assert result.returncode == 2
    assert result.stderr.strip() == "error: no reading with id 999"


# ---------------------------------------------------------------------------
# F4 - owner passcode lock
# ---------------------------------------------------------------------------
def test_lock_status_unset(home: Path) -> None:
    result = cli(home, "lock", "status")
    assert result.returncode == 0
    assert result.stdout.strip() == (
        "lock: not set - writes are open; set one with: "
        "solegrip.py lock set --passcode ****"
    )


def test_lock_set_stores_only_a_salted_hash(home: Path) -> None:
    assert cli(home, "lock", "set", "--passcode", "4321").returncode == 0
    assert "lock: set" in cli(home, "lock", "status").stdout
    meta = store(home)["meta"]
    assert len(meta["passcode_sha256"]) == 64
    assert len(meta["passcode_salt"]) == 32
    assert "4321" not in (home / "store.json").read_text(encoding="utf-8")


def test_lock_gates_writes(home: Path) -> None:
    cli(home, "lock", "set", "--passcode", "4321")
    missing = cli(home, "jobs", "add", "--customer", "Ana", "--shoe", "Derby",
                  "--due", "2025-06-01")
    assert missing.returncode == 2
    assert missing.stderr.strip() == "error: passcode required"
    wrong = cli(home, "jobs", "add", "--customer", "Ana", "--shoe", "Derby",
                "--due", "2025-06-01", "--passcode", "0000")
    assert wrong.returncode == 2
    assert wrong.stderr.strip() == "error: passcode does not match"
    assert cli(home, "jobs", "list").stdout.startswith("no jobs yet")


def test_lock_flag_and_env_passcode_open_the_gate(home: Path) -> None:
    cli(home, "lock", "set", "--passcode", "4321")
    flagged = cli(home, "jobs", "add", "--customer", "Ana", "--shoe", "Derby",
                  "--due", "2025-06-01", "--passcode", "4321")
    assert flagged.returncode == 0
    from_env = cli(home, "jobs", "add", "--customer", "Ben", "--shoe", "Loafer",
                   "--due", "2025-06-02", env={"SOLEGRIP_PASSCODE": "4321"})
    assert from_env.returncode == 0
    assert len(store(home)["jobs"]) == 2


def test_reads_stay_open_when_locked(home: Path) -> None:
    cli(home, "jobs", "add", "--customer", "Ana", "--shoe", "Derby", "--due", "2025-06-01")
    cli(home, "lock", "set", "--passcode", "4321")
    assert cli(home, "jobs", "list").returncode == 0
    assert cli(home, "sizes", "list").returncode == 0
    assert cli(home, "gauges", "list").returncode == 0


def test_lock_change_requires_the_current_passcode(home: Path) -> None:
    cli(home, "lock", "set", "--passcode", "4321")
    blocked = cli(home, "lock", "set", "--passcode", "9999")
    assert blocked.returncode == 2
    assert blocked.stderr.strip() == "error: passcode required"
    changed = cli(home, "lock", "set", "--passcode", "9999", "--current", "4321")
    assert changed.returncode == 0
    assert cli(home, "jobs", "add", "--customer", "Ana", "--shoe", "Derby",
               "--due", "2025-06-01", "--passcode", "9999").returncode == 0
