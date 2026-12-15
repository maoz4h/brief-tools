"""Every rule humanizer had before it moved here keeps a test, so a later edit that drops one fails here
(design: "No tool may work worse", 2026-12-14). Each entry: the rule, and phrases SKILL.md must still contain.
Run: python3 -m unittest discover tests"""
import os, re, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(HERE)
SKILL_PATH = os.path.join(PLUGIN, "skills", "humanizer", "SKILL.md")
SKILL = open(SKILL_PATH, encoding="utf-8").read()
INBOX_ZERO_COPY = os.path.join(os.path.dirname(PLUGIN), "inbox-zero", "humanizer.md")

RULES = {
    "skill name and when to use it": ["name: humanizer", "emails, posts, LinkedIn", "bot replies", "\"humanize\""],
    "English and Hebrew alike": ["English and Hebrew alike"],
    "fix every hit, no synonym swaps": ["fix every hit", "Don't swap a banned word for its synonym"],
    "return only the final text": ["Return only the final text"],
    "keep the user's facts, meaning, own phrases": ["Keep the user's facts, meaning and length", "keep their own phrases"],
    "AI vocabulary list": ["**AI vocabulary.**", "delve", "tapestry", "Newer tells too", "a cluster is the giveaway"],
    "puffing up importance": ["**Puffing up importance.**", "Say what the thing does"],
    "plain is/has": ["**Avoiding plain \"is/has\".**", "Use is and has"],
    "empty -ing tails": ["**Empty -ing tails.**"],
    "negative parallelisms": ["**Negative parallelisms.**", "It's not just X, it's Y"],
    "rule of three": ["**Rule of three.**"],
    "vague attribution": ["**Vague attribution.**", "Name the source or drop the claim"],
    "formula endings": ["**Formula endings.**", "End on the last real point"],
    "marketing gloss": ["**Marketing gloss.**", "Replace with a fact"],
    "chatbot voice": ["**Chatbot voice.**", "Never in text meant for others"],
    "hedges and disclaimers": ["**Hedges and disclaimers.**"],
    "punctuation and rhythm, don't overcorrect": ["**Punctuation and rhythm.**", "don't overcorrect", "Vary sentence length"],
    "self-check: voice, patterns, facts, fit": ["**Voice:**", "**Patterns:**", "**Facts:**", "**Fit:**", "don't mention the check"],
    "never invent a detail": ["never invent a detail to sound concrete"],
    "Wikipedia source line (CC BY-SA)": ["Source: Wikipedia, \"Wikipedia:Signs of AI writing\" (CC BY-SA)",
                                         "https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing"],
}


class Rules(unittest.TestCase):
    def test_every_rule_is_still_there(self):
        for rule, phrases in RULES.items():
            for p in phrases:
                with self.subTest(rule=rule, phrase=p):
                    self.assertIn(p, SKILL)

    def test_frontmatter_description_is_one_line(self):
        m = re.match(r"---\nname: humanizer\ndescription: (.+)\n---\n", SKILL)
        self.assertIsNotNone(m, "SKILL.md must start with name and a one-line description")

    def test_inbox_zero_copy_matches(self):
        # inbox-zero pins a copy for its cloud runs; it must not drift from the skill.
        if not os.path.exists(INBOX_ZERO_COPY):
            self.skipTest("inbox-zero not in this checkout")
        self.assertEqual(open(INBOX_ZERO_COPY, encoding="utf-8").read(), SKILL)


if __name__ == "__main__":
    unittest.main()
