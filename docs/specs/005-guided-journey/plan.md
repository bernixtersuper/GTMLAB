# 005 Plan

| Task | Refs | Done when |
| --- | --- | --- |
| T-01 journey derivation and `GET /journey` | FR-02 | `test_005_journey.py` derivation tests green |
| T-02 override table, endpoints, audit | FR-05 | override tests green, 403 and isolation covered |
| T-03 hub, header trim, locked guard | FR-01, FR-02, FR-03, FR-06 | hub renders at 375 and 1440 px, tsc/lint/build green |
| T-04 onboarding | FR-04 | shows once per team, re-opens from hub |
| T-05 staff override UI | FR-05 | organizer unlocks from the team sheet |

Order: T-01, T-02, then T-03 to T-05. One PR for #103.
