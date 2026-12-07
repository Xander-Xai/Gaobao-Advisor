# MySQL Backup and Restore

`docker-compose.industrial.yml` uses an externally managed MySQL database.
`scripts/backup_db.sh` is a legacy SQLite demo helper and is **not** a backup
for the industrial database. Use `scripts.mysql_backup` with an explicitly
configured MySQL `DATABASE_URL`.

## Create a backup

Install the MySQL command-line client (`mysqldump` and `mysql`) on the operator
host. Choose a private backup directory on encrypted storage with enough space.
The command streams the dump directly through gzip, verifies the gzip stream,
writes a SHA-256 sidecar, and publishes each file with an atomic rename and
mode `0600`.
It never writes the uncompressed SQL dump to disk.

```bash
umask 077
export DATABASE_URL="mysql+pymysql://<user>:<password>@<host>:3306/<database>?charset=utf8mb4"
python -m scripts.mysql_backup backup --directory /secure/backups/gaobao --keep-days 14
unset DATABASE_URL
```

The password is read from the process environment and passed to the native
client through `MYSQL_PWD`; it is not printed or placed in command-line
arguments. Protect the host environment and backup storage as sensitive data.
For managed databases requiring TLS/client certificates, configure the local
MySQL client according to the provider's documented TLS policy before backup.

## Verify and restore

The restore command checks the gzip stream and SHA-256 sidecar before opening
the target database. It requires an exact database-name confirmation and
refuses non-test names unless an operator explicitly supplies
`--allow-non-test-database`.

```bash
export DATABASE_URL="mysql+pymysql://<user>:<password>@<host>:3306/gaobao_restore_test?charset=utf8mb4"
python -m scripts.mysql_backup restore \
  /secure/backups/gaobao/gaobao_mysql_<timestamp>.sql.gz \
  --confirm-database gaobao_restore_test
unset DATABASE_URL
```

Restore is a destructive operation for the named database and MySQL may have
applied earlier statements if a later SQL statement fails. Always use a newly
created isolated database for drills; validate required tables and representative
row counts after restore. Production restore requires an explicit
`--allow-non-test-database` override and a separately approved incident/runbook
procedure.

## Evidence and limitations

CI runs a MySQL 8.4 smoke that writes a sentinel row, creates a compressed
backup, verifies its checksum, restores it into `gaobao_restore_test`, and reads
the sentinel back. This proves the script path against the CI MySQL service; it
does not prove the managed production provider's credentials, TLS, retention,
encryption-at-rest, off-site durability, RPO/RTO, or disaster-recovery process.

`scripts/mysql_backup.py` prunes old matching backups in the selected directory
after a successful new backup. Retain an independent encrypted/off-site copy if
the required recovery point cannot be met by that local retention policy.
