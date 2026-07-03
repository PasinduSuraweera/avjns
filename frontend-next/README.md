# AVJNS — Frontend (Next.js)

Modern, animated, privacy-first web client for the AVJNS backend. This is the
full Next.js app the root README marked as the deferred follow-up; the old
`frontend/index.html` static preview is left untouched.

It is a **thin client** — all legal logic stays in the backend. This app renders
the chat UI and calls `POST /api/chat`, streaming the reply and parsing the
`__AVJNS_META__` trailer for classification, risk, agent trace, and structured
guidance.

## What's included (matches the spec'd UX)

- **Orbit Mark logo** (`components/OrbitLogo.tsx`) — orbiting blue + teal dots
  around a glowing core, with the Sora "AVJNS" wordmark.
- **Calm aurora background** — slow, blurred gradient blobs on deep navy
  (`components/AnimatedBackground.tsx`).
- **Persistent safety banner** + **Quick-Exit** (instant redirect; also on
  `Esc`) + Hide.
- **EN / සිංහල toggle** — drives the `language` field sent to the API.
- **Streaming chat** with a calming "agents working…" indicator (turns take
  ~90s — a reasoning model running several agents).
- **Risk / classification chips**, a collapsible **agent-trace** panel, and the
  structured guidance with **sources + always-visible disclaimer**.
- **Anonymity:** no login, **no `localStorage`** — conversation lives only in
  memory and is cleared on Quick-Exit / reload.
- **Accessibility:** all decorative motion (aurora, orbit, entrance animations)
  auto-stills under `prefers-reduced-motion`.

## Run it

The backend must be running first (see the root README, step 5 — default
`http://127.0.0.1:8000`). Then, in a separate terminal:

```bash
cd frontend-next
npm install
cp .env.local.example .env.local      # adjust NEXT_PUBLIC_AVJNS_API if needed
npm run dev
```

Open <http://127.0.0.1:3000>. The backend already allows the `:3000` origin via
CORS (`AVJNS_CORS_ORIGINS`), so no extra config is needed for local dev.

### Smoke test

With the backend live, send the README's sample message:

> *I am married under Kandyan law and want a divorce and maintenance, no danger*

You should see a `family_law` classification chip, a risk chip, a populated
agent-trace panel, and a structured guidance panel with source ids (e.g.
`C3-03`, `C3-06`) and a disclaimer.

## Configuration

| Var | Default | Purpose |
|---|---|---|
| `NEXT_PUBLIC_AVJNS_API` | `http://127.0.0.1:8000` | Base URL of the FastAPI backend. |

## Project layout

```
frontend-next/
  app/
    layout.tsx              # fonts (next/font) + aurora background
    page.tsx                # chat state, streaming, quick-exit
    globals.css             # Tailwind + aurora/orbit keyframes + reduced-motion
  components/
    OrbitLogo.tsx           # the "01 Orbit Mark" logo
    AnimatedBackground.tsx  # calm aurora blobs
    SafetyBanner.tsx        # banner + Quick-Exit + Hide
    LanguageToggle.tsx      # EN / සිංහල
    MessageBubble.tsx       # animated chat bubble
    Composer.tsx            # textarea (Enter=send, Shift+Enter=newline)
    ThinkingIndicator.tsx   # cycling "agents working" copy
    MetaChips.tsx           # category / confidence / risk chips
    AgentTrace.tsx          # collapsible multi-agent flow
    GuidancePanel.tsx       # structured FinalGuidance + sources + disclaimer
  lib/
    api.ts                  # streaming fetch + __AVJNS_META__ parser
    types.ts                # TS mirrors of backend Pydantic models
    i18n.ts                 # EN/SI UI strings
```

## Stack

Next.js 14 (App Router) · TypeScript · Tailwind CSS · Framer Motion. Fonts
(Sora / Space Grotesk / Space Mono) are self-hosted via `next/font` — no runtime
Google CDN call, keeping the client privacy-clean.
