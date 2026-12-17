#!/bin/zsh
# launchd entry for the evening album run. Lives in <data folder>/app/launchd (copied there by
# schedule.py install); every path is found from this file's own place, never from the plugin.
# Logs counts only; a macOS notification only on error.
APP="${0:A:h:h}"
DATA="${APP:h}"
export GROUP_DIGEST_DATA="$DATA"
LOG="$HOME/Library/Logs/brief-group-digest.log"
umask 077                      # the log and anything the job writes: this user only
/usr/bin/touch "$LOG" && /bin/chmod 600 "$LOG"
"$DATA/venv/bin/python" -I "$APP/scripts/auto.py" >> "$LOG" 2>&1
code=$?
if [ $code -ne 0 ]; then
  /usr/bin/osascript -e 'display notification "The evening photo run failed. See ~/Library/Logs/brief-group-digest.log" with title "group-digest"'
fi
exit $code
