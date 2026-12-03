#!/bin/bash
# Invoke through bash explicitly (Windows checkouts do not need executable bits).
set -Eeuo pipefail
umask 077
export LC_ALL=C
root=/backups
valid_id() { [[ "$1" =~ ^[0-9]{8}T[0-9]{6}Z-[A-Za-z0-9]{6}$ ]]; }
verify() {
    local id="$1"
    valid_id "$id" || { echo "Invalid backup identifier" >&2; return 1; }
    local dir="$root/$id"
    [[ -d "$dir" && ! -L "$dir" && -f "$dir/database.dump" && ! -L "$dir/database.dump" && -f "$dir/SHA256SUMS" && ! -L "$dir/SHA256SUMS" ]] || return 1
    # Do not follow paths supplied by a checksum manifest.
    local hash name rest
    read -r hash name rest < "$dir/SHA256SUMS"
    [[ "$hash" =~ ^[0-9a-f]{64}$ && "$name" == "database.dump" && -z "$rest" ]] || return 1
    [[ "$(sha256sum "$dir/database.dump" | cut -d' ' -f1)" == "$hash" ]] || { echo "Checksum mismatch: $id" >&2; return 1; }
    pg_restore --list "$dir/database.dump" >/dev/null
}
backup_once() (
    : "${POSTGRES_DB:?}" "${POSTGRES_USER:?}" "${POSTGRES_PASSWORD:?}"
    local retention="${BACKUP_RETENTION_DAYS:-14}" stage id
    [[ "$retention" =~ ^[1-9][0-9]{0,2}$ ]] && ((retention <= 365)) || { echo "BACKUP_RETENTION_DAYS must be 1–365" >&2; exit 1; }
    mkdir -p "$root"
    chmod 700 "$root"
    exec 9>"$root/.lock"
    flock -x 9
    stage=$(mktemp -d "$root/.pending-XXXXXX")
    trap 'rm -rf -- "$stage"' EXIT
    id="$(date -u +%Y%m%dT%H%M%SZ)-${stage##*-}"
    export PGPASSWORD="$POSTGRES_PASSWORD" PGCONNECT_TIMEOUT=10
    pg_dump --host=db --username="$POSTGRES_USER" --dbname="$POSTGRES_DB" \
        --format=custom --compress=6 --no-owner --no-privileges --lock-wait-timeout=30s \
        --file="$stage/database.dump"
    pg_restore --list "$stage/database.dump" >/dev/null
    (cd "$stage"; sha256sum database.dump > SHA256SUMS; sha256sum --check SHA256SUMS)
    # Publish a complete backup atomically on the same filesystem.
    mv -T -- "$stage" "$root/$id"
    verify "$id"
    date -u +%s > "$root/.last-success.tmp"
    mv -f "$root/.last-success.tmp" "$root/.last-success"
    echo "Backup completed: $id"
    # Prune only recognized completed backups, never the backup just created.
    while IFS= read -r -d '' dir; do
        old="${dir##*/}"
        if valid_id "$old" && [[ "$old" != "$id" && ! -L "$dir" ]]; then
            rm -rf -- "$dir"
            echo "Expired backup removed: $old"
        fi
    done < <(find "$root" -mindepth 1 -maxdepth 1 -type d -mtime "+$retention" -print0)
)
list_backups() {
    for dir in "$root"/*; do
        id="${dir##*/}"
        if valid_id "$id" && [[ -d "$dir" && ! -L "$dir" ]]; then
            printf '%s\n' "$id"
        fi
    done
}
health() {
    local last now
    [[ -f "$root/.last-success" ]] || return 1
    read -r last < "$root/.last-success"
    [[ "$last" =~ ^[0-9]{1,12}$ ]] || return 1
    now=$(date -u +%s)
    ((now >= last && now - last < 93600))
}
restore_check() (
    # This action is available only in a network-disabled disposable container.
    [[ "${RESTORE_ISOLATED:-}" == "1" ]] || { echo "Use the restore-check service" >&2; exit 1; }
    [[ "$#" == 1 ]] || { echo "Supply a backup ID or latest" >&2; exit 1; }
    local id="$1" work
    if [[ "$id" == latest ]]; then id=$(list_backups | tail -n 1); fi
    verify "$id" || { echo "Missing or invalid backup" >&2; exit 1; }
    work=$(mktemp -d /tmp/immo-restore-XXXXXX)
    chown postgres:postgres "$work"
    chmod 700 "$work"
    trap 'runuser -u postgres -- pg_ctl -D "$work/data" -m fast -w stop >/dev/null 2>&1 || true; rm -rf -- "$work"' EXIT
    runuser -u postgres -- initdb -D "$work/data" --auth-local=trust --auth-host=reject >/dev/null
    runuser -u postgres -- pg_ctl -D "$work/data" -o "-h '' -k $work" -w start >/dev/null
    createdb -h "$work" -U postgres -T template0 immo_restore_check
    pg_restore --host="$work" --username=postgres --dbname=immo_restore_check \
        --exit-on-error --no-owner --no-privileges "$root/$id/database.dump"
    psql -h "$work" -U postgres -d immo_restore_check -v ON_ERROR_STOP=1 -At <<'SQL'
SELECT 'Django migrations: ' || count(*) FROM django_migrations;
SELECT 'Users: ' || count(*) FROM accounts_user;
SELECT 'Organizations: ' || count(*) FROM organizations_organization;
SELECT 'Property photos: ' || count(*) FROM properties_photo;
SELECT 'Client documents: ' || count(*) FROM clients_clientdocument;
SELECT 'Listing photos: ' || count(*) FROM marketplace_listingphoto;
SELECT 'Administrative documents: ' || count(*) FROM platformops_evidence;
SELECT 'Land documents: ' || count(*) FROM land_landdocument;
SELECT 'Maintenance documents: ' || count(*) FROM operations_evidence;
SQL
    echo "Isolated restore completed: $id"
)
case "${1:-}" in
    once) backup_once ;;
    loop)
        while true; do
            # A subprocess retains fail-fast behavior even when the parent retries.
            if bash /ops/backup.sh once; then sleep 86400; else echo "Backup failed; retry in five minutes" >&2; sleep 300; fi
        done ;;
    list) list_backups ;;
    verify) verify "${2:?Specify backup ID}"; echo "Backup integrity verified: $2" ;;
    health) health ;;
    restore-check) shift; restore_check "$@" ;;
    *) echo "Usage: once | loop | list | verify ID | health | restore-check ID" >&2; exit 2 ;;
esac
