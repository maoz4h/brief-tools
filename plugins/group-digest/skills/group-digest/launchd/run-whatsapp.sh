#!/bin/zsh
# launchd entry for the night WhatsApp read: waits a random time inside the night window (hours, the
# first argument), keeping the Mac awake, then reads the listed groups once. Lives in
# <data folder>/app/launchd; paths come from this file's own place. A notification only on error.
APP="${0:A:h:h}"
DATA="${APP:h}"
export GROUP_DIGEST_DATA="$DATA"
LOG="$HOME/Library/Logs/brief-group-digest.log"
umask 077                      # the log and anything the job writes: this user only
/usr/bin/touch "$LOG" && /bin/chmod 600 "$LOG"
WINDOW="${1:-7}"
case "$WINDOW" in [0-7]) ;; *) WINDOW=7 ;; esac
delay=0
if [ "$WINDOW" -gt 0 ]; then delay=$(( (RANDOM * 32768 + RANDOM) % (WINDOW * 3600) )); fi
echo "$(date +%Y-%m-%dT%H:%M:%S) WA: waiting $((delay / 60)) minutes" >> "$LOG"
/usr/bin/caffeinate -i /bin/sleep "$delay"
/usr/bin/caffeinate -i "$DATA/venv/bin/python" -I "$APP/scripts/wa_run.py" >> "$LOG" 2>&1
code=$?
if [ $code -ne 0 ]; then
  /usr/bin/osascript -e 'display notification "The night WhatsApp read did not finish. See ~/Library/Logs/brief-group-digest.log" with title "group-digest"'
fi
exit $code
