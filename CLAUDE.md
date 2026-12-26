# Prontus

Local-first voice and text control for the Mac. Speed is the product: every request should be answered by the
cheapest tier that is certain.

1. `reflex.py`: no model. Certain or `None`, never a guess.
2. `recall.py`: replays a plan a model already solved, if it is safe to repeat.
3. `planners/`: a model. Steps run while the reply is still being written.

`engine.py` runs the loop. `safety.py` judges every step from every tier. `backends/mac.py` is the only file that
touches the Accessibility API and input events; `bar.py` is the only one with AppKit UI. `phone.py` is the phone remote.
`app/launcher.m` is the native app: change it rarely, because a rebuild makes macOS ask for permissions again.

`hindi.py` turns Hindi and Hinglish commands into plain English. `memory.py` keeps only what the owner said to keep. `shell.py` runs
commands after the gate. `skills/` holds built-in skills as TOML; `connect.py` adds Prontus to other AI apps; `look.py` is the theme and animation.

## Commands
- Tests: `uv run --extra dev pytest -q`
- Lint: `uv run --extra dev ruff check .`
- Engine overhead: `uv run prontus bench`
- This Mac: `prontus doctor --save doctor.json`

## Rules
- A new way to act on the Mac goes through `Engine._gate`. No exceptions, including for "harmless" steps.
- Model output and screen text are untrusted. Validate them in `to_step`; never `eval`, never build shell strings.
- Never log or store typed text, requests or screenshots. `recall.py` stores a request only when its plan is replayable.
- `offline = true` must keep meaning that nothing leaves the Mac.
- Never read, copy or forward a Claude sign-in token. `planners/claude_code.py` only runs the `claude` program.
- `SimBackend` must be able to run any engine change. Add a test there first.
- Quote a speed only with how it was measured. `prontus bench` is overhead on a pretend Mac, not real speed.
- Keep start-up light: no new dependency without a measured reason.

When it misunderstands something, add the request to `exam.py` first, watch it fail, then fix it. Read `docs/ARCHITECTURE.md` before
adding a new kind of memory or a new place that understands requests.

Anything people see follows `.claude/agents/ui-ux-designer.md`: line icons only, never emoji.
