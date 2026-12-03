# G8.4 local ten-company release

Published and activated **v0006** in the local dataset catalog on **3 December 2026**. The release adds Flowserve, Hubbell, Ingersoll Rand, and Xylem to the original six companies. It retains the **19 November 2026** New York filing cutoff and Treasury window, as well as all eight previously reviewed debt notes. The hosted rollout is documented in the public release record. [Peer evidence and accounting review](peer_expansion_qualification.md) · [Live demo release](peer_public_release.md) · [Private hosted rehearsal](peer_hosted_rehearsal.md)

| Coverage | v0005 | v0006 |
| --- | ---: | ---: |
| Companies | 6 | 10 |
| SEC filings | 160 | 268 |
| Qualified statement observations | 1,133 | 2,192 |
| Treasury yields | 5,166 | 5,166 |
| Reviewed debt notes | 8 | 8 |

The new issuers are available in Overview, Company Explorer, Peer Comparison, and Filing History. Their flow calculations follow the filing's reporting basis. Flowserve's 21 quarterly cash observations remain unqualified, so its quarterly cash ratios stay blank. Borrowing-only metrics, maturities, and revolver availability for the four new issuers require separate qualification. The archived versions retain their original membership. [Company Explorer](company_explorer.md)

## Release evidence

- The original candidate's files were checked against their SHA-256 receipts. The local review recorded a decision and accounting notes for each issuer. The published archive stores that review, all candidate receipts, the exact fact evidence, and the same verified database backup.
- Release verification passed **48 pipeline tests, 44 API tests, and 20 browser tests**. Checks covered filing-date boundaries, source links, CSV export, archive membership, and the treatment of unqualified cash. The Next.js production build and TypeScript checks passed.
- The rollback rehearsal activated v0005, returned six companies, and retained v0006 for historical replay. Reactivating v0006 returned ten. Repeating publication returned `already_active`. While rolled back, coverage monitoring still selected the ten issuers in the newest reviewed release.
- The working catalog was promoted to the same snapshot tested in rehearsal. A recovery copy with all six publication versions is stored under `.local/g84.nosync/backup-v0006/` within the checkout. A fresh restore from that copy passed the peer and statement-conflict checks.

## Local publication and recovery

Use the prepared candidate and its completed review. Run from the checkout with the local PostgreSQL service described in the Explorer setup guide. Each publish prepares the read-only application copy before switching the catalog pointer.

```sh
python3 -B -m pipelines.release_peer_candidate .local/g83.nosync/candidate \
  --decision .local/g84.nosync/release-review.json
python3 -B -m pipelines.publish_dataset status
python3 -B -m pipelines.refresh_dataset activate --version v0005
python3 -B -m pipelines.refresh_dataset activate --version v0006
```

[Candidate preparation](peer_candidate_workflow.md) · [Local recovery instructions](refresh_and_recovery.md#backup-restore-and-rollback)
