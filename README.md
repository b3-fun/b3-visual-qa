# Visual QA Cinematographer

**Autonomous Browser QA, accessibility auditor, and video repro recorder on B3IQ.** Scrapes any URL with B3IQ Browsers, runs 20 deterministic DOM/a11y/contrast checks, captures desktop + mobile screenshots and a goal-directed MP4/GIF walkthrough via B3IQ Render, and diffs regressions across SQLite history.

<p>
  <a href="https://b3iq.org/deploy?repo=https://github.com/b3-fun/b3-visual-qa">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="./assets/deploy-on-b3iq-dark.svg">
      <source media="(prefers-color-scheme: light)" srcset="./assets/deploy-on-b3iq-light.svg">
      <img alt="Deploy on B3IQ" src="./assets/deploy-on-b3iq-dark.svg" height="38">
    </picture>
  </a>&nbsp;
  <a href="https://visual-qa.b3iq.app">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="./assets/try-live-demo-dark.svg">
      <source media="(prefers-color-scheme: light)" srcset="./assets/try-live-demo-light.svg">
      <img alt="Try Live Demo" src="./assets/try-live-demo-dark.svg" height="38">
    </picture>
  </a>
</p>

> **Try it live:** [visual-qa.b3iq.app](https://visual-qa.b3iq.app) · **Browse all templates:** [b3iq.org/platform/templates](https://b3iq.org/platform/templates)

<br/>

![Visual QA Cinematographer live on B3IQ](./assets/preview.png)

### Live Walkthrough (Captured with B3IQ Render)

![Visual QA animated demo on visual-qa.b3iq.app](./assets/demo.gif)

---

### Architecture

![Visual QA B3IQ Architecture](./assets/architecture.svg)

| B3IQ Primitive | Role in Visual QA | Keys Needed |
| :--- | :--- | :--- |
| **Browsers (`vision`)** | Scrapes rendered HTML, metadata, headings, forms, and links in ~60 ms | None |
| **Render Screenshots** | Captures Retina desktop (`1440×900`) and mobile (`390×844`) PNGs | None |
| **Render Video** | Goal-directed autonomous walkthrough producing MP4 + GIF + WebVTT captions | None |
| **Platform Inference** | `b3os/default` synthesizes prioritized findings, design notes, and GitHub Issue Markdown | None |
| **Routines + Volume** | `nightly-audit` routine + `2 GiB` SQLite volume track scores and regression diffs | None |

---

## B3IQ vs. DIY Stack

![B3IQ vs. DIY Stack — Visual QA Cinematographer](./assets/stack-comparison.svg)

| Stack | Vendors | External Keys | Solo (100/mo) | Team (1,000/mo · 4 devs) | Scale (10,000/mo · 5 devs) |
| :--- | :---: | :---: | ---: | ---: | ---: |
| **B3IQ Platform** (`512 MiB` service · `b3iq.yaml`) | **1** | **0** | `$16.06` | **`$109.72`** | `$488.02` |
| **Vercel** + Turso + Browserless + Remotion + AWS Lambda/S3 + OpenRouter | 6 | 5 | `$0.79` | `$241.88` | `$447.83` |
| **Railway** + Browserless + Remotion + AWS Lambda/S3 + OpenRouter | 5 | 4 | `$5.79` | `$152.88` | **`$338.83`** |

<sub>Right-sized 512 MiB B3IQ service; Qwen 3.5 9B FP8 token parity across stacks; Dec 2026 list prices. Solo reflects hobby free tiers. Full methodology, raw latency JSON, and reproducible harnesses in [b3-fun/b3-platform-benchmarks](https://github.com/b3-fun/b3-platform-benchmarks).</sub>

---

### Quickstart

```bash
# Deploy directly from GitHub on B3IQ (zero secrets required)
npx b3iq deploy https://github.com/b3-fun/b3-visual-qa

# Or run locally with tests
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt pytest
.venv/bin/pytest -q
DEMO_MODE=1 .venv/bin/uvicorn app.main:app --port 8000
```

<details>
<summary><strong>API, 20 Checks & Evals</strong></summary>

- **Checks:** Viewport meta, `<html lang>`, `<title>`, heading order, `<main>` landmark, image `alt`, empty buttons, unlabeled form inputs, broken anchors, contrast & layout signals.
- **Endpoints:** `GET /healthz`, `POST /api/audits`, `GET /api/audits/:id/stream` (SSE), `POST /api/eval`.
- **CI Evals:** `b3iq.yaml` runs `evals/cases.jsonl` against `POST /api/eval` on PRs.

</details>

Apache-2.0 · Built with [B3IQ](https://b3iq.org)
