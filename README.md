# notesmith

An agent that turns your own material into a Xiaohongshu (RedNote) note: title, body, hashtags and cover text, in Chinese, in your own voice. Built with Google ADK (Python) as a practice project and a personal tool.

It only writes from facts you give it. If something required is missing it asks, and when its checks cannot be satisfied it says so instead of pretending the note is fine.

## What it does

1. Reads your material and works out the note type (store visit, travel guide, pitfall warning, experience).
2. Asks for missing required fields. Optional fields are asked about once, with examples; you can reply "你看着办" to move on.
3. Plans the angle and picks the points worth writing (and lists what it left out).
4. Writes the body and the title, hashtags and cover text in parallel.
5. Reviews in a loop of up to 3 rounds. Hard rules (title and total length, invented numbers, names and time words) are checked by code. Tone and repetition are judged by a model.
6. Shows the note, other title candidates, what was left out, and anything still unresolved.
7. On later messages it revises the existing note instead of starting over.

## Setup

Python 3.10 or newer.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env     # then put your own Gemini API key in .env
```

Never commit `.env`. Style samples go in `notesmith/config/voice_samples/` and are gitignored because they are your own writing. Name them `<note type>__<anything>.md`, for example `经验__实习.md`.

## Run

```bash
adk web          # from the repository root, then pick "notesmith" (not "tests")
pytest           # 86 offline tests, no API key needed
adk eval notesmith evals/notesmith_core.evalset.json --config_file_path evals/test_config.json --print_detailed_results
```

`adk web` is a developer UI. Use the Events and Traces tabs to see each agent, tool call and state change.

## Layout

```
notesmith/            package loaded by adk (root_agent in agent.py)
  agents/             LLM agents, one file each
  tools/              format_check, fact_check, review (exit_loop)
  prompts/            Chinese prompts, one file each
  config/             platform rules, fact rules, note types, voice samples
  orchestrator.py     the control flow, in plain Python
tests/                offline tests with a scripted model
evals/                adk eval set and config
docs/architecture.md  one-page design note
```

## Known limits

- Platform rule values come partly from third-party sources and are marked as such in `config/`. Only the title limit is verified in the app.
- The model reviewer can miss small invented details. Code catches numbers, Latin names and relative time words only.
- `LoopAgent` is deprecated in ADK 2.10 in favour of Workflow. It still works.
- `adk web` and `adk api_server` have no authentication. Run them locally only.
