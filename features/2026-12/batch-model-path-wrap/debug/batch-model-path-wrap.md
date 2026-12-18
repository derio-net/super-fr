<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-model-path-wrap--batch-model-path-wrap

<!-- fr:journal kind=hypothesis scope=debug id=06534822beae created=2026-12-18T20:18:28+00:00 -->
### 06534822beae · hypothesis · Rich can fold the installed path inside a filename or directory

The set command prints the absolute change.path through Rich. The test seeks an uninterrupted string in captured terminal text. Force a long XDG_CONFIG_HOME and vary COLUMNS under xdist to separate rendering from model behavior.

<!-- fr:journal kind=repro scope=debug id=f14c41607f30 created=2026-12-18T20:19:09+00:00 -->
### f14c41607f30 · repro · Long config path fails at 40, 80 and 200 columns under xdist

With a 160-character directory under tmp_path, uv run pytest --fr-ended -n 2 -q --no-cov tests/unit/test_models_cmd.py::TestModelsSetClosesTheLoop::test_set_names_the_file_it_changed failed all three cases on the original assertion. The CLI succeeded in each.

<!-- fr:journal kind=root-cause scope=debug id=9dcf37840453 created=2026-12-18T20:19:21+00:00 -->
### 9dcf37840453 · root-cause · The assertion treated Rich line breaks as part of the path

The captured report contains the installed absolute path split across lines, with the breaks moving when COLUMNS changes. The test required a contiguous substring. Compare the complete reported path after removing display newlines only; leave model behavior unchanged.

<!-- fr:journal kind=finding scope=debug id=agent-path-wrap created=2026-12-18T20:21:25+00:00 state=fixed -->
### agent-path-wrap · finding [fixed] · Match the complete reported agent path across Rich line breaks

In tests/unit/test_models_cmd.py, force a long configuration path and exercise 40, 80 and 200 columns. The original assertion failed in all three cases under xdist. Require a successful command and match the full absolute path with its report delimiters, removing only newlines. The bounded two-worker run passed all 32 tests in the module. Ruff lint and format checks passed. No CLI behavior changed.

<!-- fr:journal kind=review scope=debug id=agent-path-review created=2026-12-18T20:24:58+00:00 -->
### agent-path-review · review · No findings on full-path matching across wrapped lines

WrapPathCheck confirmed that all three widths force wrapping, the assertion preserves both path boundaries and monkeypatch isolates the environment. No findings.

<!-- fr:journal kind=finding scope=debug id=explicit-console-width created=2026-12-18T20:26:22+00:00 state=fixed -->
### explicit-console-width · finding [fixed] · Exercise real console widths even when Rich cached COLUMNS at import

Review found that setting the environment alone could exercise 200 columns three times. Supply a real Rich console per case and put a space in the long config path. With COLUMNS=200, the original assertion failed all three xdist cases, the corrected module passed 32 tests and a separate rendering check confirmed widths of 40, 80 and 200. Ruff lint and format passed.
