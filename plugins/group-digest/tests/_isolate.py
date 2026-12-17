"""Imported first by every test: a fake home folder and data folder, so no test reads or writes the real ones
(the person's faces, config, WhatsApp link or log). Removed when the tests end."""
import atexit
import os
import shutil
import tempfile

_real = os.path.expanduser("~")
# the WhatsApp page tests drive a real Chromium from the real cache
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", os.path.join(_real, "Library", "Caches", "ms-playwright"))
FAKE_HOME = os.path.realpath(tempfile.mkdtemp(prefix="gd-test-home-"))
os.environ["HOME"] = FAKE_HOME
os.environ["GROUP_DIGEST_DATA"] = os.path.join(FAKE_HOME, ".local", "share", "brief-group-digest")
atexit.register(shutil.rmtree, FAKE_HOME, True)
