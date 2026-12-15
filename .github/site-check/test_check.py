import unittest

from check import load_cards, problems

MP = {"plugins": [{"name": "brief"}, {"name": "a"}, {"name": "b"}]}
OK = {"en": ["T", "line"], "he": ["כ", "שורה"]}


class SiteCheck(unittest.TestCase):
    def test_all_cards_present_is_clean(self):
        cards = [dict(plugin="a", **OK), dict(plugin="b", **OK), dict(plugin="", coming=True, **OK)]
        self.assertEqual(problems(MP, cards), [])

    def test_new_plugin_without_card_fails(self):
        self.assertTrue(any("no card for plugin 'b'" in p for p in problems(MP, [dict(plugin="a", **OK)])))

    def test_card_for_unknown_plugin_fails(self):
        cards = [dict(plugin="a", **OK), dict(plugin="b", **OK), dict(plugin="zzz", **OK)]
        self.assertTrue(any("zzz" in p for p in problems(MP, cards)))

    def test_missing_hebrew_fails(self):
        cards = [dict(plugin="a", en=["T", "l"]), dict(plugin="b", **OK)]
        self.assertTrue(any("'he'" in p for p in problems(MP, cards)))

    def test_coming_without_flag_fails(self):
        cards = [dict(plugin="a", **OK), dict(plugin="b", **OK), dict(plugin="", **OK)]
        self.assertTrue(any("coming" in p for p in problems(MP, cards)))

    def test_load_cards_reads_js(self):
        self.assertEqual(load_cards('// x\nwindow.TOOLS = [{"plugin": "a"}];\n'), [{"plugin": "a"}])


if __name__ == "__main__":
    unittest.main()
