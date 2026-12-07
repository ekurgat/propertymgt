# Move-out charges and tenancy agreement — rulings and open items

Commits 351ac1c..HEAD on `feat/foundation` (migrations 0019, 0020). Suites: backend 537 passed + 1 skipped, frontend 231 passed.

## Rulings
- Settlement choice in End tenancy defaults to "Deduct from the deposit" whenever a deposit is held.
- Agreements can be uploaded, replaced and removed on ended tenancies too.
- The download name's extension always matches the real file type; Unicode direction controls are stripped from names.
- Import rollback is blocked once imported tenancies have move-out charges or an agreement.
- Upload/replace/remove of files: new file removed if the request fails; old file deleted only after commit.

## Open — owner decision
- Voiding a final invoice reverses its move-out charges, final water and deposit lines, and an ended tenancy cannot be billed again. The void window now warns about this. Re-billing after a void would need a "reopen" or "add charge to ended tenancy" feature.

## Later (minor)
- Orphan files if the server crashes between commit and file delete — a cleanup job.
- CSP sandbox header on agreement downloads (defence in depth).
- Tenant portal access to their own agreement (planned with the Documents release).
