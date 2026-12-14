#!/bin/sh
# Temporary local profile transaction. Run as the authenticated mobile user.
set -eu
PATH=/var/jb/usr/bin:/var/jb/usr/sbin:/var/jb/bin:/var/jb/sbin:/usr/bin:/usr/sbin:/bin:/sbin
export PATH
umask 077
CACHE='/var/mobile/Library/Carrier Bundles/Overlay/device+carrier+20815+D10+50.0.1.plist'
DIR=${0%/*}
LOCK=/var/mobile/Library/FreeWatchBackport.lock
OLD=823e303a84b3ea00d28aad0df6b288da88cd16072ec697f4dac4d8c8912c4f09
NEW=ad3299591083e170e8a154d8e53e72588dfaf6e7ade68b694b699890a5eb30ac
SERVICE=system/com.apple.CommCenter
LAUNCHCTL=/var/jb/usr/bin/launchctl
SUDO=/var/jb/usr/bin/sudo
armed=0
fresh=0
tmp=''
hash_file() { sha256sum "$1" | cut -d ' ' -f 1; }
get_pid() { "$LAUNCHCTL" print "$SERVICE" | sed -n 's/^[[:space:]]*pid = \([0-9][0-9]*\)$/\1/p' | head -n 1; }
owns_lock() { [ -d "$LOCK" ] && [ ! -L "$LOCK" ] && [ "$(cat "$LOCK/transaction" 2>/dev/null)" = "$DIR" ]; }
release_lock() {
    owns_lock || return 1
    if [ -d "$LOCK/restoring" ]; then rmdir "$LOCK/restoring" || return 1; fi
    rm -f "$LOCK/transaction" "$LOCK/pid" && rmdir "$LOCK"
}
replace_file() {
    src=$1 expected=$2
    tmp=$(mktemp "${CACHE%/*}/.freewatch-reload.XXXXXX") || return 1
    cp -p "$DIR/original.plist" "$tmp" || return 1
    cat "$src" > "$tmp" || return 1
    [ "$(hash_file "$tmp")" = "$expected" ] || return 1
    [ "$(stat -c '%a %U:%G' "$tmp")" = '644 mobile:mobile' ] || return 1
    mv -f "$tmp" "$CACHE" || return 1
    tmp=''
    [ "$(hash_file "$CACHE")" = "$expected" ]
}
wait_new_pid() {
    previous=$1 i=0
    while [ "$i" -lt 15 ]; do
        current=$(get_pid || true)
        if [ -n "$current" ] && [ "$current" != "$previous" ]; then
            printf 'CommCenter: PID %s -> %s\n' "$previous" "$current"
            return 0
        fi
        i=$((i+1))
        sleep 1
    done
    return 1
}
restore_disk() {
    [ -f "$CACHE" ] && [ ! -L "$CACHE" ] || return 1
    [ "$(hash_file "$DIR/original.plist")" = "$OLD" ] || return 1
    case "$(hash_file "$CACHE")" in
        "$NEW") replace_file "$DIR/original.plist" "$OLD" || return 1 ;;
        "$OLD") ;;
        *) printf 'Unexpected active cache; preserve recovery files.\n' >&2; return 1 ;;
    esac
    [ "$(hash_file "$CACHE")" = "$OLD" ]
}
restore_runtime() {
    previous=$(get_pid || true)
    [ -n "$previous" ] || return 1
    if [ "$fresh" = 1 ]; then
        printf 'Authenticate again for verified stock-runtime restoration.\n'
        "$SUDO" -v || return 1
    fi
    "$SUDO" -n "$LAUNCHCTL" kickstart -k "$SERVICE" || return 1
    wait_new_pid "$previous" || return 1
    [ "$(hash_file "$CACHE")" = "$OLD" ] || return 1
    printf 'Original profile and new CommCenter generation verified.\n'
}
finish() {
    status=$?
    trap - EXIT HUP INT TERM
    set +e
    if [ -n "$tmp" ]; then rm -f "$tmp"; fi
    if [ "$armed" = 1 ]; then
        if restore_disk; then
            printf 'Original profile on disk verified.\n'
            if restore_runtime && release_lock; then
                printf 'RESTORED\n'
            else
                printf 'Runtime restore unverified. Keep recovery directory.\n' >&2
                status=1
            fi
        else
            printf 'Disk restore unverified. Keep recovery directory.\n' >&2
            status=1
        fi
    else
        release_lock || status=1
    fi
    if [ -n "$tmp" ]; then rm -f "$tmp"; fi
    if owns_lock && [ -d "$LOCK/restoring" ]; then rmdir "$LOCK/restoring" || status=1; fi
    exit "$status"
}
[ "$(id -u)" = 501 ]
[ -t 0 ] || { printf 'Interactive SSH terminal required.\n' >&2; exit 1; }
printf '%s\n' "$DIR" | grep -Eq '^/var/mobile/Library/FreeWatchBackport\.[A-Za-z0-9]{6,32}$'
[ -d "$DIR" ] && [ ! -L "$DIR" ]
for f in "$CACHE" "$DIR/original.plist" "$DIR/candidate.plist"; do
    [ -f "$f" ] && [ ! -L "$f" ]
done
[ "$(stat -c '%a %U:%G' "$CACHE")" = '644 mobile:mobile' ]
[ "$(hash_file "$DIR/original.plist")" = "$OLD" ]
[ "$(hash_file "$DIR/candidate.plist")" = "$NEW" ]
case "${1:-}" in
apply)
    [ "$(hash_file "$CACHE")" = "$OLD" ]
    printf 'Authenticate using the phone administrator password.\n'
    "$SUDO" -v
    "$SUDO" -n -l "$LAUNCHCTL" kickstart -k "$SERVICE" >/dev/null
    old_pid=$(get_pid)
    [ -n "$old_pid" ]
    mkdir "$LOCK" || { printf 'Another transaction or recovery exists.\n' >&2; exit 1; }
    printf '%s\n' "$DIR" > "$LOCK/transaction"
    printf '%s\n' "$$" > "$LOCK/pid"
    trap finish EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM HUP
    armed=1
    replace_file "$DIR/candidate.plist" "$NEW"
    "$SUDO" -n "$LAUNCHCTL" kickstart -k "$SERVICE"
    wait_new_pid "$old_pid" || exit 1
    case "$(hash_file "$CACHE")" in
        "$NEW") printf 'Temporary profile loaded.\n' ;;
        "$OLD") printf 'System regenerated original immediately; stop.\n'; exit 2 ;;
        *) printf 'Unexpected cache after reload.\n'; exit 1 ;;
    esac
    printf 'Open Watch > Cellular. Complete the genuine Free login and activation.\n'
    printf 'Test standalone mobile data and a normal call; restore Wi-Fi/Bluetooth afterward.\n'
    printf 'Press Enter to restore the stock phone profile, even if activation failed.\n'
    IFS= read -r answer
    : "$answer"
    fresh=1
    ;;
restore)
    owns_lock || { printf 'No matching recovery lock.\n' >&2; exit 1; }
    previous_owner=$(cat "$LOCK/pid")
    case "$previous_owner" in ''|*[!0-9]*) exit 1 ;; esac
    if kill -0 "$previous_owner" 2>/dev/null; then
        printf 'Original transaction still running; finish it first.\n' >&2
        exit 1
    fi
    # Recovery never installs a Watch package or alters a cellular plan.
    mkdir "$LOCK/restoring" || { printf 'Recovery already in progress.\n' >&2; exit 1; }
    printf '%s\n' "$$" > "$LOCK/pid"
    fresh=1
    armed=1
    trap finish EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM HUP
    ;;
*) printf 'Use apply or restore.\n' >&2; exit 1 ;;
esac
