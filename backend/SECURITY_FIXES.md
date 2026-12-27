# Backend security review

| Severity | File | Issue | Fix | Test |
|---|---|---|---|---|
| Medium | backend/security_headers.py | Headers absent from main | Reused existing middleware, report-only CSP | test_security_headers.py |
| High | backend/app.py:38 | Declared length alone misses streamed bodies | Count actual bytes and reject invalid lengths | test_security_boundaries.py |
| Medium | backend/limits.py | Rotating visitor keys bypass per-visitor limits and can erase counters | Preserve active counters and add global quotas | test_security_boundaries.py |
| Medium | backend/runs.py | Failed or excessive workers can strand cases or exhaust resources | Terminal errors, retry and active worker cap | test_security_boundaries.py |
| Medium | backend/app.py decision endpoint | Status could be published before actions finish | Reserve decision under lock and publish after execution | Existing decision tests |
| High | backend/app.py decision endpoint | Typed names do not authenticate approvers | Pending identity and authorization design with frontend owner | Pending |
| Medium | backend/app.py case and sandbox endpoints | No authenticated session ownership | Pending identity design and coordinated frontend changes | Pending |
| Medium | backend/agent.py | Valid references and exact quotes do not establish semantic correctness | Keep rule verdict independent; further claim validation and adversarial review needed | Existing quote tests, further tests pending |

No credential values are recorded. CSP remains report-only until live browser console verification. SQLite queries in the earlier audit were parameterized. World and contract findings remain with their respective owners.
