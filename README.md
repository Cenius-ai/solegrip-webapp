# SoleGrip — complete Full-stack app command-line tool example app

Most open-source command-line tool projects ship a skeleton. **SoleGrip** ships the whole thing: production-ready Full-stack app source, seeded demo data, and a SoleGrip install script that runs in minutes. SoleGrip is a single-file Python command-line tool for a cobbler's bench: it tracks resoling jobs from intake to pickup, keeps a reference table of last sizes, and logs leather thickness gauge readings. Apache-2.0-licensed — [remix SoleGrip on cenius.ai](https://cenius.ai/marketplace/p/solegrip?ref=gh&utm_campaign=solegrip-webapp) for your own branded build.


[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE) ![Stack](https://img.shields.io/badge/Stack-Full--stack%20app-3b82f6) [![Built with cenius.ai](https://img.shields.io/badge/Built%20with-cenius.ai-8b5cf6)](https://cenius.ai)

[![Open in cenius.ai](https://img.shields.io/badge/▶%20Open%20%26%20edit%20in-cenius.ai-8b5cf6?style=for-the-badge)](https://cenius.ai/marketplace/p/solegrip?ref=gh&utm_campaign=solegrip-webapp)

> **▶ [Open & edit in cenius.ai](https://cenius.ai/marketplace/p/solegrip?ref=gh&utm_campaign=solegrip-webapp)** — one click to an editable workspace: describe changes in plain English, get an instant preview, one-click deploy and host. Modifications made on the platform come with full rebrand & relicense rights.

_Local clone? See [Quick start](#quick-start) below. cenius.ai is the zero-setup path._

## Demo

![SoleGrip demo — command-line tool built with Full-stack app](.github/media/hero.gif)

▶ **[Video walkthrough](https://cenius.ai/marketplace/p/solegrip?ref=gh&utm_campaign=solegrip-webapp)** — see the app in action on the cenius.ai project page · [MP4 file](.github/media/demo.mp4)

## Screenshots

<img src=".github/media/shot-1.png" width="32%" alt="SoleGrip command-line tool screenshot 1"/> <img src=".github/media/shot-2.png" width="32%" alt="SoleGrip command-line tool screenshot 2"/>

## Features

- Resoling job tracker
- Cobbler last-size reference table
- Leather thickness gauge log

## Quick start

```bash
./install.sh   # installs dependencies + seeds demo data
```

See [`INSTALL.md`](INSTALL.md) for full setup and usage instructions.

## Usage guide

Three small trackers share one store file and one command-line grammar:

```
solegrip.py <group> <command> [flags]
```

Reads never need a passcode. Errors are always one line on stderr with exit code `2`, and a
failed command writes nothing.

### Reading a row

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

### A day at the bench

**Intake.** A customer drops off a pair; you take the job.

```bash
python3 solegrip.py jobs add --customer "Ana Ruiz" --shoe "Red Wing 875" --due 2026-12-15
## 1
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

_Full guide: [`USAGE.md`](USAGE.md)_

## Architecture

Open the repo and you'll find a complete Full-stack app application (22 files). Top-level layout: `demo/`, `tests/`. Kick off `./install.sh` to pull packages and seed the database, then the app is up. Step-by-step setup guide: [`INSTALL.md`](INSTALL.md).

## FAQ

### How do I run SoleGrip on my own server?

Pull the repo, run `./install.sh`, and you are up — the script installs packages and pre-seeds the database. [`INSTALL.md`](INSTALL.md) covers any platform-specific tweaks.

### Is SoleGrip free for commercial use?

The code is under the Apache-2.0 license, which allows commercial use without restriction. You can build, sell, and deploy it freely. Full text: [LICENSE](LICENSE).

### How do I make SoleGrip my own brand?

Yes — and the easiest way is [remixing it on cenius.ai](https://cenius.ai/marketplace/p/solegrip?ref=gh&utm_campaign=solegrip-webapp): modifications made on the platform come with full rebrand and relicense rights over your derivative.

### Is SoleGrip editable without a developer?

[cenius.ai](https://cenius.ai/marketplace/p/solegrip?ref=gh&utm_campaign=solegrip-webapp) handles the implementation. Tell it what you want in everyday words, pick up the updated build. No coding needed.

### What technologies are in SoleGrip's stack?

Full-stack app. The full source in this repository is exactly what the app runs. Highlights include leather thickness gauge log.

## License & rebranding

Released under the [Apache License 2.0](LICENSE) (© 2026 Cenius AI) — free for personal and commercial use. The Cenius name/logo are trademarks (see NOTICE).

**Need a customized version?** [Remix this app on cenius.ai](https://cenius.ai/marketplace/p/solegrip?ref=gh&utm_campaign=solegrip-webapp) — modifications made on the platform come with **full rebrand & relicense rights** over your derivative.

## Built with cenius.ai

This entire application — code, design, seeded demo data — was generated on **[cenius.ai](https://cenius.ai)** from a plain-English description.

- 🚀 [Build your own app on cenius.ai](https://cenius.ai)
- 🎛️ [Remix SoleGrip on the marketplace](https://cenius.ai/marketplace/p/solegrip?ref=gh&utm_campaign=solegrip-webapp) — open it in a workspace, prompt for changes, and ship your own version.

More open-source apps: [the Cenius-ai catalog](https://github.com/Cenius-ai) · [showcase index](https://github.com/Cenius-ai/showcase)
