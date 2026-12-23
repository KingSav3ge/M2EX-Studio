# Admiral traits

Six traits for admirals, on top of the base game's own (Sailor, Landlubber, FamousPirate). Data only, no script.

| Trait | Gained | Effect |
| --- | --- | --- |
| SeaWolf (3 levels) | Close wins (odds below 1.5) and outnumbered wins (below 0.8). Antitrait: base Landlubber. | +1 to +3 Command at sea, Dread at the top level |
| Navigator (2) | Turns ended at sea | +2 / +4 movement points |
| Corsair (2) | Wins at odds above 2 | Dread, then -1 Loyalty |
| HonourableCaptain (2) | Wins at odds below 1.2 | Chivalry, then +1 Loyalty |
| CautiousCommander | Turns sat in port without moving | +1 Command at sea, -2 movement points |
| StormSurvivor | Turns ended at sea (rare) | +1 Loyalty, +1 Command at sea |

## Install

1. Paste `export_descr_character_traits.admiral_traits.txt` into `data/export_descr_character_traits.txt` with the other traits, before the Trigger section.
2. Paste `export_descr_character_traits.admiral_triggers.txt` after the last trait, with the other triggers.
3. Add the lines of `export_VnVs.admiral_traits.txt` to `data/text/export_VnVs.txt`. Both files are UTF-16 LE with BOM and CRLF.

## Notes

- Admirals use NavalCommand and Loyalty. Command (the land stat), HitPoints and IsGeneral do nothing for them, and there is no Dread effect (Dread is negative Chivalry).
- MovementPoints are points, not percent. The base sail-range bonus is +2.
- If your mod renamed or removed the base Landlubber trait, change SeaWolf's AntiTraits line to match.
- Not yet checked in game: whether Chivalry shows or does anything on an admiral.
