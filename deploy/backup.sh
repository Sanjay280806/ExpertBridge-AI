#!/bin/sh
# Daily database backups for the production setup (slice 6.12).
# Each backup is a pg_dump custom-format file with a SHA-256 checksum beside it.
# Restore: see docs/deployment.md.
set -eu

umask 077
printf '%s:5432:%s:%s:%s\n' "$PGHOST" "$PGDATABASE" "$PGUSER" "$(cat "$PGPASSFILE_SOURCE")" > /tmp/pgpass
export PGPASSFILE=/tmp/pgpass

while true; do
  stamp=$(date -u +%Y%m%dT%H%M%SZ)
  file="/backups/expertbridge-$stamp.dump"
  if pg_dump -Fc -f "$file.part"; then
    mv "$file.part" "$file"
    sha256sum "$file" > "$file.sha256"
    echo "Backup written: $file"
  else
    rm -f "$file.part"
    echo "Backup failed at $stamp" >&2
  fi
  # Keep the newest backups only.
  find /backups -name 'expertbridge-*.dump*' -mtime "+$BACKUP_KEEP_DAYS" -delete
  sleep "$BACKUP_INTERVAL_SECONDS"
done
