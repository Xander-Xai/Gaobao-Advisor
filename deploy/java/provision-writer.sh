#!/bin/sh
# Repeatable least-privilege MySQL grants for the Java Catalog writer
# (existing volumes too). Passwords are generated locally and must not appear
# in SQL logs or CLI args. The writer account is deliberately NOT root and has
# no DELETE or DDL privileges.
set -eu

: "${MYSQL_ROOT_PASSWORD:?missing MYSQL_ROOT_PASSWORD}"
: "${CATALOG_WRITE_PASSWORD:?missing CATALOG_WRITE_PASSWORD}"
: "${MYSQL_DATABASE:?missing MYSQL_DATABASE}"

case "$MYSQL_DATABASE" in
  ""|*[!a-zA-Z0-9_]*)
    echo "MYSQL_DATABASE must be a simple SQL identifier" >&2; exit 2 ;;
esac
case "$CATALOG_WRITE_PASSWORD" in
  ""|*[!a-f0-9]*)
    echo "CATALOG_WRITE_PASSWORD must be generated lowercase hex" >&2; exit 2 ;;
esac
if [ "${#CATALOG_WRITE_PASSWORD}" -lt 48 ]; then
  echo "CATALOG_WRITE_PASSWORD too short" >&2
  exit 2
fi

export MYSQL_PWD="$MYSQL_ROOT_PASSWORD"
# Read-only reference data plus DML on the admissions import domain only.
# No DELETE, no DDL, and nothing from Python-private tables (conversations,
# messages, memory, research journals, admin sessions, sandbox, etc.).
mysql --protocol=tcp -hmysql -uroot --batch <<SQL
CREATE USER IF NOT EXISTS 'gaobao_writer'@'%' IDENTIFIED BY '$CATALOG_WRITE_PASSWORD';
ALTER USER 'gaobao_writer'@'%' IDENTIFIED BY '$CATALOG_WRITE_PASSWORD';
REVOKE IF EXISTS ALL PRIVILEGES, GRANT OPTION FROM 'gaobao_writer'@'%';
GRANT SELECT ON $MYSQL_DATABASE.schools TO 'gaobao_writer'@'%';
GRANT SELECT ON $MYSQL_DATABASE.majors TO 'gaobao_writer'@'%';
GRANT SELECT ON $MYSQL_DATABASE.dataset_snapshots TO 'gaobao_writer'@'%';
GRANT SELECT, INSERT, UPDATE ON $MYSQL_DATABASE.admission_scores TO 'gaobao_writer'@'%';
GRANT SELECT, INSERT, UPDATE ON $MYSQL_DATABASE.admission_import_batches TO 'gaobao_writer'@'%';
GRANT SELECT, INSERT, UPDATE ON $MYSQL_DATABASE.admission_import_records TO 'gaobao_writer'@'%';
GRANT SELECT, INSERT, UPDATE ON $MYSQL_DATABASE.admission_import_requests TO 'gaobao_writer'@'%';
GRANT SELECT, INSERT, UPDATE ON $MYSQL_DATABASE.admission_publish_log TO 'gaobao_writer'@'%';
GRANT SELECT, INSERT, UPDATE ON $MYSQL_DATABASE.operation_audit_logs TO 'gaobao_writer'@'%';
SQL
unset MYSQL_PWD
echo "Java Catalog writer least-privilege grants installed (SELECT reference tables, DML only on import domain)"
