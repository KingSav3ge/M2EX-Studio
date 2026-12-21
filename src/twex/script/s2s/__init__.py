"""TWEX's script converter: classic campaign text scripts to Squirrel that runs on M2EX and REX.

Rebuilt for TWEX from the Total War Script Converter by Warrior_Queen
(https://github.com/unlimited-fun-ship-it/totalwar-script-converter, CC BY-NC-SA 4.0 plus source
availability, the licence TWEX itself carries). Her parser (src/twex/vendor/twscript, unchanged) reads
the script; this module writes the Squirrel. Her own Squirrel target is a portable sketch: it calls
an `import()` and an `M2TWEOP.callConsole` that neither engine has, joins conditions with `and`,
which Quirrel does not read, and its event registration is a stub, so nothing it writes runs. This
writer targets the engines' real script API instead, and reads what each engine knows from TWEX's
engine facts (src/twex/ex/data/engine_facts.json, scanned from the engine source).

What the output stands on, from the engine source (src/game/scripting/sq/SqGame.cpp, built into both
games):
  * monitors become ::events.on handlers (it throws on an unknown name, so only events the game has
    are written);
  * a condition that needs no event trigger (I_TurnNumber, RandomPercent ...) goes to
    ::game.evaluateCondition. A Squirrel handler has NO trigger in scope (SCRIPT::current_activation
    is null there), so a condition that reads the event (FactionType, Trait ...) is written in
    Squirrel from the handler's payload; one with no Squirrel form is reported as an error;
  * commands go to ::game.runScriptCommand, the engine's own parser. Script counters stay in
    ::persistent, because the engine's counter commands assert without a running text script;
  * the top-level body becomes a generator resumed each campaignTick, so a `while` waits a tick per
    pass instead of freezing the game. Its progress is saved, so a loaded save doesn't repeat it.

M2EX and REX get separate output, each with its own runtime (runtime_m2ex.nut / runtime_rex.nut),
per the project rule that the two engines never share a patched script.

convert() returns the text and a report; nothing is written here.
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

HERE = Path(__file__).resolve().parent
VENDOR = HERE.parents[1] / "vendor" / "twscript"
GAMES = ("m2ex", "rex")
#: the profile of the vendored parser that reads each source dialect
SOURCES = ("m2tw-text", "rtw-text", "rex-text", "rr-text")

JOINERS = {"and": "&&", "&&": "&&", "or": "||", "||": "||"}
NEGATE = {"not", "!"}
COMPARE = {"=", "==", "!=", "<>", "<", "<=", ">", ">="}

# Counter commands, written in Squirrel (the engine's need a text script's scope).
COUNTER_CMDS = {"declare_counter", "declare_persistent_counter", "set_counter", "inc_counter", "add_counter",
                "abs_counter", "clamp_counter", "set", "counter_operation", "log_counter",
                "set_event_counter", "inc_event_counter"}
# Commands that pause a text script. The generator yields a tick for them (time is not measured).
WAIT_CMDS = {"wait", "campaign_wait", "battle_wait", "wait_for_battle_complete"}
# Script timers live in the text script's scope too, and there is no clock in the script API.
TIMER_CMDS = {"declare_timer", "restart_timer"}
TIMER_CONDS = {"i_timerelapsed"}

SEVERITIES = ("error", "warning", "info")


@dataclass
class Finding:
    line: int
    severity: str
    code: str
    text: str
    why: str

    def as_dict(self) -> dict:
        return {"line": self.line, "severity": self.severity, "code": self.code, "text": self.text, "why": self.why}


def _parser():
    if not (VENDOR / "totalwar_script_converter.py").is_file():
        raise ValueError(f"the script converter's parser isn't installed at {VENDOR}")
    if str(VENDOR) not in sys.path:
        sys.path.insert(0, str(VENDOR))
    import totalwar_script_converter as core
    return core


def _facts(game: str) -> Dict[str, Dict[str, dict]]:
    from ...ex import facts
    data = facts.load()
    g = data.get("games", {}).get(game, {})
    return {k: g.get(k, {}) or {} for k in ("events", "conditions", "commands")} | {"sq_events": set(g.get("sq_events", []))}


def runtime_text(game: str, namespace: str) -> str:
    return (HERE / f"runtime_{game}.nut").read_text(encoding="utf-8").replace("@NS@", namespace)


def sq_str(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t") + '"'


def _num(tok: str) -> Optional[str]:
    return tok if re.fullmatch(r"-?\d+(\.\d+)?", tok or "") else None


def _value(tok: str) -> str:
    """A counter operand: a number, or the name of a counter."""
    return _num(tok) or sq_str(tok)


def namespace_for(stem: str) -> str:
    ns = re.sub(r"[^A-Za-z0-9_]", "_", stem)
    return "s2s_" + (ns if ns else "script")


# ---------------------------------------------------------------------------
# conditions

def _tokens(text: str) -> List[str]:
    out = []
    for t in re.findall(r'"(?:\\.|[^"])*"|\S+', text):
        if t.startswith('"'):
            out.append(t)
            continue
        while t.startswith("(") and t != "(":
            out.append("(")
            t = t[1:]
        tail = []
        while t.endswith(")") and t != ")":
            tail.append(")")
            t = t[:-1]
        if t.startswith("!") and len(t) > 1 and t[1] != "=":
            out.append("!")
            t = t[1:]
        if t:
            out.append(t)
        out.extend(tail)
    return out


class _CondParser:
    """and/or/not/&&/||/! chains with RR's ( ) groups; && binds tighter than ||."""

    def __init__(self, toks: List[str]):
        self.t = toks
        self.i = 0

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else None

    def parse(self):
        node = self.orx()
        if self.peek() is not None:
            node = ("and", [node, self.orx()])      # stray tokens: keep them, joined by and
        return node

    def orx(self):
        parts = [self.andx()]
        while self.peek() is not None and self.peek().lower() in ("or", "||"):
            self.i += 1
            parts.append(self.andx())
        return parts[0] if len(parts) == 1 else ("or", parts)

    def andx(self):
        parts = [self.unary()]
        while self.peek() is not None and self.peek().lower() in ("and", "&&"):
            self.i += 1
            parts.append(self.unary())
        return parts[0] if len(parts) == 1 else ("and", parts)

    def unary(self):
        t = self.peek()
        if t is not None and t.lower() in NEGATE:
            self.i += 1
            return ("not", self.unary())
        if t == "(":
            self.i += 1
            node = self.orx()
            if self.peek() == ")":
                self.i += 1
            return node
        atom = []
        while self.peek() is not None and self.peek() not in ("(", ")") and self.peek().lower() not in JOINERS:
            atom.append(self.peek())
            self.i += 1
        return ("atom", atom)


@dataclass
class _Ctx:
    game: str
    facts: dict
    findings: List[Finding]
    ev: str = "e"           # the Squirrel name of the event in scope, or "null"
    event: str = ""         # the event name ("" outside a monitor)
    loop: str = ""          # the for_each kind in scope
    source: str = ""        # the source dialect
    line: int = 0


def _cmp_expr(lhs: str, op: str, rhs: str) -> str:
    return f"S.cmp({lhs}, {sq_str(op)}, {_num(rhs) or sq_str(rhs)})"


def _native(head: str, args: List[str], ctx: _Ctx) -> Optional[str]:
    """A Squirrel form for a condition that reads the event. None when there is none."""
    e = ctx.ev
    h = head.lower()
    a = args
    if h == "factiontype" and a:
        return f"(S.fac({e})?.name == {sq_str(a[0])})"
    if h == "factionislocal":
        return f"S.isLocal(S.fac({e}))"
    if h == "characterislocal":
        return f"S.isLocal(S.rec({e})?.faction)"
    if h == "settlementislocal":
        return f"S.isLocal(S.set({e})?.owner)"
    if h == "settlementname" and a:
        return f"(S.set({e})?.name == {sq_str(a[0])})"
    if h == "isfactionleader":
        return f"(S.rec({e})?.isLeader == true)"
    if h == "isfactionheir":
        return f"(S.rec({e})?.isHeir == true)"
    if h == "iscapital":
        return f"(S.set({e})?.isCapital == true)"
    if h == "governorinresidence":
        return f"(S.set({e})?.governor != null)"
    if h == "hasancillary" and a:
        return f"S.anc(S.rec({e}), {sq_str(a[0])})"
    if h in ("trait", "factionleadertrait") and len(a) >= 3 and a[1] in COMPARE:
        who = f"S.rec({e})" if h == "trait" else f"S.fac({e})?.leader"
        return _cmp_expr(f"S.trait({who}, {sq_str(a[0])})", a[1], a[2])
    if h == "treasury" and len(a) >= 2 and a[0] in COMPARE:
        return _cmp_expr(f"S.fac({e})?.money", a[0], a[1])
    if h == "hashiddenresource" and a:
        return f"S.hidden({e}, {sq_str(a[0])})"
    if h == "hasresource" and a and ctx.source == "rr-text":
        ctx.findings.append(Finding(ctx.line, "warning", "rr_hasresource", "HasResource " + a[0],
                                    "Rome Remastered's HasResource also matches hidden resources; the conversion "
                                    "tests the hidden resource only, because Squirrel can't read a trade "
                                    "resource's name (give the EDB to sort them)"))
        return f"S.hidden({e}, {sq_str(a[0])})"
    if h == "unittype" and a and ctx.loop == "":
        return f"(S.get({e}, \"unitType\")?.name == {sq_str(' '.join(a).strip(chr(34)))})"
    return None


def _atom(words: List[str], neg: bool, line: int, ctx: _Ctx) -> str:
    ctx.line = line
    if not words:
        return "true"
    head, args = words[0], words[1:]
    text = " ".join(words)
    h = head.lower()
    conds = ctx.facts["conditions"]
    known = {k.lower(): (k, v) for k, v in conds.items()}
    expr = None
    if h == "i_comparecounter" and len(args) >= 3 and args[1] in COMPARE:
        expr = _cmp_expr(f"S.counter({sq_str(args[0])})", args[1], args[2])
    elif h in ("i_eventcounter", "eventcounter") and len(args) >= 3 and args[1] in COMPARE:
        expr = _cmp_expr(f"S.ecounter({sq_str(args[0])})", args[1], args[2])
    elif h == "truecondition":
        expr = "true"
    elif h in TIMER_CONDS:
        ctx.findings.append(Finding(line, "error", "timer", text, "script timers need a running text script and "
                                    "the Squirrel API has no clock; reads false"))
        expr = "false"
    elif h not in known:
        ctx.findings.append(Finding(line, "error", "condition_unknown", text,
                                    f"{ctx.game.upper()} has no condition {head}; reads false"))
        expr = "false"
    else:
        name, info = known[h]
        if info.get("implemented") is False:
            ctx.findings.append(Finding(line, "warning", "condition_stub", text,
                                        f"{ctx.game.upper()} reads {name} but doesn't implement it"))
        needs = (info.get("requires") or "").strip()
        if not needs:
            line_text = " ".join([name] + args)
            expr = f"S.cond({sq_str(line_text)})"
        else:
            expr = _native(name, args, ctx)
            if expr is None:
                line_text = " ".join([name] + args)
                ctx.findings.append(Finding(line, "error", "needs_trigger", text,
                                            f"{name} reads the event ({needs}) and TWEX has no Squirrel form for "
                                            "it. Builds with the engine's trigger-scope change "
                                            "(::game.evaluateConditionAt) answer it right; older builds give a "
                                            "Squirrel script no trigger, so there it reads false"))
                expr = f"S.condT({ctx.ev}, {sq_str(line_text)})"
    return f"!({expr})" if neg else expr


def _cond_node(node, line: int, ctx: _Ctx) -> str:
    kind = node[0]
    if kind == "atom":
        words = node[1]
        neg = False
        while words and words[0].lower() in NEGATE:      # 'not' read inside the atom by the engine
            neg, words = not neg, words[1:]
        return _atom(words, neg, line, ctx)
    if kind == "not":
        return f"!({_cond_node(node[1], line, ctx)})"
    sep = " && " if kind == "and" else " || "
    return "(" + sep.join(_cond_node(n, line, ctx) for n in node[1]) + ")"


def conditions_expr(conditions, ctx: _Ctx, source: str) -> str:
    """The Squirrel expression for a block's condition lines."""
    if not conditions:
        return "true"
    text = " ".join(c.text for c in conditions)
    toks = _tokens(text)
    if toks and toks[0].lower() in ("and", "&&"):
        toks = toks[1:]
    line = conditions[0].line.number
    if source == "m2tw-text" and any(t.lower() in ("or", "||") for t in toks):
        ctx.findings.append(Finding(line, "warning", "or_in_m2", text, "Medieval II's condition sets join with "
                                    "and only; the original never read this 'or' as or. The conversion does"))
    return _cond_node(_CondParser(toks).parse(), line, ctx)


# ---------------------------------------------------------------------------
# the writer

class Writer:
    def __init__(self, game: str, source: str, src_name: str, source_lines: bool = False):
        if game not in GAMES:
            raise ValueError(f"no game {game}; games: {', '.join(GAMES)}")
        self.game = game
        self.source = source
        self.src_name = src_name
        self.source_lines = source_lines
        self.facts = _facts(game)
        self.findings: List[Finding] = []
        self.out: List[str] = []
        self.monitors = 0
        self.steps = 0
        self.counts = {"monitors": 0, "conditions": 0, "commands": 0}
        self._cmd_lower = {k.lower(): k for k in self.facts["commands"]}
        self._events = {k.lower(): k for k in self.facts["sq_events"]}

    def note(self, line: int, severity: str, code: str, text: str, why: str):
        self.findings.append(Finding(line, severity, code, text, why))

    def ctx(self, ev: str = "null", event: str = "", loop: str = "") -> _Ctx:
        return _Ctx(self.game, self.facts, self.findings, ev, event, loop, self.source)

    def w(self, ind: int, s: str):
        self.out.append("    " * ind + s)

    def src(self, ind: int, line):
        if self.source_lines and line is not None and line.number:
            self.w(ind, f"// {Path(line.file).name if line.file else self.src_name}:{line.number}")

    # -- statements -------------------------------------------------------
    def block(self, items, ind: int, ctx: _Ctx, top: bool, mon: str = ""):
        for node in items:
            self.node(node, ind, ctx, top, mon)

    def node(self, node, ind: int, ctx: _Ctx, top: bool, mon: str):
        core = _parser()
        if isinstance(node, core.Command):
            if node.name.lower() in ("end_script", "wait_monitors"):
                return              # the monitors stay registered; nothing to run
            self.counts["commands"] += 1
            if top is True:
                self.steps += 1
                n = self.steps
                self.src(ind, node.line)
                self.w(ind, f"if (S.todo({n})) {{")
                self.command(node, ind + 1, ctx, top, mon)
                self.w(ind + 1, f"S.done({n})")
                self.w(ind, "}")
            else:
                self.src(ind, node.line)
                self.command(node, ind, ctx, top, mon)
            return
        kind = node.kind
        if kind == "monitor":
            self.monitor(node, ind, top)
            return
        self.counts["conditions"] += len(node.conditions)
        if top is True:
            self.steps += 1
            n = self.steps
            self.src(ind, node.line)
            self.w(ind, f"if (S.todo({n})) {{")
            self.control(node, ind + 1, ctx, top, mon)
            self.w(ind + 1, f"S.done({n})")
            self.w(ind, "}")
        else:
            self.src(ind, node.line)
            self.control(node, ind, ctx, top, mon)

    def control(self, node, ind: int, ctx: _Ctx, top: bool, mon: str):
        kind = node.kind
        if kind == "if":
            cond = conditions_expr(node.conditions, ctx, self.source)
            self.w(ind, f"if ({'!' if node.negated else ''}({cond})) {{")
            self.block(node.commands, ind + 1, ctx, "inner" if top else False, mon)
            if node.else_block is not None:
                self.w(ind, "} else {")
                self.block(node.else_block.commands, ind + 1, ctx, "inner" if top else False, mon)
            self.w(ind, "}")
        elif kind == "while":
            cond = conditions_expr(node.conditions, ctx, self.source)
            test = f"{'!' if node.negated else ''}({cond})"
            if node.holding or not top:
                if not node.holding:
                    self.note(node.line.number, "warning", "while_in_monitor", node.line.text,
                              "a while inside a monitor can't wait for later ticks in Squirrel: it runs at once, "
                              "at most 10000 passes")
                self.w(ind, "for (local __n = 0; __n < 10000 && " + test + "; __n++) {")
                self.block(node.commands, ind + 1, ctx, "inner" if top else False, mon)
                self.w(ind, "}")
            else:
                self.w(ind, f"while ({test}) {{")
                self.block(node.commands, ind + 1, ctx, "inner", mon)
                self.w(ind + 1, "yield null")
                self.w(ind, "}")
        elif kind == "for":
            self.for_each(node, ind, ctx, top, mon)
        else:
            self.note(node.line.number, "error", "block_unknown", node.line.text, f"no conversion for a {kind} block")

    def for_each(self, node, ind: int, ctx: _Ctx, top, mon: str):
        words = node.for_header.split()
        what = words[0].lower() if words else ""
        rest = [w.lower() for w in words[1:]]
        scope = None
        if what == "faction":
            src = "S.factions()"
        elif what in ("settlement", "character"):
            fn = "S.settlements" if what == "settlement" else "S.characters"
            if not rest or rest == ["in", "world"]:
                src = f"{fn}(null)"
            elif len(rest) >= 2 and rest[0] == "in" and rest[1] == "faction":
                name = words[3] if len(words) > 3 else "local"
                src = f"{fn}(S.namedFaction({sq_str(name)}))"
            elif len(rest) >= 2 and rest[0] == "in":
                name = words[2]
                src = f"{fn}(S.namedFaction({sq_str(name)}))"
            else:
                src = None
        else:
            src = None
        if src is None:
            self.note(node.line.number, "error", "for_each_unknown", node.line.text,
                      "TWEX can't convert this for_each yet (faction, settlement and character loops only); "
                      "the loop is left out")
            self.w(ind, f"// left out: for_each {node.for_header}")
            return
        kind = "faction" if what == "faction" else what
        var = f"__{kind[0]}{ind}"
        ev = f"__e{ind}"
        self.w(ind, f"foreach ({var} in {src}) {{")
        self.w(ind + 1, f"local {ev} = S.scope({sq_str(kind)}, {var})")
        inner = self.ctx(ev, ctx.event, kind)
        self.block(node.commands, ind + 1, inner, "inner" if top else False, mon)
        self.w(ind, "}")

    def monitor(self, node, ind: int, top):
        self.monitors += 1
        self.counts["monitors"] += 1
        self.counts["conditions"] += len(node.conditions)
        mid = f"L{node.line.number}" if node.line.number else f"M{self.monitors}"
        if node.header:
            ev = self._events.get(node.header.lower())
            info = None
            for k, v in self.facts["events"].items():
                if k.lower() == node.header.lower():
                    info = v
            if ev is None:
                self.note(node.line.number, "error", "event_unknown", node.line.text,
                          f"{self.game.upper()} has no event {node.header} (::events.on would throw and stop "
                          "the script); the monitor is left out")
                self.w(ind, f"// left out: monitor_event {node.header} (no such event on {self.game.upper()})")
                return
            if info and info.get("stub"):
                self.note(node.line.number, "warning", "event_never_fires", node.line.text,
                          f"{self.game.upper()} accepts {ev} but never fires it (an RR stub)")
        else:
            ev = "campaignTick"
        ctx = self.ctx("e", ev)
        cond = conditions_expr(node.conditions, ctx, self.source)
        self.src(ind, node.line)
        self.w(ind, f"S.monitor({sq_str(mid)}, {sq_str(ev)}, function(e) {{")
        if cond != "true":
            self.w(ind + 1, f"if (!({cond})) return")
        self.block(node.commands, ind + 1, ctx, False, mid)
        self.w(ind, "})")
        if not top:
            self.note(node.line.number, "info", "nested_monitor", node.line.text,
                      "a monitor inside a block is registered when the block runs, as the text script does")

    # -- commands ---------------------------------------------------------
    def command(self, cmd, ind: int, ctx: _Ctx, top, mon: str):
        name = cmd.name
        low = name.lower()
        args = cmd.args
        words = args.split()
        line = cmd.line.number
        text = cmd.line.text
        in_body = bool(top)          # the top-level body (a generator), or a block inside it
        if low in ("end_script", "wait_monitors"):
            return
        if low == "terminate_monitor":
            if mon:
                self.w(ind, f"S.end({sq_str(mon)})")
                self.w(ind, "return")
            else:
                self.note(line, "warning", "terminate_outside_monitor", text, "terminate_monitor outside a monitor; left out")
            return
        if low == "terminate_script":
            self.w(ind, "S.stop()")
            self.w(ind, "return")
            return
        if low in ("return", "break"):
            self.w(ind, low)
            return
        if low in ("goto", "set_label"):
            self.note(line, "error", "goto", text, "Squirrel has no goto; rewrite this part by hand")
            self.w(ind, f"// left out: {text}")
            return
        if low in WAIT_CMDS:
            if in_body:
                self.note(line, "warning", "wait", text, "waits one tick, not the time given: the script API has no clock")
                self.w(ind, "yield null")
            else:
                self.note(line, "warning", "wait_in_monitor", text, "a monitor can't wait in Squirrel; left out")
            return
        if low in TIMER_CMDS:
            self.note(line, "error", "timer", text, "script timers need a running text script; left out")
            self.w(ind, f"// left out: {text}")
            return
        if low in COUNTER_CMDS:
            self.counter(cmd, ind, low, words)
            return
        if low == "console_command":
            verb, _, rest = args.partition(" ")
            self.w(ind, f"S.console({sq_str(verb)}, {sq_str(rest.strip())})")
            return
        real = self._cmd_lower.get(low)
        if real is None:
            self.note(line, "error", "command_unknown", text, f"{self.game.upper()} has no script command {name}; the "
                      "call is kept and logs a refusal")
            real = name
        else:
            info = self.facts["commands"].get(real) or {}
            if info.get("implemented") is False:
                self.note(line, "warning", "command_stub", text, f"{self.game.upper()} reads {real} but doesn't implement it")
        sub = None
        if re.search(r"(^|[\s,{])(local|this)([\s,}]|$)", args):
            sub = self._local_args(real, args, ctx)
            if sub is None:
                self.note(line, "warning", "local_target", text, "`local`/`this` names the event's subject. Builds "
                          "with the engine's trigger-scope change resolve it; older builds run it with no subject")
        if cmd.block:
            body = "\r\n".join(l.text.strip() for l in cmd.block)
            args = (args + " " if args else "") + "{\r\n" + body + "\r\n}"
            self.note(line, "info", "block_command", text, "the { } block is passed to the engine's parser as written")
        if low == "spawn_army":
            self.note(line, "warning", "spawn_army", text, "spawn_army's lines are passed to the engine's parser as one "
                      "command (checked in the source, not yet in game)")
        if sub is not None and not cmd.block:
            self.w(ind, f"S.cmd({sq_str(real)}, @() {sub})")
        elif re.search(r"(^|[\s,{])(local|this)([\s,}]|$)", args) and ctx.ev != "null":
            self.w(ind, f"S.cmdIn({ctx.ev}, {sq_str(real)}, {sq_str(args)})")
        else:
            self.w(ind, f"S.cmd({sq_str(real)}, {sq_str(args)})")

    def _local_args(self, real: str, args: str, ctx: _Ctx) -> Optional[str]:
        """A Squirrel expression for the arguments with `local` replaced by the name it stands for: a
        settlement or faction named first, or the factions { local, } list. None when TWEX can't tell."""
        if ctx.ev == "null":
            return None
        params = ((self.facts["commands"].get(real) or {}).get("params") or "").lower()
        first = re.split(r"[\s,<>/]+", params.strip("<> "))[0] if params else ""
        m = re.match(r"(local|this)(?=[\s,]|$)", args)
        if m:
            fn = {"settlement": "S.sname", "faction": "S.fname"}.get(first)
            if fn is None:
                return None
            rest = args[m.end():]
            if re.search(r"(^|[\s,{])(local|this)([\s,}]|$)", rest):
                return None
            return f"{fn}({ctx.ev}) + {sq_str(rest)}"
        m = re.search(r"(factions\s*\{[^}]*?)(?<![\w])(local)(?![\w])", args)
        if m and not re.search(r"(^|[\s,{])(local|this)([\s,}]|$)", args[:m.start(2)] + args[m.end(2):]):
            return f"{sq_str(args[:m.start(2)])} + S.fname({ctx.ev}) + {sq_str(args[m.end(2):])}"
        return None

    def counter(self, cmd, ind: int, low: str, words: List[str]):
        line, text = cmd.line.number, cmd.line.text
        if low in ("declare_counter", "declare_persistent_counter") and words:
            self.w(ind, f"S.declare({sq_str(words[0])})")
        elif low == "set_counter" and len(words) >= 2:
            self.w(ind, f"S.setc({sq_str(words[0])}, {_value(words[1])})")
        elif low in ("inc_counter", "add_counter") and len(words) >= 2:
            self.w(ind, f"S.incc({sq_str(words[0])}, {_value(words[1])})")
        elif low == "abs_counter" and words:
            n = sq_str(words[0])
            self.w(ind, f"if (S.counter({n}) < 0) S.setc({n}, -S.counter({n}))")
        elif low == "clamp_counter" and len(words) >= 3:
            n = sq_str(words[0])
            self.w(ind, f"S.setc({n}, S.op(S.op({n}, \"max\", {_value(words[1])}), \"min\", {_value(words[2])}))")
        elif low in ("set", "counter_operation") and len(words) >= 3 and words[1] == "=":
            dst = sq_str(words[0])
            if len(words) >= 5:
                self.w(ind, f"S.setc({dst}, S.op({_value(words[2])}, {sq_str(words[3])}, {_value(words[4])}))")
            else:
                self.w(ind, f"S.setc({dst}, S.val({_value(words[2])}))")
        elif low == "log_counter" and words:
            n = words[-1]
            self.w(ind, f"S.log({sq_str(n + ' = ')} + S.counter({sq_str(n)}))")
        elif low == "set_event_counter" and len(words) >= 2:
            v = _num(words[1]) or f"S.ecounter({sq_str(words[1])})"
            self.w(ind, f"S.esetc({sq_str(words[0])}, {v})")
        elif low == "inc_event_counter" and len(words) >= 2:
            n = sq_str(words[0])
            self.w(ind, f"S.esetc({n}, S.ecounter({n}) + {_value(words[1])})")
        else:
            self.note(line, "error", "counter_syntax", text, "couldn't read this counter command; left out")
            self.w(ind, f"// left out: {text}")

    # -- the file ---------------------------------------------------------
    def write(self, root, namespace: str) -> str:
        head = [
            f"// {Path(self.src_name).name} converted for {self.game.upper()} by TWEX (twex script convert).",
            "// The text script's monitors are ::events.on handlers; its top-level body runs once per campaign,",
            "// a tick at a time, and its progress and counters are saved in ::persistent." + namespace + ".",
            "// What didn't convert exactly is in the conversion report. Remove the text script from the mod,",
            "// or both run.",
            "",
        ]
        self.out = []
        self.block(root.commands, 1, self.ctx("null"), True)
        self.w(1, "yield null      // makes the body a generator even when it never waits")
        body = self.out
        self.out = []
        text = "\n".join(head) + runtime_text(self.game, namespace) + "\n\n"
        text += "local function __body() {\n" + "\n".join(body) + "\n}\n\nS.run(__body)\n"
        return text


def convert(src, game: str, source: Optional[str] = None, edb: Optional[str] = None,
            resources: Optional[str] = None, source_lines: bool = False, namespace: Optional[str] = None) -> dict:
    """Convert one campaign text script for one engine. Returns the Squirrel and the report."""
    core = _parser()
    src = Path(src)
    if not src.is_file():
        raise ValueError(f"no script at {src}")
    if game not in GAMES:
        raise ValueError(f"no game {game}; games: {', '.join(GAMES)}")
    source = source or ("m2tw-text" if game == "m2ex" else "rtw-text")
    if source not in SOURCES:
        raise ValueError(f"no source dialect {source}; dialects: {', '.join(SOURCES)}")
    fx = _facts(game)
    heads = {k.lower() for k in fx["conditions"]} | {"and", "or", "not", "&&", "||", "!", "(", ")"}
    from twscript_profile import get_profile
    heads |= set(get_profile(source).parser_condition_heads() or ())
    try:
        root, lines, included = core.parse_file(str(src), heads)
    except core.ParseError as e:
        raise ValueError(f"{src.name}: {e}")
    hidden = 0
    if source == "rr-text":
        from twscript_data import load_data_context
        from twscript_text import TransformResult, transform_conditions
        data = load_data_context(edb=edb, resources=resources)
        tr = TransformResult()
        transform_conditions(root, "rr-text", "rex-squirrel", data.hidden_resources, tr)
        hidden = tr.hidden_mapped
    w = Writer(game, source, src.name, source_lines)
    if source == "rr-text" and not (edb or resources):
        w.note(0, "warning", "hidden_resources", "", "Rome Remastered's HasResource also matches hidden resources; "
               "give the EDB or descr_sm_resources.txt so those become HasHiddenResource")
    ns = namespace or namespace_for(src.stem)
    text = w.write(root, ns)
    findings = [f.as_dict() for f in sorted(w.findings, key=lambda f: (SEVERITIES.index(f.severity), f.line))]
    by = {s: sum(1 for f in findings if f["severity"] == s) for s in SEVERITIES}
    report = {"source": src.name, "game": game, "dialect": source, "namespace": ns,
              "source_lines": len(lines), "output_lines": text.count("\n"), **w.counts,
              "included": included, "hidden_mapped": hidden, "errors": by["error"], "warnings": by["warning"],
              "findings": findings}
    return {"output": text, "report": report, "extension": ".nut"}
