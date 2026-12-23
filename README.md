# Visual QA

Audit a page on desktop and mobile. Locate a finding in the screenshot, export a release ticket, then check what changed after the fix.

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
  <a href="https://visual-qa.b3iq.app"><img src="./assets/preview.png" alt="A mobile pricing page with its 30 px Start trial button located beside the audit finding" width="1040" /></a>
</p>

Run a second audit of the same URL after a release to see new, persistent and resolved findings. The comparison matches rule IDs or AI review titles. Findings can change even if the pixels stay the same.

## Run locally

From the repository root with Python 3.11 or newer, run

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt pytest
.venv/bin/python -m pytest -q
DEMO_MODE=1 DATA_DIR=./data/demo .venv/bin/python -m uvicorn app.main:app --port 8000
```

Open [localhost:8000](http://localhost:8000). **Demo mode** uses a simulated pricing page and saved captures. Changing the URL only changes its label. Use a separate data directory for live reports.

## Deploy and monitor a page

Deploy your fork with [b3iq.yaml](./b3iq.yaml). The service uses B3IQ Managed Browsers, Render and model inference. Its single worker stores audits and the schedule on the mounted SQLite volume.

1. Run a manual audit for a baseline. Video is optional.
2. To allow scheduling, set **QA_MONITOR_KEY** as a private environment secret on the QA service. Use a random value of at least 24 characters, for example from `openssl rand -hex 32`. Restart the service. No checks start automatically.
3. Open **Monitor**, enter the public URL and operator key, and choose **Start daily checks**. Demo mode skips the key. The first scheduled check runs at the next 06:00 UTC while the service is awake.
4. Open **Daily on** to see the next check in local time or open the latest report. Select the change count under Findings to inspect the comparison. **Stop daily checks** keeps prior reports and lets any active audit finish. Stop before switching targets.

One page per deployment. Each daily check uses credits for page analysis, two captures and AI review. Video and stealth mode stay off. Missed runs, active audits for that page and audits within the last five minutes cause the slot to be skipped. Restarts retain the schedule. Removing the key or switching demo mode clears it.

The app opens with a link you share: run `b3iq app link` for one. Everyone with it sees the same history and can run manual audits or delete reports. Audit public URLs without credentials or tokens. To let anyone in, set `access: public` in the manifest, which needs credit on your account. The operator key protects schedule changes only.

## API

- Create a report with `POST /api/audits`, follow `GET /api/audits/{id}/stream` and export `GET /api/audits/{id}/report.md`.
- Read `GET /api/monitor`. Send `PUT /api/monitor` with `{"url":"https://example.com/"}` or `DELETE /api/monitor` to stop. In live mode both changes require the `X-QA-Monitor-Key` header over HTTPS.
- The legacy `POST /api/routines/nightly-audit/run` is a manual capture only. It does not schedule checks or create reports.
- Run deterministic checks against fixtures with `POST /api/eval`. See [eval cases](./evals/cases.jsonl).

---

Apache-2.0 · Built on [B3IQ](https://b3iq.org) · [Browse all templates](https://b3iq.org/platform/templates)
