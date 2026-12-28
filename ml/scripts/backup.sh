#!/bin/sh
# Used by the service "backup" of docker-compose.yml:  backup.sh daily | once | restore <file>
set -eu
once() {
  f=/backups/aastha-$(date -u +%Y%m%d-%H%M%S).dump
  pg_dump -Fc -f "$f.part"
  pg_restore -l "$f.part" > /dev/null   # can it be read again?
  mv "$f.part" "$f"
  echo "saved $f"
  ls -1 /backups/aastha-*.dump | sort -r | tail -n +15 | xargs -r rm --
}
case "$1" in
  daily) while true; do once || echo "BACKUP FAILED" >&2; sleep 86400; done ;;
  once) once ;;
  restore) pg_restore --clean --if-exists --single-transaction -d "$PGDATABASE" "$2" && echo "restored $2" ;;
esac
