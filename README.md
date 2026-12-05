# SAKI Studio

SAKI Studio is a native desktop workspace for planning and reviewing a reference-protein ELISA. Choose direct, indirect, sandwich or competitive ELISA. Drag a block from the library into the canvas, select it to inspect its fields, and commit a version before taking the plan to the bench.

Drag the **standard assay** item at the top of the library onto the dotted board to insert the selected ELISA format with its steps already arranged. Drag the group header to move the whole assay or select a step to edit it. Drag a filled circle on the right of one card to a hollow circle on the left of another to connect them. The inspector lists incoming dependencies.

## Run the desktop application

Download the archive for your operating system from [GitHub Releases](https://github.com/Rishikakaps/Saki-MVP/releases). Extract the entire folder. On macOS open **SAKI Studio.app** (choose arm64 for Apple silicon or x86_64 for Intel). On Windows open **SAKI Studio.exe** in the extracted folder. On Linux run **SAKI Studio** from the extracted folder. The release bundles Qt, Python, the fitted evidence model and a small Java runtime. The macOS pilot uses ad-hoc signing. It has not been Apple-notarized.

The installed app opens its own native window and saves personal boards on the device. To collaborate, everyone connects to the same Python service in **Team workspace**. Enter the service URL, request a single-use email code and sign in. The owner creates a shared copy and grants access by email. Members can fork their own branches. The owner reviews changes against main, approves a variant or adopts its draft. Keep the service reachable from each device. An internet-facing deployment requires HTTPS, working SMTP and a configured login secret.

Start the shared service using `docker compose up --build --detach --wait`. The default Compose port binds to loopback for local use. A collaborator on another computer needs a reachable HTTPS service URL. For a local development inbox with two test identities, see [the contributor guide](docs/CONTRIBUTING.md). The desktop app works without Docker when using a personal board or connecting to an existing server.

## Work on the code

[Contributor guide](docs/CONTRIBUTING.md) covers setup, ownership by module, the write and sync paths, test commands and release packaging. [Scientific review and launch criteria](https://github.com/Rishikakaps/Saki-MVP/issues/1) track independent validation. Native mobile binaries are a later milestone. A responsive browser preview is available for phone testing.

## Optional browser preview and local service

**[Open the hosted Method Board](https://rishikakaps.github.io/Saki-MVP/)** on a phone or laptop. The hosted preview saves drafts on the current device.

**[Download the service source ZIP](https://github.com/Rishikakaps/Saki-MVP/archive/refs/heads/main.zip)** for the laptop pilot. Extract the folder and start Docker with Compose v2 or newer. On macOS double-click **Start SAKI.command**. On Windows double-click **Start SAKI.cmd**. On Linux run `sh "Start SAKI.command"`. The launcher builds the API and literature worker, starts PostgreSQL and opens the dashboard at `http://127.0.0.1:8000`. Allow internet access during the first build to download the container images and dependencies. The local URL belongs to the laptop. For shared phone access and email login use a common HTTPS deployment and the email settings below. To stop the local app while retaining shared records, run `docker compose stop` in the extracted folder.

**[Download the standalone board](https://github.com/Rishikakaps/Saki-MVP/raw/refs/heads/main/demo/SAKI.html).** Open the downloaded HTML file in a modern desktop browser. Choose an ELISA format and use **Use format template**, or drag a block from the library. On a narrow screen, tap **＋ Blocks**. This edition saves on the current device. Keep a backup using **Bench sheet → Export workspace**.

**[Launch the full stack in GitHub Codespaces](https://codespaces.new/Rishikakaps/Saki-MVP).** Open forwarded port 8000 when the containers finish starting. Alternatively run `docker compose up --build` from the repository root and open `http://localhost:8000`. PostgreSQL retains shared revisions in a named volume. PDF, scanned PDF, Word and image OCR run in the full-stack service. Local development enables transient import on a loopback-bound port. Set `SAKI_LOCAL_IMPORT=0` before exposing a shared service.

## First laptop test

1. Choose sandwich ELISA, insert the template and click **Issues**. Open a finding to focus the affected block or missing field. Enter a documented reagent target and potential cross-reactant from a permitted reference-protein example. Matching sample entries should raise a review flag.
2. Enter a planned incubation interval or measured exposure and the bounds from the chosen SOP or datasheet. Review the resulting finding. The program uses entered measurements and source limits. Geographic location by itself cannot establish a reagent's exposure.
3. Open **Bench calculations** and leave one of the four dilution variables blank. Change units and verify the result and diluent. Add well count, volume per well and excess for the shared mix.
4. Generate a plate layout or import an Excel or CSV map. A two-column map uses **Well, Assignment**. A matrix uses A–H as row labels and twelve data columns. The import preview flags overlapping assignments. Image maps retain the reference image for manual assignment. Select the template checkbox to reuse that image and layout on subsequent boards.
5. Import a calculation sheet with **variable, value, unit** columns. Use c1, v1, c2 and v2 or the corresponding Stock/Final concentration/volume labels. Text imports also work locally. Paper/SOP imports propose blocks anchored to matching passages. Review quantities and scientific applicability in the inspector.
6. Set **Edit rationale**, create a branch, change a field, commit a reason, and switch between versions. Review field changes against main. The owner can keep the variant or adopt its entire draft. History can mark the last working version or restore a revision as a new commit.
7. Use **Bench sheet** to record an actual observation, export plate CSV or print the plan to PDF. **History → Audit log** shows field changes, issue transitions, reasons, actors and timestamps.

## Sync and access

Email sync requires a continuously running API, Postgres and an SMTP provider. Set SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM and a random LOGIN_SECRET in deployment secrets. Use HTTPS on a shared deployment. A user signs in with a single-use emailed code, creates a shared copy, and grants collaborators access by email. A second device signs in with the same address and opens the workspace. The API enforces owner review, immutable historical commits, membership and optimistic revision checks. A stale device keeps its draft for export before reconciliation.

GitHub Pages serves the static board. GitHub Actions must be selected under repository Pages settings. Open the full-stack deployment for device sync and document processing. Keep real user records, uploads, credentials and reviewer data outside this public repository.

## Evidence and training

The board immediately checks the selected format for missing records, reported cross-reactant overlap, documented enzyme compatibility and numeric intervals. Users can record source-backed exceptions. These checks cover declared evidence. A zero-alert screen is not a statement of assay validity.

The full stack includes a background worker. It refreshes Europe PMC article records and Crossref book-chapter metadata for each format every 30 minutes while the service runs, including when the board is closed. The API shares these cached results among clients and retains the last successful list when a source fails. The board ranks titles and available abstracts locally after edits. Static and offline-file editions use Europe PMC directly when online. Each result links to the source and identifies access when known. The Google Scholar link opens a manual search for that format. Queries use public format names. Finding a paper by title or abstract does not verify an experimental claim inside the full text.

Run `node model/train.mjs` to regenerate the shipped weights from 25 synthetic observations across five topics. This is an initial supervised model. Independent passage labels, a retrieval baseline comparison and per-format false-alert and miss rates are tracked in [issue 1](https://github.com/Rishikakaps/Saki-MVP/issues/1).

## Verification and change history

Run `node tests/core.mjs` for the core checks. GitHub Actions also verifies reproducible training, runs Python integration tests against Postgres, and exercises the real board in Chromium at desktop and phone widths. To regenerate the standalone artifact, run `node tools/build-demo.mjs`.

Git commits record code edits and their reasons. GitHub issues track validation work, deployment issues and open acceptance criteria. Experiment history lives inside the corresponding workspace. The server records the authenticated actor and revision for shared edits and keeps an append-only history through the application API.
