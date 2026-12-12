# Using SoleGrip

Three small trackers share one store file and one command-line grammar:

```
solegrip.py <group> <command> [flags]
```

Reads never need a passcode. Errors are always one line on stderr with exit code `2`, and a
failed command writes nothing.

## Reading a row

```
ID  CUSTOMER     SHOE               DUE         DAYS  STATUS
──  ───────────  ─────────────────  ──────────  ────  ───────────
 1  Ana Ruiz     Red Wing 875       2026-12-15     3  intake
 3  Marta Silva  Loake Aldwych      2026-12-13        picked-up
```

- `DAYS` is the number of days between today and the promised date. Negative means overdue.
- `DAYS` is blank the moment a job is `done` or `picked-up` - the date has stopped mattering
  but the row stays for the record.
- `STATUS` is always spelled out, so the column reads correctly on a black-and-white
  printout or through a pipe.

## A day at the bench

**Intake.** A customer drops off a pair; you take the job.

```bash
python3 solegrip.py jobs add --customer "Ana Ruiz" --shoe "Red Wing 875" --due 2026-12-15
# 1
```

**Working the queue.** Print the queue at the start of the day; the number you act on is the
`DAYS` column.

```bash
python3 solegrip.py jobs list
```

**Moving a job along.** `intake` -> `in-progress` when it is on the bench -> `done` when the
resole is finished -> `picked-up` when the customer takes it home.

```bash
python3 solegrip.py jobs status --id 1 --set in-progress
python3 solegrip.py jobs status --id 1 --set done
python3 solegrip.py jobs status --id 1 --set picked-up
```

Each call prints the status it set, so a scripted loop can check it.

**A last lookup.** A customer asks for the same fit as last time; the front desk reads the
row straight off the table.

```bash
python3 solegrip.py sizes list
python3 solegrip.py sizes add --id LAST-A --system UK --size 9.5 --width E
python3 solegrip.py sizes add --id LAST-A --system UK --size 10 --width E --update
```

`--update` is the only way to change an existing row: a repeated id without it is an error,
so a mistyped `LAST-B` can never silently rewrite `LAST-A`.

**A hide check.** Caliper the leather before you cut it and log the number.

```bash
python3 solegrip.py gauges log --hide H7 --thick 1.4
python3 solegrip.py gauges log --hide H7 --thick 0.8 --date 2026-11-30
python3 solegrip.py gauges list
```

Readings outside 0.1-10.0 mm are refused (that is a unit mistake, not a hide). A reading
logged by mistake is removable:

```bash
python3 solegrip.py gauges delete --id 2
```

**Locking the bench.** On a shared machine, set a passcode before you leave.

```bash
python3 solegrip.py lock set --passcode 4321
python3 solegrip.py lock status
# lock: set - since 2026-12-12 23:52
python3 solegrip.py jobs add --customer "Nadia Haddad" --shoe "Grenson Fred" --due 2026-12-15
# error: passcode required   (exit 2)
SOLEGRIP_PASSCODE=4321 python3 solegrip.py jobs add --customer "Nadia Haddad" --shoe "Grenson Fred" --due 2026-12-15
```

To change the passcode later, supply the current one:

```bash
python3 solegrip.py lock set --passcode 8642 --current 4321
```

## Scripting recipes

The tool is one process per command and prints results on stdout, so plain shell works.

```bash
# How many jobs are open?
python3 solegrip.py jobs list | tail -n +2 | grep -c -E ' (intake|in-progress)$'

# Capture a new job id for later steps
JOB=$(python3 solegrip.py jobs add --customer "Ben Okafor" --shoe "Church's Chetwynd" --due 2026-12-20)
python3 solegrip.py jobs status --id "$JOB" --set in-progress

# Keep two independent stores on one machine
SOLEGRIP_HOME=~/.solegrip-shop python3 solegrip.py jobs list
```

`NO_COLOR=1` disables the accent colour (it is already off whenever stdout is not a
terminal, so pipes and files are always plain text).

## Backups

The whole database is `$SOLEGRIP_HOME/store.json` (default `~/.solegrip/store.json`). Copy
that one file to back up everything; SoleGrip's atomic writes mean a copy is never a
half-written file. There is no sync, no cloud and no account - that is deliberate.

## What SoleGrip deliberately does not do

No reminders or email about due jobs, no photos or PDFs attached to a job, no price
history, no UK/US/EU conversion tables, no averages or reports over the gauges, no
multi-user accounts, no encryption of the store, no web or GUI front end.
