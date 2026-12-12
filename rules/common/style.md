# Style

## Code
- Strict types everywhere. No `any`, no `unwrap()` in production paths, no untyped Python signatures.
- Prefer named exports, functional components, `const`, early returns.
- Prettier: tabs, no semicolons, print width 120. ESLint flat config. No Biome.
- Icons: `@phosphor-icons/react` only.
- No hardcoded colours. Design tokens or tenant config.

## No comments
Code carries no comments. Names, types, guards and tests say what the code does and why.
- Delete comments on sight: explanations, section banners, TODOs, commented-out code, docstrings, JSDoc, `///` doc comments.
- Allowed: tool directives (`eslint-disable`, `@ts-expect-error`, `# noqa`, `# type: ignore`, `prettier-ignore`), shebangs, license headers, and `// SAFETY:` on `unsafe`.
- One exception: a comment that stops the next change from breaking a non-obvious invariant in security, money, concurrency or an external API quirk, and that no name, type, assertion or test can carry. Try those first. Expect a handful per repo, not per file.
- A TODO is a GitHub issue, not a comment.

## No docs in repos
Repos hold code, not documentation. Public-facing docs live in the org's docs repo (glitch: `glitch-docs`).
- A repo keeps one README stub: name, one-line description, link to the docs repo. No `docs/` directory, no nested READMEs, no ADRs, no guides, no experiment write-ups.
- Agent instructions (`AGENTS.md`, `CLAUDE.md`) and content that is the product itself (a knowledge vault, agent prompts, fixtures code reads) are not docs.
- A doc that records a missing feature, a bug or a follow-up becomes a GitHub issue, not a page.
- Exception: the user explicitly asks for docs inside a repo, e.g. a docs package in a monorepo.

## Negative space
Define what must not happen, not only the happy path.
- Guard clauses at the top of a function, before any work, with a message that says what was expected.
- Allowlists, never denylists. Unknown enum, filter, sort field or action is rejected with the list of what is allowed.
- Strict schemas at trust boundaries (`.strict()` in zod). A typo'd field name 4xxs, it does not vanish.
- Discriminated unions over optional-field soup. DB constraints (`CHECK`, `NOT NULL`, `UNIQUE`, FK) over app-level checks alone.
- `?? default` for a real default only, never for "I don't know what happened". No empty `catch`.
- `switch` on a union ends with a `never` check.
- Every guard gets a test proving it fires.

Prose of any kind: see `writing.md`.
