# Evaluation report

- generated_at: 2026-12-26T12:05:09Z
- gate_passed: **True**

| metric | value | threshold | pass |
|---|---|---|---|
| completion_rate | 1.0 | 0.95 | True |
| skill_top3_hit_rate | 1.0 | 0.8 | True |
| citation_traceability_rate | 1.0 | 0.9 | True |
| rework_rate | 0.0 | - | - |
| avg_latency_ms | 7.23 | - | - |
| tokens | 0 | - | - |
| cost_usd | 0.0 | - | - |

## Per-task results

| id | template | completed | skill_hit | top3 |
|---|---|---|---|---|
| eval-tech-001 | tech-survey | True | True | comparison-matrix, local-corpus-search, fact-check |
| eval-tech-002 | tech-survey | True | True | comparison-matrix, local-corpus-search, fact-check |
| eval-tech-003 | tech-survey | True | True | comparison-matrix, local-corpus-search, fact-check |
| eval-tech-004 | tech-survey | True | True | comparison-matrix, local-corpus-search, fact-check |
| eval-tech-005 | tech-survey | True | True | comparison-matrix, local-corpus-search, web-search |
| eval-tech-006 | tech-survey | True | True | comparison-matrix, local-corpus-search, fact-check |
| eval-tech-007 | tech-survey | True | True | comparison-matrix, local-corpus-search, fact-check |
| eval-tech-008 | tech-survey | True | True | comparison-matrix, local-corpus-search, fact-check |
| eval-code-001 | codebase-plan | True | True | codebase-scan, fact-check, local-corpus-search |
| eval-code-002 | codebase-plan | True | True | codebase-scan, fact-check, local-corpus-search |
| eval-code-003 | codebase-plan | True | True | codebase-scan, fact-check, local-corpus-search |
| eval-code-004 | codebase-plan | True | True | codebase-scan, fact-check, local-corpus-search |
| eval-code-005 | codebase-plan | True | True | codebase-scan, fact-check, local-corpus-search |
| eval-code-006 | codebase-plan | True | True | codebase-scan, fact-check, local-corpus-search |
| eval-code-007 | codebase-plan | True | True | codebase-scan, fact-check, local-corpus-search |
| eval-code-008 | codebase-plan | True | True | codebase-scan, fact-check, local-corpus-search |
| eval-trouble-001 | troubleshoot | True | True | log-triage, local-corpus-search, fact-check |
| eval-trouble-002 | troubleshoot | True | True | log-triage, local-corpus-search, fact-check |
| eval-trouble-003 | troubleshoot | True | True | log-triage, local-corpus-search, fact-check |
| eval-trouble-004 | troubleshoot | True | True | log-triage, local-corpus-search, fact-check |
| eval-trouble-005 | troubleshoot | True | True | log-triage, local-corpus-search, fact-check |
| eval-trouble-006 | troubleshoot | True | True | log-triage, local-corpus-search, fact-check |
| eval-trouble-007 | troubleshoot | True | True | log-triage, local-corpus-search, fact-check |
| eval-trouble-008 | troubleshoot | True | True | log-triage, local-corpus-search, fact-check |
