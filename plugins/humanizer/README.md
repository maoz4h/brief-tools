# humanizer

A skill that writes or rewrites text so it doesn't read as AI-written. Claude uses it whenever it writes something real people will read (emails, posts, LinkedIn, captions, product and shop copy, customer messages, bot replies, release notes), and when you ask to "humanize", "make it sound like me" or "fix the tone" of a text. It works in English and Hebrew.

It removes the usual tells (words like "delve" and "seamless", "it's not just X, it's Y", lists of three, empty "-ing" tails, chatbot openers and closers, drama dashes) and checks the result for voice, rhythm, facts and fit before you see it. It never invents a detail to sound concrete.

## Install

    /plugin install humanizer@brief-tools

Nothing to set up. It reads and writes no files. To make every session use it, add one line to your global CLAUDE.md: "Use the humanizer skill for any text real people will read."

License: CC BY-SA 4.0. Built from Wikipedia's "Signs of AI writing" field guide, https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing
