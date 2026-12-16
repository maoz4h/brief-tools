#!/bin/sh
# Sends one line to the person's own Telegram bot, only if they set it up themselves.
# Usage: notify.sh [--silent] "text"
# The bot token and chat id come from the environment (BRIEF_HQ_TELEGRAM_TOKEN, BRIEF_HQ_TELEGRAM_CHAT) or, on a
# Mac, from the person's login keychain (items brief-hq-telegram-token and brief-hq-telegram-chat). Never from a
# file in a repo, never from a command argument. They are never printed.
# Prints: sent | failed: <reason> | no-token (then the chat message is enough). Exit 0 for sent and no-token.
SILENT=false
[ "$1" = "--silent" ] && { SILENT=true; shift; }
[ -z "$1" ] && { echo "usage: notify.sh [--silent] \"text\""; exit 2; }

if [ -z "$BRIEF_HQ_TELEGRAM_TOKEN" ] && command -v security >/dev/null 2>&1; then
  BRIEF_HQ_TELEGRAM_TOKEN=$(security find-generic-password -s brief-hq-telegram-token -w 2>/dev/null)
fi
if [ -z "$BRIEF_HQ_TELEGRAM_CHAT" ] && command -v security >/dev/null 2>&1; then
  BRIEF_HQ_TELEGRAM_CHAT=$(security find-generic-password -s brief-hq-telegram-chat -w 2>/dev/null)
fi
if [ -z "$BRIEF_HQ_TELEGRAM_TOKEN" ] || [ -z "$BRIEF_HQ_TELEGRAM_CHAT" ]; then
  echo "no-token"
  exit 0
fi

# Token, chat id and text go to Python through the environment, so none of them shows in the process list.
BRIEF_HQ_TELEGRAM_TOKEN="$BRIEF_HQ_TELEGRAM_TOKEN" BRIEF_HQ_TELEGRAM_CHAT="$BRIEF_HQ_TELEGRAM_CHAT" \
BRIEF_HQ_TEXT="$1" BRIEF_HQ_SILENT="$SILENT" exec python3 -I -c '
import json, os, urllib.request, urllib.error
token = os.environ["BRIEF_HQ_TELEGRAM_TOKEN"].strip()
body = json.dumps({"chat_id": os.environ["BRIEF_HQ_TELEGRAM_CHAT"].strip(),
                   "text": os.environ["BRIEF_HQ_TEXT"][:4000],
                   "disable_notification": os.environ["BRIEF_HQ_SILENT"] == "true"}).encode()
req = urllib.request.Request("https://api.telegram.org/bot%s/sendMessage" % token, data=body,
                             headers={"content-type": "application/json"})
try:
    with urllib.request.urlopen(req, timeout=20) as r:
        ok = json.load(r).get("ok")
    print("sent" if ok else "failed: telegram said no")
    raise SystemExit(0 if ok else 1)
except urllib.error.HTTPError as e:
    print("failed: HTTP %d" % e.code)   # never the URL: it holds the token
except (urllib.error.URLError, OSError, ValueError) as e:
    print("failed: %s" % type(e).__name__)
raise SystemExit(1)
'
