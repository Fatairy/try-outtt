export const meta = {
  name: 'milestone',
  description: 'Plan, build, test, review, then commit and push one milestone of the BoQ assistant',
  whenToUse: 'Run one CLAUDE.md work-order step at a time. args: {milestone: 1-7, approved?: bool, feedback?: string, branch?: string}',
  phases: [
    { title: 'Plan', detail: 'planner (opus, medium) reads the docs, the .pages source and the code', model: 'opus' },
    { title: 'Build', detail: 'developer (sonnet, xhigh first pass, high on fixes)', model: 'sonnet' },
    { title: 'Verify', detail: 'tester (sonnet, medium) and reviewer (opus, medium) run in parallel' },
    { title: 'Release', detail: 'commit and push (haiku, low)', model: 'haiku' },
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
const GOAL = MILESTONES[N]
const BRANCH = args?.branch || 'main'
const MAX_FIX_ROUNDS = 3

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
  `Milestone ${N}: ${GOAL}`,
  `Summary: ${p.summary}`,
  `Requirements: ${p.requirement_ids.join(', ')}`,
  p.already_done?.length ? `Already done (do not redo): ${p.already_done.join('; ')}` : '',
  'Tasks:',
  ...p.tasks.map(t => `- [${t.id}] ${t.title}\n  files: ${t.files.join(', ')}\n  ${t.details}\n  acceptance: ${t.acceptance}`),
  `Test commands:\n${p.test_commands.map(c => `  ${c}`).join('\n')}`,
  `Trial run:\n${p.trial_run.map(s => `  - ${s}`).join('\n')}`,
].filter(Boolean).join('\n')

// ---------- 1. PLAN ----------
// Prompt is independent of approved/feedback so a resumed run hits the cache.
phase('Plan')
let plan = await agent(
  `You are the PLANNER for milestone ${N} of the BoQ assistant: ${GOAL}

Read only what this milestone needs:
- docs/requirements.md (relevant F-IDs), docs/check_catalouge.md (relevant checks), docs/data_inventory.md, docs/ground_truth_plan.md
- Challenge_A_Requirements_EN_AR.pages (a zip package; inspect with unzip -l / textutil / strings) ONLY to resolve ambiguity in requirements.md for this milestone
- The existing code under backend/, frontend/, Makefile, pyproject.toml (it is partly implemented: inventory what exists, plan only the delta)
- For GAEB/data work: verify element names against the actual files in "Challenge A Dataset/" (e.g. GAEB-[PROJEKT_004].X83); quote the verified names in task details so the developer need not re-derive them.

Gate: run \`git log --oneline\`. If milestone ${N} > 1 and there is no "Milestone ${N - 1}" commit, set blocked=true.
Put any unclear construction-side point into open_questions instead of assuming. Plan nothing outside docs/requirements.md.
Keep the plan tight: small, ordered tasks with exact file paths and acceptance criteria. Include backend pytest, frontend vitest/build, and a trial run that starts the app and uploads a real dataset file.`,
  { label: 'planner', phase: 'Plan', schema: PLAN, ...M.planner },
)

if (plan.blocked) return { status: 'blocked', milestone: N, reason: plan.blocked_reason, plan }

if (args?.approved && args?.feedback) {
  plan = await agent(
    `You are the PLANNER. Revise this plan for milestone ${N} according to the user's feedback. Change only what the feedback requires.\n\nFEEDBACK:\n${args.feedback}\n\nPLAN:\n${JSON.stringify(plan)}`,
    { label: 'planner:revise', phase: 'Plan', schema: PLAN, ...M.planner },
  )
}

// CLAUDE.md: present the plan and wait for approval; ask on open construction questions.
if (!args?.approved || plan.open_questions.length) {
  return { status: 'awaiting_approval', milestone: N, open_questions: plan.open_questions, plan: fmtPlan(plan) }
}
const PLAN_TEXT = fmtPlan(plan)

// ---------- 2..3. BUILD -> VERIFY loop ----------
const tester = () => agent(
  `You are the TESTER for milestone ${N}. Do NOT edit source files; only verify.
1. Run every test command and report each result:\n${plan.test_commands.map(c => `   ${c}`).join('\n')}
   Also run the full existing backend and frontend test suites to catch regressions.
2. Trial run: start the app (prefer \`make dev\`; run in background, wait for health), then:\n${plan.trial_run.map(s => `   - ${s}`).join('\n')}
   Use the real file(s) in "Challenge A Dataset/". Confirm a faulty/garbage file gives an understandable error, not a crash. Stop every process you started.
3. Report selected/reviewed coverage and label status from data/ground_truth.json. Score only if evaluation_ready=true with approved labels; otherwise say accuracy is not measured.
Report failures with minimal excerpts. Do not log BoQ content beyond what identifies the failure.`,
  { label: 'tester', phase: 'Verify', schema: TEST, ...M.tester },
)

const reviewer = (prior) => agent(
  prior
    ? `You are the REVIEWER for milestone ${N}. Re-check ONLY whether these previously blocking issues are fixed, and whether the fixes introduced new blocking problems (\`git diff\` of the touched files):\n${JSON.stringify(prior)}`
    : `You are the REVIEWER for milestone ${N}. Review the uncommitted changes (\`git status\`, \`git diff\`, plus untracked files) against this plan and the Fixed rules in CLAUDE.md.

PLAN:\n${PLAN_TEXT}

Blocking = correctness bug, plan task missing, a Fixed rule broken (e.g. rule not in registry or missing hit/non-hit test, placeholder/hard-coded findings in UI, namespace-dependent parsing, crash on faulty file, BoQ content in logs, LLM computing numbers, missing quote verification, secrets in code, absent prices treated as zero, non-German UI/number format), or scope beyond docs/requirements.md.
Everything else is a nit. Be specific: file, line, concrete fix.`,
  { label: prior ? 'reviewer:recheck' : 'reviewer', phase: 'Verify', schema: REVIEW, ...M.reviewer },
)

phase('Build')
let dev = await agent(
  `You are the DEVELOPER. Implement this approved plan completely. Follow CLAUDE.md Fixed rules and the Finding schema.

${PLAN_TEXT}

Write the tests the plan names (every rule: one hit + one non-hit test). Run the test commands yourself before finishing and fix what fails. Do not commit. Do not modify "Challenge A Dataset/" or data/ originals.`,
  { label: 'developer', phase: 'Build', schema: DEV, ...M.devFirst },
)

let test, review, round = 0
let openIssues = null
while (true) {
  ;[test, review] = await parallel([() => tester(), () => reviewer(openIssues)])
  if (!test || !review) throw new Error('tester or reviewer did not return')
  log(`Round ${round}: tests ${test.passed ? 'green' : 'red'}, review ${review.approved ? 'approved' : `${review.blocking.length} blocking`}`)
  if (test.passed && review.approved) break
  if (round >= MAX_FIX_ROUNDS) {
    return { status: 'failed_after_fixes', milestone: N, rounds: round, test, review, note: 'Nothing committed. Inspect and rerun.' }
  }
  round++
  openIssues = review.approved ? null : review.blocking
  dev = await agent(
    `You are the DEVELOPER, fix round ${round} for milestone ${N}. Fix exactly these problems, nothing else. Re-run the affected tests before finishing. Do not commit.

${test.passed ? '' : `TEST FAILURES:\n${JSON.stringify(test.failures)}\n`}${review.approved ? '' : `BLOCKING REVIEW ISSUES:\n${JSON.stringify(review.blocking)}\n`}
Plan context (milestone goal): ${GOAL}`,
    { label: `developer:fix${round}`, phase: 'Build', schema: DEV, ...M.devFix },
  )
}

// ---------- 4. RELEASE ----------
phase('Release')
const release = await agent(
  `You are RELEASE. Commit and push milestone ${N}.
1. \`git checkout ${BRANCH}\` (create it if missing). \`git add -A\`.
2. Run \`git diff --cached --name-only\`. ABORT (committed=false) if any staged path is .env (not .env.example), a key/credential file, anything under "Challenge A Dataset/", data/, uploads/, cache/, node_modules/, or a *.sqlite file. Unstage nothing silently; report it.
3. Commit with message:
Milestone ${N}: ${GOAL.split(':')[0]}

${plan.summary}

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
4. \`git push -u origin ${BRANCH}\`. Report the short sha. Do not force-push.`,
  { label: 'release', phase: 'Release', schema: RELEASE, ...M.release },
)

return {
  status: release.pushed ? 'pushed' : 'not_pushed',
  milestone: N,
  fix_rounds: round,
  release,
  evaluation_status: test.evaluation_status,
  nits: review.nits,
  dev_notes: dev.notes,
}
