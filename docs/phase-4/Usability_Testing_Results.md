# Phase 4: recorded usability sessions and follow-up
20 December 2026; three real participants (P1–P3); observer recorded consent. Each tested the same synthetic qualification case in an isolated reviewer UI/API session, with local AI services.

| Participant | Independent (observer) | Assisted (observer) | Not completed (observer) | Ease (1–5) | Session seconds | Persisted decision |
|---|---:|---:|---:|---:|---:|---|
| P1 | 6 | 0 | 0 | 1 | 266.3 | rejected |
| P2 | 4 | 2 | 0 | 1 | 146.4 | approved |
| P3 | 2 | 4 | 0 | 1 | 66.0 | approved |

Observer recorded 12/18 independent and 6/18 assisted task attempts. All 3 gave a reason and saved a real manual decision. All three explicitly were unsure who makes the final decision; 0/3 demonstrated understanding in feedback. Thus task 4's observer ratings do not establish comprehension. No participant session log shows a download API request: downloading/inspection was not independently confirmed. All show sign-in, queue, document list, AI endpoint HTTP 200, decision and logout; HTTP 200 does not establish AI semantic success. Average ease 1/5; mean elapsed session 159.6 seconds (includes browser launch and observer stopping time; not task timing).

P1: signing in worked well; confusing; requested clearer instructions. P2: AI review worked well; difficult; no suggestion. P3: saving the decision worked well; confusing; no suggestion. All reported uncertainty about decision ownership. Preserve original participant JSON files unchanged in evidence/usability.

## Improvements applied to the supplied source
Reviewer page now explains the human reviewer owns the final decision before AI review; step-by-step queue instructions and a visible final-decision heading/reason guidance; AI result explicitly called a recommendation; improved layout, focus visibility and empty-queue/download messages. No API, model, verification policy or database change. Added browser assertions for guidance and advisory labeling. Local revised-source backend regression: 71 passed, one deprecation warning; Ruff and JS parse passed. Revised browser test could not launch in the preparation environment because the Chromium binary was unavailable; must run on Mac/CI. No post-change human retest has been conducted, so improvement in usability scores is not established.

## Related evidence
Expanded live comparison: 15 PDFs x 3 configurations (45 successful attempts), v3 status accuracy 15/15 with 46/51 fields exact; see evaluation_extended.json and report. Prior GitHub run CI #21 (commit 61afc06) passed before the usability UI changes. Run CI for the follow-up commit separately.
