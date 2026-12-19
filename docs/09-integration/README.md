# 09 · Full-system integration, security hardening and demo readiness (Phase 9)

Phase 9 validated and hardened the system built in Phases 1–8 without changing its architecture or adding
technologies. Every claim in these documents is backed by a test that ran or by a live measurement. The raw
evidence is in [`evidence/`](evidence/).

| Document | Content |
|---|---|
| [01_findings_report.md](01_findings_report.md) | Prioritized findings from the full-repository review (Part 1) and what happened to each |
| [02_integration_test_report.md](02_integration_test_report.md) | End-to-end flow React → Spring Boot → FastAPI → PostgreSQL/PostGIS, failure and retry behaviour |
| [03_security_audit_report.md](03_security_audit_report.md) | Security review by area, findings by severity, fixes and accepted risks |
| [04_four_role_verification.md](04_four_role_verification.md) | Loan Officer, Credit Manager, Risk Analyst, Admin: live vs automated evidence |
| [05_performance_report.md](05_performance_report.md) | Response times, concurrency, outage recovery, bundle size, with environment and method |
| [06_known_limitations.md](06_known_limitations.md) | What is still open and why |
| [07_demo_guide.md](07_demo_guide.md) | Repeatable jury demonstration: services, accounts (no passwords), sequence, expected results |
| [08_final_architecture.md](08_final_architecture.md) | Final system architecture |
| [09_api_integration_summary.md](09_api_integration_summary.md) | Every API contract between the browser, the Core API and the engine |
| [10_h1_runtime_db_role.md](10_h1_runtime_db_role.md) | H1 closure: least-privilege runtime database account, activation and live proof |

## Headline results (2026-12-17)

* **Live verification:** 116/116 checks passed, for all four roles with real Keycloak tokens. That includes the
  role matrix, the officer workflow, SHAP and provenance integrity, concurrency, rate limiting, and engine and
  database outage drills (`tools/phase9/live_verify.py`, evidence `evidence/live_verification_20261217T123441Z.json`).
* **Automated tests:** Java 210/210, Python 298/298, frontend 91/91, TypeScript check clean, production build
  successful. See the final regression section of [02](02_integration_test_report.md).
* **Security:** no Critical findings. Two High findings, both fixed (H1, the least-privilege
  database account, activated on 2026-12-18: [10](10_h1_runtime_db_role.md)). Four Medium findings fixed or mitigated; the rest are
  documented with reasons.
* **Model honesty preserved:** headline 10-split district-held-out mean test ROC-AUC 0.800 (target 0.75 met); fixed-seed split 0.751; validation 0.823. Reported unchanged. The model and the training
  data were not touched.
