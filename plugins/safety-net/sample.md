# Sample message (made-up persona Dana)

For the "build your day" page. Dana is Head of Product at Kestrel; everything here is invented.

- **When:** Tuesday 08:00, inside her Morning. The backup at 02:30 couldn't read her Documents folder, and her monthly portability drill came due on the 1st.
- **Message (the Safety net part of her Morning):**

  **Safety net**
  4. Last night's backup ran, but 12 files couldn't be read (permission denied): restic lost Full Disk Access after an update. Add it again in System Settings > Privacy & Security > Full Disk Access.
  5. Portability drill is due (about 15 minutes): walk your portability page now?

  Walk the portability page now, or later?
- **Buttons:** Walk it now · Later
- **How it talks to other parts:** the backup writes one status line on her Mac; the hq heartbeat reads it once a day and Morning shows it, and both stay silent when it's fine. The drill reads her portability page in her Brief and writes one dated line to its drill log there; any fix to the page happens only after her yes.
