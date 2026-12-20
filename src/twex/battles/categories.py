"""descr_custom_battle_categories.txt, read the way the M2EX/REX parser reads
it (its errors stop the file loading, so every category after it is lost).

    name                         one word
    {
        inverse | hidden | label KEY | tooltip KEY     first, in that order, each once
        unit_type { category X  class Y }   mount { type X  class Y }   engine { type X  class Y }
        unit <EDU type>
        limit N { ...the same entries...  faction <name> <N> }
        limit_per_unit N [{ ... }]
        battle_setup { max_money N [shared_budget|individual_budget] | max_exp | max_attack | max_defense:
                       a number, or { default N  faction <name> N } }
    }

Written for this project.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

HEADER = ("inverse", "hidden", "label", "tooltip")
ENTRY = ("unit_type", "mount", "engine", "unit", "limit", "limit_per_unit", "battle_setup")
SETUP = {"max_money": 0x7FFFFFFF, "max_exp": 9, "max_attack": 3, "max_defense": 3}
UNIT_CATEGORIES = ("infantry", "cavalry", "siege", "handler", "ship", "non_combatant")
UNIT_CLASSES = ("light", "heavy", "missile", "spearmen", "skirmish")


@dataclass
class Category:
    name: str
    line: int
    end_line: int = 0
    header: Dict[str, str] = field(default_factory=dict)
    units: List[Tuple[str, int]] = field(default_factory=list)          # every 'unit' line, in limits too
    unit_types: List[Tuple[str, str, int]] = field(default_factory=list)  # (category|class, value, line)
    factions: List[Tuple[str, int]] = field(default_factory=list)
    limits: List[Tuple[str, int, int]] = field(default_factory=list)    # (limit|limit_per_unit, n, line)
    setup: Dict[str, str] = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {"name": self.name, "line": self.line, "header": self.header, "units": [u for u, _l in self.units],
                "unit_types": [f"{k} {v}" for k, v, _l in self.unit_types],
                "limits": [{"kind": k, "n": n, "line": ln} for k, n, ln in self.limits], "battle_setup": self.setup}


@dataclass
class CategoryFile:
    categories: List[Category] = field(default_factory=list)
    errors: List[Tuple[int, str]] = field(default_factory=list)     # (line, message): each stops the file
    stopped_at: Optional[int] = None


def _tokens(text: str):
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.split(";", 1)[0].strip()
        if line:
            yield n, line


def parse(text: str) -> CategoryFile:
    cf = CategoryFile()
    lines = list(_tokens(text))
    i = 0

    def err(n, msg):
        cf.errors.append((n, msg))
        cf.stopped_at = n

    while i < len(lines):
        n, line = lines[i]
        if line in ("{", "}"):
            err(n, "expected a category name")
            return cf
        if len(line.split()) != 1:
            err(n, f"category name '{line}' must be one word (underscores instead of spaces)")
            return cf
        cat = Category(line, n)
        i += 1
        if i >= len(lines) or lines[i][1] != "{":
            err(n, f"expected '{{' to open category '{line}'")
            return cf
        i += 1
        k = 0
        while i < len(lines):
            n2, l2 = lines[i]
            w = l2.split()
            if w[0] in HEADER:
                pos = HEADER.index(w[0])
                if pos < k:
                    err(n2, f"'{w[0]}' in '{cat.name}' is out of order: inverse, hidden, label and tooltip come "
                            "first, in that order, each once")
                    return cf
                k = pos + 1
                cat.header[w[0]] = " ".join(w[1:]) or "yes"
                if w[0] in ("label", "tooltip") and len(w) < 2:
                    err(n2, f"expected a text key after '{w[0]}' in '{cat.name}'")
                    return cf
                i += 1
                continue
            break
        depth = 1
        stack = ["category"]
        while i < len(lines):
            n2, l2 = lines[i]
            w = l2.split()
            head = w[0]
            if head == "}":
                depth -= 1
                stack.pop()
                if depth == 0:
                    cat.end_line = n2
                    i += 1
                    break
            elif head == "{":
                depth += 1
                stack.append(stack[-1] + "+")
            elif head in HEADER and stack[-1] == "category":
                err(n2, f"'{head}' in '{cat.name}' is out of order: inverse, hidden, label and tooltip come first")
                return cf
            elif head in ("unit_type", "mount", "engine"):
                stack_next = head
                if len(w) > 1 and w[1] == "{":
                    depth += 1
                    stack.append(stack_next)
                elif i + 1 < len(lines) and lines[i + 1][1] == "{":
                    depth += 1
                    stack.append(stack_next)
                    i += 1
                else:
                    err(n2, f"expected '{{' after '{head}' in '{cat.name}'")
                    return cf
            elif head in ("category", "class", "type") and stack[-1] in ("unit_type", "mount", "engine"):
                if len(w) < 2:
                    err(n2, f"'{head}' needs a value in '{cat.name}'")
                    return cf
                cat.unit_types.append((f"{stack[-1]} {head}", w[1], n2))
            elif head == "unit":
                name = l2[4:].strip()
                if not name:
                    err(n2, f"'unit' needs a unit type in '{cat.name}'")
                    return cf
                cat.units.append((name, n2))
            elif head in ("limit", "limit_per_unit"):
                if len(w) != 2 or not w[1].isdigit():
                    err(n2, f"expected '{head} <number>' in '{cat.name}'")
                    return cf
                cat.limits.append((head, int(w[1]), n2))
                if i + 1 < len(lines) and lines[i + 1][1] == "{":
                    depth += 1
                    stack.append(head)
                    i += 1
                elif head == "limit":
                    err(n2, f"expected '{{' after 'limit' in '{cat.name}'")
                    return cf
            elif head == "faction":
                if len(w) < 2:
                    err(n2, f"expected 'faction <name> <number>' in '{cat.name}'")
                    return cf
                cat.factions.append((w[1], n2))
            elif head == "battle_setup":
                if len(w) > 1 and w[1] != "{":
                    err(n2, f"unexpected text after 'battle_setup' in '{cat.name}'")
                    return cf
                if len(w) == 1:
                    if i + 1 >= len(lines) or lines[i + 1][1] != "{":
                        err(n2, f"expected '{{' after 'battle_setup' in '{cat.name}'")
                        return cf
                    i += 1
                depth += 1
                stack.append("battle_setup")
            elif head in SETUP and stack[-1] == "battle_setup":
                if head in cat.setup:
                    err(n2, f"'{head}' appears twice in battle_setup of '{cat.name}'")
                    return cf
                val = " ".join(w[1:])
                if not val:
                    if i + 1 < len(lines) and lines[i + 1][1] == "{":
                        depth += 1
                        stack.append("cap")
                        i += 1
                        val = "{per faction}"
                    else:
                        err(n2, f"expected a number or '{{' after '{head}' in '{cat.name}'")
                        return cf
                else:
                    num = w[1]
                    if not num.isdigit() or int(num) > SETUP[head]:
                        err(n2, f"expected a number 0-{SETUP[head]} for '{head}' in '{cat.name}'")
                        return cf
                    if len(w) > 2 and (head != "max_money" or w[2] not in ("shared_budget", "individual_budget")):
                        err(n2, f"unexpected text after '{head} {num}' in '{cat.name}'")
                        return cf
                cat.setup[head] = val
            elif head == "default" and stack[-1] == "cap":
                pass
            elif stack[-1] == "battle_setup":
                err(n2, f"expected max_money, max_exp, max_attack or max_defense in battle_setup of '{cat.name}'")
                return cf
            i += 1
        if depth != 0:
            err(cat.line, f"category '{cat.name}' is not closed with '}}'")
            cf.categories.append(cat)
            return cf
        cf.categories.append(cat)
    return cf


def block_text(name: str, label: str = "", tooltip: str = "", units: List[str] = (), unit_types: List[Tuple[str, str]] = (),
               limits: List[dict] = (), setup: Optional[Dict[str, object]] = None, hidden: bool = False,
               inverse: bool = False) -> List[str]:
    """A category as lines, laid out as the shipped file is."""
    out = [name, "{"]
    if inverse:
        out.append("\tinverse")
    if hidden:
        out.append("\thidden")
    if label:
        out.append(f"\tlabel \t{label}")
    if tooltip:
        out.append(f"\ttooltip {tooltip}")
    if unit_types:
        out += ["\tunit_type", "\t{"] + [f"\t\t{k} \t{v}" for k, v in unit_types] + ["\t}"]
    out += [f"\tunit \t{u}" for u in units]
    for lim in limits:
        out += [f"\t{lim.get('kind', 'limit')} {int(lim['n'])}", "\t{"]
        out += [f"\t\tunit \t{u}" for u in lim.get("units", [])]
        if lim.get("unit_types"):
            out += ["\t\tunit_type", "\t\t{"] + [f"\t\t\t{k} \t{v}" for k, v in lim["unit_types"]] + ["\t\t}"]
        out.append("\t}")
    if setup:
        out += ["\tbattle_setup", "\t{"] + [f"\t\t{k} {v}" for k, v in setup.items()] + ["\t}"]
    out.append("}")
    return out
