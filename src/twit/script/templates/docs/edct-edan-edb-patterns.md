# Data-script patterns that pair with the modules

These are the shapes I use in the mod's data files. `<...>` = placeholder.

## 1. Hidden label trait set by script, read by EDCT triggers (generals_and_climate)

The script gives a family member a hidden trait each turn (`CharacterRecord.addTrait` / `removeTrait`);
ordinary EDCT triggers then do the slow, chance-based part. That keeps game rules in the data files
where modders expect them.

```
;------------------------------------------
Trait <MOD>_Clime_Arid
    Characters family
    Hidden

    Level <MOD>_Clime_Arid_1
        Description <MOD>_Clime_Arid_1_desc
        EffectsDescription <MOD>_Clime_Arid_1_effects_desc
        Threshold  1

;------------------------------------------
Trait <MOD>_Acclim_Desert
    Characters family

    Level <MOD>_Acclim_Desert_1
        Description <MOD>_Acclim_Desert_1_desc
        EffectsDescription <MOD>_Acclim_Desert_1_effects_desc
        GainMessage <MOD>_Acclim_Desert_1_gain_desc
        Threshold  2

    Level <MOD>_Acclim_Desert_2
        ...
        Threshold  6
```

Trigger (goes after all Trait blocks, in the Trigger section):

```
Trigger <mod>_acclim_desert
    WhenToTest CharacterTurnEnd

    Condition AgentType = family
          and Trait <MOD>_Clime_Arid = 1
          and not EndedInSettlement
          and RandomPercent < 20

    Affects <MOD>_Acclim_Desert  1  Chance  100
```

Every Description / EffectsDescription / GainMessage key needs a line in
`data/text/english/export_VnVs.txt` (UTF-16 LE with BOM, CRLF):
`{<key>}<TAB>text`. A missing key is a load error.

The engine looks up a trait called `immortality` at every birth and
marriage. If your EDCT lacks it, add a hidden placeholder trait with that name.

## 2. Ancillary as an office or title the script hands out (military_offices, settlement_lordships, provincial_great_offices)

```
Ancillary <mod>_province_<KeySettlement>
    Type <mod>_province
    Transferable  0
    Image court_noble.tga
    Description <mod>_province_<KeySettlement>_desc
    EffectsDescription <mod>_province_effects_desc
    Effect Authority  1
    Effect Law  1
    Effect TaxCollection  5
```

Text goes in `data/text/english/export_ancillaries.txt` (UTF-16). The script renames the record at
runtime through `::vnv` (the name follows the holder's culture), which is not saved, so it re-applies on
every load. Raise the per-character limit first: `setAncillaryLimit(n)` (default 8, max 127).

RULE: EDCT is parsed before EDAN, so a trait trigger must never name an ancillary record. Test the
ancillary's Type instead:

```
    Condition AgentType = family
          and HasAncType <mod>_province
```

## 3. EDB gates the scripts switch

Global switch (one value for the whole world), set by script with `::game.setEventCounter(name, v)`
or by campaign_script `set_event_counter`:

```
        building_name requires factions { all, } and event_counter <mod>_holy_war_orthodox 1
        recruit_pool "<Unit Name>"  1  0.5  2  0  requires factions { <faction>, } and event_counter <counter> 1
```

Per-region switch: there are no regional counters. Use a hidden resource declared in
`descr_regions.txt` and toggle it from script with `Region.setHiddenResource(name, true|false)`
(not saved: re-apply on `campaignMapLoaded`). EDB reads it with `hidden_resource <name>`:

```
        <level> requires factions { all, } and hidden_resource <rc_tag>
```

Per-faction unit access: `UnitType.setOwnership(factionId, true)` grants a unit to one faction
(technology_spread). Existing recruit pools are not rebuilt; grants are not saved (re-apply on load).

## 4. Script-placed building levels (settlement_rule_types)

A chain whose levels cannot be built by the player (no construction cost path, or a condition the
player never meets) and that the script places with `Settlement.createBuilding(levelName)`
(instant, complete). The script re-places it each quarter if a city/castle conversion removed it.

## 5. descr_strat shapes the modules rely on

- Dormant faction for a breakaway/colony slot: list it in descr_strat and give it
  `dead_until_resurrected`; the script hands it settlements and an army later.
- Starting vassal (needs `client_status_enable true` in descr_ex): `client_of <master>` in the
  vassal's faction block.
- In each faction block, all `character` lines must come before `character_record` and `relative`
  lines, and a relative line links at most 4 children.
- One army per settlement tile: extra stacks on a settlement tile sit on top and log a warning.
