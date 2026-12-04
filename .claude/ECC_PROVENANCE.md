# ECC (everything-claude-code): what was installed here and why

Source: https://github.com/affaan-m/ECC (official repo, MIT), commit `4adeee6732a12d1540f49a4d50a38ce8c97f9a53`
(2026-11-19, plugin version 2.2.3). Cloned into a scratch folder, read, then copied by hand.

## Installed (project scope only: this folder's `.claude/`)

Nothing was written to `~/.claude`, no plugin/marketplace was registered, no hooks, no MCP servers,
no rules, no npm package, no auto-update script.

Skills (`.claude/skills/ecc-*`, renamed with an `ecc-` prefix so they don't clash):

| Skill | Why it helps at Hack Apertus |
|---|---|
| ecc-eval-harness | eval-first workflow: define evals before coding (jury criterion "technical rigour") |
| ecc-regex-vs-llm-structured-text | regex-first, LLM-fallback extraction for invoices/forms (Artificialy track) |
| ecc-fastapi-patterns | backend for the demo |
| ecc-python-testing | pytest patterns |
| ecc-verification-loop | build/lint/test/diff check before submit |
| ecc-frontend-slides | HTML slide deck -> PDF (10-slide limit). Its `export-pdf.sh` runs `npx playwright install chromium` and the template loads fonts from fontshare.com: fine for the deck, never for the product |
| ecc-ui-demo | scripted Playwright demo video (2-min video deliverable) |
| ecc-make-interfaces-feel-better | UI polish checklist |
| ecc-santa-method | two independent reviewers must both pass (use for the report and the final demo check) |
| ecc-search-first | look for an existing library before writing one |
| ecc-content-hash-cache-pattern | cache OCR text and Apertus answers by file hash: reruns give the same CSV (rule 7d) and spare the shared gateway. Added by Julien |
| ecc-architecture-decision-records | one short file per decision in docs/adr/ (OCR engine, 8B vs 70B, rules in code): feeds the report's trade-offs section. Added by Julien |

Agents (`.claude/agents/ecc-*.md`): planner (opus), code-reviewer, python-reviewer, rag-pipeline-reviewer,
silent-failure-hunter, security-reviewer (sonnet). Local change: removed "Use PROACTIVELY / MUST BE USED /
Automatically activates" phrases from descriptions so Claude doesn't auto-spawn them on every edit (cost).

## Not installed, and why

- **Hooks runtime** (`hooks-runtime`, part of every profile except `minimal`): ~25 node scripts on every tool
  call (session tracker, observe-runner, auto-format, typecheck, tmux, desktop notify, MCP health check).
  Adds latency and noise; nothing we need in a 30-hour sprint.
- **Rules packs**: Claude Code auto-loads `.claude/rules/**` into every session. The `minimal` profile alone
  copies rules for ~20 languages (743 file operations). Pure context cost.
- **72 agents / 328 skills**: every agent and skill description sits in the context of every session.
- **platform-configs**: ships `scripts/auto-update.js` and an MCP catalog.
- Official installer `npx ecc-universal@2.2.3 setup`: registers a marketplace and plugin under `~/.claude`
  (global, not just this project).

## Risk notes

- Many look-alike repos exist (ECC README warns re-uploads "may contain malware"). Only affaan-m/ECC.
- The ECC npm deps are pure JS; the installer runs `npm install --ignore-scripts` (good).
- Nothing reviewed here phones home. The ECC CLI advertises paid "ecc.tools"/Itô compute; not used.

## Remove

`rm -rf .claude/skills/ecc-* .claude/agents/ecc-* .claude/ECC_PROVENANCE.md`

## If you want the full thing anyway (project scope)

`npx ecc-universal@2.2.3 install --guided --harness claude --claude-scope project --claude-hooks off --profile minimal`
(check `--dry-run` first; the plugin cache still lands under `~/.claude/plugins`).

## Other skills added on 3 Dec (after reviewing Batu's report)

| Skill | Source (commit) | Licence | Why | Left out |
|---|---|---|---|---|
| sp-systematic-debugging | obra/superpowers `22f0b46` | MIT | root cause before fixes; demo-path bugs on Saturday | the plugin's SessionStart hook |
| sp-verification-before-completion | obra/superpowers `22f0b46` | MIT | "evidence before claims": no number on a slide without a run | |
| sp-dispatching-parallel-agents | obra/superpowers `22f0b46` | MIT | splitting independent failures across subagents | |
| anth-webapp-testing | anthropics/skills `6e83444` | Apache-2.0 | Playwright checks of the demo UI (`scripts/with_server.py`) | |
| anth-frontend-design | anthropics/skills `6e83444` | Apache-2.0 | distinctive demo UI instead of default look | |

**superpowers as a whole was not installed.** Its plugin adds a SessionStart hook that injects
"if there is even a 1 % chance a skill applies, you MUST invoke it" into every session and makes brainstorming
and TDD mandatory before any change. Good discipline for a long project, too slow for a 27-hour sprint. The three
skills above are copied without the hook; references to `superpowers:*` skills were pointed to our names.
pdf / pptx / docx / xlsx come with Claude's built-in Anthropic skills already; nothing to install.

Remove these: `rm -r .claude/skills/sp-* .claude/skills/anth-*`.

## Added on 4 Dec morning (Orhun asked for ponytail and mattpocock/skills, and for more research)

| Skill (folder) | Source (commit) | Licence | Why |
|---|---|---|---|
| ponytail, ponytail-review, ponytail-audit | DietrichGebert/ponytail `ebd8654` | MIT | smallest change that solves the task; review/audit for bloat (30-hour sprint) |
| mp-tdd, mp-diagnosing-bugs, mp-prototype, mp-grill-me, mp-handoff | mattpocock/skills `58af1d7` | MIT | test-first, bug diagnosis loop, throwaway prototypes, plan grilling before Checkpoint 1, handoff between shifts |
| hf-cli, hf-trl-training | huggingface/skills `b76dfd9` | Apache-2.0 | download Apertus / publish the fine-tuned adapter (rule: published weights), LoRA with TRL on a GPU |

All are plain markdown copied into `.claude/skills/` (no hooks, no plugin registration). Renamed with `mp-`/`hf-`
prefixes where a name could clash; the `agents/openai.yaml` files of mattpocock skills were dropped (Codex only).
The hf-cli description was shortened: the original asked to trigger on any AI/ML topic.
Left out: ponytail-help/-gain/-debt (install help, stats), mattpocock to-spec/implement/to-tickets (need an issue
tracker), git-guardrails (installs hooks), the AWS/SageMaker HF skills (not our deployment).
Reference repo (not installed): swiss-ai/apertus-finetuning-recipes `fe94ada` (TRL SFT/LoRA configs for Apertus).
Remove: `rm -rf .claude/skills/ponytail* .claude/skills/mp-* .claude/skills/hf-*`

## Added on 4 Dec, after reading both awesome lists end to end

Reviewed every entry of ComposioHQ/awesome-claude-skills (README plus its skill folders; the ~80 "X Automation"
entries are Composio app connectors that need a Composio account) and travisvn/awesome-claude-skills, plus the full
skill lists of anthropics/skills `6e83444` and obra/superpowers `22f0b46`.

| Skill (folder) | Source (commit) | Licence | Why |
|---|---|---|---|
| anth-pdf | anthropics/skills `6e83444` | Apache-2.0 | PDF text/table extraction, page-to-image, merge: invoices and SFS docs; teammates may not have it globally |
| anth-theme-factory | anthropics/skills `6e83444` | Apache-2.0 | one consistent colour/font theme for slides, report and demo UI |
| anth-mcp-builder | anthropics/skills `6e83444` | Apache-2.0 | if we expose the invoice check as an MCP tool other agents can call (stretch idea) |

Scripts were checked: pdf scripts are local pypdf/pdfplumber helpers; mcp-builder `scripts/evaluation.py` calls the
Anthropic API only when someone runs it by hand. Nothing runs on install.
Skipped (with reason): invoice-organizer (renames receipts for taxes, not payment control), Composio connect/automation
skills (send real messages through a third-party account), artifacts-builder/web-artifacts-builder (claude.ai
artifacts, not our FastAPI app), docx/xlsx/pptx (no Office output needed; pptx only if the jury asks for a file),
brainstorming (its description forces it on every creative task), writing-plans/executing-plans/subagent-driven
(ecc-planner covers it), test-driven-development (mp-tdd covers it), Trail of Bits / ffuf (security fuzzing),
playwright-skill (anth-webapp-testing covers it), d3js / csv-summarizer (dataviz skill covers it), loki-mode,
get-shit-done (whole-workflow systems that fight ours), K-Dense scientific, iOS/Expo/shadcn, Skill_Seekers.
Remove: `rm -rf .claude/skills/anth-pdf .claude/skills/anth-theme-factory .claude/skills/anth-mcp-builder`
