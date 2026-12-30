# APIGuard 🛡️

**Test any HTTP API and find out, in plain English, why a request failed.**

APIGuard is a lightweight Postman-style debugging toolkit built with Python and Streamlit. Send a request, and instead of just a status code you get *what went wrong* and *how to fix it* — with an optional AI explanation for errors the built-in rules don't cover.

![API Tester showing a 401 diagnosis](docs/screenshots/tester-error-diagnosis.png)

## Features

- **API Tester** – GET/POST/PUT/PATCH/DELETE with custom headers, JSON body and auth (Bearer, Basic, API key).
- **Plain-English diagnosis** – a rule engine maps status codes, slow responses, rate limits (`Retry-After`) and bad payloads to a clear problem + fix list.
- **AI explanations** – for responses no rule covers (or on demand, with follow-up questions) via [OpenRouter](https://openrouter.ai). Optional.
- **Request history** – every request is saved locally with filtering.
- **Dashboard** – success rate, average latency, status-code breakdown and response-time chart.
- **Secrets stay secret** – tokens, passwords and API keys are masked *before* anything is stored, displayed or sent to the AI.

| History | Dashboard |
|---|---|
| ![History](docs/screenshots/history.png) | ![Dashboard](docs/screenshots/dashboard.png) |

## Design decisions

- **Rules first, AI second.** Common failures (401, 404, 429, 5xx, timeouts…) are explained instantly and deterministically by `backend/diagnostics.py`; the LLM is only a fallback, which keeps it fast, cheap and predictable.
- **Mask at the boundary.** `backend/security.py` redacts credentials once, when a response is built, so history files, the UI and AI prompts can never leak them.
- **Private-network awareness.** Requests to loopback/private hosts (`localhost`, `192.168.x.x`, `.internal`…) are detected and flagged to reduce SSRF-style misuse.
- **Separated layers.** Core logic in `backend/` has no Streamlit dependency and is unit-tested; `frontend/` only renders.
- **Timeouts everywhere**, bounded response sizes and a capped history file.

## Project structure

```
app.py                 entry point (Streamlit navigation)
backend/               core logic, no Streamlit dependency
  http_client.py       send requests, validate input
  diagnostics.py       rule engine: response -> problem + fixes
  security.py          secret masking, header validation
  ai_helper.py         OpenRouter client
  history.py, analytics.py, models.py, config.py
  rules/*.json         diagnosis wording (editable without code changes)
  prompts/             AI system prompt
frontend/              Streamlit UI only
  page_tester.py, page_history.py, page_dashboard.py
  components.py, charts.py, ai_panel.py, state.py, navigation.py
  static/styles.css
tests/                 automated tests
docs/screenshots/
```

## Getting started

Developed and tested on Python 3.14.

```bash
git clone https://github.com/jonna-agnes/APIGuard.git
cd APIGuard
python -m venv .venv
# Windows: .venv\Scripts\activate     macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

### Optional: enable AI explanations

Create `.streamlit/secrets.toml` (git-ignored):

```toml
OPENROUTER_API_KEY = "sk-or-..."
# OPENROUTER_MODEL = "anthropic/claude-opus-5.5"   # optional override
```

Without a key everything else works; only the AI panel is disabled.

## Tech stack

Python · Streamlit · Requests · pandas · Plotly · OpenRouter

## License

[MIT](LICENSE)
