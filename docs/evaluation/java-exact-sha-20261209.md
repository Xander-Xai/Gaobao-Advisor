# Java exact-SHA receipt — 2026-12-09

Exact-SHA engineering receipt for the remediation branch. It is
not a release, merge or deployment receipt.

- **Commit:** `a79095eb1a471c85ffe106732700764831c4091f`
- **Tree:** `baf7d3ea03eb9a706de36013c5a4b82e02154c3d`
- **Base audit SHA:** `8e96df45f70896e397cf96f25a4f30169ec4fec0`
- **Branch:** remediation branch (pre-merge) (not merged to `master`)
- **Recorded run timestamp:** `2026-12-09T16:11:32Z` (unit log; IT log same day)
- **MySQL:** **8.4.13**, container `gb-java-mysql`, `127.0.0.1:13306`, database `gaobao`

Commands recorded in the evidence logs (Maven container, offline mode):

```bash
docker run --rm \
  -v <repo-root>/java-services:/workspace \
  -v "$HOME/.m2":/root/.m2 -w /workspace \
  maven:3.9-eclipse-temurin-21 \
  mvn -o -B -ntp -pl catalog,gateway -am test

docker run --rm --network host \
  -v <repo-root>/java-services:/workspace \
  -v "$HOME/.m2":/root/.m2 -w /workspace \
  maven:3.9-eclipse-temurin-21 \
  mvn -o -B -ntp -pl catalog \
    -Dtest=AdmissionImportMySqlIT -Dsurefire.failIfNoSpecifiedTests=false test
```

## Results

| Suite | Result |
|---|---|
| Catalog unit | **85 passed**, 0 failures / 0 errors / 0 skipped |
| Gateway unit | **8 passed**, 0 failures / 0 errors / 0 skipped |
| `AdmissionImportMySqlIT` | **24 passed**, 0 failed / 0 skipped |

Both Maven runs ended `BUILD SUCCESS`.

Historical baseline (superseded, retained for provenance): `a3e261c` reported
80 JVM unit (Catalog 72 + Gateway 8) and 18 MySQL IT; `v3.3.0` (`7f0c0a2`)
reported 77 unit / 16 IT. The `a3e261c` figures are **not** current.

## Evidence

Archived raw logs:

- `<evidence-archive>/java-unit-exact-sha.log`
- `<evidence-archive>/java-it-exact-sha.log`

No push, merge, tag, release or deployment was performed for this receipt. The
numbers apply only to the exact commit/tree above.
