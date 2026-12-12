# Installing SoleGrip

SoleGrip is one Python file. Installing it means putting `solegrip.py` somewhere on the
machine; nothing is compiled and no service is registered.

## Prerequisites

| Requirement | Version | Check |
| --- | --- | --- |
| Python | 3.9 or newer (standard library only) | `python3 --version` |

No `sudo`, no system packages, no database server, no network access at runtime.
`pip` is only used for the test runner.

## 1 - Install the project dependencies (this step exits when it is done)

```bash
bash install.sh
```

`install.sh` refreshes pip/setuptools/wheel, installs `requirements.txt` (pytest, used by the
test suite), verifies that `solegrip.py` imports, prints the next commands and **exits**. It
does not start anything in the foreground and it is safe to re-run.

Python needs no build step and there is no migration to run: the store is created on the
first write.

## 2 - Check it runs

```bash
python3 solegrip.py --help
python3 solegrip.py --version
python3 solegrip.py jobs list        # prints the copy-paste empty state
```

## 3 - Run the demo (optional, uses a throwaway store)

```bash
bash demo.sh
```

The demo seeds a temp store, walks every command (including the deliberate errors) and
deletes the temp store on exit. Your real records are never touched.

## 4 - Point it at your own store (optional)

By default the store is `~/.solegrip/store.json`, created on first write. To keep the
records on a USB stick or a shared bench folder:

```bash
export SOLEGRIP_HOME=/media/usb/solegrip     # add to ~/.bashrc to make it permanent
python3 solegrip.py jobs list
```

## 5 - Set the owner passcode (optional)

```bash
python3 solegrip.py lock set --passcode 4321
```

From then on the write commands need `--passcode 4321` or `SOLEGRIP_PASSCODE=4321`.
Reads stay open. `python3 solegrip.py lock status` tells you whether a lock is set.

## 6 - Run the tests

```bash
python3 -m pytest -q
```

## Copying SoleGrip to another machine

```bash
scp solegrip.py ~/.solegrip/store.json bench:/tmp/solegrip/
```

Copy both files to keep the records; copy only `solegrip.py` for a clean machine.

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| `error: store file is unreadable` | `store.json` is not valid JSON (partial copy, hand edit). Restore your backup; SoleGrip refuses to overwrite a store it cannot read. |
| `error: cannot write store file at ...` | `SOLEGRIP_HOME` points at a directory that does not exist, or you lack permission. Create it or unset `SOLEGRIP_HOME`. |
| `error: passcode required` | A lock is set. Add `--passcode CODE` or export `SOLEGRIP_PASSCODE`. |
| `error: passcode does not match` | Wrong passcode. There is no reset: the digest lives in the store file, so keep the passcode with the records. |
| `error: unknown command 'frobnicate'` | Run `python3 solegrip.py --help` for the four groups: `jobs`, `sizes`, `gauges`, `lock`. |
