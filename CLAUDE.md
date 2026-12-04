# Groki Bot (`domonmy2008` fork)

- Only touch `origin` (`domonmy2008/groki-bot`); never touch upstream `JosssphZhou/groki-bot`.
- Never open physical serial ports in tests or local runs.
- Run checks before finishing:
  - `python3 script/check_repo_invariants.py`
  - `./script/check_html_js.sh`
  - `cd gateway && uv run --all-extras pytest -q && uv run ruff check stackchan_mcp tests`
  - `node --test gateway/scripts/gbot_voice_session_bridge.test.mjs`
  - Relevant `components/*/test/host` C++ tests (ASan+UBSan).
