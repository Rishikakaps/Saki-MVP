# Developing SAKI Studio

## First run

Install Python 3.12 and a JDK 17 or 21. Use a virtual environment so dependencies stay with this project.

```sh
python -m venv .venv
# macOS or Linux
source .venv/bin/activate
# Windows PowerShell uses .venv\Scripts\Activate.ps1
python -m pip install -r requirements-desktop.txt
python tools/build-desktop.py --engine
python desktop_main.py
```

The first window is a personal ELISA board. Click **Use format template**, select a card, enter one field and a reason, and save. In **History → Audit log**, find that exact field and its before/after values. Create a branch, change the field and compare it to main. The native UI uses PySide6 widgets and QGraphicsScene. No browser process or development web server participates in this path.

## Where code belongs

| Change | Start here | Responsibility |
|---|---|---|
| New board interaction | `desktop/board.py`, `desktop/ui.py` | Paint cards and connections, handle drags, inspect stable IDs, route user actions |
| Validation or a new assay field | `desktop/domain.py`, `web/engine.js`, `desktop/assets/assay.json` | Pure rules with a specific node and field for each finding |
| Store drafts or history | `desktop/workspace.py` | SQLite transactions, branches, immutable snapshots and issue transitions |
| Collaboration | `desktop/account.py`, `desktop/network.py`, `server/main.py` | Qt background jobs, HTTP client, server-side ownership and revisions |
| Bench mathematics | `desktop/java/BenchCalculation.java`, `desktop/bench.py` | Unit normalization and solving in Java, typed result returned to Python |
| Import a file | `desktop/imports.py`, `server/reader.py` | Read, preview, retain the originating page or worksheet, ask before applying |
| Rank a source | `desktop/evidence.py`, `model/train.mjs`, `server/literature.py` | Train reproducible weights, rank locally and refresh shared metadata |
| Package an executable | `tools/build-desktop.py`, `.github/workflows/desktop.yml` | Bundle Qt, Python and Java per OS, smoke-test that exact executable, then publish |
| Maintain the browser preview | `web/`, `tools/build-demo.mjs` | Separate lightweight client using the same workspace document |

## Method Board gestures

The first library item carries `assay:<format>` in the same drag format as individual steps. Dropping it calls `desktop/assay_group.py` once inside a workspace transaction. Each child is a normal node with an optional group ID. The frame derives its bounds from its members. Dragging its header translates the members together. Documents without groups continue to render as individual cards.

The filled right port is an output, the hollow left port is an input. A drag previews the wire. Releasing on a compatible port adds a directed dependency after checking for self-links, duplicates and cycles. Multiple inputs are represented by separate edge pairs and can be removed individually in the step inspector. Shared drafts and history serialize these same IDs.

The native theme assigns both foregrounds and surfaces in the Qt palette, including detached dropdowns and inactive windows. Run `QT_QPA_PLATFORM=offscreen python tests/qt_board.py` to exercise drag/drop, wiring, group movement, persistence and contrast under an initially dark system palette.

## Follow an edit

1. A card is identified by a UUID. Qt emits the card's ID and its final coordinates when the mouse is released. The window passes the operation and a reason to `Workspace.edit`.
2. The edit snapshots the previous draft, runs validation before and after the change, and appends an audit event. Paths identify changed fields. One SQLite transaction saves the updated workspace, local generation and audit entry.
3. A commit takes a copy of the branch's draft and stores it under a new ID. A branch has its own draft, head commit, author and optional last-working commit. Restoring a revision creates a new commit. It never rewrites the old one.
4. When connected, the native client submits the workspace and last known server revision. PostgreSQL locks the workspace row, checks membership, protects existing commits and audit events, and permits owners to modify main. The server records the authenticated actor independently of the client.
5. A successful response advances the revision. Edits made during that request stay dirty. A stale write leaves the device copy intact. **Team workspace → Recover draft as branch** archives the local document and appends its current plan to the latest server state as a named branch. Different people can then review the difference. Serving multiple app workers is safe because PostgreSQL owns the revision lock.

SQLite lives under the OS-specific application data directory for SAKI Studio. Set `SAKI_DATA_DIR` to a temporary path for tests. Device records are local to an OS user. Shared state lives in the named PostgreSQL volume. Account tokens stay in process memory in the native app. Keep real lab documents and secrets out of this repository.

## Run a two-person collaboration test on one laptop

Start Docker and run the following from this directory.

```sh
docker compose -f compose.yaml -f compose.pilot.yaml up --build --detach --wait
```

Open the local inbox at `http://127.0.0.1:8025`. Open Studio and choose **Team workspace**. Use `http://127.0.0.1:8000` for the service and request a code for `owner@example.test`. Read the code in the local inbox, sign in, create a shared copy and grant access to `member@example.test`. On the second client, request a code for the member, open the shared workspace, fork a branch, change a field and commit. Return to the owner once sync has completed. Switch to the member's branch and choose **History → Review branch**.

For an automated check with disposable local inbox addresses, run `python tests/pilot.py` against the running pilot stack. It signs in two separate native clients, grants access, forks and commits, performs owner review, downloads the merged plan, checks audit actors and rejects a stale write.

For a source checkout, use a second terminal with its own `SAKI_DATA_DIR` to simulate the second device. The test inbox can read every local test email. For actual remote use, configure a normal SMTP provider, real deployment secrets and HTTPS, set `SAKI_LOCAL_IMPORT=0`, and omit the pilot override. Stop the test services with `docker compose -f compose.yaml -f compose.pilot.yaml stop`. This retains the test database.

## Assay rules and model updates

Keep documented contradictions separate from unknown inputs. A measured temperature can be compared to a datasheet limit. Geography alone cannot establish exposure. Every new rule needs an example that should flag, an appropriate clean example, and a case with insufficient evidence. Use independent supervisor-reviewed cases for performance estimates. The 25 synthetic topic examples exercise training and ranking only.

The native and preview clients currently implement validation separately and share field definitions. Update both rule implementations and tests when changing a rule. After editing the field definitions or training observations regenerate derived files:

```sh
node model/train.mjs
node tools/export-assets.mjs
node tools/build-demo.mjs
```

The literature worker queries fixed public assay-format terms while the server is up. Each source refresh is stored with its timestamp and last successful result. A title in the index establishes discovery. A reviewer must check access, the underlying passage and its applicability to the plan.

## Tests and releases

```sh
python -m unittest discover -s tests -p test_desktop.py
node tests/core.mjs
python tools/build-desktop.py --engine
python desktop_main.py --smoke-test
```

Run the native smoke test with an empty temporary `SAKI_DATA_DIR`. It creates synthetic plans. `QT_QPA_PLATFORM=offscreen` selects the Qt headless renderer. To exercise shared storage, run PostgreSQL and set `DATABASE_URL`, install `requirements.txt` and `httpx`, then run `python -m unittest discover -s tests`. CI also boots the real Compose stack and tests browser widths.

On a minimal Ubuntu 22.04 system install the Qt display libraries listed in the Linux step of `.github/workflows/desktop.yml`, including `libegl1`, `libgl1`, and `libxcb-cursor0`. A normal graphical desktop and a local display are needed for interactive use.

Build native archives on the target OS after installing PyInstaller. Run `python tools/build-desktop.py`. The output is in `release/`. CI launches the packaged executable, checks canvas creation and the Java calculation, and publishes version-specific archives and SHA-256 checksums. The proof-of-concept desktop release is unsigned on Windows and ad-hoc signed on macOS. Native mobile builds, production SMTP hosting and independent scientific validation have separate acceptance criteria.
