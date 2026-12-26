---
name: add-command
description: Add or fix a Prontus command that runs without a model. Use when a common phrase goes to the planner and should not, or a phrase does the wrong thing.
---
1. Add the phrase to `test_plain_commands` in tests/test_reflex.py. Also add two phrases that look alike but must not
   match to `test_anything_unsure_is_left_to_the_planner`.
2. Run the tests and see the new ones fail.
3. Prefer a line in `HOTKEYS`, `BROWSER_HOTKEYS`, `SITES` or `SEARCH`. Write a new pattern only when none fits, and match
   the whole request (`re.fullmatch`), never a part.
4. If the action could send, delete, pay or publish, add a case to tests/test_safety.py that expects CONFIRM.
5. Run all tests and `ruff check .`.
