#!/usr/bin/env bash
# SoleGrip demo - seeds a throwaway store and walks every command once.
# Nothing here touches your real ~/.solegrip records.
set -u
cd "$(dirname "$0")"

PY="${PYTHON:-python3}"
export SOLEGRIP_HOME="$(mktemp -d "${TMPDIR:-/tmp}/solegrip-demo.XXXXXX")"
export NO_COLOR=1
unset SOLEGRIP_PASSCODE

cleanup() { rm -rf "$SOLEGRIP_HOME"; }
trap cleanup EXIT

# due_date <offset in days from today> -> ISO date
due_date() {
    "$PY" -c 'import datetime, sys; print((datetime.date.today() + datetime.timedelta(days=int(sys.argv[1]))).isoformat())' "$1"
}

# say "<command line to show>" <real argv...>
say() {
    printf '\n$ solegrip.py %s\n' "$1"
    shift
    "$PY" solegrip.py "$@" || printf '[exit %d]\n' "$?"
    return 0
}

DUE3="$(due_date 3)"
DUE8="$(due_date 8)"
DUE1="$(due_date 1)"
DUE0="$(due_date 0)"
OVERNIGHT="$(due_date -2)"

printf 'SoleGrip demo - working against a throwaway store: %s\n' "$SOLEGRIP_HOME"

say "--version" --version
say "jobs list" jobs list

say "jobs add --shoe \"Derby\" --due $DUE3" jobs add --shoe "Derby" --due "$DUE3"

say "jobs add --customer \"Ana Ruiz\" --shoe \"Red Wing 875\" --due $DUE3" \
    jobs add --customer "Ana Ruiz" --shoe "Red Wing 875" --due "$DUE3"
say "jobs add --customer \"Ben Okafor\" --shoe \"Church's Chetwynd\" --due $DUE8" \
    jobs add --customer "Ben Okafor" --shoe "Church's Chetwynd" --due "$DUE8"
say "jobs add --customer \"Marta Silva\" --shoe \"Loake Aldwych\" --due $DUE1" \
    jobs add --customer "Marta Silva" --shoe "Loake Aldwych" --due "$DUE1"
say "jobs add --customer \"Yusuf Demir\" --shoe \"Tricker's Bourton\" --due $OVERNIGHT" \
    jobs add --customer "Yusuf Demir" --shoe "Tricker's Bourton" --due "$OVERNIGHT"

say "jobs list" jobs list

say "jobs status --id 2 --set in-progress" jobs status --id 2 --set in-progress
say "jobs status --id 3 --set done" jobs status --id 3 --set done
say "jobs status --id 3 --set picked-up" jobs status --id 3 --set picked-up
say "jobs status --id 4 --set in-progress" jobs status --id 4 --set in-progress
say "jobs status --id 99 --set done" jobs status --id 99 --set done
say "jobs status --id 1 --set shipped" jobs status --id 1 --set shipped

say "jobs list" jobs list

say "sizes list" sizes list

say "sizes add --id LAST-A --system UK --size 9 --width E" \
    sizes add --id LAST-A --system UK --size 9 --width E
say "sizes add --id LAST-B --system US --size 10.5 --width D" \
    sizes add --id LAST-B --system US --size 10.5 --width D
say "sizes add --id LAST-C --system EU --size 42 --width F" \
    sizes add --id LAST-C --system EU --size 42 --width F
say "sizes add --id LAST-A --system UK --size 9.5 --width E" \
    sizes add --id LAST-A --system UK --size 9.5 --width E
say "sizes add --id LAST-B --system US --size 11 --width D --update" \
    sizes add --id LAST-B --system US --size 11 --width D --update
say "sizes add --id NOPE --system UK --size 9 --width E --update" \
    sizes add --id NOPE --system UK --size 9 --width E --update

say "sizes list" sizes list

say "gauges list" gauges list

say "gauges log --hide H7 --thick 1.4" gauges log --hide H7 --thick 1.4
say "gauges log --hide H8 --thick 2.0 --date $DUE0" gauges log --hide H8 --thick 2.0 --date "$DUE0"
say "gauges log --hide H9 --thick 0.8" gauges log --hide H9 --thick 0.8
say "gauges log --hide H7 --thick 12.5" gauges log --hide H7 --thick 12.5

say "gauges list" gauges list

say "gauges delete --id 2" gauges delete --id 2

say "gauges list" gauges list

say "lock status" lock status
say "lock set --passcode 4321" lock set --passcode 4321
say "lock status" lock status

say "jobs add --customer \"Nadia Haddad\" --shoe \"Grenson Fred\" --due $DUE3" \
    jobs add --customer "Nadia Haddad" --shoe "Grenson Fred" --due "$DUE3"
say "jobs add --customer \"Nadia Haddad\" --shoe \"Grenson Fred\" --due $DUE3 --passcode 0000" \
    jobs add --customer "Nadia Haddad" --shoe "Grenson Fred" --due "$DUE3" --passcode 0000

printf '\n$ SOLEGRIP_PASSCODE=4321 solegrip.py jobs add --customer "Nadia Haddad" --shoe "Grenson Fred" --due %s\n' "$DUE3"
SOLEGRIP_PASSCODE=4321 "$PY" solegrip.py jobs add --customer "Nadia Haddad" --shoe "Grenson Fred" --due "$DUE3" \
    || printf '[exit %d]\n' "$?"

say "jobs list" jobs list
say "lock status" lock status

printf '\nDemo finished - requests that failed on purpose exited 2 and wrote nothing.\n'
