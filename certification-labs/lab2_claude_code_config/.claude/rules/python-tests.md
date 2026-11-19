---
paths:
  - "tests/**/*.py"
  - "**/test_*.py"
---
# Test conventions
- One behaviour per test; name tests `test_<unit>_<expected_behaviour>`.
- Use `pytest.mark.parametrize` for boundary values instead of loops.
- No network or real database in unit tests - use fixtures/fakes.
