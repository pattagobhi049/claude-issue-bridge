# claude-issue-bridge

> An open-source agent that turns labeled GitHub issues into reviewed draft PRs using the Claude Agent SDK — hook-guarded, human-approved, maintainer-first.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Status: alpha](https://img.shields.io/badge/status-alpha-orange.svg)](#status)

---

## What it does

`claude-issue-bridge` automates the most repetitive loop in open-source maintenance: turning a well-described issue into a draft pull request.

When a maintainer applies the `claude-agent` label to an issue, the agent:

1. Reads the issue and the repository context.
2. Plans a minimal, testable fix.
3. Implements the change inside a guarded working directory.
4. Runs the relevant tests.
5. Opens a **draft** pull request that links back to the issue.

Git operations are performed by deterministic harness code — never by the model — and dangerous tool calls are blocked before execution by `PreToolUse` hooks.

---

## Why

Maintainers spend a large share of their time on triage and first-draft work: reproducing issues, sketching a fix, writing a PR description. That work is repetitive, well-scoped, and exactly the kind of task an agent can prepare — **as long as a human still reviews and merges**.

`claude-issue-bridge` is deliberately narrow. It is not a general coding assistant and it does not merge code. It reduces first-draft workload while keeping maintainers in control.

---

## How it works

```
Issue labeled "claude-agent"
        │
        ▼
┌───────────────────────────────┐
│  GitHub Action (workflow)     │
│  - checks out repo            │
│  - creates isolated worktree  │
└───────────────┬───────────────┘
                ▼
┌───────────────────────────────┐
│  Claude Agent SDK             │
│  query() + ClaudeAgentOptions │
│  - PreToolUse hooks:          │
│      • Bash guardrail         │
│      • path jail              │
│  - plan → edit → run tests    │
└───────────────┬───────────────┘
                ▼
┌───────────────────────────────┐
│  Human approval gate          │
│  - diff shown                 │
│  - explicit "yes" required    │
└───────────────┬───────────────┘
                ▼
┌───────────────────────────────┐
│  Deterministic harness        │
│  - git commit / push          │
│  - open DRAFT pull request    │
└───────────────────────────────┘
```

The model writes code. Everything that touches the outside world — commit, push, PR creation — is handled by ordinary Python code in the harness, so every external action is auditable and independent of model behavior.

---

## Quick start

### Option A — Use the official action

Add `.github/workflows/claude-issue.yml`, which uses the MIT-licensed `anthropics/claude-code-action@v1`.

### Option B — Use the included `agent.py`

Add `.github/workflows/claude-issue.yml` with a `run: python agent.py` step. Use this option when you need custom `PreToolUse` hooks and an independent approval gate.

### Add repository secrets

| Secret | Purpose |
|---|---|
| `ANTHROPIC_API_KEY` | Claude Agent SDK authentication (or use `CLAUDE_CODE_OAUTH_TOKEN` for a subscription token) |
| `GITHUB_TOKEN` | Provided automatically by GitHub Actions |

### Label an issue

Create a label named `claude-agent` and apply it to an issue. The workflow runs, and a draft PR appears when the run completes.

---

## Configuration

| Variable | Required | Description |
|---|---|---|
| `ANTHROPIC_API_KEY` | Yes* | Claude Agent SDK API key |
| `CLAUDE_CODE_OAUTH_TOKEN` | Yes* | Alternative: long-lived subscription token |
| `GITHUB_TOKEN` | Yes | GitHub token with `contents: write`, `issues: write`, `pull-requests: write` |
| `GITHUB_REPOSITORY` | Yes | Set automatically by Actions (`owner/repo`) |
| `ISSUE_NUMBER` | Yes | Set automatically by Actions |
| `ALLOW_PUSH` | No | In CI, must be `true` for the agent to push. Default: `false` (stops after staging) |

\* One of `ANTHROPIC_API_KEY` or `CLAUDE_CODE_OAUTH_TOKEN` is required.

---

## Safety model

`claude-issue-bridge` is built around four guardrails:

- **Deterministic hooks** — `PreToolUse` hooks reject dangerous Bash patterns (`git`, `gh`, `rm -rf`, `sudo`, piped shells) and enforce a path jail so write operations cannot escape the repository or touch `.git/`. Rejected calls return a readable reason to the model, which can adapt within the same turn.
- **Separation of concerns** — the model only writes code; commit, push, and PR creation are handled by plain Python code in the harness.
- **Human-in-the-loop by default** — the agent stops before any push and requires explicit approval. In CI it only pushes when `ALLOW_PUSH=true` is set.
- **Draft-only output** — every PR is opened as a draft. A human must mark it ready for review and merge it.

The agent never runs `git push` or opens a PR through the model. Those steps are deterministic harness code.

---

## Project structure

```
claude-issue-bridge/
├── agent.py                        # Core agent: issue → plan → code → draft PR
├── guardrails.py                   # PreToolUse hooks: Bash guardrail + path jail
├── .github/workflows/
│   └── claude-issue.yml            # Label-triggered GitHub Action
├── requirements.txt
├── LICENSE
└── README.md
```

---

## Local usage

```bash
pip install -r requirements.txt

export ANTHROPIC_API_KEY="..."
export GITHUB_TOKEN="..."
export GITHUB_REPOSITORY="owner/repo"
export ISSUE_NUMBER="123"

python agent.py
```

In local mode the agent prints the diff and waits for an interactive `yes` before committing or pushing.

---

## Roadmap

- [ ] Multi-language test detection
- [ ] Configurable approval policy (label-based, comment-based, or interactive)
- [ ] Review-comment handling for existing draft PRs
- [ ] Support for issue templates with structured reproduction steps
- [ ] Opt-in telemetry for maintainer feedback (off by default)

---

## Status

Alpha (`v0.1.0`). The Claude Agent SDK is evolving; the exact `PreToolUse` hook signature and return format used in `guardrails.py` should be verified against the current SDK documentation before production use. The overall architecture — hook-guarded execution, human approval, draft-only PRs — is stable and intentionally conservative.

---

## Contributing

Issues and pull requests are welcome. Please read `CONTRIBUTING.md` before opening a PR. For changes that affect the approval or guardrail model, open an issue first so the design can be discussed.

---

## License

MIT. See [LICENSE](LICENSE).
