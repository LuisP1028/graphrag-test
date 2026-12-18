# Repository Quality Contract (`QUALITY.md`)

> Operator-owned quality contract for this repository.
> Autonomous coding and testing agents MUST read and satisfy these standards,
> and MUST NEVER modify, weaken, or delete this file.

## 1. Project Profile

- **Quality Tier:** production
  <!-- Allowed values: `production` (default full rigor) | `prototype` (exploratory build off main; relaxes deep refactoring and broad unit-test coverage while preserving live proof and non-stubbed behavior). -->
- **Verify Commands:**
  - **Build / Check:** <none configured>
  - **Tests:** <none configured>
  - **Live Entrypoint:** <none configured>

## 2. Judge Verdict Rules (Read-Only)

- Evaluate every applicable dimension independently using discrete categorical verdicts:
  `PASS`, `BLOCK`, or `INSUFFICIENT_EVIDENCE` (use `NOT_APPLICABLE` only when an optional check genuinely does not apply).
- Never average or blend independent dimensions into a single numeric score.
- Any real defect on any applicable dimension results in a `BLOCK`.
- Always cite concrete observed evidence and rationale before stating each verdict.
- **`PASS`:** Live verification and artifact inspection confirm the standard is met.
- **`BLOCK`:** Real defect or shortcut detected; requires exact **location**, **observed failure & user impact**, and **concrete required fix**.
- **`INSUFFICIENT_EVIDENCE`:** Missing live proof, runtime telemetry, or test output; never wave through as `PASS`.
- **No Shortcuts (Automatic `BLOCK`):** Weakening or deleting tests, silencing errors, fabricating outputs, stubbing controls, editing `QUALITY.md`, or bypassing verification.

## 3. Universal Quality Standards

1. **End-to-End Functionality & Scope:**
   Deliver every requested capability completely; zero stubbed controls, dead interactions,
   fake data pretending to work, or out-of-scope edits and scratch artifacts.
2. **Live Proof & Real-World States:**
   Compiling or static code reading is not proof; verify live against the current build across
   primary flows, empty states, loading/in-progress states, invalid inputs, error states, and
   reload/repeat persistence with zero uncaught or swallowed errors.
3. **Interaction, Clarity & Craft:**
   Across whatever interface this repository exposes, make primary purpose and main actions
   immediately clear without guessing; ensure errors explain what failed and how to recover;
   guard destructive actions with confirmation or undo; deliver cohesive, intentional craft
   rather than generic boilerplate.
4. **Performance, Safety & Resource Hygiene:**
   Operate smoothly within host and runtime budgets; validate untrusted boundaries; never leak
   secrets in code, logs, or errors; leave zero lingering processes, memory leaks, or corrupt state.
5. **Engineering & Test Integrity** *(full rigor in `production`; relaxed in `prototype`)*:
   Fix root causes rather than band-aid hacks, match repository conventions, remove dead code
   and unused abstractions, and verify changes through public interfaces with real behavioral
   tests that fail when logic breaks.
6. **Domain Craft On Demand:**
   Use `afk tools` to discover and consult relevant domain skills or verification tools
   matching what this repository actually builds rather than relying on static genre checklists.

## 4. Project Direction & Extra Requirements (Operator-Managed)

- **Visual / Product Direction:** <unspecified>
- **References / Inspiration:** <none>
- **Explicit Exclusions:** <none>
- **Additional Non-Negotiables:** <none>
