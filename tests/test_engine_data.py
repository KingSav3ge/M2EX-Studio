"""The readers against the engine repository's own campaign files.

These run only when TWIT_ENGINE_SOURCE names a checkout of the engine
source (private; nothing from it is kept in this repository). They are the
check that the formats here match what the engines ship: Medieval II's
imperial campaign, Rome's, Barbarian Invasion and Alexander.
"""
import os
from pathlib import Path
import unittest

from twit import check
from twit.edit import strat as es
from twit.edit.strat import StratFile
from twit.formats.strat import parse_strat
from twit.formats.text import TextDoc
from twit.games import get_game
from twit.mod import Mod

SOURCE = os.environ.get("TWIT_ENGINE_SOURCE")
#: folder holding data, game, campaign, (factions, settlements, characters)
CAMPAIGNS = (
    ("data_m2tw", "m2ex", "imperial_campaign", (22, 111, 216)),
    ("data_rtw", "rex", "imperial_campaign", (21, 96, 177)),
    ("data_rtw/bi", "rex", "barbarian_invasion", (21, 72, 167)),
    ("data_rtw/alexander", "rex", "Alexander", (6, 32, 57)),
)


@unittest.skipUnless(SOURCE and Path(SOURCE, "data_rtw").is_dir(),
                     "set TWIT_ENGINE_SOURCE to a checkout of the engine source")
class EngineCampaigns(unittest.TestCase):
    def test_every_campaign_reads_clean_and_round_trips(self):
        for folder, game, campaign, counts in CAMPAIGNS:
            with self.subTest(campaign=f"{folder}:{campaign}"):
                mod = Mod(Path(SOURCE) / folder)
                path = mod.campaign_file(campaign, "descr_strat.txt")
                raw = path.read_bytes()
                doc = TextDoc.decode(raw)
                self.assertEqual(doc.encode(), raw)
                sf = StratFile(doc)
                self.assertEqual(sf.game, game)
                self.assertEqual((len(sf.factions), len(sf.settlements()), len(sf.characters())), counts)
                self.assertEqual(es.lint(doc, game), [])
                self.assertEqual(parse_strat(doc.text).problems, [])
                self.assertEqual(mod.detect_game(campaign)["game"], game)

    def test_check_finds_nothing_wrong_with_the_engines_own_data(self):
        for folder, game, campaign, _counts in CAMPAIGNS:
            with self.subTest(campaign=f"{folder}:{campaign}"):
                rep = check.run(Mod(Path(SOURCE) / folder), get_game(game), campaign)
                self.assertEqual(rep["rules_failed"], [])
                self.assertEqual((rep["counts"]["fatal"], rep["counts"]["error"]), (0, 0), rep["findings"][:5])


if __name__ == "__main__":
    unittest.main()
