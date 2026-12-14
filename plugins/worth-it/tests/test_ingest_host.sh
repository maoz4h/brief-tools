#!/bin/bash
# Checks ingest.sh's host parsing: browser cookies are offered only to the big social sites.
# Run: bash tests/test_ingest_host.sh   (no network, no installs: it runs only the parsing lines)
cd "$(dirname "$0")/.." || exit 1
LINE="$(grep '^HOST=' skills/worth-it/ingest.sh)"
FN="$(sed -n '/^social_host() {/,/^}/p' skills/worth-it/ingest.sh)"
fail=0
check() { URL="$1"; eval "$LINE"; eval "$FN"; if social_host; then got=yes; else got=no; fi
  [ "$got" = "$2" ] || { echo "FAIL: $1 -> $got, want $2"; fail=1; }; }
check "https://www.instagram.com/reel/abc/" yes
check "https://youtu.be/abc?t=3" yes
check "https://evil.example#@instagram.com" no       # security review 2026-12-14: was read as instagram.com
check "https://evil.example/?x=@instagram.com" no
check "https://user@instagram.com.evil.example/x" no
check "https://dana@x.com/status/1" yes
[ $fail = 0 ] && echo "OK: host parsing"; exit $fail
