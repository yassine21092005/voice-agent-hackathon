# Voice history, 23–24 November 2026

Times are commit author times, Paris (+01:00). Remote tips were fetched from team17. This combines separate histories, so chronological adjacency does not imply ancestry. Source and configuration imports are listed separately from runtime changes. The untracked deployment environment has no historical audit trail. No private environment file was read into this report.

Branches examined: voice-local/original (`81b4721`), voice-local/rehearsal (`6d575a1`), voice-timeline/ayoub_web (`258dde0`), voice-timeline/fusion-v2 (`00495ec`), voice-timeline/main (`03cb95e`), voice-timeline/prevision (`53af918`), voice-timeline/prevision-ancienne (`ee20f7e`), voice-timeline/rendu (`56dd16b`), voice-timeline/voice-erp-kit-import (`8c92986`). Local backup and publishing branches were checked for extra voice commits.

The earlier speed-only working folder does not have a Git commit in these histories. Its inbound loop and session hashes are in `speed-source.json`. Its 140 ms WAV acknowledgement and exact single-product request handler were both measured independently of the Git releases.

### 2026-11-23 21:14 · cc3b263

Initial kit. Push-to-talk audio, streaming speech providers, sentence playback and model adapters. Establishes the starting defaults.

First-parent snapshot, 207 matching paths. Full manifest: `git diff-tree --root -m -r --no-commit-id --name-only cc3b263`.

### 2026-11-24 00:02 · 03cb95e

Night desk. Adds caller context after the static prefix, prompt cache accounting, a selectable voice model and cached waiting phrases 600 ms after transcription. The live checkout protocol in the later kit is a different generation.

`.env.example`; `apps/ai/app/agent/caller.py`; `apps/ai/app/agent/context_digest.py`; `apps/ai/app/agent/loop.py`; `apps/ai/app/agent/prompts.py`; `apps/ai/app/cli.py`; `apps/ai/app/clients/__init__.py`; `apps/ai/app/clients/anthropic.py`; `apps/ai/app/clients/base.py`; `apps/ai/app/clients/factory.py`; `apps/ai/app/clients/gemini.py`; `apps/ai/app/clients/openai.py`; `apps/ai/app/config.py`; `apps/ai/app/main.py`; `apps/ai/app/routers/chat.py`; `apps/ai/app/services/fillers.py`; `apps/ai/app/services/turn_log.py`; `apps/ai/app/services/voice_session.py`; `apps/ai/app/tools/__init__.py`; `apps/ai/app/tools/billing.py`; `apps/ai/app/tools/catalog.py`; `apps/ai/app/tools/orders.py`; `apps/ai/tests/conftest.py`; `apps/ai/tests/test_agent_erp_voice.py`; `apps/ai/tests/test_history_pairing.py`; `apps/ai/tests/test_latency.py`; `apps/ai/tests/test_live_stt.py`; `apps/ai/tests/test_order_tools.py`; `apps/ai/tests/test_prompt_and_caller.py`; `docker-compose.yml`

### 2026-11-24 00:24 · ac09e4d

Nested import of the project configuration, environment template and guides. Packaging snapshot.

`voice-erp-kit/.env.example`; `voice-erp-kit/Makefile`; `voice-erp-kit/docker-compose.yml`; `voice-erp-kit/pnpm-lock.yaml`

### 2026-11-24 00:24 · c64ed24

Nested Python manifest and lockfile, first import.

`voice-erp-kit/apps/ai/.gitignore`; `voice-erp-kit/apps/ai/.python-version`; `voice-erp-kit/apps/ai/README.md`; `voice-erp-kit/apps/ai/pyproject.toml`; `voice-erp-kit/apps/ai/uv.lock`

### 2026-11-24 00:25 · 87b67f8

Nested API configuration, CLI and FastAPI entry point, first import.

`voice-erp-kit/apps/ai/app/__init__.py`; `voice-erp-kit/apps/ai/app/cli.py`; `voice-erp-kit/apps/ai/app/config.py`; `voice-erp-kit/apps/ai/app/main.py`

### 2026-11-24 00:26 · 1ad377b

Second nested import of project configuration and environment template.

`voice-erp-kit/.env.example`; `voice-erp-kit/Makefile`; `voice-erp-kit/docker-compose.yml`; `voice-erp-kit/pnpm-lock.yaml`

### 2026-11-24 00:27 · 8a170e7

Python service manifest and lockfile import.

`voice-erp-kit/apps/ai/.gitignore`; `voice-erp-kit/apps/ai/.python-version`; `voice-erp-kit/apps/ai/README.md`; `voice-erp-kit/apps/ai/pyproject.toml`; `voice-erp-kit/apps/ai/uv.lock`

### 2026-11-24 00:27 · 0408778

Service boot, settings and command runner import.

`voice-erp-kit/apps/ai/app/__init__.py`; `voice-erp-kit/apps/ai/app/cli.py`; `voice-erp-kit/apps/ai/app/config.py`; `voice-erp-kit/apps/ai/app/main.py`

### 2026-11-24 00:27 · 78e6f7d

Checkout consent, agent loop and prompts import. Includes deterministic readback/confirmation.

`voice-erp-kit/apps/ai/app/agent/__init__.py`; `voice-erp-kit/apps/ai/app/agent/checkout.py`; `voice-erp-kit/apps/ai/app/agent/jev_examples.py`; `voice-erp-kit/apps/ai/app/agent/loop.py`; `voice-erp-kit/apps/ai/app/agent/prompts.py`; `voice-erp-kit/apps/ai/app/agent/sanitize.py`

### 2026-11-24 00:27 · 9d78323

Anthropic SSE, Soniox WebSocket, ElevenLabs streaming and shared HTTP client import.

`voice-erp-kit/apps/ai/app/clients/__init__.py`; `voice-erp-kit/apps/ai/app/clients/anthropic.py`; `voice-erp-kit/apps/ai/app/clients/audio.py`; `voice-erp-kit/apps/ai/app/clients/base.py`; `voice-erp-kit/apps/ai/app/clients/deepgram.py`; `voice-erp-kit/apps/ai/app/clients/elevenlabs.py`; `voice-erp-kit/apps/ai/app/clients/factory.py`; `voice-erp-kit/apps/ai/app/clients/gemini.py`; `voice-erp-kit/apps/ai/app/clients/gradium.py`; `voice-erp-kit/apps/ai/app/clients/http.py`; `voice-erp-kit/apps/ai/app/clients/jev.py`; `voice-erp-kit/apps/ai/app/clients/mock_llm.py`; `voice-erp-kit/apps/ai/app/clients/mock_speech.py`; `voice-erp-kit/apps/ai/app/clients/openai.py`; `voice-erp-kit/apps/ai/app/clients/soniox.py`; `voice-erp-kit/apps/ai/app/clients/ws.py`

### 2026-11-24 00:27 · c32992f

Wire schemas including turn timing and speech events imported.

`voice-erp-kit/apps/ai/app/schemas/__init__.py`; `voice-erp-kit/apps/ai/app/schemas/base.py`; `voice-erp-kit/apps/ai/app/schemas/chat.py`; `voice-erp-kit/apps/ai/app/schemas/command.py`; `voice-erp-kit/apps/ai/app/schemas/service.py`; `voice-erp-kit/apps/ai/app/schemas/voice.py`

### 2026-11-24 00:27 · 96b7ebb

Push-to-talk session, utterance handling, vocabulary and audit imported.

`voice-erp-kit/apps/ai/app/services/__init__.py`; `voice-erp-kit/apps/ai/app/services/command.py`; `voice-erp-kit/apps/ai/app/services/utterance.py`; `voice-erp-kit/apps/ai/app/services/vocabulary.py`; `voice-erp-kit/apps/ai/app/services/voice_audit.py`; `voice-erp-kit/apps/ai/app/services/voice_session.py`

### 2026-11-24 00:27 · 12e085e

ERP tools, catalog offers, orders, actor attribution and tool registry imported.

`voice-erp-kit/apps/ai/app/tools/__init__.py`; `voice-erp-kit/apps/ai/app/tools/calls.py`; `voice-erp-kit/apps/ai/app/tools/catalog.py`; `voice-erp-kit/apps/ai/app/tools/context.py`; `voice-erp-kit/apps/ai/app/tools/erp.py`; `voice-erp-kit/apps/ai/app/tools/history.py`; `voice-erp-kit/apps/ai/app/tools/orders.py`; `voice-erp-kit/apps/ai/app/tools/registry.py`

### 2026-11-24 00:28 · 823146e

AI regression tests imported.

`voice-erp-kit/apps/ai/tests/conftest.py`; `voice-erp-kit/apps/ai/tests/test_agent_erp_voice.py`; `voice-erp-kit/apps/ai/tests/test_checkout_voice.py`; `voice-erp-kit/apps/ai/tests/test_clients.py`; `voice-erp-kit/apps/ai/tests/test_history_pairing.py`; `voice-erp-kit/apps/ai/tests/test_jev.py`; `voice-erp-kit/apps/ai/tests/test_live_stt.py`; `voice-erp-kit/apps/ai/tests/test_speech_providers.py`; `voice-erp-kit/apps/ai/tests/test_tool_registration_errors.py`; `voice-erp-kit/apps/ai/tests/test_tools_and_mock.py`

### 2026-11-24 00:28 · b2bc828

Voice WebSocket and other routers imported.

`voice-erp-kit/apps/ai/app/routers/__init__.py`; `voice-erp-kit/apps/ai/app/routers/chat.py`; `voice-erp-kit/apps/ai/app/routers/command.py`; `voice-erp-kit/apps/ai/app/routers/health.py`; `voice-erp-kit/apps/ai/app/routers/speech.py`; `voice-erp-kit/apps/ai/app/routers/sse.py`; `voice-erp-kit/apps/ai/app/routers/voice.py`

### 2026-11-24 00:28 · 68c7767

Prerecorded French speech fixtures imported.

`voice-erp-kit/apps/ai/tests/fixtures/voice/ambiguous.wav`; `voice-erp-kit/apps/ai/tests/fixtures/voice/complaint.wav`; `voice-erp-kit/apps/ai/tests/fixtures/voice/replacement.wav`; `voice-erp-kit/apps/ai/tests/fixtures/voice/stock.wav`

### 2026-11-24 00:29 · 94d6674

Empty import commit by tree comparison. No effective router change.

### 2026-11-24 00:29 · d61b401

Read-only history evidence for browser recording and actual audio playback.

`voice-erp-kit/apps/web/src/features/assistant/AssistantPanel.tsx`; `voice-erp-kit/apps/web/src/features/assistant/LiveTranscript.tsx`; `voice-erp-kit/apps/web/src/features/assistant/ai-client.ts`; `voice-erp-kit/apps/web/src/features/assistant/audio-player.ts`; `voice-erp-kit/apps/web/src/features/assistant/chat-store.ts`; `voice-erp-kit/apps/web/src/features/assistant/silence-endpoint.ts`; `voice-erp-kit/apps/web/src/features/assistant/tools.tsx`; `voice-erp-kit/apps/web/src/features/assistant/turn-recorder.ts`; `voice-erp-kit/apps/web/src/features/assistant/useVoiceSession.ts`

### 2026-11-24 00:29 · e0e3b0b

Separate command-mode voice UI imported.

`voice-erp-kit/apps/web/src/features/voice-command/VoiceCommand.tsx`; `voice-erp-kit/apps/web/src/features/voice-command/engine.ts`; `voice-erp-kit/apps/web/src/features/voice-command/index.ts`; `voice-erp-kit/apps/web/src/features/voice-command/parts.tsx`

### 2026-11-24 00:31 · 1da43c0

ERP business services including order review, reservation, search and availability imported.

`voice-erp-kit/apps/backend/app/services/orders.py`; `voice-erp-kit/apps/backend/app/services/search.py`; `voice-erp-kit/apps/backend/app/services/stock.py`

### 2026-11-24 00:31 · 463d39a

Imports apps/web/src/pages/voice; packaging of an existing snapshot.

`voice-erp-kit/apps/web/src/pages/voice/command.tsx`; `voice-erp-kit/apps/web/src/pages/voice/index.tsx`; `voice-erp-kit/apps/web/src/pages/voice/live-activity.tsx`; `voice-erp-kit/apps/web/src/pages/voice/metrics.tsx`; `voice-erp-kit/apps/web/src/pages/voice/timeline.tsx`

### 2026-11-24 00:32 · 102c514

Imports data/context; packaging of an existing snapshot.

### 2026-11-24 00:33 · 8bd0d6a

Imports data/context/suppliers; packaging of an existing snapshot.

### 2026-11-24 00:33 · 4576fde

Client API/schema contracts imported.

`voice-erp-kit/packages/shared/src/ai.ts`; `voice-erp-kit/packages/shared/src/api.ts`; `voice-erp-kit/packages/shared/src/domain.ts`; `voice-erp-kit/packages/shared/src/index.ts`

### 2026-11-24 00:33 · 6b35b6a

Developer scripts imported, including demo/check commands.

`voice-erp-kit/scripts/check-no-native-controls.sh`; `voice-erp-kit/scripts/check-no-native-date.sh`; `voice-erp-kit/scripts/dev.sh`; `voice-erp-kit/scripts/gen-types.sh`; `voice-erp-kit/scripts/setup.sh`; `voice-erp-kit/scripts/voice-eval.mjs`

### 2026-11-24 00:33 · 2aa12a3

Container build and entry points imported.

`voice-erp-kit/docker/python.Dockerfile`; `voice-erp-kit/docker/web.Dockerfile`

### 2026-11-24 00:34 · f5a7df5

Context import for the first 32 fictional clients. Input data, no provider setting.

### 2026-11-24 00:35 · 92dc457

Context import for clients 33–64. Input data, no provider setting.

### 2026-11-24 00:35 · 8c92986

Context import for remaining fictional clients. Input data, no provider setting.

### 2026-11-24 00:52 · 828796f

Promotes imported kit to repository root. Checkout, consent and deterministic post-tool replies run in the main tree. This Git tree differs from the later speed-only folder.

`apps/ai/app/agent/checkout.py`; `apps/ai/app/agent/loop.py`; `apps/ai/app/agent/prompts.py`; `apps/ai/app/clients/http.py`; `apps/ai/app/clients/mock_llm.py`; `apps/ai/app/main.py`; `apps/ai/app/schemas/__init__.py`; `apps/ai/app/schemas/chat.py`; `apps/ai/app/schemas/voice.py`; `apps/ai/app/services/utterance.py`; `apps/ai/app/services/voice_audit.py`; `apps/ai/app/services/voice_session.py`; `apps/ai/app/tools/__init__.py`; `apps/ai/app/tools/calls.py`; `apps/ai/app/tools/catalog.py`; `apps/ai/app/tools/orders.py`; `apps/ai/app/tools/registry.py`; `apps/ai/tests/conftest.py`; `apps/ai/tests/fixtures/voice/ambiguous.wav`; `apps/ai/tests/fixtures/voice/complaint.wav`; `apps/ai/tests/fixtures/voice/replacement.wav`; `apps/ai/tests/fixtures/voice/stock.wav`; `apps/ai/tests/test_checkout_voice.py`; `apps/ai/tests/test_tools_and_mock.py`; `apps/backend/app/services/orders.py`; `apps/backend/app/services/stock.py`; `apps/web/src/features/assistant/silence-endpoint.ts`; `apps/web/src/features/assistant/useVoiceSession.ts`; `apps/web/src/features/voice-command/parts.tsx`; `apps/web/src/pages/voice/index.tsx`; `apps/web/src/pages/voice/metrics.tsx`; `docker-compose.yml`; `packages/shared/src/ai.ts`; `packages/shared/src/api.ts`; `scripts/voice-eval.mjs`

### 2026-11-24 00:52 · e8c3e08

Shell executable permissions only.

`scripts/check-no-native-controls.sh`; `scripts/check-no-native-date.sh`; `scripts/dev.sh`; `scripts/gen-types.sh`; `scripts/setup.sh`

### 2026-11-24 01:14 · 00495ec

Fusion. Caller context, Jev consent fallback, 750-token voice ceiling and parallel reads. Cached phrase scheduled 600 ms after final STT.

`apps/ai/app/agent/checkout.py`; `apps/ai/app/agent/loop.py`; `apps/ai/app/agent/prompts.py`; `apps/ai/app/clients/http.py`; `apps/ai/app/clients/mock_llm.py`; `apps/ai/app/main.py`; `apps/ai/app/routers/__init__.py`; `apps/ai/app/routers/campaigns.py`; `apps/ai/app/schemas/__init__.py`; `apps/ai/app/schemas/chat.py`; `apps/ai/app/schemas/voice.py`; `apps/ai/app/services/campaigns.py`; `apps/ai/app/services/utterance.py`; `apps/ai/app/services/voice_audit.py`; `apps/ai/app/services/voice_session.py`; `apps/ai/app/tools/__init__.py`; `apps/ai/app/tools/calls.py`; `apps/ai/app/tools/campaigns.py`; `apps/ai/app/tools/catalog.py`; `apps/ai/app/tools/orders.py`; `apps/ai/app/tools/registry.py`; `apps/ai/tests/conftest.py`; `apps/ai/tests/fixtures/voice/ambiguous.wav`; `apps/ai/tests/fixtures/voice/complaint.wav`; `apps/ai/tests/fixtures/voice/replacement.wav`; `apps/ai/tests/fixtures/voice/stock.wav`; `apps/ai/tests/test_checkout_voice.py`; `apps/ai/tests/test_order_tools.py`; `apps/ai/tests/test_tools_and_mock.py`; `apps/backend/app/services/orders.py`; `apps/backend/app/services/stock.py`; `apps/web/src/features/assistant/silence-endpoint.ts`; `apps/web/src/features/assistant/useVoiceSession.ts`; `apps/web/src/features/voice-command/parts.tsx`; `apps/web/src/pages/voice/index.tsx`; `apps/web/src/pages/voice/metrics.tsx`; `docker-compose.yml`; `packages/shared/src/ai.ts`; `packages/shared/src/api.ts`; `scripts/voice-eval.mjs`

### 2026-11-24 02:45 · 6d575a1

Humanization / speed. French normalization and explicit TTS settings, 650 ms endpoint configuration, and a 200 ms release-triggered cached phrase. Introduces private studio code on a separate path.

`.env.example`; `apps/ai/app/agent/prompts.py`; `apps/ai/app/clients/elevenlabs.py`; `apps/ai/app/clients/soniox.py`; `apps/ai/app/routers/__init__.py`; `apps/ai/app/routers/campaigns.py`; `apps/ai/app/routers/studio.py`; `apps/ai/app/schemas/chat.py`; `apps/ai/app/schemas/studio.py`; `apps/ai/app/services/campaigns.py`; `apps/ai/app/services/fillers.py`; `apps/ai/app/services/spoken_french.py`; `apps/ai/app/services/studio.py`; `apps/ai/app/services/studio_live.py`; `apps/ai/app/services/studio_replay.py`; `apps/ai/app/services/studio_store.py`; `apps/ai/app/services/voice_session.py`; `apps/ai/app/tools/__init__.py`; `apps/ai/app/tools/campaigns.py`; `apps/ai/tests/test_clients.py`; `apps/ai/tests/test_live_stt.py`; `apps/ai/tests/test_speech_providers.py`; `apps/ai/tests/test_studio.py`; `apps/backend/app/services/orders.py`; `apps/web/src/features/assistant/studio-recording.ts`; `apps/web/src/features/assistant/useVoiceSession.ts`; `packages/shared/src/ai.ts`; `packages/shared/src/index.ts`; `packages/shared/src/studio.ts`; `scripts/studio-load.py`; `scripts/studio-voice-compare.py`

### 2026-11-24 03:58 · ee20f7e

Sibling purchasing forecast adds a tool and static prompt material. Changes the possible tool prefix.

`apps/ai/app/agent/prompts.py`; `apps/ai/app/tools/__init__.py`; `apps/ai/app/tools/catalog.py`; `apps/ai/app/tools/forecast.py`; `apps/ai/tests/test_forecast_tool.py`; `apps/ai/tests/test_latency.py`; `apps/ai/tests/test_order_tools.py`; `packages/shared/src/forecast.ts`; `packages/shared/src/index.ts`

### 2026-11-24 04:42 · 4ab47de

Independent local snapshot of the humanized build. Talia defaults, shorter direct openings, one waiting phrase per conversation after a live read has been pending 1.25 s, and campaign negotiation. First evidence of this complete combination, rather than a parented single-change commit.

First-parent snapshot, 245 matching paths. Full manifest: `git diff-tree --root -m -r --no-commit-id --name-only 4ab47de`.

### 2026-11-24 06:22 · a205248

Sibling speed and humanization branch. Adds end-of-text flush during tool generation, clause guard, blocked-account handling, revised tools, post-transcript fillers and an acknowledgement. Published title mentions Haiku; runtime still follows environment configuration.

`apps/ai/app/agent/blocked.py`; `apps/ai/app/agent/caller.py`; `apps/ai/app/agent/checkout.py`; `apps/ai/app/agent/loop.py`; `apps/ai/app/agent/prompts.py`; `apps/ai/app/agent/voice_guard.py`; `apps/ai/app/clients/__init__.py`; `apps/ai/app/clients/anthropic.py`; `apps/ai/app/clients/base.py`; `apps/ai/app/clients/openai.py`; `apps/ai/app/schemas/chat.py`; `apps/ai/app/services/fillers.py`; `apps/ai/app/services/voice_session.py`; `apps/ai/app/tools/__init__.py`; `apps/ai/app/tools/calls.py`; `apps/ai/app/tools/catalog.py`; `apps/ai/app/tools/dates.py`; `apps/ai/app/tools/forecast.py`; `apps/ai/app/tools/history.py`; `apps/ai/app/tools/orders.py`; `apps/ai/app/tools/registry.py`; `apps/ai/tests/test_clients.py`; `apps/ai/tests/test_forecast_tool.py`; `apps/ai/tests/test_guard_erp_truth.py`; `apps/ai/tests/test_haiku_discipline.py`; `apps/ai/tests/test_history_pairing.py`; `apps/ai/tests/test_short_turns.py`; `apps/backend/app/services/orders.py`; `packages/shared/src/ai.ts`; `packages/shared/src/api.ts`

### 2026-11-24 06:35 · 35f27bd

Humanization on sibling. Filters internal step narration while preserving promises and questions.

`apps/ai/app/agent/prompts.py`; `apps/ai/app/agent/voice_guard.py`; `apps/ai/tests/test_step_narration.py`

### 2026-11-24 07:28 · 4f58fd5

Sibling forecast-aware prompt, caller and stock tools; changes the static prefix and the tool set.

`apps/ai/app/agent/caller.py`; `apps/ai/app/agent/loop.py`; `apps/ai/app/agent/prompts.py`; `apps/ai/app/tools/catalog.py`; `apps/ai/app/tools/forecast.py`; `apps/ai/app/tools/orders.py`; `apps/ai/app/tools/registry.py`; `apps/ai/tests/test_forecast_tool.py`; `packages/shared/src/forecast.ts`; `scripts/forecast_figures.py`

### 2026-11-24 07:32 · a0c0a77

Sibling wording prevents speaking internal tool/field names; revises forecast descriptions.

`apps/ai/app/agent/prompts.py`; `apps/ai/app/tools/forecast.py`; `apps/ai/tests/test_forecast_tool.py`

### 2026-11-24 07:42 · 5ccefee

Publishes exactly the inbound AI tree present in 4ab47de. Baseline benchmark applies to both.

First-parent snapshot, 245 matching paths. Full manifest: `git diff-tree --root -m -r --no-commit-id --name-only 5ccefee`.

### 2026-11-24 07:50 · ed5e369

Forecast/docs packaging; no substantive change to the inbound production AI directory.

`scripts/forecast_figures.py`

### 2026-11-24 10:27 · efc5a59

Replay historical alerts and evaluate purchasing scenarios in the forecast worker. See changed paths below.

`packages/shared/src/previsions-replay.ts`; `packages/shared/src/previsions.ts`

### 2026-11-24 12:21 · 53af918

Decision document only. The inherited sibling voice tree is identified by the earlier commits.

### 2026-11-24 12:23 · 08cc041

Restore the upstream demand model, stock projections and historical replay in a read-only worker. See changed paths below.

`packages/shared/src/forecast.ts`

### 2026-11-24 12:26 · 5e19e61

Copy the original Risks and Method screens and keep the existing Stocks entry. See changed paths below.

`packages/shared/src/previsions-replay.ts`; `packages/shared/src/previsions.ts`

### 2026-11-24 13:07 · 258dde0

Published website at start of this investigation. Its entire apps/ai/app Git tree equals 4ab47de and 5ccefee.

`packages/shared/src/forecast.ts`; `packages/shared/src/previsions.ts`

### 2026-11-24 13:43 · 732ccfa

Line endings and executable bits normalized. No intended timing-settings change.

First-parent snapshot, 198 matching paths. Full manifest: `git diff-tree --root -m -r --no-commit-id --name-only 732ccfa`.

### 2026-11-24 13:48 · b547e46

Merges the sibling voice guards, streaming and forecasting work with the published studio/website tree.

`apps/ai/app/agent/blocked.py`; `apps/ai/app/agent/caller.py`; `apps/ai/app/agent/checkout.py`; `apps/ai/app/agent/loop.py`; `apps/ai/app/agent/prompts.py`; `apps/ai/app/agent/voice_guard.py`; `apps/ai/app/clients/__init__.py`; `apps/ai/app/clients/anthropic.py`; `apps/ai/app/clients/base.py`; `apps/ai/app/clients/openai.py`; `apps/ai/app/schemas/chat.py`; `apps/ai/app/services/fillers.py`; `apps/ai/app/services/voice_session.py`; `apps/ai/app/tools/__init__.py`; `apps/ai/app/tools/calls.py`; `apps/ai/app/tools/catalog.py`; `apps/ai/app/tools/dates.py`; `apps/ai/app/tools/forecast.py`; `apps/ai/app/tools/history.py`; `apps/ai/app/tools/orders.py`; `apps/ai/app/tools/registry.py`; `apps/ai/tests/test_clients.py`; `apps/ai/tests/test_forecast_tool.py`; `apps/ai/tests/test_guard_erp_truth.py`; `apps/ai/tests/test_haiku_discipline.py`; `apps/ai/tests/test_history_pairing.py`; `apps/ai/tests/test_latency.py`; `apps/ai/tests/test_order_tools.py`; `apps/ai/tests/test_short_turns.py`; `apps/ai/tests/test_step_narration.py`; `apps/backend/app/services/orders.py`; `packages/shared/src/ai.ts`; `packages/shared/src/api.ts`; `packages/shared/src/index.ts`; `scripts/forecast_figures.py`

### 2026-11-24 14:18 · e7b1fac

Adds order cutoff guidance to the static voice prompt and two scenarios.

`apps/ai/app/agent/prompts.py`; `apps/ai/tests/test_short_turns.py`

### 2026-11-24 14:32 · 608da73

Replay-driven checkout parsing, prompt and loop corrections; updates ERP order handling and text replay tests.

`apps/ai/app/agent/checkout.py`; `apps/ai/app/agent/loop.py`; `apps/ai/app/agent/prompts.py`; `apps/ai/tests/test_short_turns.py`; `apps/backend/app/services/orders.py`; `scripts/replay_scenarios.py`

### 2026-11-24 14:45 · c091122

Guard against a turn ending with only the acknowledgement; adds a spoken fallback and scenario assertions.

`apps/ai/app/agent/loop.py`; `apps/ai/app/agent/voice_guard.py`; `apps/ai/tests/test_haiku_discipline.py`; `apps/ai/tests/test_short_turns.py`; `scripts/replay_scenarios.py`

### 2026-11-24 14:55 · 56dd16b

Consolidates decisions and saves historical model replay results. No inbound executable change.
