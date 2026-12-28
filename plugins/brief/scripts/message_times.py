#!/usr/bin/env python3
"""The switch of the option "Message times" (off by default): a small time under each message of a chat.

It is one empty file, ~/.local/state/brief/message-times. hooks/message-times.tsx shows the times only while it exists.

  message_times.py on        make the file: times show in every session started after that
  message_times.py off       delete it: no times in every session started after that
  message_times.py status    prints "on" or "off"
"""
import os
import sys


def switch():
    return os.path.join(os.path.expanduser("~"), ".local", "state", "brief", "message-times")


def main(argv):
    cmd = argv[1] if len(argv) == 2 else ""
    file = switch()
    if cmd not in ("on", "off", "status"):
        print(__doc__)
        return 2
    if os.path.lexists(file) and (os.path.islink(file) or not os.path.isfile(file)):
        print(f"PROBLEM: {file} is not a plain file; nothing changed")
        return 2
    if cmd == "on":
        os.makedirs(os.path.dirname(file), exist_ok=True)
        with open(file, "a", encoding="utf-8"):
            pass
    elif cmd == "off" and os.path.exists(file):
        os.remove(file)
    print("message times: " + ("on" if os.path.exists(file) else "off") if cmd != "status"
          else ("on" if os.path.exists(file) else "off"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
