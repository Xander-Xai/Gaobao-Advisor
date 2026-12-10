## Summary

What changed and why?

## Scope and evidence

- Related issue (if any):
- Relevant source/test files:
- Data provenance or redistribution impact:

## Verification

- [ ] `ruff check . && ruff format --check .` (or docs-only: not applicable)
- [ ] Python tests (or docs-only: not applicable)
- [ ] Frontend tests/build (or docs-only: not applicable)
- [ ] No-key Docker smoke (or docs-only: not applicable)
- [ ] Docs changes checked: links/anchors, commands, Mermaid and referenced files (or docs-only: applicable)
- [ ] No new secrets, real user data, persona corpus or unauthorized material
- [ ] Default `SYNTHETIC_DEMO` data and RAG boundaries preserved (RAG defaults on against the original synthetic corpus; fail-closed on missing/corrupt corpus)

## Reviewer notes

State any known limitations or unrun checks truthfully. Do not claim production readiness.

## Public repository boundary

- [ ] Every changed/generated artifact is classified as `PUBLIC_ENGINEERING` and has documented publication/redistribution rights.
- [ ] No `PRIVATE_CAREER`, `RESTRICTED_CONFIDENTIAL`, or unresolved `MIXED` content is included.
- [ ] The complete diff, PR metadata, generated artifacts/logs, and applicable boundary/secret/license checks have been reviewed.
- [ ] Any pre-existing historical exposure is identified separately; no history rewrite, force-push, tag/PR deletion, or cache-purge request is included without separate Owner authorization.
