# SAKI Method Board

Plan and review a reference-protein ELISA in a browser. The same method schema supports direct, indirect, sandwich and competitive formats. The initial audience is a student planning an experiment with a supervisor.

## Try the first build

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

The open board searches Europe PMC on edits and every five minutes while visible. Queries use the format and generic research terms. Uploaded documents and user-entered reagent details stay out of the search. The browser ranks returned metadata and abstracts with the fitted topic model and links to publisher or repository access. A failed search visibly falls back to the reference handbook.

Run `node model/train.mjs` to regenerate the shipped weights from 25 synthetic observations across five topics. This is an initial supervised model. Independent passage labels, a retrieval baseline comparison and per-format false-alert and miss rates are tracked in [issue 1](https://github.com/Rishikakaps/Saki-MVP/issues/1).

## Verification and change history

Run `node tests/core.mjs` for the core checks. GitHub Actions also verifies reproducible training, runs Python integration tests against Postgres, and exercises the real board in Chromium at desktop and phone widths. To regenerate the standalone artifact, run `node tools/build-demo.mjs`.

Git commits record code edits and their reasons. GitHub issues track validation work, deployment issues and open acceptance criteria. Experiment history lives inside the corresponding workspace. The server records the authenticated actor and revision for shared edits and keeps an append-only history through the application API.
