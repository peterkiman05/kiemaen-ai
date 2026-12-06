# Kiemaen AI — Master System Audit and Upgrade Blueprint
**Audit date:** 6 December 2026  
**Repository:** peterkiman05/kiemaen-ai  
**Branch policy:** main only; preserve existing data and backups

## Executive assessment

Kiemaen has a real deployed FastAPI application, authenticated browser sessions, per-account conversation history, a native Android companion, and a constrained device-command queue. It is not yet a fully integrated personal AI agent. The principal gap is not the absence of an AI model; it is the lack of a common orchestration layer connecting models, permissions, durable user data, and verified tools.

This audit distinguishes source-code evidence from live-device behavior. No claim of successful Huawei device execution, WhatsApp access, or live calendar integration is made without an end-to-end test.

## Verified deployment and repository state

- Render service: kiemaen-ai, Free plan, one instance, main branch, automatic deployment on commits.
- Latest recorded live deployment at audit time: commit 653488cb04088256f9fcba3dce5bf735e785f815.
- Render service was not suspended. The latest recorded Android companion build succeeded. The latest backend and device-agent test runs succeeded on the preceding backend commit.
- Render reports both GROQ_API_KEY and GEMINI_API_KEY as configured variable names. Secret values were not read. OPENAI_API_KEY was not present in the service variable-name list.
- The service has no configured HTTP health-check path. Its /health route reports application status and conversation-memory status, but does not verify every dependency.
- No error-level Render logs were returned for the queried recent window. This does not prove that all user-facing features work.
- The live HTTP health endpoint could not be independently reached during this audit, so runtime database connectivity and live chat responses remain unverified.

## Active runtime and data flows

Render starts uvicorn app.main:app. app/main.py is a compatibility wrapper importing the root main.app. The active browser interface is web/index.html.

The browser interface uses /login/request, /login/verify, /register/* and /me. These functions use the SQLite kiemaen.db account/session store in core/auth.py. A second /auth/* route family uses SQLAlchemy models and core/database.py, which hard-codes a separate auth.db. This is a duplicate account/authentication surface and should be consolidated only after schema mapping and a verified backup.

The conversation history store in core/memory_store.py uses DATABASE_URL and stores a rolling, per-account conversation history (up to 200 messages). This is active in the current chat path. It is not a semantic personal-memory system: preferences, long-lived facts, task history and reminders are not separately modelled. Aiven/PostgreSQL therefore currently supports conversation history, not all account, task and device data.

The active planner commands TASK:, SHOW_TASKS and DONE_TASK use user-scoped tables in kiemaen.db. The older JSON-file task engine is not the active planner.

## Confirmed capability gaps

1. **AI provider integration:** The active brain previously called only Groq, although a Gemini key is configured. The current upgrade adds provider-neutral routing for Groq and Gemini, with optional OpenAI support when OPENAI_API_KEY is supplied. Provider order and model IDs are configurable. This is an API integration; it does not merge paid subscriptions or share ChatGPT account entitlements.
2. **Agent orchestration:** The active chat path now has a bounded model-directed function/tool loop for signed-in planner tasks (create, list, complete), with JSON-schema tool definitions, account-scoped execution, four-call/four-round limits, tool-result receipts, and protection against replaying a completed state-changing action during provider fallback. This is a foundation, not a general autonomous agent: Calendar, notifications, web research, messaging, calling, and arbitrary Android operations are not exposed as model tools. Existing phone command handling remains a deterministic parser and supports only setting an alarm and opening an installed app.
3. **Android companion:** Local wake-word detection, speech recognition, text-to-speech, secure pairing and a constrained command queue exist. The queue currently supports set_alarm and open_app. The foreground voice service polls while active; stopping it or Huawei/Android background restrictions can prevent command delivery.
4. **Notifications and WhatsApp:** The Android manifest does not declare a NotificationListenerService. Kiemaen therefore cannot currently ingest notification text. A future listener must be explicitly enabled by the user and should process notification snippets only; it must not claim unrestricted access to WhatsApp's private chat database or full history.
5. **Calls and messaging:** No implemented call or general message-send action was found in the active device command allowlist. Outbound calling needs a clearly chosen phone-call or telephony provider path and explicit permissions/consent.
6. **Calendar:** ChatGPT's connected Google Calendar integration is separate from Kiemaen. Kiemaen needs its own Google OAuth consent, token storage, scope minimisation and Calendar API client.
7. **Scheduling:** APScheduler is listed as a dependency but no durable schedule engine is wired into the active runtime. A sleeping Free web service is not a reliable clock for exact daily events. Device alarms should be scheduled on Android; server-side recurring work needs an always-on worker or external scheduler.
8. **Research:** No source-grounded web research pipeline is wired into the active chat path. Add a search/retrieval tool with source capture and citations rather than asking the model to invent current facts.
9. **Memory:** Conversation history is active, but there is no structured profile memory, preference store, task-event history or controlled retrieval/forget workflow.
10. **Code execution and self-modification:** tools/coder.py can write files and start subprocesses; core/code_engine.py uses exec. These are not a secure OS sandbox and are not wired into the active chat route. core/security.py edit proposal/confirm/rollback helpers are placeholders. Keep these capabilities disabled until a real isolated sandbox, path policy, audit trail and approval workflow exist.
11. **Error handling and observability:** The chat route currently catches broad exceptions and can return raw exception text with HTTP 200. Replace this with structured server-side logging, safe client errors, correlation IDs and accurate HTTP status codes.
12. **Database architecture:** kiemaen.db, auth.db and the DATABASE_URL conversation store coexist. Do not migrate or merge account data until a verified backup/export, schema mapping, hash compatibility and rollback procedure are prepared.

## Target integrated architecture

- **Central orchestrator:** one authenticated task/session controller that receives the request, selects an AI provider, loads only relevant user context, exposes approved tools, manages multi-step execution and produces a verified result.
- **Provider adapters:** Groq, Gemini and optional OpenAI behind one interface. Fail over only on retryable provider/model errors. Keep provider keys server-side and record provider/model metadata without recording secrets.
- **Typed tool registry:** each tool declares its schema, owner, read/write classification, permission scope, idempotency behavior, timeout and verification method. Never let model output become shell commands or arbitrary Android intents.
- **Permission and approval engine:** read-only actions can run within granted scopes; state-changing actions use previews and approvals according to risk. Calls, messages, payments, account/security changes and destructive actions require explicit approval.
- **Memory layers:** per-account conversation history; structured user-approved profile facts; task/calendar event history; and searchable knowledge. Each layer needs ownership, retention, deletion and export controls.
- **Android bridge:** explicit notification-listener opt-in, app allowlists, redaction, encrypted transport, revocation, typed commands, result reporting and target-device testing. Notification snippets are not equivalent to full WhatsApp inbox access.
- **External integrations:** Kiemaen-owned Google OAuth for Calendar; approved communication provider integrations; and a search service for cited research. ChatGPT's own connectors are not automatically available to Kiemaen.
- **Scheduling and workers:** durable job storage, retry/idempotency, time-zone handling, missed-run recovery and a reliable scheduler independent of a sleeping web process.
- **Observability:** readiness checks, provider health, queue age, command outcomes, error rates and user-visible task receipts.

## Implementation order for the coordinated upgrade

### Phase 1 — Intelligence foundation
**Partially implemented (6 December 2026):** provider-neutral Groq/Gemini/optional OpenAI routing and fallback; a bounded, account-scoped planner tool loop; tool-call validation, result receipts and regression tests. CI passed on commit 407e79c077823b5ccdc26ff97b4430866b4cc2d2 and Render reports that commit live. The provider fallback and tool loop still require live authenticated end-to-end verification. Remaining work: common execution/approval framework, provider-specific compatibility tests, structured errors, correlation IDs and broader tools. Do not expose high-risk tools until the permission layer is complete.

### Phase 2 — Data and memory
Map all SQLite and PostgreSQL schemas, back up live data, add migrations, unify account/task ownership, then add structured memory and user-controlled retention. Do not blindly point account tables at Aiven.

### Phase 3 — Android personal-assistant bridge
Add opt-in notification access, filtered notification ingestion, local reminder/alarm scheduling, safe app actions, device status and Huawei-specific background/reboot testing. Keep the existing pairing and command allowlist as the foundation.

### Phase 4 — Calendar and communications
Implement Kiemaen-specific Google OAuth and Calendar read/write scopes. Add message summaries from permitted notification data and only supported reply/call actions. Use a telephony provider if an actual outbound call is required.

### Phase 5 — Reliability and release
Automated backend and Android tests, dependency health checks, security review, live smoke tests, rollback readiness and a user-facing capability/status report. Deploy only after the integrated release passes its checks.

## Safety and release constraints

- Keep work on main as requested; do not create a parallel replacement repository or branch.
- Preserve the existing database files and backups. No destructive schema migration without verified backup and rollback.
- Do not claim WhatsApp, calling, Calendar, background scheduling, or autonomous tool use until the relevant integration has passed end-to-end tests.
- Keep arbitrary shell execution and automatic self-modification disabled.
- Distinguish code committed, CI passed, Render deploy live, and real Huawei-device test passed. These are separate verification states.
