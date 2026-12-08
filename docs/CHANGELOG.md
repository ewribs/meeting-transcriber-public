# Changelog

This changelog tracks meaningful product, architecture, workflow, and reliability changes in Meeting Transcriber. It is intentionally curated rather than being a commit-by-commit diary.

Use the `Unreleased` section for user-visible features, significant bug fixes, and architecture/workflow changes that should carry into the next release. Routine refactors, typo fixes, and test-only maintenance usually belong in Git history rather than here.

## Unreleased

## v2.6.6 — 2026-12-08

### Added
- Preferences > Local AI has an **MLX model** dropdown listing the MLX language models already downloaded to this Mac, with their sizes. Models that have been run on real meetings are marked "tested". Choose one and click **Save**; it is used the next time a meeting is processed. Before, switching models meant editing `settings.json` by hand. **Refresh Models** picks up a model downloaded since the window opened.

## v2.6.5 — 2026-12-08

### Fixed
- When a model answers a request for structured data in plain text instead of JSON (a numbered list, for example), the MLX backend now asks once more with a firmer reminder instead of giving up. Before, one such reply made the whole rebuild of a meeting fail with "MLX returned malformed structured JSON". A reply that still is not JSON fails with the same message as before.

### Developer tools
- The model benchmark (`tools/benchmark/model_bench.sh`) and its side-by-side page now include Qwen3.6-35B-A3B (4-bit and 5.4-bit). On the test meetings the 4-bit version ran about as fast as the default (about 26 against 23 minutes for five meetings), while a dense 27B model took about four times as long.
- New `tools/mt models` lists the downloaded language models with their sizes, removes one (`rm`), and clears leftover files that no model uses (`clean`). It never removes the model the app uses without `--force`, and asks before deleting anything.
- `tools/mt test` now runs with named transcripts forced off, like the release script, so the results do not depend on your settings.

### Docs
- INSTALL.md explains how to use a different MLX model.

## v2.6.4 — 2026-11-03

### Fixed
- A meeting made while voice recognition could not run (so it was built with no names) now gets the **Update…** strip once you name its voices. Before, a meeting with no record of the names it was built with never showed the strip.

### Developer tools
- The upgrade tool (`tools/maintenance/upgrade_tool.py`) runs its tests with named transcripts forced off, so they no longer depend on your settings.
- For tools that use the model (mlx-lm, mlx, ollama) it now asks for a quick model check (the model loads and answers one question, about a minute) or the full benchmark (20-30+ minutes). Quick is the default; `--full` runs the benchmark.
- It also checks that voice recognition still works, if it is on: the voice environment exists, starts and has its packages. A Python update that breaks the environment is reported straight away.

## v2.6.3 — 2026-11-03

### Fixed
- Applying (or undoing) an update after naming voices now refreshes the published-meeting index and the dashboard page, so the meeting list and `meeting_index.html` show the updated participants without running `tools/mt rebuild-index` by hand. `catch_up.py apply-all` refreshes once at the end of the batch.

## v2.6.2 — 2026-11-03

### Changed
- **An update after naming voices keeps your action items.** The model varies from run to run, so a rebuild could miss an action item the current summary had (a preview test lost two). Now an earlier action item with a named owner is put back when its quote is still in the rebuilt or the original transcript and the rebuild does not already have it; an unconfirmed copy of it is replaced by the firm item. Preview shows only what really changed.

### Developer tools
- The release audit and the history scan also block names kept in the private local files (known people, name replacements, report terms), not only names taken from meeting and file names. The owner's own names are left out; harmless words go in `derived_allow` as before.

## v2.6.1 — 2026-11-03

### Added
- **Preview before applying an update.** After a meeting is rebuilt with new names, **Preview…** shows what was added and removed in the decisions, action items, risks and open questions, the full rebuilt summary, and the current summary, with Apply and Discard in the same window. Backend: `meeting-names-preview`.
- **Progress while an update runs.** The waiting strip shows the current step (cleaning the transcript, finding action items, writing the summary).

### Fixed
- "The team / We / They will <do something>" (gather, have a conversation, track down, ...) is treated as a task, not a decision.

## v2.6 — 2026-10-29

### Added
- **Update a meeting after naming voices.** When you name voices in a meeting after its summary was made, the meeting pane shows a strip ("Dana was named after this summary was made") with an **Update…** button. The update rebuilds the transcript, action items and summary with the new names in a staging area, in the background. You see how the item counts changed, then choose **Apply** (the originals are saved, and **Undo** puts them back) or **Discard**. The strip appears only when the newly named voices spoke at least 5% of the meeting, and only with named transcripts on. Backend: `names_refresh.py` and the `meeting-names-*` bridge commands.
- Each summary built with names now records which named voices it was built with (`names_used.json`). `python3 names_refresh.py stamp-all` marks existing meetings as built with today's names.

### Fixed
- A catch-up rebuild is refused when any model step fails (for example when the Mac runs out of memory), instead of quietly falling back to the original words or the older extraction and offering the result. The app shows a short message and nothing is changed.

## v2.5.1 — 2026-10-27

### Fixed
- The named action items pass merges the same job worded twice (same owner, close wording, or nearly the same quote with similar wording). Two different jobs from one quote are kept.

### Developer tools
- Read-only scans for repeated action items, decisions, risks and open questions, a window probe for checking whether a missed item is found from a short passage, and scripts to compare models on the same meetings.

## v2.5 — 2026-10-27

### Added (optional, off by default; needs voice recognition)
- **Named transcripts.** With the `named_transcript` setting on (in the app's `settings.json`, or `MT_NAMED_TRANSCRIPT=1`), the AI steps read a transcript where every turn carries the speaker's name from `speakers.json` instead of "Mic" and "Remote". Voices that could not be named show as "Unidentified". `MT_NAMED_TRANSCRIPT=0` forces the setting off.
- **Better Action Items.** A dedicated pass reads the named transcript and writes each item as a complete sentence with the owner's name. Every item must quote the transcript; items from a speaker's own first-person commitment are firm, and everything else is listed under **Other next steps mentioned (unconfirmed)**.
- **Decisions, Risks and Open Questions.** A similar pass (two reads with different chunk boundaries, then a quote check, a second look and a one-item-at-a-time support check) fills these sections. Items that pass are shown normally; doubtful ones appear in labelled **Possible … (unconfirmed)** blocks instead of being dropped or passed off as fact.
- **Transcript tab** in the Meetings workspace: the cleaned transcript with each speaker's name, read-only.
- **Single-microphone meetings.** When the remote audio was not captured, the Mic track is analyzed for voices automatically, so speakerphone and in-person meetings get names too.
- **Catch-up tool** (`catch_up.py`): rebuild older meetings with names from their saved material (no audio needed) in a staging folder, then apply with a backup of every replaced file and a per-meeting `undo`. `rebuild-all` (resumable, newest first), `tidy-all` and `apply-all` handle many meetings at once.

### Fixed
- Open questions are no longer closed by a later mention that only parks the topic or by the same speaker repeating it.
- Near-duplicate wording (different word endings) is recognized, and stance statements or things said in the meeting itself no longer become action items.

### Documentation
- User Guide and Architecture describe named transcripts, the new passes and the catch-up tool.

## v2.2 — 2026-10-24

### Added
- Voices that are really static or silence are detected and set aside: they no longer form groups on the Speakers screen, count as unnamed in Who Spoke, or inflate unnamed counts, and the Voices sheet shows them last with an **It is a person** option. `voice_cli.py noise-scan` checks meetings analyzed earlier; `noise-check RUN` shows the measurements.
- **Change…** in the meeting Voices sheet corrects a wrong name and takes back what the app learned from it, deleting a profile that came only from the mistake.
- `voice_cli.py check` reports whether the voice environment is ready (packages, Hugging Face login, access to each model).

### Documentation
- Installation guide: a step-by-step voice-recognition section covering the separate Python environment, the Hugging Face account, token and gated model pages, and how to verify the setup.

## v2.1 — 2026-10-24

### Added (Speakers, optional voice recognition)
- A **Speakers** workspace lists unnamed voices that keep coming back, with short clips to listen to, a name field with a Known people menu, and confirmation before naming. Naming applies to every meeting in the group and teaches the app the person's voice.
- **Hide for Now** and **Don't Track** keep the list manageable; both are remembered per meeting voice, without saving a fingerprint, and can be undone.
- **Voices…** in a meeting's header (and **Name Voices in a Meeting** on the Speakers screen) names a single voice in a single meeting, even when it has not appeared in other meetings yet.
- A **Who Spoke** section in meeting detail shows the people heard and how long each spoke.
- After naming someone, the app re-checks your other meetings in seconds using fingerprints it already saved (`voice_cli.py rematch`), so no separate re-analysis step is needed.
- Preferences → Voices can set how long fingerprints of unnamed voices are remembered (six months by default; the previous limit was never applied). Listening clips are deleted when you leave the Speakers screen or quit.

### Fixed
- The published copy of a meeting's voice information is now kept up to date, and the meeting list's participants refresh after voices are named.

## v2.0 — 2026-10-22

### Added (voice recognition, optional and off by default)
- Voice fingerprints, learned locally, that turn the generic "Remote" speaker into real names. Fingerprints stay on your Mac and are never saved in meetings, exports, archives or the repository.
- A command-line workflow (`voice_cli.py`) to learn people from one-on-one recordings, list recurring unnamed voices, listen to short clips before naming anyone, and name a voice or a whole group of recurring voices at once. Re-analyzing meetings keeps names you confirmed by hand.
- An optional step after each transcription ("Recognizing voices…") that identifies the voices in the new meeting and writes a `speakers.json` next to it. It never affects the transcript if it fails, and every run is logged so it can be checked outside Terminal.
- Voice-based participants: the meeting list can show the people who actually spoke instead of names guessed from the title and transcript. Previews and undo are available (`participants-new`, `--restore`).
- Preferences → Voices: a switch for automatic recognition, a switch for voice-based participants, the number of people with a fingerprint, and the most recent automatic runs.
- `show --clips --count N` saves several short audio clips of each voice so you can be sure of who is who.

## v1.3 — 2026-10-20

- Preferences → Storage has a new Backups section: second backup folder, keep counts for each location, last-backup status and Back Up Now.

### Added (Meetings workspace)
- Folders for organizing meetings, with a Meetings sidebar (All Meetings, Recent, Unpublished, Not in a Folder, Folders, Dynamic and Fixed sessions) and quick **Add to** menus.
- Sort folders and sessions A–Z or drag them into a manual order; the order is saved.
- **Make Session from Folder…** and one-step **Make 1v1 Session With** for a person's one-on-one meetings.
- Dynamic session rules can match **All** or **Any** rule, and Dynamic sessions now refresh automatically when the app opens and when meetings are added, published or deleted.
- **Changes** view ("What changed since last time?") for a selected session.
- Meeting list grouping (by month or person) and a density setting.
- Search can be scoped to a folder or a session.
- Member list for a session in the Ask view.
- Preferences reorganized into Storage, Local AI and Meetings tabs; Meetings settings apply instantly.

### Added (safety)
- Unfinished recordings are finalized and queued automatically at the next launch; unrecoverable captures are kept.
- Automatic local backups of folders, session order, saved sessions and local-only project files (private ignore list, helper scripts, local settings), with `tools/mt backup` to list and restore, and an optional second copy on another volume such as a NAS.
- `tools/mt rebuild-index` to rebuild the meeting index after moving the archive folder.

### Changed
- Removed the standalone Sessions tab; sessions are managed in the Meetings sidebar, and Search results for sessions open there.
- Meetings sidebar toggles respond immediately; Meetings preferences no longer redraw the whole Preferences window.
- Friendlier message when a session name is already in use.

### Earlier unreleased changes
- Tightened explicit decision fallback recovery so recovered candidates must pass the same proposition-level evidence validation as model-extracted decisions, preventing descriptive or interrogative "is out" fragments from becoming authoritative decisions.
- Tightened grounded precision validation for decisions, commitments, and open questions: rejects false `is out` decision fragments, clipped commitments, malformed question-like statements, duplicate commitments, and locally answered/rhetorical questions while preserving explicitly unresolved questions.
- Changed setup bootstrap to preserve existing setup paths/models by default, choose a hardware-aware model only for fresh installs, and avoid reinstalling functional local dependencies.

### Added
- Added Preferences controls for Auto / Ollama / MLX inference selection, including the effective backend/model and hardware-aware Auto resolution.
- Added a pluggable local inference backend boundary with Ollama remaining the default and an opt-in MLX backend for higher-memory Apple Silicon systems.
- Added a transparent macOS setup/validation workflow with dry-run/check modes, configurable storage/model paths, documented network actions, safe Application Support configuration backups, and optional Xcode build validation.
- Added install metadata so the Swift app can locate the Python backend from a configurable repository directory instead of requiring one fixed checkout path.
- Added configurable Working, Archive, and Meetings / Recordings paths.
- Added `docs/SETUP_AND_SECURITY.md` documenting exactly what setup installs, changes, downloads, and does not upload.
- Added a dry-run-first private-to-public synchronization helper with public-only file preservation, transient-file exclusion, candidate validation, and post-sync validation.
- Added a repeatable public-release export builder that strips private/per-user state, rewrites public-safe bundle identifiers, and requires a clean release audit.
- Added a tracked-file public-release audit scanner with optional Git-ignored sensitive-literal denylist support.
- Added a Public Release Privacy Guide covering sanitized exports, fresh public history, and manual review requirements.
- Hardware-aware performance profile UX in Preferences, including detected hardware, effective profile resolution (for example, `Auto → High Performance`), context mode, effective context size, and direct-token budget.
- Repository-wide automated regression discovery under `tests/` with a single documented test command.
- Primary project documentation set:
  - `README.md`
  - `docs/INSTALL.md`
  - `docs/USER_GUIDE.md`
  - `docs/ARCHITECTURE.md`
  - `docs/DEVELOPMENT.md`

### Changed
- Changed the default inference preference to Auto: capable Apple Silicon Macs with at least 36 GB unified memory use MLX when available, while lower-memory or unsupported systems retain Ollama.
- Removed tracked Xcode per-user state and anonymized remaining legacy/Swift/source examples that identified a developer, coworker, or supplier.
- Externalized organization-specific topic-normalization rules into Git-ignored local business context configuration.
- Externalized local user identity/self-reference aliases into a Git-ignored runtime configuration so real names no longer need to live in committed application source.
- Replaced organization-specific people and supplier examples in production prompt templates with behavior-equivalent generic examples for safer public-release preparation.
- Reorganized automated tests under `tests/` and moved manual smoke/diagnostic scripts under `tools/diagnostics/` so they are no longer executed accidentally by test discovery.
- Moved maintenance, backfill, and query utilities under `tools/`.
- Moved retired Qt/PySide application code under `legacy/qt/`.
- Simplified and clarified Python runtime dependencies, including explicitly declaring the Markdown dependency used by the current backend.
- Clarified the SwiftUI/Python boundary in project documentation: Swift owns the native app experience while Python remains the source of truth for transcription, AI, memory, sessions, persistence, and publishing.

### Fixed
- Tightened recovered open-question filtering to reject incomplete ASR fragments and dangling question clauses while preserving complete unresolved business questions.
- Tightened grounded meeting extraction so conditional or low-information offers are not promoted to commitments, adjacent pronoun-based commitment fragments are merged, ambiguous removal decisions require same-turn business context, and open-question recovery rejects transcript spill, near-duplicates, and unrelated uncertainty.
- Fixed fresh installations ignoring the configured Meetings / Recordings directory during transcription preflight and runtime processing.
- Grounded Risks and Concerns in transcript evidence so unsupported hypothetical risks are omitted and sections with no supported risks render `None identified.`
- Stabilized grounded meeting-memory and summary composition so precision-sensitive sections are sourced from structured evidence rather than free-form narrative output.
- Fixed explicit decision recovery for vendor-removal decisions and semantic deduplication of repeated decision fragments.
- Prevented malformed or rhetorical questions from being promoted into authoritative open questions.
- Prevented unsupported vendor-selection language from being promoted into structured decisions/topics.
- Fixed topic-status reconciliation so an approved decision does not incorrectly imply an entire migration or implementation topic is complete.
- Fixed duplicate Topics rendering in the SwiftUI meeting detail view.
- Fixed metadata ordering/recovery so completed transcript/summary artifacts can resume safely without rerunning Whisper or the LLM.
- Fixed narrative consistency so the Executive Summary cannot claim there were no decisions or claim action items existed when authoritative structured sections say otherwise.

## Development Milestones

### 2026-09-27 — Repository, documentation, and performance-profile cleanup

#### Added
- Completed a full repository cleanup pass while preserving meaningful automated regression coverage.
- Established `tests/`, `tools/`, `legacy/`, and `docs/internal/` as the primary homes for automated tests, utilities, retired UI code, and historical planning notes.
- Added the full user/developer documentation set and linked it from the root README.
- Added backend-provided descriptions for performance profiles so Swift can display behavior without duplicating resolution logic.
- Added Preferences display for detected hardware, requested profile, effective profile, context mode, effective context size, and direct-token budget.

#### Changed
- Converted manual `test_*.py` scripts into explicitly named diagnostics outside the automated test suite.
- Consolidated test discovery into:

  ```bash
  python -m unittest discover -s tests -p 'test_*.py' -v
  ```

- Verified the reorganized suite with 286 passing automated tests after the cleanup.

### 2026-09-26 — Grounded meeting memory and summary stabilization

#### Changed
- Made structured meeting memory authoritative for precision-sensitive summary sections such as Decisions, Action Items, Open Questions, and Topics.
- Added deterministic recovery and reconciliation around explicit transcript-supported decisions rather than adding another LLM validation pass.
- Preserved the hardware-aware Direct vs. Chunked execution strategy and the existing Whisper chunking model while tightening post-processing.

#### Fixed
- Recovered explicit decisions that the structured extractor omitted.
- Removed malformed ASR decision fragments and semantic duplicates.
- Rejected synthetic analyst-style questions and malformed/rhetorical transcript questions from authoritative meeting memory.
- Prevented topic summaries from inventing action items when authoritative commitments/follow-ups were empty.
- Prevented unsupported vendor recommendations from becoming authoritative facts.
- Corrected topic status handling for unresolved amendments, migrations, and implementation work.
- Corrected narrative/structured-section contradictions.
- Added production-path regression coverage based on real failure modes uncovered during repeated end-to-end validation.
- Fixed post-summary artifact ordering so metadata is created before structured consumers and refreshed after final artifact generation.
- Added recovery behavior that can reuse completed transcript/summary artifacts instead of retranscribing/re-summarizing after late-stage failures.

### September 2026 — Native SwiftUI application expansion

#### Added
- Native SwiftUI application shell for Meetings, Sessions, Search, Preferences, and Transcribe workflows.
- Native multi-channel recording flow using the established five-channel audio contract.
- Swift meeting browser/detail views backed by Python services.
- Saved Sessions with fixed and dynamic criteria.
- Persisted session conversation history and resume/continue behavior.
- Global search across structured meeting fields and saved sessions.
- Prompt favorites and reusable query recipes.
- Hardware-aware execution profiles and Auto resolution based on detected Apple Silicon hardware/memory.
- Query execution planning with Direct and Chunked modes, token budgeting, context overrides, execution metadata, and calibration telemetry.
- Queue-based transcription workflow and resumable publish/archive behavior.

#### Changed
- Established Python as the backend/source of truth while moving the user experience to SwiftUI.
- Kept model discovery, performance-profile resolution, session/query logic, persistence, and publishing in Python and exposed them through the backend bridge.
- Improved meeting-detail text presentation and split-pane behavior for the native application.

### August 2026 — Archive, metadata, and meeting-index foundation

#### Added
- Meeting metadata and consolidated meeting index generation.
- OneNote-friendly export generation and recovery support.
- Archive/publish lifecycle with verification and retention controls.
- Meeting browsing/indexing foundations that later supported the native application.

---

## v1.2 — 2026-08-06

### Added

#### OneNote Export Workflow
- Added OneNote-friendly HTML export generation.
- Added recovery option to generate OneNote exports from completed meetings.
- Added dedicated `exports/` directory for generated artifacts.
- OneNote export filenames include the meeting run identifier for easy NAS sharing.
- OneNote exports can be regenerated without rerunning Whisper or AI processing.

#### Meeting Metadata Foundation
- Added centralized application metadata configuration.
- Added `APP_NAME` and `APP_VERSION` configuration values.
- Added new `metadata.py` module for generating `meeting_metadata.json`.
- Metadata tracks meeting identity and generated artifacts.
- Recovery workflows automatically refresh metadata after artifact changes.

#### Meeting Index Foundation
- Added `indexer.py` module for generating a consolidated meeting index.
- Added `meeting_index.json` generation from individual `meeting_metadata.json` files.
- Added meeting location references to index entries for future navigation and archive workflows.
- Added isolated index test coverage.

### Changed

#### HTML Generation
- Consolidated HTML generation usage across recovery workflows.
- Updated rebuild workflow to use shared HTML generator functions.

### Developer Experience
- Added reusable metadata test coverage.
- Added developer virtual environment helper script.
- Continued small, feature-focused Git commits.

## v1.1 — 2026-08-03

### Added
- Introduced a dedicated `html_generator.py` module.
- Added reusable `build_transcript_html()` function.
- Added reusable `build_summary_html()` function.
- Added isolated HTML generator test coverage.
- Began the project documentation structure.

### Changed
- Refactored `transcribe.py` to delegate HTML generation to `html_generator.py`.
- Removed approximately 150 lines of embedded HTML/CSS from `transcribe.py`.
- Eliminated duplicated HTML generation logic.
- Transcript HTML generation now uses reusable helper functions.
- Summary HTML generation now uses reusable helper functions.
- Verified that HTML output remained functionally identical after refactoring.
- Added exception handling around AI cleanup and summary generation to allow the pipeline to continue when individual chunks fail.

### Infrastructure
- Initialized Git repository.
- Established first project commit history.
- Tagged initial working baseline as **v1.0**.
- Adopted small, feature-focused Git commits.

## v1.0 — 2026-08-03

### Initial Release

#### Features
- Zoom meeting transcription pipeline.
- Separate transcription of remote and microphone audio.
- Automatic transcript merging.
- Silence removal.
- Adjacent speaker merging.
- AI-powered transcript cleanup.
- Hierarchical AI meeting summarization.
- Markdown transcript generation.
- HTML transcript generation.
- HTML meeting summary generation.
- Chunked processing for long meetings.
- Project preflight validation.

#### Documentation
- Initial README.
