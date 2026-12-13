# Support `degrees` and `radians` in `calc`

## Context

`safe_eval` in `src/agentforge/tools/builtin/calc.py` exposes `sin`, `cos`, and `tan`, which expect radians. Adding `degrees` and `radians` makes angle math straightforward.

## Files to Touch

- `src/agentforge/tools/builtin/calc.py`
- `tests/test_calc.py`
- `docs/tools.md`

## Acceptance Criteria

- Add `math.degrees` and `math.radians` to `_FUNCTIONS`.
- Add assertions in `tests/test_calc.py` covering both functions.
- Update the `calc` function list in `docs/tools.md`.

## Hint

Follow the existing entries in `_FUNCTIONS` in `src/agentforge/tools/builtin/calc.py`.
