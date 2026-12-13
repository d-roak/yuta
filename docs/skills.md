# Skills

Each skill is one directory under `skills/` with a `SKILL.md`. Frontmatter: `name`, `description` ending in "Use when ...". Body under a page, ending with "Not this skill".

| Skill | One line | Hands off to |
|---|---|---|
| `plan` | grill the request, write a spec, decide, list tasks | `implement`, `tdd` |
| `tdd` | red, green, refactor at a seam | `verify` |
| `implement` | build a clear task with the smallest diff | targeted check, or `review` for substantive work |
| `debug` | reproduce, root cause, regression check, fix | targeted check, or `verify` / `plan` when scope needs it |
| `review` | substantive diff: correctness, rules, deletions, tests | `verify` |
| `quote-eval` | buyer-side review of project quotes and proposals | `copy`, `design`, `implement` for revisions |
| `quote-create` | draft a buyer-ready project quote or proposal | `copy`, `design`, `implement` for delivery |
| `audit` | security walk from entry points to assets | `debug` / `implement` for fixes, then `audit` again |
| `verify` | gate, behaviour, negative check, scope check | `ship` |
| `ship` | commit, push, PR, merge, deploy, one action per instruction | nothing |
| `handoff` | note for the next session | nothing |
| `memory` | recall at start, record after corrections | everything |
| `socratic-tutor` | teach a topic by questioning: diagnostic, skill map, spaced review (vendored from janestreet/agent_skills, MIT) | nothing |
| `verification` | create or maintain app-local control CLI and Feature Map | `verify` |
| `copy` | words without slop: UI strings, pages, docs, notes | `design`, `implement` |
| `brand` | identity and design system as a `DESIGN.md` | `imagegen`, `design` |
| `design` | audit, dials, layout plan, pre-flight for a UI | `implement` |
| `imagegen` | a consistent image set from a written bible | `videogen`, `design` |
| `videogen` | shot list, references, clips, assembly | nothing |
| `blender` | scene, materials, light, render or GLB via the Blender CLI | `imagegen`, `videogen`, `implement` |

## Invocation

- Claude Code: `/plan`, `/review` and so on, or the model picks one from the description.
- Codex reads `~/.agents/skills` and `~/.codex/skills` and picks by description. Ask for a skill by name to select it explicitly.

## Writing style inside a skill

Imperative. Numbered steps where order matters, bullets where it does not. Commands in code blocks. No preamble about what a skill is.
