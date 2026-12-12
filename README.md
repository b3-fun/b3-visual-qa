<p align="center">
  <img src="./assets/hero-banner.png" alt="Visual QA Studio on B3IQ" width="880" />
</p>

<p align="center">
  <a href="https://b3iq.org/deploy?repo=https://github.com/b3-fun/b3-visual-qa">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="./assets/deploy-on-b3iq-dark.svg">
      <source media="(prefers-color-scheme: light)" srcset="./assets/deploy-on-b3iq-light.svg">
      <img alt="Deploy on B3IQ" src="./assets/deploy-on-b3iq-dark.svg" height="38">
    </picture>
  </a>&nbsp;&nbsp;
  <a href="https://visual-qa.b3iq.app">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="./assets/try-live-demo-dark.svg">
      <source media="(prefers-color-scheme: light)" srcset="./assets/try-live-demo-light.svg">
      <img alt="Try Live Demo" src="./assets/try-live-demo-dark.svg" height="38">
    </picture>
  </a>
</p>

<p align="center">
  <a href="https://visual-qa.b3iq.app"><b>Live App</b></a> &middot;
  <a href="#live-walkthrough">Demo</a> &middot;
  <a href="#architecture">Architecture</a> &middot;
  <a href="#b3iq-vs-diy-stack">B3IQ vs. DIY</a> &middot;
  <a href="#quickstart">Quickstart</a> &middot;
  <a href="https://b3iq.org/platform/templates">All Templates</a>
</p>

Scrapes any live URL with Managed Browsers, runs 20 deterministic DOM, accessibility, and contrast checks, and records desktop/mobile captures plus an autonomous MP4/GIF repro video via B3IQ Render. Regressions and scores persist across runs in SQLite.

<p align="center">
  <img src="./assets/preview.png" alt="Visual QA Studio live on B3IQ" width="880" />
</p>

## Live Walkthrough

<p align="center">
  <img src="./assets/demo.gif" alt="Visual QA Studio animated walkthrough on visual-qa.b3iq.app" width="880" />
</p>

<p align="center"><em>Running 20 accessibility checks and capturing a goal-driven walkthrough on visual-qa.b3iq.app.</em></p>

## Architecture

<p align="center">
  <img src="./assets/architecture.png" alt="Visual QA Studio B3IQ architecture" width="880" />
</p>

<p align="center"><em>Combines Managed Browsers, Retina screenshots, goal-driven Render video, and nightly regression tracking in one manifest.</em></p>

## B3IQ vs. DIY Stack

<p align="center">
  <img src="./assets/stack-comparison.png" alt="B3IQ vs. DIY Stack — Visual QA Studio" width="880" />
</p>

<p align="center"><em>Right-sized 512 MiB B3IQ service with Qwen 3.5 9B FP8 token parity (Dec 2026 list prices; solo hobby free tiers differ). Methodology and raw JSON in <a href="https://github.com/b3-fun/b3-platform-benchmarks">b3-fun/b3-platform-benchmarks</a>.</em></p>

<details>
<summary><strong>View full 3-tier cost breakdown (Solo / Team / Scale)</strong></summary>

<br/>

| Stack | Vendors | External Keys | Solo (100/mo) | Team (1,000/mo · 4 devs) | Scale (10,000/mo · 5 devs) |
| :--- | :---: | :---: | ---: | ---: | ---: |
| **B3IQ Platform** (`512 MiB` · `b3iq.yaml`) | **1** | **0** | `$16.06` | **`$109.72`** | `$488.02` |
| **Vercel + Turso + Browserless + Remotion + AWS Lambda/S3 + OpenRouter** | 6 | 5 | `$0.79` | `$241.88` | `$447.83` |
| **Railway + Browserless + Remotion + AWS Lambda/S3 + OpenRouter** | 5 | 4 | `$5.79` | `$152.88` | `$338.83` |

</details>

## Quickstart

```bash
# Deploy directly from GitHub on B3IQ (zero secrets required)
npx b3iq deploy https://github.com/b3-fun/b3-visual-qa

# Local tests & offline demo
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt pytest
.venv/bin/pytest -q
DEMO_MODE=1 .venv/bin/uvicorn app.main:app --port 8000
```

<details>
<summary><strong>20 checks, API & CI evals</strong></summary>

<br/>

- **20 deterministic checks:** Viewport meta, `<html lang>`, `<title>`, heading hierarchy, `<main>` landmark, image `alt`, empty buttons, unlabeled inputs, broken anchors, contrast, and layout signals.
- **Endpoints:** `GET /healthz`, `POST /api/audits`, `GET /api/audits/:id/stream` (SSE), `POST /api/eval`.
- **Honest cost note:** At 10,000+ MP4 walkthroughs/month, DIY Remotion on AWS Lambda can cost less than managed Render; B3IQ eliminates 5–6 vendors and 4–5 API keys.
- **CI evals:** `b3iq.yaml` runs `evals/cases.jsonl` against `POST /api/eval` on PRs.

</details>

---

Apache-2.0 · Built on [B3IQ](https://b3iq.org) · [Browse all templates](https://b3iq.org/platform/templates)
