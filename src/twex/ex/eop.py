"""EOP (M2TWEOP) mods on M2EX and REX: find them, check them, convert their Lua.

M2TWEOP is a DLL that patches the retail Medieval II exe and runs Lua plugins from
eopData/eopScripts. M2EX and REX ship their own EOP-compatible Lua layer (the engine's
generated eop.lua describes it), so most EOP scripts run unchanged on M2EX. This module
answers how much:

  * detect(root): is this an EOP mod, and which of EOP's files does it carry.
  * report(...): every EOP script call checked against the engine's eop.lua - names the
    engine lacks, calls it accepts but ignores, events added to EOP after the engine's
    snapshot - plus EOP launcher settings and EOP-only units.
  * eop_units(root): unit types an EOP mod adds from files at run time
    (M2TWEOPDU.addEopEduEntryFromFile), which export_descr_unit.txt doesn't list.
  * to_squirrel(text, ...): a draft Squirrel module from an EOP Lua script, for the
    engine named. M2EX and REX scripts stay separate: convert once per engine.

Written for this project from EOP's public interface (names, events, file layout).
No EOP code is used: EOP is GPLv3.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import scriptapi
from ..formats import moddata

# ---------------------------------------------------------------------------
# what EOP looks like

EOP_FILES = [
    ("eopData", "folder"),
    ("eopData/eopScripts/luaPluginScript.lua", "plugin script"),
    ("eopData/config", "launcher settings"),
    ("M2TWEOP GUI.exe", "EOP launcher"),
    ("M2TWEOPLibrary.dll", "EOP library"),
    ("d3d9.dll", "EOP loader (d3d9 proxy)"),
    ("eopBattles", "online hotseat battle files"),
]

# Lua files EOP itself ships beside a mod's plugin: libraries, not the mod's own script.
BUNDLED = {"dkjson.lua", "f-strings.lua", "inspect.lua", "mobdebug.lua", "profiler.lua", "tablesave.lua",
           "ltn12.lua", "mime.lua", "socket.lua", "ftp.lua", "http.lua", "smtp.lua", "tp.lua", "url.lua",
           "luaimguidocs.lua", "soundevents.lua", "eopluahelpers.lua"}

# Mods EOP's own Discord presets name, by folder-name fragment.
KNOWN_MODS = [
    ("tatw", "Third Age: Total War"), ("third age", "Third Age: Total War"),
    ("divide_and_conquer_ago", "Divide and Conquer: AGO"), ("divide_and_conquer_eur", "Divide and Conquer: EUR"),
    ("divide_and_conquer_gaw", "Divide and Conquer: Gondor at War"), ("divide_and_conquer", "Divide and Conquer"),
    ("divide and conquer", "Divide and Conquer"), ("ebii", "Europa Barbarorum II"), ("europa", "Europa Barbarorum II"),
    ("stainless", "Stainless Steel"), ("broken_crescent", "Broken Crescent"), ("broken crescent", "Broken Crescent"),
    ("rusichi", "Rusichi"), ("tsardoms", "Tsardoms"), ("vespers", "Sicilian Vespers"),
    ("elder_scrolls", "Elder Scrolls"), ("elder scrolls", "Elder Scrolls"), ("warhammer", "Warhammer"),
    ("warcraft", "Warcraft"), ("rotk", "Rise of the Kingdoms"), ("insularis", "Insularis Draco"),
    ("dragon_age", "Dragon Age"), ("got", "Game of Thrones"), ("silmarillion", "Silmarillion"),
    ("great conflicts", "The Great Conflicts"), ("botet", "Bellum Crucis / BotET"), ("denmod", "DenMod"),
]

# Events EOP added after the snapshot M2EX's Lua layer was built from (EOP history, 2026).
NEWER_EVENTS = {
    "onBattleCompleted": "EOP added it in Oct 2026: any battle ending, fought or autoresolved",
    "onInstigateBattle": "EOP added it in Dec 2026: a battle being set up",
    "onUnitDestroy": "EOP added it in Aug 2026: a unit being wiped out",
    "onBlockadePort": "EOP added it in Aug 2026: a port being blockaded",
    "onCalculationRatioForBirth": "EOP added it in Jul 2026: the odds of births and adoptions",
    "onCreateTooltip": "EOP added it in Jul 2026: the yellow tooltip being built",
    "onCreateTooltipByCoords": "EOP added it in Jul 2026: a map tooltip being built",
}

# Launcher settings (eopData/config/*.json) and what they turn on.
SETTINGS = {
    "gameCfg.json": {
        "isTacticalMapViewerNeeded": "the battle-map viewer for campaign tiles",
        "isDeveloperModeNeeded": "EOP's developer mode (tile inspector, battle-map override)",
        "isContextMenuNeeded": "the middle-click campaign context menu",
        "isDiscordRichPresenceEnabled": "Discord status",
        "isSaveBackupEnabled": "backup copies of saves",
        "isDXVKEnabled": "DXVK rendering (d3d9_vk.dll)",
        "isFreecamIntegrationEnabled": "the freecam tool",
        "isOpenTelemetryCollectorIntegrationEnabled": "OpenTelemetry logging",
        "isBlockLaunchWithoutEop": "refusing to start without EOP",
    },
    "battlesCfg.json": {
        "enableAutoGeneration": "writing campaign battles out for online hotseat play",
        "enableResultsTransfer": "loading online battle results back onto the campaign",
        "isPlannedRetreatRoute": "planned retreat routes",
    },
}

# Engine docs that mean "this call does nothing here".
_NOOP_RE = re.compile(r"\b(not implemented|accepted and ignored|is ignored|always false|returns false\.|"
                      r"no game system consumes|has no effect|does nothing|no-op)", re.I)

_GLOBAL_TABLES = ("M2TWEOP", "M2TWEOPDU", "M2TWEOPFBX", "M2TWEOPSounds", "M2TWEOPVideos", "M2TWEOP3dObjects",
                  "stratMap", "EDB", "gameSTDUI", "M2TW")
# Tables the converter removes calls into: EOP's own, and ImGui (Squirrel UI is daRg, not ImGui).
_DROP_TABLES = _GLOBAL_TABLES + ("ImGui", "ImGuiKey", "ImGuiWindowFlags", "ImGuiCond", "ImGuiCol", "persistence")
# EOP hooks without the "on" prefix -> Squirrel lifecycle events.
_BARE_HOOKS = {"draw": "draw", "initDX": "deviceReset", "deinitDX": "deviceLost"}


def _find(root: Path, rel: str) -> Optional[Path]:
    """rel under root, matching names without regard to case, as Windows does."""
    cur = root
    for part in rel.split("/"):
        if not cur.is_dir():
            return None
        hit = next((p for p in cur.iterdir() if p.name.lower() == part.lower()), None)
        if hit is None:
            return None
        cur = hit
    return cur


def detect(root) -> dict:
    root = Path(root)
    found = []
    for rel, what in EOP_FILES:
        p = _find(root, rel)
        if p is not None:
            found.append({"path": rel, "what": what})
    name = root.name.lower()
    spaced = re.sub(r"[_\-.]+", " ", name)
    known = next((title for frag, title in KNOWN_MODS if frag in name or frag in spaced), None)
    scripts = [str(p.relative_to(root)).replace("\\", "/") for p in lua_files(root)]
    return {"is_eop": any(f["path"] != "d3d9.dll" for f in found), "found": found, "scripts": scripts,
            "known_mod": known}


def lua_files(root) -> List[Path]:
    """The mod's own EOP Lua: everything under eopData/eopScripts except EOP's bundled libraries."""
    d = _find(Path(root), "eopData/eopScripts")
    if d is None:
        return []
    out = []
    for p in sorted(d.rglob("*.lua")):
        rel = p.relative_to(d).parts
        if p.name.lower() in BUNDLED or (rel and rel[0].lower() in ("redist", "helpers")):
            continue
        out.append(p)
    return out


# ---------------------------------------------------------------------------
# checking EOP Lua against the engine's eop.lua

def _strip(text: str) -> str:
    """Lua with comments and strings blanked (same length, same lines), so names in them don't count."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if text.startswith("--", i):
            m = re.match(r"--\[(=*)\[", text[i:])
            if m:
                end = text.find("]" + m.group(1) + "]", i)
                end = n if end < 0 else end + len(m.group(1)) + 2
            else:
                end = text.find("\n", i)
                end = n if end < 0 else end
            out.append(re.sub(r"[^\n]", " ", text[i:end]))
            i = end
            continue
        m = re.match(r"\[(=*)\[", text[i:])
        if m:
            end = text.find("]" + m.group(1) + "]", i)
            end = n if end < 0 else end + len(m.group(1)) + 2
            out.append(re.sub(r"[^\n]", " ", text[i:end]))
            i = end
            continue
        if c in "\"'":
            j = i + 1
            while j < n and text[j] != c and text[j] != "\n":
                j += 2 if text[j] == "\\" else 1
            out.append(c + " " * (min(j, n) - i - 1) + (c if j < n else ""))
            i = j + 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


def check_lua(text: str, game: str, engine_source: Optional[str] = None, path: Optional[str] = None) -> List[dict]:
    """EOP script calls the engine can't serve, or serves as no-ops. Needs the engine's eop.lua."""
    lp = scriptapi.lua_file(game, path, engine_source)
    if lp is None:
        return []
    la = scriptapi._load_lua(str(lp))
    classes, globals_ = la["classes"], la["globals"]
    events = {k for k, v in globals_.items() if v["kind"] == "event"}
    engine = "REX" if game == "rex" else "M2EX"
    noop_fields = {}
    for cname, c in classes.items():
        for mname, m in c["members"].items():
            if _NOOP_RE.search(m.get("doc", "")):
                noop_fields.setdefault(mname, (cname, m["doc"]))
    out = []
    seen = set()
    clean = _strip(text)
    for n, line in enumerate(clean.splitlines(), 1):
        m = re.match(r"\s*function\s+(on[A-Z]\w*)\s*\(", line)
        if m and m.group(1) not in events:
            ev = m.group(1)
            why = NEWER_EVENTS.get(ev)
            out.append({"line": n, "code": "eop.event_missing", "severity": "warning",
                        "message": f"{ev}: {engine} has no such event, so nothing calls this handler."
                        + (f" {why}, after {engine}'s EOP layer was built." if why else "")})
        for m in re.finditer(r"\b(" + "|".join(_GLOBAL_TABLES) + r")\s*\.\s*(\w+)", line):
            table, member = m.group(1), m.group(2)
            if table not in classes:
                if (table, None) not in seen:
                    seen.add((table, None))
                    out.append({"line": n, "code": "eop.table_missing", "severity": "warning",
                                "message": f"{table}: {engine}'s Lua layer has no such table."})
                continue
            info = classes[table]["members"].get(member)
            if info is None:
                out.append({"line": n, "code": "eop.call_missing", "severity": "error",
                            "message": f"{table}.{member}: {engine}'s Lua layer doesn't have it, so the script "
                            "stops here with an error."})
            elif _NOOP_RE.search(info.get("doc", "")):
                out.append({"line": n, "code": "eop.call_ignored", "severity": "warning",
                            "message": f"{table}.{member} does nothing on {engine}: {info['doc'][:220]}"})
        for m in re.finditer(r"[.:]\s*(\w+)", line):
            member = m.group(1)
            pre = line[:m.start()].rstrip()
            if any(pre.endswith(t) for t in _GLOBAL_TABLES):
                continue
            hit = noop_fields.get(member)
            if hit and (member, n) not in seen:
                seen.add((member, n))
                out.append({"line": n, "code": "eop.member_ignored", "severity": "note",
                            "message": f"{hit[0]}.{member} does nothing on {engine}: {hit[1][:220]}"})
    return out


def settings(root) -> List[dict]:
    """EOP launcher settings that are on, and what each turns on."""
    out = []
    d = _find(Path(root), "eopData/config")
    if d is None:
        return out
    for fname, keys in SETTINGS.items():
        p = _find(d, fname)
        if p is None:
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        except ValueError as e:
            out.append({"file": fname, "setting": None, "on": None, "what": f"not valid JSON: {e}"})
            continue
        for k, what in keys.items():
            if data.get(k) is True:
                out.append({"file": fname, "setting": k, "on": True, "what": what})
    return out


def eop_units(root) -> List[dict]:
    """Unit types an EOP mod adds from files at run time (M2TWEOPDU.addEopEduEntryFromFile): every
    EDU-style file under eopData that the mod's Lua names, plus eopData/unitTypes."""
    root = Path(root)
    files = set()
    d = _find(root, "eopData/unitTypes")
    if d is not None:
        files.update(p for p in d.glob("*.txt"))
    for lp in lua_files(root):
        for m in re.finditer(r"addEopEduEntryFromFile\s*\(([^\n]*)", lp.read_text(encoding="utf-8", errors="replace")):
            for s in re.findall(r"[\"']([^\"']+\.txt)[\"']", m.group(1)):
                s = s.replace("\\", "/").lstrip("/")
                p = _find(root, s) or _find(root, "eopData/" + s.split("eopData/", 1)[-1])
                if p is not None and p.is_file():
                    files.add(p)
    out = []
    for p in sorted(files):
        for u in moddata.parse_unit_refs(p.read_text(encoding="utf-8", errors="replace")):
            out.append({"type": u.type, "file": str(p.relative_to(root)).replace("\\", "/"), "line": u.line})
    return out


def eop_buildings(root) -> int:
    """How many EDB.addEopBuildEntry calls the mod's Lua makes (the buildings are copies made at run time)."""
    return sum(len(re.findall(r"EDB\s*\.\s*addEopBuildEntry\s*\(", _strip(p.read_text(encoding="utf-8",
               errors="replace")))) for p in lua_files(root))


def report(root, game: str = "m2ex", engine_source: Optional[str] = None, limit: int = 200) -> dict:
    root = Path(root)
    det = detect(root)
    findings, files = [], []
    have_api = scriptapi.lua_file(game, None, engine_source) is not None
    for p in lua_files(root):
        rel = str(p.relative_to(root)).replace("\\", "/")
        res = check_lua(p.read_text(encoding="utf-8", errors="replace"), game, engine_source)
        files.append({"file": rel, "findings": len(res)})
        findings += [{**x, "file": rel} for x in res]
    counts: Dict[str, int] = {}
    for f in findings:
        counts[f["code"]] = counts.get(f["code"], 0) + 1
    st = settings(root)
    units = eop_units(root)
    todo = []
    if counts.get("eop.call_missing"):
        todo.append(f"{counts['eop.call_missing']} call(s) stop the script with an error: replace or remove them.")
    if counts.get("eop.event_missing"):
        todo.append(f"{counts['eop.event_missing']} handler(s) never fire on {game.upper()}.")
    if counts.get("eop.call_ignored") or counts.get("eop.member_ignored"):
        todo.append(f"{counts.get('eop.call_ignored', 0) + counts.get('eop.member_ignored', 0)} call(s) or field(s) do "
                    "nothing here: the features behind them need another way.")
    if st:
        todo.append(f"{len(st)} EOP launcher settings are on that the engine's script API has no switch for: "
                    "check the engine's own launcher.")
    if game == "rex":
        todo.append("EOP mods are Medieval II mods: on REX the data itself needs porting too (port-report).")
    out = {"game": game, **det, "lua_api": "current" if have_api else "none", "files": files,
           "counts": counts, "findings": findings[:limit] if limit else findings, "finding_count": len(findings),
           "settings_on": st, "eop_units": units, "eop_building_copies": eop_buildings(root), "to_do": todo}
    if not have_api:
        out["note"] = ("No eop.lua for this game, so the scripts were not checked: run 'twex ex api-sync "
                       "--engine-source DIR --save' with an engine checkout.")
    return out


# ---------------------------------------------------------------------------
# EOP Lua -> Squirrel (a draft to review)

# EOP global call -> Squirrel name. "=" marks the same behaviour; "?" a near match to check by hand.
CALL_MAP = {
    "M2TWEOP.callConsole": ("game.runConsoleCommand", "="), "M2TWEOP.scriptCommand": ("game.runScriptCommand", "="),
    "M2TWEOP.condition": ("game.evaluateCondition", "="), "M2TWEOP.copyFile": ("game.copyFile", "="),
    "M2TWEOP.logGame": ("game.log", "="), "M2TWEOP.getModPath": ("game.modPath", "="),
    "M2TWEOP.getModFolderName": ("game.modName", "="), "M2TWEOP.getPluginPath": ("game.pluginPath", "="),
    "M2TWEOP.getLocalFactionID": ("game.localFactionId", "="), "M2TWEOP.getFactionRecord": ("game.factionRecord", "="),
    "M2TWEOP.getFactionRecordNum": ("game.factionRecordCount", "="), "M2TWEOP.getReligion": ("game.religionId", "="),
    "M2TWEOP.getReligionName": ("game.religionName", "="), "M2TWEOP.getReligionCount": ("game.religionCount", "="),
    "M2TWEOP.getCultureID": ("game.cultureId", "="), "M2TWEOP.getCultureName": ("game.cultureName", "="),
    "M2TWEOP.getClimateID": ("game.climateId", "="), "M2TWEOP.getClimateName": ("game.climateName", "="),
    "M2TWEOP.getScriptCounter": ("game.eventCounter", "?"), "M2TWEOP.setScriptCounter": ("game.setEventCounter", "="),
    "M2TWEOP.getStratString": ("game.stratText", "="), "M2TWEOP.setStratString": ("game.setStratText", "="),
    "M2TWEOP.getExpandedString": ("game.text", "?"), "M2TWEOP.setExpandedString": ("game.setText", "?"),
    "M2TWEOP.isTileFree": ("game.isTileFree", "="), "M2TWEOP.getTileVisibility": ("game.isTileVisible", "?"),
    "M2TWEOP.getTileMoveCost": ("game.tileMoveCost", "="), "M2TWEOP.getGroundTypeMoveCost": ("game.groundMoveCost", "="),
    "M2TWEOP.setGroundTypeMoveCost": ("game.setGroundMoveCost", "="), "M2TWEOP.getTileRegionID": ("game.tileRegionId", "="),
    "M2TWEOP.getRegionOwner": ("game.regionOwner", "="), "M2TWEOP.saveGame": ("game.save", "="),
    "M2TWEOP.loadGame": ("game.load", "="), "M2TWEOP.reloadScript": ("game.reloadScripts", "?"),
    "M2TWEOP.toggleConsole": ("game.toggleConsole", "="), "M2TWEOP.setAncillariesLimit": ("game.setAncillaryLimit", "="),
    "M2TWEOP.setMaxBgSize": ("game.setBodyguardSizeMax", "="), "M2TWEOP.setMinBgSize": ("game.setBodyguardSizeMin", "="),
    "M2TWEOP.setExtraHeirSoldiers": ("game.setHeirBodyguardBonus", "="),
    "M2TWEOP.setExtraLeaderSoldiers": ("game.setLeaderBodyguardBonus", "="),
    "M2TWEOP.setEDUUnitsSize": ("game.setUnitSizeRange", "="), "M2TWEOP.setGuildCooldown": ("game.setGuildCooldown", "="),
    "M2TWEOP.setKhakiTextColor": ("game.setKhakiTextColour", "="), "M2TWEOP.setPerfectSpy": ("game.setPerfectSpy", "="),
    "M2TWEOP.setPhalanxMissileDefense": ("game.setPhalanxMissileDefence", "="),
    "M2TWEOP.setSchiltromMissileDefense": ("game.setSchiltromMissileDefence", "="),
    "M2TWEOP.setShieldWallMissileDefense": ("game.setShieldWallMissileDefence", "="),
    "M2TWEOP.setWatchTowerRange": ("game.setWatchtowerRange", "="),
    "M2TWEOP.setWeaponBonusModifier": ("game.setWeaponUpgradePoints", "="),
    "M2TWEOP.setArmourUpgradeModifier": ("game.setArmourUpgradePoints", "="),
    "M2TWEOP.setElephantHitpointDamage": ("game.setElephantThrownDamage", "="),
    "M2TWEOP.setElephantJavBonus": ("game.setElephantThrownHitBonus", "="),
    "M2TWEOP.setEquipmentCosts": ("game.setSiegeEquipmentCost", "?"),
    "M2TWEOP.setApIsShieldPiercing": ("game.setArmourPiercingHalvesShield", "="),
    "M2TWEOP.enableFamilyEventsWithoutTree": ("game.setFamilyEventsWithoutTree", "="),
    "M2TWEOP.enableRangedWeaponUpg": ("game.setMissileWeaponUpgrades", "="),
    "M2TWEOP.hideUnknownUnitTooltips": ("game.setHideUnknownUnitTooltips", "="),
    "M2TWEOP.ignoreOwnershipRecruitment": ("game.setIgnoreRecruitmentOwnership", "="),
    "M2TWEOP.drawUnitCardOutline": ("game.setOutlineAllCardNumbers", "="),
    "M2TWEOP.changeGeneralPosition": ("game.setGeneralInBlock", "="),
    "M2TWEOP.openGateOnStratMap": ("game.setAlwaysOpenGates", "?"),
    "M2TWEOP.setConversionLvlFromCastle": ("game.setCastleConversionLevel", "="),
    "M2TWEOP.setConversionLvlFromCity": ("game.setCityConversionLevel", "="),
    "M2TWEOP.playGameSound": ("game.playSound", "?"),
    "M2TWEOP.addBanner": ("game.models.addBanner", "?"), "M2TWEOP.addModelToGame": ("game.models.add", "?"),
    "M2TWEOP.setModel": ("game.models.setOnTile", "?"), "M2TWEOP.generateSprite": ("game.models.generateSprite", "="),
    "M2TWEOP.modelExists": ("game.models.battleModelExists", "="),
    "M2TWEOP.getTrait": ("vnv.trait", "="), "M2TWEOP.getTraitByIndex": ("vnv.traitAt", "="),
    "M2TWEOP.getTraitCount": ("vnv.traitCount", "="), "M2TWEOP.getAncillary": ("vnv.ancillary", "="),
    "M2TWEOP.getAncillaryByIndex": ("vnv.ancillaryAt", "="), "M2TWEOP.getAncillaryCount": ("vnv.ancillaryCount", "="),
    "M2TWEOP.getRebelFaction": ("rebels.byName", "?"), "M2TWEOP.getMount": ("mounts.byName", "="),
    "M2TWEOP.getMountByIndex": ("mounts.at", "="), "M2TWEOP.getMountCount": ("mounts.count", "="),
    "M2TWEOP.getStratHoveredCoords": ("stratMap.hoveredTile", "?"),
    "M2TWEOP.getCampaignDbExtra": ("campaignDb.extra", "?"), "M2TWEOP.getCampaignDb": ("campaignDb", "?"),
    "stratMap.getTile": ("stratMap.tile", "="), "stratMap.getRegion": ("stratMap.region", "="),
    "stratMap.getRegionByName": ("stratMap.findRegion", "="), "stratMap.getSettlement": ("stratMap.findSettlement", "="),
    "stratMap.findValidTileNearTile": ("stratMap.findValidTileNear", "="), "stratMap.getMovePath": ("stratMap.movePath", "?"),
    "stratMap.mapWidth": ("stratMap.width", "="), "stratMap.mapHeight": ("stratMap.height", "="),
    "stratMap.regionsNum": ("stratMap.regionCount", "="), "stratMap.landMassNum": ("stratMap.landMassCount", "="),
    "stratMap.getLandMass": ("stratMap.landMass", "="), "stratMap.landConnectionsNum": ("stratMap.landConnectionCount", "="),
    "stratMap.getLandConnection": ("stratMap.landConnection", "="), "stratMap.volcanoesNum": ("stratMap.volcanoCount", "="),
    "stratMap.setOwnExtentsColor": ("stratMap.setOwnExtentsColour", "="),
    "stratMap.setEnemyExtentsColor": ("stratMap.setEnemyExtentsColour", "="),
    "stratMap.setZocColor": ("stratMap.setZocColour", "="),
    "stratMap.startDrawModelAt": ("game.models.drawAt", "?"), "stratMap.stopDrawModel": ("game.models.stopDrawing", "?"),
    "M2TWEOPDU.getEduEntryByType": ("units.get", "="), "M2TWEOPDU.getEduEntry": ("units.at", "="),
    "M2TWEOPDU.getEduEntryNum": ("units.count", "="), "M2TWEOPDU.getEduIndexByType": ("units.indexOf", "="),
    "M2TWEOPDU.addEopEduEntryFromFile": ("units.createFromFile", "?"),
    "M2TWEOPDU.addEopEduEntryFromEDUID": ("units.clone", "?"), "M2TWEOPDU.findGeneralUnit": ("units.generalUnit", "?"),
    "M2TWEOP3dObjects.makeTextFont": ("mapText.createFont", "?"), "M2TWEOP3dObjects.make3dText": ("mapText.create", "?"),
    "M2TWEOP3dObjects.deleteTextFont": ("mapText.releaseFont", "?"),
    "EDB.getBuildingByName": ("buildings.byName", "="), "EDB.getBuildingByID": ("buildings.byIndex", "="),
    "EDB.getBuildingNum": ("buildings.count", "="), "EDB.getGuild": ("buildings.guildByIndex", "="),
    "EDB.getGuildByName": ("buildings.guildByName", "="), "EDB.getGuildNum": ("buildings.guildCount", "="),
    "M2TW.campaign": ("game.campaign", "="), "M2TW.stratMap": ("stratMap", "="),
    "M2TW.battle": ("battle.current", "?"), "M2TW.uiCardManager": ("ui.cardManager", "="),
    "M2TWEOPSounds.createEOPSound": ("sound.create", "?"), "M2TWEOPSounds.playEOPSound": ("sound.play", "?"),
    "M2TWEOPSounds.stopEOPSound": ("sound.stop", "?"), "M2TWEOPSounds.pauseEOPSound": ("sound.pause", "?"),
    "M2TWEOPSounds.deleteEOPSound": ("sound.release", "?"),
}

# Lua standard library -> Squirrel.
STD_MAP = {"tostring": "_tostring", "tonumber": "_tonumber", "math.random": "_random", "math.floor": "_math.floor",
           "math.ceil": "_math.ceil", "math.abs": "_math.fabs", "math.sqrt": "_math.sqrt", "math.max": "_max",
           "math.min": "_min", "string.format": "_string.format", "table.insert": "_append", "os.time": "_time",
           "string.find": "_strfind", "string.sub": "_strsub", "string.len": "_strlen", "string.upper": "_strupper",
           "string.lower": "_strlower", "table.remove": "_remove", "type": "typeof"}

_PRELUDE = """// Helpers for the Lua standard calls this script used. Quirrel has no root rand/format:
// they come from its math and string modules.
local _math = require("math")
local _string = require("string")
local _tostring = function(v) { return v == null ? "nil" : v.tostring() }
local _tonumber = function(v) { try { return v.tofloat() } catch (e) { return null } }
local _random = function(a = null, b = null) {
    if (a == null) return (1.0 * _math.rand()) / _math.RAND_MAX
    if (b == null) { b = a; a = 1 }
    return a + (_math.rand() % (b - a + 1))
}
local _max = function(a, b) { return a > b ? a : b }
local _min = function(a, b) { return a < b ? a : b }
local _append = function(t, a, b = null) { if (b == null) t.append(a); else t.insert(a - 1, b) }
local _time = function() { return require("datetime").time() }
// Plain-text search only: Lua patterns are not translated.
local _strfind = function(s, p) { local i = s.indexof(p); return i == null ? null : i + 1 }
local _strsub = function(s, i, j = -1) { local n = s.len(); if (i < 0) i = n + i + 1; if (j < 0) j = n + j + 1
    return i > j ? "" : s.slice(i - 1, j) }
local _strlen = function(s) { return s.len() }
local _strupper = function(s) { return s.toupper() }
local _strlower = function(s) { return s.tolower() }
local _remove = function(t, i = null) { return i == null ? t.pop() : t.remove(i - 1) }
"""

_TOKEN = re.compile(r"""
    (?P<ws>[ \t\r]+) | (?P<nl>\n) |
    (?P<lcomment>--\[(?P<eq>=*)\[.*?\](?P=eq)\]) | (?P<comment>--[^\n]*) |
    (?P<lstr>\[(?P<eq2>=*)\[.*?\](?P=eq2)\]) |
    (?P<str>"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*') |
    (?P<num>0[xX][0-9a-fA-F]+|\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+) |
    (?P<name>[A-Za-z_]\w*) |
    (?P<op>\.\.\.|\.\.|==|~=|<=|>=|::|[-+*/%^#<>=(){}\[\];:,.])
""", re.X | re.S)

_KEYWORDS = {"and", "break", "do", "else", "elseif", "end", "false", "for", "function", "goto", "if", "in",
             "local", "nil", "not", "or", "repeat", "return", "then", "true", "until", "while"}


def _tokens(text: str) -> List[Tuple[str, str]]:
    out, i = [], 0
    while i < len(text):
        m = _TOKEN.match(text, i)
        if not m:
            out.append(("op", text[i]))
            i += 1
            continue
        kind = next(k for k in ("ws", "nl", "lcomment", "comment", "lstr", "str", "num", "name", "op") if m.group(k))
        out.append((kind, m.group(0)))
        i = m.end()
    return out


def _sq_string(tok: str) -> str:
    if tok.startswith("'"):
        body = tok[1:-1].replace("\\'", "'").replace('"', '\\"')
        return '"' + body + '"'
    return tok


def _event_name(lua: str, sq_events: List[str]) -> Optional[str]:
    """The Squirrel event for an EOP handler name: the trigger token, or the lifecycle hook."""
    base = lua[2:]
    alias = {"BattnemyUnitRouts": "BattleEnemyUnitRouts", "BattnemyArmyHalfDestroyed": "BattleEnemyArmyHalfDestroyed",
             "BattnemySiegeEngineDestroyed": "BattleEnemySiegeEngineDestroyed",
             "BattngineUnmanned": "BattleEngineUnmanned", "ReadGameDbsAtStart": "gameDbsRead",
             "BattleGatesDestroyedByEngine": "BattleBattleGatesDestroyedByEngine",
             "FamilyTreePanelOpenFunc": "FamilyTreePanelOpen"}
    base = alias.get(base, base)
    low = {e.lower(): e for e in sq_events}
    for cand in (base, base[:1].lower() + base[1:]):
        if cand in sq_events:
            return cand
    return low.get(base.lower())


def to_squirrel(text: str, game: str = "m2ex", engine_source: Optional[str] = None,
                api_path: Optional[str] = None, name: str = "eop_script") -> dict:
    """A draft Squirrel module from one EOP Lua script. Every place that needs a person is marked
    `// TWEX:` in the output and listed in the report."""
    p, _which = scriptapi.api_file(game, api_path, engine_source, fallback=False)
    if p is None:
        raise ValueError(f"no current api.d.nut for {game}: run 'twex ex api-sync --engine-source DIR --save' once, "
                         "or give --engine-source")
    sq_events = scriptapi.events(p)
    spaces = scriptapi.namespaces(p)
    from ..script import api as sq_api
    sq_classes = sq_api.load(str(p))
    kinds = {(c, m): mem.kind for c, cl in sq_classes.items() for m, mem in cl.members.items()}
    all_members = {m for cl in sq_classes.values() for m in cl.members}
    lua_members: Dict[str, int] = {}
    toks = _tokens(text)
    out: List[str] = []
    notes: List[dict] = []
    stack: List[str] = []
    scopes: List[set] = [set()]
    globals_made: set = set()
    used_std: set = set()
    line = 1
    mapped, unmapped, approx = [], [], []

    def note(msg: str) -> None:
        notes.append({"line": line, "message": msg})
        out.append(f" /* TWEX: {msg} */")

    def sig(j: int, step: int = 1) -> Optional[Tuple[str, str]]:
        while 0 <= j < len(toks):
            if toks[j][0] not in ("ws", "nl", "comment", "lcomment"):
                return toks[j]
            j += step
        return None

    def sig_index(j: int, step: int = 1) -> int:
        while 0 <= j < len(toks) and toks[j][0] in ("ws", "nl", "comment", "lcomment"):
            j += step
        return j

    def at_line_start(j: int) -> bool:
        k = j - 1
        while k >= 0 and toks[k][0] == "ws":
            k -= 1
        return k < 0 or toks[k][0] in ("nl", "comment", "lcomment") or toks[k][1] == ";"

    def exists(sq: str) -> bool:
        parts = sq.split(".")
        if len(parts) == 1:
            return sq in spaces
        return parts[-1] in spaces.get(".".join(parts[:-1]), set())

    def is_local(nm: str) -> bool:
        return any(nm in s for s in scopes)

    # names the script makes global (Lua: assigned without `local`, or a global function). Quirrel
    # refuses a free name at compile time, so every use of these goes through the root table: ::name.
    declared_local = {toks[k + 2][1] for k in range(len(toks) - 2)
                      if toks[k][1] == "local" and toks[k + 2][0] == "name"}
    script_globals = set()
    brace = 0
    for k, (kd, tv) in enumerate(toks):
        if tv == "{":
            brace += 1
        elif tv == "}":
            brace -= 1
        if kd != "name" or tv in _KEYWORDS:
            continue
        if at_line_start(k) and brace == 0:
            a = sig_index(k + 1)
            if a < len(toks) and toks[a][1] == "=" and (sig(a + 1) or ("", ""))[1] != "=" \
                    and tv not in declared_local:
                script_globals.add(tv)
        prev = sig(k - 1, -1)
        if prev and prev[1] == "function" and not re.fullmatch(r"on[A-Z]\w*", tv):
            pp = sig(sig_index(k - 1, -1) - 1, -1)
            nx = sig(k + 1)
            if not (pp and pp[1] == "local") and nx and nx[1] == "(":
                script_globals.add(tv)
    roots = {r for r in spaces if "." not in r}

    def fix(nm: str) -> str:
        if not is_local(nm) and (nm in script_globals or nm in roots):
            return "::" + nm
        return STD_MAP.get(nm, nm) if nm == "tostring" else nm

    i = 0
    pending_close: List[str] = []     # what the next `then`/`do` closes with
    while i < len(toks):
        kind, tok = toks[i]
        if kind == "nl":
            line += 1
            out.append(tok)
            i += 1
            continue
        if kind == "ws":
            out.append(tok)
            i += 1
            continue
        if kind == "comment":
            out.append("//" + tok[2:].lstrip("-"))
            i += 1
            continue
        if kind == "lcomment":
            body = re.sub(r"^--\[=*\[|\]=*\]$", "", tok)
            out.append("/*" + body.replace("*/", "* /") + "*/")
            line += tok.count("\n")
            i += 1
            continue
        if kind == "lstr":
            body = re.sub(r"^\[=*\[|\]=*\]$", "", tok)
            out.append('@"' + body.replace('"', '""') + '"')
            line += tok.count("\n")
            i += 1
            continue
        if kind == "str":
            out.append(_sq_string(tok))
            i += 1
            continue
        if kind == "num":
            out.append(tok)
            i += 1
            continue
        if kind == "op":
            if tok == "~=":
                out.append("!=")
            elif tok == "..":
                out.append("+")
            elif tok == "...":
                out.append("...")
                note("varargs: Squirrel reads them from vargv")
            elif tok == "#":
                j = sig_index(i + 1)
                expr = []
                while j < len(toks) and (toks[j][0] == "name" or toks[j][1] in (".",)):
                    expr.append(toks[j][1])
                    j += 1
                if expr:
                    out.append("".join(expr) + ".len()")
                    i = j
                    continue
                out.append("/* # */")
                note("length operator on an expression: use .len()")
            elif tok == ":" and sig(i + 1) and sig(i + 1)[0] == "name":
                out.append(".")
                mname = sig(i + 1)[1]
                if mname not in all_members:
                    lua_members.setdefault(mname, line)
            elif tok == "{":
                # a table with no `key =` at its top level is a Lua array
                depth, j, keyed, empty = 0, i + 1, False, True
                while j < len(toks):
                    t = toks[j]
                    if t[1] in ("{", "(", "["):
                        depth += 1
                    elif t[1] in ("}", ")", "]"):
                        if depth == 0:
                            break
                        depth -= 1
                    elif depth == 0 and t[0] not in ("ws", "nl", "comment"):
                        empty = False
                        if t[1] == "=" and sig(j + 1) and sig(j + 1)[1] != "=":
                            keyed = True
                        if t[1] == "[" :
                            keyed = True
                    j += 1
                if not empty and not keyed:
                    out.append("[")
                    stack.append("array")
                else:
                    out.append("{")
                    stack.append("table")
                    if empty:
                        notes.append({"line": line, "message": "empty table: if the script uses it as a list, make it []"})
            elif tok == "}":
                kind_open = stack.pop() if stack and stack[-1] in ("array", "table") else "table"
                out.append("]" if kind_open == "array" else "}")
            elif tok == "=" and stack and stack[-1] == "table":
                out.append("=")
            else:
                out.append(tok)
            i += 1
            continue
        # names and keywords
        if tok == "local":
            nxt = sig(i + 1)
            if nxt and nxt[1] == "function":
                out.append("local")
                i += 1
                continue
            j = sig_index(i + 1)
            names = []
            while j < len(toks) and toks[j][0] == "name":
                names.append(toks[j][1])
                k = sig_index(j + 1)
                if k < len(toks) and toks[k][1] == ",":
                    j = sig_index(k + 1)
                    continue
                break
            scopes[-1].update(names)
            k = sig_index(j + 1)
            if len(names) > 1:
                out.append("local " + ", ".join(names))
                note("several names in one local: Squirrel needs one declaration each")
                i = j + 1
                continue
            if k >= len(toks) or toks[k][1] != "=":
                out.append(f"local {names[0] if names else ''} = null")
                i = j + 1
                continue
            out.append("local")
            i += 1
            continue
        if tok == "function":
            j = sig_index(i + 1)
            fname = []
            while j < len(toks) and (toks[j][0] == "name" or toks[j][1] in (".", ":")):
                fname.append(toks[j][1])
                j += 1
            full = "".join(fname)
            pj = sig_index(j)
            depth, k = 0, pj
            while k < len(toks):
                if toks[k][1] == "(":
                    depth += 1
                elif toks[k][1] == ")":
                    depth -= 1
                    if depth == 0:
                        break
                k += 1
            params = [t[1] for t in toks[pj + 1:k] if t[0] == "name"]
            vararg = any(t[1] == "..." for t in toks[pj + 1:k])
            plist = ", ".join(params + (["..."] if vararg else []))
            is_local_fn = bool(out) and "".join(out).rstrip().endswith("local")
            scopes.append(set(params))
            if full in _BARE_HOOKS and not is_local_fn and _BARE_HOOKS[full] in sq_events:
                out.append(f'::events.on("{_BARE_HOOKS[full]}", function({plist}) {{')
                stack.append("handler")
                if full == "draw":
                    notes.append({"line": line, "message": "draw: EOP draws ImGui here; Squirrel UI is daRg, so "
                                  "the ImGui calls were removed - rebuild the UI with the daRg kit"})
            elif full and re.fullmatch(r"on[A-Z]\w*", full) and not is_local_fn:
                ev = _event_name(full, sq_events)
                if ev in ("createSaveFile", "loadSaveFile"):
                    notes.append({"line": line, "message": f"{full}: on {game.upper()} keep save data in "
                                  "::persistent (saved with the campaign) instead of writing files"})
                if ev:
                    out.append(f'::events.on("{ev}", function({plist}) {{')
                    stack.append("handler")
                else:
                    out.append(f"function {full}({plist}) {{")
                    stack.append("function")
                    note(f"{full}: {game.upper()} has no such event, so nothing will call this")
            elif full:
                if ":" in full:
                    owner, meth = full.split(":", 1)
                    out.append(f"{owner}.{meth} <- function({plist}) {{")
                    stack.append("method")
                elif "." in full:
                    owner, meth = full.rsplit(".", 1)
                    out.append(f"{owner}.{meth} <- function({plist}) {{")
                    stack.append("method")
                elif is_local_fn:
                    out.append(f"function {full}({plist}) {{")
                    scopes[-2].add(full)
                    stack.append("function")
                else:
                    out.append(f"::{full} <- function({plist}) {{")
                    globals_made.add(full)
                    stack.append("function")
            else:
                out.append(f"function({plist}) {{")
                stack.append("anon")
            line += sum(t[0] == "nl" for t in toks[i:k + 1])
            i = k + 1
            continue
        if tok == "if":
            out.append("if (")
            pending_close.append("if")
            i += 1
            continue
        if tok == "elseif":
            out.append("} else if (")
            pending_close.append("elseif")
            i += 1
            continue
        if tok == "then":
            out.append(") {")
            kind_open = pending_close.pop() if pending_close else "if"
            if kind_open == "if":
                stack.append("if")
                scopes.append(set())
            i += 1
            continue
        if tok == "else":
            out.append("} else {")
            i += 1
            continue
        if tok == "while":
            out.append("while (")
            pending_close.append("while")
            i += 1
            continue
        if tok == "for":
            j = sig_index(i + 1)
            k = j
            while k < len(toks) and toks[k][1] != "do":
                k += 1
            head = [t for t in toks[j:k] if t[0] not in ("ws", "nl", "comment")]
            names = []
            h = 0
            while h < len(head) and head[h][0] == "name" and head[h][1] != "in":
                names.append(head[h][1])
                if h + 1 < len(head) and head[h + 1][1] == ",":
                    h += 2
                    continue
                h += 1
                break
            rest = head[h:]
            scopes.append(set(names))
            if rest and rest[0][1] == "=":
                parts, cur, depth = [], [], 0
                for t in rest[1:]:
                    if t[1] in "([{":
                        depth += 1
                    elif t[1] in ")]}":
                        depth -= 1
                    if t[1] == "," and depth == 0:
                        parts.append(cur)
                        cur = []
                    else:
                        cur.append(t)
                parts.append(cur)
                conv = [_expr(x, fix) for x in parts]
                v = names[0]
                step = conv[2] if len(conv) > 2 else "1"
                cmp = ">=" if step.strip().startswith("-") else "<="
                out.append(f"for (local {v} = {conv[0]}; {v} {cmp} {conv[1]}; {v} += {step}) {{")
                if conv[0].strip() == "1" and conv[1].endswith(".len()"):
                    notes.append({"line": line, "message": f"loop from 1 to {conv[1]}: Squirrel arrays count "
                                  f"from 0, so run {v} from 0 to {conv[1]} - 1 if it indexes the array"})
            elif rest and rest[0][1] == "in":
                src = rest[1:]
                txt = _expr(src, fix)
                m = re.fullmatch(r"\s*(i?pairs)\s*\((.*)\)\s*", txt)
                if m:
                    txt = m.group(2)
                    if m.group(1) == "ipairs":
                        notes.append({"line": line, "message": "ipairs: Squirrel arrays count from 0, Lua's from 1"})
                else:
                    notes.append({"line": line, "message": "generic for over an iterator: rewrite by hand"})
                out.append(f"foreach ({', '.join(names)} in {txt}) {{")
            else:
                out.append("for (")
                note("unrecognised for loop")
            stack.append("for")
            line += sum(t[0] == "nl" for t in toks[i:k + 1])
            i = k + 1
            continue
        if tok == "do":
            if pending_close and pending_close[-1] == "while":
                pending_close.pop()
                out.append(") {")
                stack.append("while")
            else:
                out.append("{")
                stack.append("do")
            scopes.append(set())
            i += 1
            continue
        if tok == "repeat":
            out.append("do {")
            stack.append("repeat")
            scopes.append(set())
            i += 1
            continue
        if tok == "until":
            if stack and stack[-1] == "repeat":
                stack.pop()
                if len(scopes) > 1:
                    scopes.pop()
            j = i + 1
            cond = []
            while j < len(toks) and toks[j][0] != "nl":
                cond.append(toks[j])
                j += 1
            out.append(f"}} while (!({_expr(cond, fix).strip()}));")
            i = j
            continue
        if tok == "end":
            top = stack.pop() if stack else "do"
            if len(scopes) > 1:
                scopes.pop()
            out.append("});" if top == "handler" else "}")
            i += 1
            continue
        if tok == "require" and not is_local(tok):
            a = sig_index(i + 1)
            b = a + 1 if a < len(toks) and toks[a][1] == "(" else a
            b = sig_index(b)
            if b < len(toks) and toks[b][0] == "str":
                mod_name = toks[b][1][1:-1]
                if (mod_name.replace("\\", "/").split("/")[-1].lower() + ".lua") in BUNDLED:
                    c = sig_index(b + 1)
                    end_i = c if c < len(toks) and toks[c][1] == ")" and toks[a][1] == "(" else b
                    out.append(f"null /* TWEX: removed require of EOP's {mod_name} - not needed here */")
                    i = end_i + 1
                    continue
                notes.append({"line": line, "message": f"require {toks[b][1]}: a Lua module - convert it too and "
                              "require the .nut"})
            out.append("require")
            i += 1
            continue
        if tok in ("and", "or", "not", "nil"):
            out.append({"and": "&&", "or": "||", "not": "!", "nil": "null"}[tok])
            i += 1
            continue
        if tok in _KEYWORDS:
            if tok == "goto":
                note("goto has no Squirrel form")
            out.append(tok)
            i += 1
            continue
        # a dotted name: map known EOP and Lua-library calls
        j, chain = i, [tok]
        while True:
            a = sig_index(j + 1)
            if a < len(toks) and toks[a][1] == "." and sig(a + 1) and sig(a + 1)[0] == "name":
                b = sig_index(a + 1)
                chain.append(toks[b][1])
                j = b
            else:
                break
        dotted = ".".join(chain)
        for n_parts in (2, 1):
            if len(chain) < n_parts:
                continue
            key = ".".join(chain[:n_parts])
            if key in STD_MAP and not is_local(chain[0]):
                used_std.add(key)
                out.append(STD_MAP[key] + ("." + ".".join(chain[n_parts:]) if len(chain) > n_parts else ""))
                i = j + 1
                break
            if key in CALL_MAP and not is_local(chain[0]):
                sq, how = CALL_MAP[key]
                if exists(sq):
                    out.append("::" + sq + ("." + ".".join(chain[n_parts:]) if len(chain) > n_parts else ""))
                    owner, _dot, last = sq.rpartition(".")
                    sk = kinds.get((owner, last), "function" if not owner else "property")
                    a = sig_index(j + 1)
                    called = a < len(toks) and toks[a][1] == "("
                    if len(chain) == n_parts and sk == "property" and called:
                        b = sig_index(a + 1)
                        if b < len(toks) and toks[b][1] == ")":
                            j = b             # a Lua getter call -> a Squirrel property read
                    elif len(chain) == n_parts and sk == "function" and not called and owner:
                        out.append("()")      # a Lua field -> a Squirrel getter call
                    (mapped if how == "=" else approx).append({"line": line, "lua": key, "squirrel": sq})
                    if how == "?":
                        out.append(f" /* TWEX: {key} -> {sq}: check the arguments and result */")
                else:
                    out.append(dotted)
                    unmapped.append({"line": line, "lua": key})
                    out.append(f" /* TWEX: {key} has no {game.upper()} Squirrel equivalent */")
                i = j + 1
                break
        else:
            if chain[0] in _DROP_TABLES and not is_local(chain[0]):
                key = ".".join(chain[:2])
                unmapped.append({"line": line, "lua": key})
                a = sig_index(j + 1)
                call = dotted
                if a < len(toks) and toks[a][1] == "(":
                    depth, b = 0, a
                    while b < len(toks):
                        if toks[b][1] == "(":
                            depth += 1
                        elif toks[b][1] == ")":
                            depth -= 1
                            if depth == 0:
                                break
                        b += 1
                    call += "".join(t[1] for t in toks[a:b + 1])
                    line += sum(t[0] == "nl" for t in toks[a:b + 1])
                    j = b
                call = call.replace("*/", "* /").replace("\n", " ")
                out.append(f"null /* TWEX: removed {call} - no {game.upper()} Squirrel equivalent */")
                i = j + 1
                continue
            # a statement `name = value` makes a global in Lua; Squirrel needs `<-` for a new slot
            nxt_i = sig_index(j + 1)
            in_table = bool(stack) and stack[-1] == "table"
            if (len(chain) == 1 and at_line_start(i) and nxt_i < len(toks) and toks[nxt_i][1] == "="
                    and not is_local(tok) and not in_table):
                out.append(f"::{tok} <-")
                globals_made.add(tok)
                i = nxt_i + 1
                continue
            if len(chain) > 1 and (is_local(chain[0]) or chain[0] in ("eventData",)):
                for mname in chain[1:]:
                    if mname not in all_members:
                        lua_members.setdefault(mname, line)
            prev = sig(i - 1, -1)
            after_dot = bool(prev) and prev[1] in (".", ":", "::")
            if not after_dot and not is_local(chain[0]) and (chain[0] in script_globals or chain[0] in roots):
                dotted = "::" + dotted
            out.append(dotted)
            i = j + 1
            continue
        continue
    body = "".join(out)
    if stack:
        notes.append({"line": line, "message": f"{len(stack)} blocks left open: the Lua may not have parsed"})
    head = (f"// {name}.nut - converted by TWEX from EOP Lua for {game.upper()}. A DRAFT: review every "
            "\"TWEX:\" note,\n// then test in game. Lua counts arrays from 1 and Squirrel from 0, and "
            "integer division differs.\n\n")
    prelude = (_PRELUDE + "\n") if used_std - {"type"} else ""
    unknown = [{"member": k, "line": v} for k, v in sorted(lua_members.items(), key=lambda x: x[1])]
    return {"game": game, "output": head + prelude + body, "mapped": mapped, "approximate": approx,
            "unmapped": unmapped, "unknown_members": unknown, "notes": notes,
            "summary": {"mapped": len(mapped), "approximate": len(approx), "unmapped": len(unmapped),
                        "unknown_members": len(unknown), "notes": len(notes)}}


def _expr(toks: List[Tuple[str, str]], fix=None) -> str:
    """A Lua expression's tokens as Squirrel text: operators and literals, and names through fix()."""
    out = []
    prev = ""
    for kind, t in toks:
        if kind == "nl":
            continue
        if kind == "name" and fix and t not in _KEYWORDS and prev not in (".", ":"):
            out.append(fix(t))
            prev = t
            continue
        if kind not in ("ws",):
            prev = t
        if kind == "str":
            out.append(_sq_string(t))
        elif t == "~=":
            out.append("!=")
        elif t == "..":
            out.append("+")
        elif t in ("and", "or", "not", "nil"):
            out.append({"and": " && ", "or": " || ", "not": "!", "nil": "null"}[t])
        elif t == ":":
            out.append(".")
        elif kind == "ws":
            out.append(" ")
        else:
            out.append(t)
    text = re.sub(r"\s+", " ", "".join(out)).strip()
    return re.sub(r"#\s*((?:::)?[A-Za-z_][\w.]*)", r"\1.len()", text)
