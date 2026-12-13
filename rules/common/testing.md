# Testing

- Test observable behavior at the public interface. Include a runnable check for changed logic and a rejection case for a new constraint. Reproduce a bug before fixing it.
- Preserve cases that cover different requirements, boundary values, invariants or past regressions, even if they take the same branch. Remove a redundant test only after identifying equivalent coverage.
- Prefer stable outcomes such as status codes and state changes. Assert exact wording only when it is part of the contract. Avoid assertions about private state, generated SQL or mock internals.
- Investigate flaky failures. Repair the cause or replace the test with equivalent reliable coverage. Report unresolved failures. Never delete or rerun a test just to obtain a passing result.
- Prefer real local dependencies and temporary directories. For provider clients, test a realistic response plus a distinct failure. Use an authorized sandbox when available. Never create credentials or make production writes to verify a flow.
- Use the repository's runner and checks. Defaults are Vitest, cargo test, Forge, pytest and Playwright. Yuta's standard-library suite runs through `yuta test`. Use property tests for structured inputs where examples miss important cases.
