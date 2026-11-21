export const meta = {
  name: 'milestone',
  description: 'Plan, build, test, review, then commit and push one milestone of the BoQ assistant',
  whenToUse: 'Run one CLAUDE.md work-order step at a time. args: {milestone: 1-7, approved?: bool, feedback?: string, env?: string, branch?: string, autoApprove?: bool, goal?: string, slug?: string, title?: string}',
  phases: [
    { title: 'Plan', detail: 'planner (opus, medium): superpowers writing-plans + brainstorming; reads docs, Challenge_A_Requirements_Condensed_EN.md, DatasetReadme.md and the code', model: 'opus' },
    { title: 'Build', detail: 'developer (sonnet, xhigh first pass, high on fixes): superpowers TDD + executing-plans; fixes use receiving-code-review + systematic-debugging', model: 'sonnet' },
    { title: 'Verify', detail: 'tester (sonnet, medium; verification-before-completion) and reviewer (opus, medium; requesting-code-review) run in parallel' },
    { title: 'Release', detail: 'commit and push (haiku, low): finishing-a-development-branch', model: 'haiku' },
  ],
}

// ---------- Milestones = binding "Order of work" in CLAUDE.md ----------
const MILESTONES = {
  1: 'End-to-end slice: upload GAEB XML -> data model -> rules R01-R04 -> list of findings in the browser (F1.1, F1.5-F1.8, F2.1 for R01-R04, F2.3, F2.4)',
  2: 'Rules R01-R10 complete, each with hit/non-hit tests, plus evaluation against approved reviewed-subset labels (reports "not measured" when none exist)',
  3: 'Excel import with automatic column detection and manual mapping correction (F1.2)',
  4: 'Checks L01-L06 and N01-N08 by language model: title by title, in parallel, with cache, Pydantic JSON, one retry, literal-quote verification (F2.2)',
  5: 'Risk score, aggregation, risk report (PDF, Excel), bidder questions (F3.1-F3.6)',
  6: 'What-if scenarios (F5.1-F5.4)',
  7: 'PDF import and price reference (F1.3, F4.1-F4.3)',
}

const N = Number(args?.milestone)
if (!MILESTONES[N]) throw new Error('args.milestone must be 1-7')
// Optional custom package (e.g. gap closure) on top of milestone N: args.goal, args.slug, args.title.
const CUSTOM = Boolean(args?.goal)
const GOAL = args?.goal || MILESTONES[N]
const SLUG = args?.slug || `milestone-${N}`
const TITLE = args?.title || `Milestone ${N}: ${MILESTONES[N].split(':')[0]}`
// args.autoApprove: the user delegated decisions; build right after planning, planner defaults answer open questions.
const AUTO = Boolean(args?.autoApprove)
const BRANCH = args?.branch || 'main'
const MAX_FIX_ROUNDS = 3

// ---------- Token accounting ----------
// budget.spent() = output tokens of this turn (shared counter). Deltas around each stage give the
// output tokens per stage. Input/total tokens per agent are only visible in the completion
// notification; the main session reports that figure after the run.
const TOK = { plan: 0, build: 0, verify: 0, release: 0 }
const spentNow = () => { try { return budget.spent() } catch (e) { return 0 } }
const track = async (k, fn) => { const s0 = spentNow(); try { return await fn() } finally { TOK[k] += spentNow() - s0 } }
const tokens = () => ({ ...TOK, total: TOK.plan + TOK.build + TOK.verify + TOK.release })
const tokLine = () => { const t = tokens(); return `output tokens: plan ${t.plan}, build ${t.build}, verify ${t.verify}, release ${t.release}, total ${t.total}` }

// ---------- Source requirements (replaces the .pages package) ----------
const REQ_DOC = 'Challenge_A_Requirements_Condensed_EN.md'
const REQUIREMENTS = `SOURCE REQUIREMENTS: ${REQ_DOC} (repo root) is the original challenge text in Markdown. Navigate it by heading; read only the sections this milestone needs:
- "Scope and approach": operating modes (unpriced X83 vs priced X84) and the seven implementation decisions (rules first, LLM for text, evidence per finding, GAEB XML -> Excel -> PDF, end-to-end first, actionable output).
- "Functional requirements": tables F1.1-F5.4 with Must/Should/Could rank. NOTE: its headings "Milestone 1..5" group REQUIREMENTS; they are NOT the work-order milestones of this workflow (those are CLAUDE.md "Order of work" 1-7). Map by F-ID, never by heading number.
- "Check catalogue": R01-R10, L01-L06, N01-N08 definitions, and "Structure of a finding".
- "Architecture and technology": six-step pipeline, building blocks, data model (six tables), LLM usage, and "GAEB" (namespace-independent; BoQCtgy, Item, Qty, QU, UP, IT must be verified against sample files).
- "Non-functional requirements": runtime, repeatability, traceability, robustness, German UI/number format, data protection, one-command start-up, tests.
- "Test data and acceptance" and the embedded "Text for CLAUDE.md": HISTORICAL. The repo CLAUDE.md supersedes them (no 25 planted errors, no synthetic primary ground truth; real-data reviewed subset; accuracy "not measured" without approved labels).
- "To clarify before the start": open construction/scope questions -> surface relevant unresolved ones in open_questions.
Precedence on conflict: CLAUDE.md > docs/requirements.md > ${REQ_DOC}.`

// ---------- Dataset (described by DatasetReadme.md) ----------
const DATA_DIR = 'Dataset/Challenge A Dataset'
const DATASET = `DATASET FACTS (source: DatasetReadme.md at the repo root; read it before any data work):
- The original 44 files live flat in "${DATA_DIR}/" or, on some machines, in "Challenge A Dataset/" at the repo root; use whichever exists (the code accepts both). Never modify them; never commit them (Dataset/ is git-ignored).
- 4 XML BoQs (X83, unpriced, 753 Item nodes total; extension case varies: .X83 and .x83):
  GAEB-[PROJEKT_004].X83 (50 items, first import/demo), 8209.003_Leistungsverzeichnis_leer.X83 (159),
  [NUMMER_001]_leer.X83 (248), 501-24-01_GAEB-XML_sas.x83 (296, uses a DIFFERENT namespace -> namespace-independent parsing is mandatory).
- X83 files contain no unit prices: absent price = unknown, never zero.
- Also 1 D83, 2 D84, 2 D86 (fixed-width GAEB 90), 34 PDFs, 1 DOCX. No Excel sample, no verified defect answer key.
- data/ (ground_truth.json, evaluation subset) may not exist in this checkout; if missing, report "no labels available, accuracy not measured".`

// ---------- Environment ----------
const ENV = args?.env ? `ENVIRONMENT: ${args.env}` : `ENVIRONMENT: Windows 11, shells available: PowerShell and Git Bash. GNU make is NOT installed.
Python via \`uv\` (uv sync / uv run), Node 24 + npm. CLAUDE.md requires \`make dev\`: provide a Makefile AND a cross-platform equivalent
that works without make (e.g. \`uv run python scripts/dev.py\` starting backend + frontend); document both in README.md.`

// ---------- Superpowers skills, one set per stage ----------
// .agents/skills/superpowers is a local junction to the installed superpowers plugin (git-ignored).
const SP = '.agents/skills/superpowers'
const SKILLS = {
  plan:    ['writing-plans/SKILL.md', 'brainstorming/SKILL.md'],
  build:   ['test-driven-development/SKILL.md', 'test-driven-development/writing-good-tests.md', 'executing-plans/SKILL.md', 'verification-before-completion/SKILL.md'],
  fix:     ['receiving-code-review/SKILL.md', 'systematic-debugging/SKILL.md', 'test-driven-development/SKILL.md', 'verification-before-completion/SKILL.md'],
  test:    ['verification-before-completion/SKILL.md', 'systematic-debugging/SKILL.md'],
  review:  ['requesting-code-review/SKILL.md', 'requesting-code-review/code-reviewer.md'],
  release: ['finishing-a-development-branch/SKILL.md', 'verification-before-completion/SKILL.md'],
}
const skills = stage => `SUPERPOWERS SKILLS (binding process for this stage): first Read these files and follow them (if a file does not exist on this machine, skip it silently and follow the CLAUDE.md way of working instead):
${SKILLS[stage].map(f => `- ${SP}/${f}`).join('\n')}
You run unattended inside a workflow: where a skill says to ask "your human partner", wait for input, write files to docs/, or offer options, do NOT block. Make the conservative choice, return results in the required JSON schema, and record the choice in your notes/output.`

// ---------- Models (role -> model/effort) ----------
const M = {
  planner:  { model: 'opus',   effort: 'medium' },
  devFirst: { model: 'sonnet', effort: 'xhigh' },
  devFix:   { model: 'sonnet', effort: 'high' },
  tester:   { model: 'sonnet', effort: 'medium' },
  reviewer: { model: 'opus',   effort: 'medium' },
  release:  { model: 'haiku',  effort: 'low' },
}

// ---------- Schemas (small outputs keep context lean between roles) ----------
const PLAN = {
  type: 'object',
  properties: {
    blocked: { type: 'boolean', description: 'true if the previous milestone is not committed and tested, or a prerequisite is missing' },
    blocked_reason: { type: 'string' },
    open_questions: { type: 'array', items: { type: 'string' }, description: 'Construction-domain or scope questions that must be answered by the user before building. Empty if none.' },
    summary: { type: 'string' },
    requirement_ids: { type: 'array', items: { type: 'string' } },
    already_done: { type: 'array', items: { type: 'string' }, description: 'Parts of this milestone that already exist in the code and pass' },
    tasks: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          id: { type: 'string' },
          title: { type: 'string' },
          files: { type: 'array', items: { type: 'string' } },
          details: { type: 'string', description: 'Concrete instructions incl. verified GAEB element names / data facts the developer needs' },
          acceptance: { type: 'string' },
        },
        required: ['id', 'title', 'files', 'details', 'acceptance'],
      },
    },
    test_commands: { type: 'array', items: { type: 'string' }, description: 'Exact shell commands that must pass' },
    trial_run: { type: 'array', items: { type: 'string' }, description: 'Exact steps to play the flow from upload to findings against the real app' },
  },
  required: ['blocked', 'open_questions', 'summary', 'requirement_ids', 'tasks', 'test_commands', 'trial_run'],
}
const DEV = {
  type: 'object',
  properties: {
    status: { type: 'string', enum: ['done', 'partial'] },
    changed_files: { type: 'array', items: { type: 'string' } },
    notes: { type: 'string', description: 'Max 5 lines: deviations from plan, anything unresolved' },
  },
  required: ['status', 'changed_files', 'notes'],
}
const TEST = {
  type: 'object',
  properties: {
    passed: { type: 'boolean', description: 'true only if every test command passed AND the trial run succeeded' },
    commands: { type: 'array', items: { type: 'object', properties: { cmd: { type: 'string' }, ok: { type: 'boolean' } }, required: ['cmd', 'ok'] } },
    trial_run_ok: { type: 'boolean' },
    failures: { type: 'array', items: { type: 'object', properties: { area: { type: 'string' }, detail: { type: 'string', description: 'Failing test/step + the minimal error excerpt (no BoQ content beyond what is needed)' } }, required: ['area', 'detail'] } },
    evaluation_status: { type: 'string', description: 'Selected/reviewed coverage and label status of data/ground_truth.json; "accuracy not measured" unless evaluation_ready=true with approved labels' },
  },
  required: ['passed', 'commands', 'trial_run_ok', 'failures', 'evaluation_status'],
}
const REVIEW = {
  type: 'object',
  properties: {
    approved: { type: 'boolean', description: 'true if there are no blocking issues' },
    blocking: { type: 'array', items: { type: 'object', properties: { file: { type: 'string' }, line: { type: 'integer' }, issue: { type: 'string' }, fix: { type: 'string' } }, required: ['file', 'issue', 'fix'] } },
    nits: { type: 'array', items: { type: 'string' } },
  },
  required: ['approved', 'blocking', 'nits'],
}
const RELEASE = {
  type: 'object',
  properties: {
    committed: { type: 'boolean' },
    pushed: { type: 'boolean' },
    commit_sha: { type: 'string' },
    details: { type: 'string' },
  },
  required: ['committed', 'pushed', 'details'],
}

const fmtPlan = p => [
  `${TITLE}`,
  `Goal: ${GOAL}`,
  `Summary: ${p.summary}`,
  `Requirements: ${p.requirement_ids.join(', ')}`,
  p.already_done?.length ? `Already done (do not redo): ${p.already_done.join('; ')}` : '',
  'Tasks:',
  ...p.tasks.map(t => `- [${t.id}] ${t.title}\n  files: ${t.files.join(', ')}\n  ${t.details}\n  acceptance: ${t.acceptance}`),
  `Test commands:\n${p.test_commands.map(c => `  ${c}`).join('\n')}`,
  `Trial run:\n${p.trial_run.map(s => `  - ${s}`).join('\n')}`,
  AUTO && p.open_questions.length ? `Open questions, resolved by the user's delegation: use the default proposed in each question:\n${p.open_questions.map(q => `  - ${q}`).join('\n')}` : '',
].filter(Boolean).join('\n')

// ---------- 1. PLAN ----------
// Prompt is independent of approved/feedback so a resumed run hits the cache.
phase('Plan')
let plan = await track('plan', () => agent(
  `You are the PLANNER for milestone ${N} of the BoQ assistant: ${GOAL}

${skills('plan')}
Use writing-plans for granularity (small TDD-sized tasks, exact paths, exact commands, test-first order) and brainstorming only for scoping/YAGNI; return the plan in the JSON schema (no markdown plan file). Unresolved design or construction questions go into open_questions.

${REQUIREMENTS}

${DATASET}

${ENV}

Read only what this milestone needs:
- docs/requirements.md (relevant F-IDs), docs/check_catalouge.md (relevant checks), docs/data_inventory.md, docs/ground_truth_plan.md, DatasetReadme.md
- ${REQ_DOC}: the sections listed above that are relevant to this milestone, to resolve ambiguity in docs/requirements.md
- The existing code under backend/, frontend/, Makefile, pyproject.toml (it is partly implemented: inventory what exists, plan only the delta)
- For GAEB/data work: verify element names against the actual files in "${DATA_DIR}/" (GAEB-[PROJEKT_004].X83 and the other-namespace 501-24-01_GAEB-XML_sas.x83); quote the verified names in task details so the developer need not re-derive them.

${CUSTOM ? `Gate: run \`git log --oneline\`. If there is no "Milestone ${N}" commit, set blocked=true.` : `Gate: run \`git log --oneline\`. If milestone ${N} > 1 and there is no "Milestone ${N - 1}" commit, set blocked=true.`}
For every unclear point, also state the conservative default you propose inside the open question text.
Put any unclear construction-side point into open_questions instead of assuming. Plan nothing outside docs/requirements.md.
Keep the plan tight: small, ordered tasks with exact file paths and acceptance criteria. Include backend pytest, frontend vitest/build, and a trial run that starts the app and uploads a real dataset file.`,
  { label: 'planner', phase: 'Plan', schema: PLAN, ...M.planner },
))

if (plan.blocked) return { status: 'blocked', milestone: N, reason: plan.blocked_reason, plan, tokens: tokens() }

if (args?.approved && args?.feedback) {
  plan = await track('plan', () => agent(
    `You are the PLANNER. ${skills('plan')}\nRevise this plan for milestone ${N} according to the user's feedback. Change only what the feedback requires.\n\nFEEDBACK:\n${args.feedback}\n\nPLAN:\n${JSON.stringify(plan)}`,
    { label: 'planner:revise', phase: 'Plan', schema: PLAN, ...M.planner },
  ))
}

// CLAUDE.md: present the plan and wait for approval; ask on open construction questions.
if (!AUTO && (!args?.approved || plan.open_questions.length)) {
  return { status: 'awaiting_approval', milestone: N, open_questions: plan.open_questions, plan: fmtPlan(plan), tokens: tokens() }
}
const PLAN_TEXT = fmtPlan(plan)

// ---------- 2..3. BUILD -> VERIFY loop ----------
const tester = () => agent(
  `You are the TESTER for milestone ${N}. Do NOT edit source files; only verify.
${skills('test')}
Apply verification-before-completion strictly: every claim in your report must come from command output you ran in this session. Use systematic-debugging only to locate the root cause of a failure and put it in failures[].detail; do not fix it.

${DATASET}

${ENV}

1. Run every test command and report each result:\n${plan.test_commands.map(c => `   ${c}`).join('\n')}
   Also run the full existing backend and frontend test suites to catch regressions.
2. Trial run: start the app (\`make dev\` if make exists, otherwise the documented no-make equivalent; run in background, wait for health), then:\n${plan.trial_run.map(s => `   - ${s}`).join('\n')}
   Use the real file(s) in "${DATA_DIR}/", including 501-24-01_GAEB-XML_sas.x83 for the other namespace. Confirm a faulty/garbage file gives an understandable error, not a crash. Stop every process you started by its PID only (record the PIDs when you start them); NEVER use pkill/killall or kill by name or port, because other app instances (e.g. a user preview) may be running.
3. Report selected/reviewed coverage and label status from data/ground_truth.json. Score only if evaluation_ready=true with approved labels; otherwise say accuracy is not measured.
Report failures with minimal excerpts. Do not log BoQ content beyond what identifies the failure.`,
  { label: 'tester', phase: 'Verify', schema: TEST, ...M.tester },
)

const reviewer = (prior) => agent(
  prior
    ? `You are the REVIEWER for milestone ${N}. ${skills('review')}\nRe-check ONLY whether these previously blocking issues are fixed, and whether the fixes introduced new blocking problems (\`git diff\` of the touched files):\n${JSON.stringify(prior)}`
    : `You are the REVIEWER for milestone ${N}. ${skills('review')}
Act as the code-reviewer described in code-reviewer.md (you ARE the dispatched reviewer; do not dispatch another). Review the uncommitted changes (\`git status\`, \`git diff\`, plus untracked files) against this plan, the Fixed rules in CLAUDE.md, and the relevant F-IDs/checks in ${REQ_DOC}. Map its Critical/Important issues to blocking and Minor to nits.

PLAN:\n${PLAN_TEXT}

Blocking = correctness bug, plan task missing, a Fixed rule broken (e.g. rule not in registry or missing hit/non-hit test, placeholder/hard-coded findings in UI, namespace-dependent parsing, crash on faulty file, BoQ content in logs, LLM computing numbers, missing quote verification, secrets in code, absent prices treated as zero, non-German UI/number format), or scope beyond docs/requirements.md.
Everything else is a nit. Be specific: file, line, concrete fix.`,
  { label: prior ? 'reviewer:recheck' : 'reviewer', phase: 'Verify', schema: REVIEW, ...M.reviewer },
)

phase('Build')
let dev = await track('build', () => agent(
  `You are the DEVELOPER. Implement this approved plan completely. Follow CLAUDE.md Fixed rules and the Finding schema.
${skills('build')}
Execute the plan task by task (executing-plans) with strict TDD: for each task write the failing test first, run it and see it fail, then the minimal code, then see it pass. Every rule: one hit + one non-hit test. Before returning status "done", apply verification-before-completion: run the test commands and only claim what their output shows.

${DATASET}

${ENV}

${PLAN_TEXT}

Look up requirement details in ${REQ_DOC} by F-ID/check ID if the plan is unclear. Do not commit. Do not modify "${DATA_DIR}/" or data/ originals.`,
  { label: 'developer', phase: 'Build', schema: DEV, ...M.devFirst },
))

let test, review, round = 0
let openIssues = null
while (true) {
  ;[test, review] = await track('verify', () => parallel([() => tester(), () => reviewer(openIssues)]))
  if (!test || !review) throw new Error('tester or reviewer did not return')
  log(`Round ${round}: tests ${test.passed ? 'green' : 'red'}, review ${review.approved ? 'approved' : `${review.blocking.length} blocking`}`)
  if (test.passed && review.approved) break
  if (round >= MAX_FIX_ROUNDS) {
    return { status: 'failed_after_fixes', milestone: N, rounds: round, test, review, note: 'Nothing committed. Inspect and rerun.', tokens: tokens() }
  }
  round++
  openIssues = review.approved ? null : review.blocking
  dev = await track('build', () => agent(
    `You are the DEVELOPER, fix round ${round} for milestone ${N}. Fix exactly these problems, nothing else. Re-run the affected tests before finishing. Do not commit.
${skills('fix')}
For review issues apply receiving-code-review (verify each claim against the code; if one is technically wrong, do not implement it and explain in notes). For test failures apply systematic-debugging (root cause before fix) and add a regression test first (TDD).

${ENV}

${test.passed ? '' : `TEST FAILURES:\n${JSON.stringify(test.failures)}\n`}${review.approved ? '' : `BLOCKING REVIEW ISSUES:\n${JSON.stringify(review.blocking)}\n`}
Plan context (milestone goal): ${GOAL}`,
    { label: `developer:fix${round}`, phase: 'Build', schema: DEV, ...M.devFix },
  ))
}

// ---------- 4. RELEASE ----------
phase('Release')
const release = await track('release', () => agent(
  `You are RELEASE. Commit and push milestone ${N}.
${skills('release')}
The integration option is already decided: commit on ${BRANCH} and push (finishing-a-development-branch option "push"); do not offer options, merge other branches or delete anything. Per verification-before-completion, confirm the tester's green result is still valid by running \`uv run python -m pytest\` once before committing (after the doc edits); abort (committed=false) if it fails.
0. Update the team handover docs in docs/claude/ (keep each edit short, English, no BoQ content):
   a. If docs/claude/plans/${SLUG}.md does not exist, write it: a title line, "Status: implemented", then the PLAN below verbatim. If it exists, only set its Status line to "implemented".
   b. If the USER DECISIONS below are not "none" and no docs/claude/adr/*${SLUG}* file exists, add docs/claude/adr/NNNN-${SLUG}-decisions.md (next free 4-digit number; sections Context / Decision / Consequences) recording them.
   c. Prepend an entry to the top of the list in docs/claude/CHANGELOG.md: "## ${TITLE}", then bullets of changed areas (derive them from \`git status --short\`), fix rounds: ${round}, evaluation: <EVALUATION below>, tokens before release: ${tokLine()} (the full total is added by the main session after the run).
   d. In docs/claude/README.md, update the "Current state" section: ${CUSTOM ? `${TITLE} done; next is still milestone ${N + 1}` : `milestone ${N} done; next is milestone ${N + 1}`}.
   USER DECISIONS: ${[args?.feedback, AUTO && plan.open_questions.length ? 'User delegated decisions; planner defaults applied to: ' + plan.open_questions.join(' | ') : ''].filter(Boolean).join(' ') || 'none'}
   EVALUATION: ${test.evaluation_status}
   PLAN:
${PLAN_TEXT}
1. \`git checkout ${BRANCH}\` (create it if missing). \`git add -A\`.
2. Run \`git diff --cached --name-only\`. ABORT (committed=false) if any staged path is .env (not .env.example), a key/credential file, anything under "Dataset/", "Challenge A Dataset/", .agents/, data/, uploads/, cache/, node_modules/, or a *.sqlite file. Unstage nothing silently; report it.
3. Commit with message:
${TITLE}

${plan.summary}

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
4. MANDATORY: \`git push -u origin ${BRANCH}\`. The user explicitly requested a push after every successful milestone; do not skip it or ask. Report the short sha. Do not force-push.`,
  { label: 'release', phase: 'Release', schema: RELEASE, ...M.release },
))

return {
  status: release.pushed ? 'pushed' : 'not_pushed',
  milestone: N,
  fix_rounds: round,
  release,
  evaluation_status: test.evaluation_status,
  nits: review.nits,
  dev_notes: dev.notes,
  tokens: tokens(),
}
