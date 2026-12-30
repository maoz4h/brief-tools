#!/bin/zsh
# launchd entry for the evening WhatsApp read (optional, "Evening read" in the config): reads only the
# groups marked "evening: yes", at the set time with no random wait, with no browser window, keeping the
# Mac awake while it runs. When WhatsApp Web is too slow, wa_run.py itself waits (10, then 20 minutes) and tries
# again, so this stays one job and one notification. Same lock as the night read, so the two never overlap. A notification on error.
APP="${0:A:h:h}"
DATA="${APP:h}"
export GROUP_DIGEST_DATA="$DATA"
LOG="$HOME/Library/Logs/brief-group-digest.log"
umask 077
/usr/bin/touch "$LOG" && /bin/chmod 600 "$LOG"
/usr/bin/caffeinate -i "$DATA/venv/bin/python" -I "$APP/scripts/wa_run.py" run --evening >> "$LOG" 2>&1
code=$?
if [ $code -ne 0 ]; then
  /usr/bin/osascript -e 'display notification "The evening WhatsApp read did not finish. See ~/Library/Logs/brief-group-digest.log" with title "group-digest"'
fi
exit $code
