# b3-visual-qa

<a href="https://b3iq.org/deploy?repo=https://github.com/b3-fun/b3-visual-qa">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/deploy-on-b3iq-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="./assets/deploy-on-b3iq-light.svg">
    <img alt="Deploy on B3IQ" src="./assets/deploy-on-b3iq-dark.svg">
  </picture>
</a>

Point `b3-visual-qa` at any staging or production URL to run a full visual QA pass: DOM and accessibility auditing, desktop and mobile PNG captures, a narrated MP4 walkthrough repro clip, and a regression diff against the previous run on the same URL. Everything executes inside B3IQ with zero external API keys.

## Deploy on B3IQ

One command from the B3IQ CLI:

```bash
npx b3iq deploy https://github.com/b3-fun/b3-visual-qa
```

Or click the **Deploy on B3IQ** button above to deploy directly from GitHub. The service runs with `egress: { mode: deny }` and talks to B3IQ on `http://127.0.0.1:7700` under its sandbox grant, capped at `$25` (`grant.spend_cap_usd: 25`).

## What runs on B3IQ (0 external keys)

| Stage | B3IQ Endpoint / Feature | What it produces |
|---|---|---|
| 1. Scrape DOM | `POST /v1/vision/scrape` | Cleaned HTML, Markdown, absolute links, HTTP status, page state, optional `proxy: "auto"` stealth mode |
| 2. Static & A11y Checks | Local Python analyzer | Deterministic WCAG, heading hierarchy, missing alt text, unnamed buttons/links, unlabeled inputs, broken `#anchors`, fixed-width mobile overflow risks, inline WCAG 2.1 contrast ratio, and leaked runtime stack traces |
| 3. Render Captures | `POST /v1/render/screenshots` + `POST /v1/render/videos` | Parallel `1440×900` desktop and `390×844` mobile PNGs plus a goal-planned H.264 MP4 walkthrough with WebVTT captions |
| 4. AI Triage & Diff | `POST /v1/infer/chat/completions` (`b3os/default`) | Structured visual QA critique, release summary, and regression diff against the prior completed run in SQLite |
| 5. Nightly Monitoring | `routines/nightly-audit.yaml` (`0 0 6 * * *` UTC) | Scheduled daily scrape plus parallel desktop and mobile screenshots, also triggerable from the UI |
| 6. Persistent History | B3IQ Volume `audits` mounted at `/data` | SQLite WAL database holding audit history, SSE event logs, media metadata, and regression baselines |

## Local development

Install dependencies and run against B3IQ from your machine (requires a `B3IQ_API_KEY` only when running outside a B3IQ sandbox):

```bash
cp .env.example .env
# Edit .env: set B3IQ_API_URL=https://api.b3iq.org and B3IQ_API_KEY=<your-key>
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --reload --port 8000
```

Open `http://127.0.0.1:8000`.

To preview the web UI completely offline without hitting B3IQ, set `DEMO_MODE=1`:

```bash
DEMO_MODE=1 .venv/bin/uvicorn app.main:app --port 8000
```

When `DEMO_MODE` is unset or `0`, upstream B3IQ errors surface directly with their HTTP status and message.

## API reference

- `GET /healthz`: Service and SQLite WAL readiness probe (`200 OK`).
- `POST /api/audits`: Start an audit (`{ "url": "https://...", "goal": "...", "include_video": true, "stealth": false }`). Returns `202 Accepted` with the audit ID and relative `stream_url`.
- `GET /api/audits`: List persisted audits from SQLite (optional `?q=` search filter and `?limit=`).
- `GET /api/audits/{id}`: Full audit record including findings, screenshots/MP4 URLs, regression diff, telemetry calls, SSE events, and `issue_markdown`.
- `GET /api/audits/{id}/stream`: Server-Sent Events (`text/event-stream`) stream replaying past events and pushing live stage and video render progress.
- `GET /api/audits/{id}/report.md`: Downloadable GitHub Issue Markdown report with severity table and Render media links.
- `DELETE /api/audits/{id}`: Cancel an in-flight audit (if running) and delete it from SQLite.
- `POST /api/routines/nightly-audit/run`: Trigger the deployed `nightly-audit` B3IQ Routine on demand for a URL.
- `POST /api/eval`: Structured eval endpoint used by the `audit-schema` suite in `b3iq.yaml`.

## Running tests

```bash
uv run --with fastapi --with uvicorn --with httpx --with pytest pytest -v
```

The suite spins up a local mock B3IQ HTTP server and exercises the full pipeline end-to-end: Vision scrape, deterministic a11y rules, concurrent desktop/mobile screenshots, MP4 polling, Inference JSON synthesis, SSE streaming, SQLite persistence, regression diffs across runs, honest upstream failure reporting, GitHub Issue Markdown export, and every case in `evals/cases.jsonl`.

## License

Apache-2.0. See [LICENSE](LICENSE).
