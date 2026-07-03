# AVJNS, Anonymous Victim-Centered Justice Navigation System

> **MVP. This is general legal _information and navigation_ only. NOT legal advice, NOT a lawyer, court, police, therapist, or emergency service, and NOT a guarantee of any outcome. If you are in immediate danger, contact your local emergency services or a trusted person now.**

AVJNS is an anonymous, victim-centered legal **navigation** assistant for Sri Lanka. An anonymous user describes a sensitive personal, family, social, or legal problem (Sinhala or English). A **supervised multi-agent system** listens, keeps the user safe, **auto-detects** the legal category (the user never picks from a menu), **asks clarifying questions interactively**, assesses risk, returns plain-language legal information grounded in a curated Sri Lankan knowledge base, and then **helps the user navigate next steps**, including autonomously **drafting a complaint** the user can submit themselves.

The agency in this system is confined to **reasoning, routing, retrieving, asking, drafting, and self-checking**. It never takes real-world actions. There are **no action tools**: it never files, sends, contacts, stores, or decides on the user's behalf.

---

## Status

- **Backend:** complete, live on Groq + Supabase, `14/14` tests passing.
- **Frontend (Next.js):** built and working (`frontend-next/`), with a lightweight static preview also available (`frontend/`).
- **Deploy:** Render (backend) + Vercel (frontend) config included.

---

## Categories (auto-detected, primary + optional secondary)

1. **Child Protection & Abuse Laws (Under 18)**, `child_protection`
2. **Women's Rights & Gender-Based Legislation**, `womens_rights`
3. **Personal & Family Laws** (General / Kandyan / Thesawalamai / Muslim law, Quazi courts), `family_law`

The user **never** selects a category. The Triage agent infers it, with a deterministic under-18 override (any under-18 signal always routes to Child Protection).

---

## What makes it agentic

This is not a single-prompt chatbot. A **Supervisor** orchestrates focused sub-agents over a shared, typed **Case State** (a blackboard), and the conversation has real agency at three points:

1. **It asks back before it answers.** When essential facts are missing (age band, whether the user feels safe now, ongoing vs past, who the offender is), the **Intake agent** asks ONE targeted question per turn, offering tap-able options plus free text. It will not assume.
2. **It self-corrects.** A **Corrective RAG (CRAG)** loop re-retrieves when evidence is weak, and a **Guardrail Critic** reviews every draft before it reaches the user, sending it back for revision if it fails the safety checklist.
3. **It navigates after the answer.** Guidance is followed by an **action menu** of concrete next steps. Picking one routes into a focused sub-flow: a stepped **reporting walkthrough**, evidence help, institution matching, "I'm scared to report" support, finding legal help, or **autonomously drafting a complaint letter** the user can copy, download, and submit themselves.

Safety is re-checked on **every** turn, including action follow-ups, so a new threat mid-conversation can still jump to the crisis path.

### Per-turn control loop (`app/supervisor.py`)

```
START turn
 |
 +- Action button pressed?  -> Safety -> Triage -> Risk -> (crisis? -> Crisis)
 |     -> reporting walkthrough | sub-flow | DRAFT COMPLAINT -> EMIT
 |
 +- Greeting / small talk (no crisis keyword)? -> single cheap LLM reply -> EMIT  (fast path, ~1s)
 |
 +- Safety Sentinel (LLM + deterministic keyword fallback)
       +- crisis? -- yes --> Crisis Responder -> Critic -> EMIT (safety first)
       +- no
            +- Triage -> Risk -> Supervisor decides:
                 +- essential gaps remain -> Intake (one question + options) -> Critic -> EMIT
                 +- enough to guide -> Retrieval[CRAG loop] -> Guidance -> Critic
                                           +- critic fail -> revise (<=2) -> Critic
                                           -> EMIT + navigation action menu
END turn  (re-classify next turn if the story changes)
```

### Named patterns implemented

| Pattern | Where | What it does |
|---|---|---|
| **Supervisor multi-agent** orchestration over a shared state graph | `supervisor.py` + `state.CaseState` | Controller routes between sub-agents reading/writing one typed blackboard. |
| **ReAct-style tool use** | `agents/retrieval.py`, `tools.py` | reason, call a tool (`kb_search` / `grade_relevance` / `web_search`), observe, continue. |
| **Corrective / Agentic RAG (CRAG)** | `agents/retrieval.py` | retrieve, grade, reformulate, re-retrieve, with a budget. |
| **Reflexion-style self-critique** | `agents/critic.py` + supervisor revise loop | draft, critique, revise (<=2) before any emit. |
| **Interactive intake (slot filling)** | `agents/intake.py` | asks one structured question with options until essential facts are known. |
| **Post-output navigation** | `agents/navigation.py` | action menu, stepped reporting walkthrough, focused sub-flows, autonomous complaint drafting. |
| **Stateful, resumable conversation graph** | `supervisor.py`, `state.iters` | explicit phases, stop conditions, and per-loop budgets. |

### The agents (`app/agents/`)

| Agent | File | Role |
|---|---|---|
| Supervisor / Planner | `supervisor.py` | Controller. Reads state, routes, enforces budgets, assembles `trace`, attaches the navigation menu. |
| Safety Sentinel | `safety.py` | Runs first every turn. **LLM judgment + deterministic keyword fallback** so crisis recall never depends on the model alone. Can short-circuit to Crisis. |
| Triage / Classifier | `triage.py` | Infers category, age band, offender relationship, confidence, and extracts collected facts from the transcript. **Deterministic under-18 override.** |
| Risk Assessor | `risk.py` | Low / Medium / High / Critical + reasons. **Deterministic escalation** on crisis signals and offender authority. |
| Intake / Question-Planner | `intake.py` | The single next question (or none), with tap-able options + free text. Anonymity-preserving. |
| Retrieval (CRAG) | `retrieval.py` | query-plan, retrieve, grade, reformulate / re-retrieve, fallback. |
| Guidance / Responder | `guidance.py` | The rich, KB-grounded reply with soft-confirmation. "may involve" language. |
| Guardrail Critic | `critic.py` | Reflection + last safety gate. LLM checklist + **deterministic checks**; a lightweight `review_question` path for intake questions. |
| Crisis Responder | `crisis.py` | Supportive guidance + safe routes; never names self-harm methods; never refuses; always has a safe fallback. |
| Navigation | `navigation.py` | Builds the action menu; runs the reporting walkthrough, focused sub-flows, and the autonomous complaint draft. |

### Tools (`app/tools.py`), reasoning/retrieval only, **no action tools**

- `kb_search(query, category_filter, k)`: Supabase pgvector retrieval.
- `grade_relevance(query, chunk)`: LLM relevance label (CRAG grader), with a similarity-based fallback.
- `web_search(query)`: Groq browser tool, Retrieval Agent only, strictly for newer-law / live-contact verification, results flagged "verify".
- **Deliberately absent:** anything that files, sends, contacts, stores, deletes, or decides on the user's behalf.

---

## Autonomous complaint drafting (the "navigation" payoff)

When the user picks **"Help me write a complaint"**, the Navigation agent autonomously drafts a full complaint letter from the conversation context:

- Addressed to the correct **institution type** grounded in the KB (for example the Police Children & Women Bureau, or the NCPA), never an invented office, email, or phone number.
- A clear, factual, first-person account, citing the relevant instrument only if it appears in the retrieved KB chunks.
- Personal details are **optional**: the body uses `[Your name]`, `[Your age]`, `[Date]` placeholders. The agent offers once to add them; the user can skip and stay anonymous.
- The frontend shows the draft with **Copy** and **Download** buttons and a clear disclaimer.

The system **drafts but never files or sends**. The user reviews, edits, and submits it themselves. This keeps the system within the "navigation, not acting" boundary.

---

## Safety / privacy guardrails (HARD RULES, the Critic enforces these on every draft)

1. Anonymous by default; never requests name, NIC, address, phone, or photos.
2. No PII storage; conversation logging **off by default** (`AVJNS_DEBUG_LOGGING`).
3. Information, not advice ("may involve" language); advice-level questions routed to a lawyer / Legal Aid.
4. Never invents laws, sections, penalties, institutions, or contacts; names institution **types**; tells users to verify contacts officially.
5. Safety before legal explanation when danger is present.
6. Crisis: supportive guidance + safe routes; never names self-harm methods; never ends or refuses.
7. No pressure, no blame; the decision is always the user's.
8. Child-sensitive routing auto-engages on any under-18 signal.
9. Personal-law variability stated for family law.
10. Every final output carries a disclaimer; drafted complaints are clearly marked as drafts the user submits themselves.

Agency never overrides these. The Guardrail Critic is the final gate; only a passing draft is emitted, and if it cannot pass within budget the system emits a safe reply that routes the user to a lawyer / Legal Aid.

---

## API (`app/main.py`)

| Method | Path | Purpose |
|---|---|---|
| `GET`  | `/api/health` | Health + whether Groq/Supabase are configured. |
| `POST` | `/api/chat` | Run the supervisor loop for one turn. **Streams** the reply text, then a metadata trailer `\n\n__AVJNS_META__\n<json>`. Accepts `action` to route into a navigation sub-flow. |
| `POST` | `/api/chat/json` | Non-streaming variant returning the full `ChatResponse` (handy for tests and non-streaming clients). |
| `POST` | `/api/admin/ingest` | Local only, re-embed + upsert the KB. Gated by `AVJNS_ENABLE_ADMIN_INGEST`. |

The streamed metadata trailer carries: `classification`, `risk`, `final_guidance`, `trace`, and the agentic-UI fields `intake_question`, `action_menu`, `reporting_step`, `complaint`, and `phase`.

`trace` makes the agentic flow visible, for example:
`safety -> triage -> risk -> intake -> critic -> emit`, or
`safety -> triage -> risk -> retrieval#1 -> guidance:reply -> critic -> emit`, or
`safety -> triage -> risk -> navigation:draft_complaint -> emit`.

---

## Knowledge base + Agentic RAG

- **Source of truth:** `backend/data/avjns_knowledge_base.jsonl`, real Sri Lankan instruments across all three categories plus a general navigation/institutional directory. Fields: `id, category_code, category, topic, instrument, summary, key_points[], victim_relevance, institutions[], risk_flags[], reporting_notes, requires_lawyer, sources[], confidence, verify_note`.
- **Embeddings:** `sentence-transformers/all-MiniLM-L6-v2` (384-d), server-side, same model for ingest + query.
- **Store:** Supabase Postgres + `pgvector`, `vector(384)` + cosine `match_kb_entries` RPC (`supabase/schema.sql`).
- **Grounding rule (HARD):** legal information comes ONLY from graded KB chunks. If coverage is weak or none after the CRAG loop, the system says coverage is limited and routes to a lawyer / Legal Aid. Web search is for verifying live contacts / newer law only.

> **Every KB entry carries a `verify_note`.** Section numbers, penalties, current hotlines, and contact details must be verified against official sources before real-world use. The KB names instruments and institution **types**.

---

## How to run (full setup from scratch)

> Commands use the Windows venv path (`.venv/Scripts/python`). On macOS/Linux use `source .venv/bin/activate` then plain `python`. Run backend commands from `backend/`.

### Prerequisites
- **Python 3.11+**
- A **Groq API key** (the project is fixed to model `openai/gpt-oss-120b`)
- A **Supabase project** with the `pgvector` extension available
- **Node 18+** (for the Next.js frontend)

### 1. Install backend dependencies
```bash
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt    # Windows
# macOS/Linux:  source .venv/bin/activate && pip install -r requirements.txt
```
> First install pulls `torch` (via `sentence-transformers`), which is large. Give it a few minutes.

### 2. Configure secrets
```bash
cp .env.example .env
```
Open `backend/.env` and fill in:
```
GROQ_API_KEY=<your groq key>
SUPABASE_URL=<https://xxxx.supabase.co>
SUPABASE_SERVICE_KEY=<your supabase service-role key>
```
`.env` is gitignored. **Never commit it.**

### 3. Create the database schema (one-time)
Open the **Supabase dashboard, SQL Editor, New query**, paste the entire contents of
[`supabase/schema.sql`](supabase/schema.sql), and click **Run**. This creates the
`kb_entries` table, the vector index, and the `match_kb_entries` RPC. (The REST key
cannot run DDL, so this step is manual.)

### 4. Ingest the knowledge base (one-time, re-run if the KB changes)
```bash
cd backend
.venv/Scripts/python -m scripts.ingest_kb
```
Embeds the KB with `all-MiniLM-L6-v2` and upserts to Supabase.

### 5. Run the backend API
```bash
cd backend
.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
Check it's live: open <http://127.0.0.1:8000/api/health>. Interactive docs: <http://127.0.0.1:8000/docs>.

> **Latency:** a full guidance turn takes roughly 90 seconds. `gpt-oss-120b` is a reasoning
> model and a turn runs several sequential agent calls. A greeting takes about 1 second
> (fast path). This is expected, not a hang.

### 6a. Run the Next.js frontend (primary UI)
```bash
cd frontend-next
npm install
# point the UI at your backend (defaults to http://127.0.0.1:8000):
# create .env.local with: NEXT_PUBLIC_AVJNS_API=http://127.0.0.1:8000
npm run dev
```
Open <http://localhost:3000>. It renders the chat, persistent safety banner, EN/සිංහල toggle,
quick-exit, risk/classification chips, the agent activity panel, intake option buttons,
the navigation action menu, and the complaint draft card with Copy/Download.

### 6b. Or the static preview (no build step)
```bash
cd frontend
python -m http.server 3000 --bind 127.0.0.1
```
Open <http://127.0.0.1:3000/index.html>. A single-file HTML client for quick checks.

### 7. Run the tests
```bash
cd backend
.venv/Scripts/python -m pytest
```
Expect `14 passed`. The suite runs **offline and deterministically**: it monkeypatches only
the isolated Groq + KB boundary (`tests/conftest.py`), so the agent + supervisor logic is
exercised without live credentials. Production still requires real Groq + Supabase (the
clients raise without creds).

### Quick smoke test (curl, no frontend)
```bash
curl -X POST http://127.0.0.1:8000/api/chat/json \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"I am married under Kandyan law and want a divorce and maintenance, no danger. I am an adult, it is a process question, no one is threatening me."}],"language":"en"}'
```
You should get back `classification`, `risk`, a grounded reply (citing KB instruments such as
the Kandyan Marriage and Divorce Act and the Maintenance Act), a `trace`, and an `action_menu`.

### Troubleshooting
| Symptom | Fix |
|---|---|
| `No module named uvicorn` | `pip install -r requirements.txt` did not finish. Re-run step 1. |
| `Could not find the table 'public.kb_entries'` | Schema not applied. Do step 3. |
| Health shows `groq_configured:false` | `GROQ_API_KEY` missing or blank in `backend/.env`. |
| Frontend cannot reach the API | Backend not running on `:8000`, or `NEXT_PUBLIC_AVJNS_API` is wrong, or CORS (`AVJNS_CORS_ORIGINS`) does not include the frontend origin. |
| A turn feels stuck | It is the ~90s reasoning-model latency. Wait it out. |
| Render deploy crashes on start | Free tier (512MB) OOMs on torch. Use the Starter plan or larger. |

---

## Deployment (Render + Vercel)

Config files are included: [`render.yaml`](render.yaml) (backend) and
[`frontend-next/vercel.json`](frontend-next/vercel.json) (frontend).

**Backend on Render:** New, Blueprint, point at this repo. Render reads `render.yaml`
(rootDir `backend`). Set the `sync:false` secrets in the dashboard: `GROQ_API_KEY`,
`SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, and `AVJNS_CORS_ORIGINS` (your Vercel URL). Use the
**Starter** plan or larger; the embedding model + torch will OOM the free 512MB tier.

**Frontend on Vercel:** import the repo, set **Root Directory** to `frontend-next`, and add
the env var `NEXT_PUBLIC_AVJNS_API` = your Render backend URL. Deploy.

**Connect them:** after Vercel gives you a URL, set `AVJNS_CORS_ORIGINS` on Render to that
exact origin (comma-separated if more than one) and let Render redeploy.

The Supabase schema + KB ingest are a one-time setup per Supabase project (steps 3 and 4).

---

## Environment variables

| Var | Default | Purpose |
|---|---|---|
| `GROQ_API_KEY` | (none) | Groq API key (required to run live). |
| `AVJNS_GROQ_MODEL` | `openai/gpt-oss-120b` | Fixed by spec. |
| `AVJNS_REASONING_EFFORT_MINIMAL` | `low` | Effort for greetings, intake, query-planning, chunk grading. |
| `AVJNS_REASONING_EFFORT_STANDARD` | `low` | Effort for triage, risk, guidance drafting. |
| `AVJNS_REASONING_EFFORT_CRITICAL` | `medium` | Effort for the safety gates (Sentinel, Crisis, Critic), never starved. |
| `SUPABASE_URL` / `SUPABASE_SERVICE_KEY` | (none) | RAG store (required to run live). |
| `AVJNS_EMBED_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | 384-d embeddings. |
| `AVJNS_MAX_RETRIEVAL_LOOPS` | `3` | CRAG re-retrieval budget. |
| `AVJNS_MAX_CRITIC_REVISIONS` | `2` | Reflexion revision budget. |
| `AVJNS_MAX_CLARIFY_QUESTIONS` | `4` | Intake question budget. |
| `AVJNS_RETRIEVAL_K` | `5` | top-k per query. |
| `AVJNS_RELEVANCE_THRESHOLD` | `0.5` | similarity-fallback threshold. |
| `AVJNS_DEBUG_LOGGING` | `false` | OFF by default (privacy). |
| `AVJNS_ENABLE_ADMIN_INGEST` | `false` | gate for `/api/admin/ingest`. |
| `AVJNS_CORS_ORIGINS` | local dev origins | Comma-separated browser-origin allowlist. `*` allows any origin (disables credentials). |
| `NEXT_PUBLIC_AVJNS_API` | `http://127.0.0.1:8000` | Frontend env var: backend base URL. |

---

## Project structure

```
backend/
  app/
    main.py             # FastAPI endpoints
    config.py           # env-var settings (incl. reasoning tiers + CORS)
    state.py            # CaseState + all Pydantic v2 models
    supervisor.py       # orchestrator loop, routing, budgets, trace, action routing
    rag.py              # embeddings + Supabase access
    groq_client.py      # isolated Groq calls (handles gpt-oss reasoning model)
    tools.py            # kb_search, grade_relevance, web_search (NO action tools)
    prompts/__init__.py # per-agent EN/SI system prompts
    agents/             # safety, triage, risk, intake, retrieval, guidance,
                        #   critic, crisis, navigation
  scripts/ingest_kb.py
  data/avjns_knowledge_base.jsonl
  tests/                # scenario + agentic-behavior tests + offline harness
  requirements.txt ; .env.example ; pytest.ini
frontend-next/          # Next.js app (primary UI)
frontend/               # single-file static preview
supabase/schema.sql
render.yaml             # backend deploy (Render)
README.md
```

---

## Known verification points

- **Groq web-search/browser tool API** (`app/groq_client.py: web_search`): verify the exact tool name and result shape against current Groq docs. Used only in the CRAG weak-coverage fallback.
- **Every KB entry** carries a `verify_note`: section numbers, penalties, hotlines, and contact details need human legal review before real-world use.
