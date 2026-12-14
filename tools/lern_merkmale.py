#!/usr/bin/env python3
"""Woran eine Kreatur eine Kampffertigkeit lernt: Element und Waffen-Tags.

    python3 tools/lern_merkmale.py            # schreibt die Metadaten
    python3 tools/lern_merkmale.py --pruefen  # nur zeigen

Vorgabe Nikolai (14.12.2026): welche Kampffertigkeit man lernt, haengt vom
Element der Kreatur, von der benutzten Waffe und von den Tags dieser Waffe
ab; vom Gegner nur wenig.  Das Werkzeug schreibt dazu je Fertigkeit in
prophecy/data/skills/combat_skill_metadata.yml:

* `learn_elements`: die Elemente der Kreatur, die sie lernen.  Hat die
  Fertigkeit `element_tags`, sind es diese.  Sonst zwei, abgeleitet aus
  ihrer Aspekt-Marke (shock -> air, ice -> water, fire -> fire,
  shadow/psychic/holy -> aether) und ihrer Kategorie.
* `teach_weapon_tags`: zwei Tags der Waffe (aus
  prophecy/data/tags/items/universal_tags.txt und item_only_tags.txt), die
  sie lehren, thematisch aus der Spielweise (bleed_on_hit -> jagged,
  stagger_chance -> heavy, critical_chance_bonus -> precise ...).

Die Waffenklasse selbst steht schon in `item_name_required`.  Gewaehlt wird
je Fertigkeit das erste thematische Paar, das bei gleichem Element und
gleicher Waffe noch keine andere Fertigkeit traegt; so legen Element, Waffe
und Waffen-Tags die Fertigkeit fast immer fest.  Wiederholbar: vorhandene
Zeilen werden ersetzt, das Ergebnis haengt nur von den Metadaten ab.
"""
import collections
import itertools
import os
import re
import sys

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
META = os.path.join(ROOT, "prophecy/data/skills/combat_skill_metadata.yml")
TAGDATEIEN = ("prophecy/data/tags/items/universal_tags.txt", "prophecy/data/tags/items/item_only_tags.txt")
ELEMENTE = ["fire", "water", "earth", "air", "aether"]

SKILLS = yaml.safe_load(open(META, encoding="utf-8"))["skills"]
WTAGS = []
for pfad in TAGDATEIEN:
    for zeile in open(os.path.join(ROOT, pfad), encoding="utf-8"):
        w = zeile.strip()
        if w and not w.startswith("#") and w not in WTAGS:
            WTAGS.append(w)

ASPEKT_ELEMENT = {"shock_aspect": "air", "ice_aspect": "water", "fire_aspect": "fire", "burn_on_hit": "fire",
                  "shadow_aspect": "aether", "psychic_aspect": "aether", "holy_aspect": "aether"}
KATEGORIE_ELEMENTE = {
    "melee_strike": ["fire", "earth"], "melee_finesse": ["air", "water"], "melee_heavy": ["earth", "fire"],
    "ranged": ["air", "water"], "mobility": ["air", "aether"], "defense": ["earth", "water"],
    "beast": ["earth", "fire"], "nature": ["earth", "water"], "tech": ["air", "fire"],
    "arcane": ["aether", "water"], "cataclysm": ["fire", "aether"], "realmbreaker": ["aether", "earth"],
    "elemental": ["water", "fire"],
}
# Spielweise -> Waffen-Tags, in Vorrangreihenfolge
SPIEL = {
    "bleed_on_hit": ["jagged", "sharp"], "stagger_chance": ["heavy", "massive"], "critical_chance_bonus": ["precise", "sharp"],
    "damage_multiplier": ["forceful", "brutal"], "flat_damage_bonus": ["hard", "rigid"], "short_cooldown": ["light", "mobile"],
    "long_cooldown": ["massive", "heavy"], "medium_cooldown": ["medium", "solid"], "tank": ["shielding", "hardened"],
    "defensive": ["warded", "shielding"], "on_defend": ["rigid", "robust"], "duelist": ["polished", "precise"],
    "hit_and_run": ["light", "flexible"], "opener": ["smooth", "fine"], "finisher": ["brutal", "terrifying"],
    "aggressive": ["forceful", "rough"], "fire_aspect": ["hot", "charred"], "burn_on_hit": ["hot", "charred"],
    "ice_aspect": ["cold", "misty"], "shock_aspect": ["charged", "shrieking"], "shadow_aspect": ["dark", "cursed"],
    "psychic_aspect": ["focusing", "enchanted"], "holy_aspect": ["holy", "blessed"], "neutral_aspect": ["plain", "smooth"],
    "poison_on_hit": ["cursed", "profane"], "dodge_bonus": ["light", "elastic"], "parry_bonus": ["rigid", "polished"],
    "counter_attack": ["disruptive", "forceful"], "on_flanking": ["mobile", "fleeting"], "on_critical_hit": ["precise", "fine"],
    "on_riposte": ["flexible", "polished"], "range_focused": ["guiding", "light"], "melee_focused": ["hard", "solid"],
    "on_attack": ["rough", "coarse"], "balanced": ["medium", "smooth"],
}
KATEGORIE_TAGS = {
    "arcane": ["arcane", "runic"], "nature": ["natural", "bestial"], "tech": ["charged", "disruptive"],
    "cataclysm": ["massive", "disruptive"], "realmbreaker": ["ancient", "warded"], "beast": ["bestial", "natural"],
    "elemental": ["magical", "glowing"], "melee_heavy": ["heavy", "blunt"], "melee_finesse": ["sharp", "light"],
    "melee_strike": ["sharp", "hard"], "ranged": ["guiding", "light"], "mobility": ["mobile", "light"],
    "defense": ["shielding", "rigid"],
}


def elemente_von(s):
    if s["element_tags"]:
        return list(s["element_tags"])
    aus = []
    for t in s["skill_tags"]:
        e = ASPEKT_ELEMENT.get(t)
        if e and e not in aus:
            aus.append(e)
    for e in KATEGORIE_ELEMENTE[s["category"]]:
        if e not in aus:
            aus.append(e)
    return aus[:2]


def tag_kandidaten(s):
    k = []
    for t in s["skill_tags"]:
        k += SPIEL.get(t, [])
    k += KATEGORIE_TAGS.get(s["category"], [])
    aus = []
    for w in k:
        if w in WTAGS and w not in aus:
            aus.append(w)
    return aus


lern = {}
benutzt = collections.defaultdict(set)   # (element, waffe) -> Paare
for s in SKILLS:
    els = elemente_von(s)
    schluessel = [(e, w) for e in els for w in s["item_name_required"]]
    kand = tag_kandidaten(s)
    paare = list(itertools.combinations(kand, 2))
    # Rueckfall: thematisches erstes Tag mit jedem anderen Waffen-Tag
    paare += [(kand[0], w) for w in WTAGS if kand and w != kand[0]]
    wahl = None
    for p in paare:
        if all(frozenset(p) not in benutzt[k] for k in schluessel):
            wahl = p
            break
    if wahl is None:
        wahl = paare[0]
    for k in schluessel:
        benutzt[k].add(frozenset(wahl))
    lern[s["id"]] = (els, list(wahl))


def schreiben():
    aus, akt = [], None
    for z in open(META, encoding="utf-8").read().split("\n"):
        m = re.match(r"\s*- id:\s*(\S+)", z)
        if m:
            akt = m.group(1)
        if re.match(r"\s*(teach_enemy_tags|learn_elements|teach_weapon_tags):", z):
            continue
        aus.append(z)
        m2 = re.match(r"(\s*)skill_tags:", z)
        if m2 and akt in lern:
            einr = m2.group(1)
            els, tags = lern[akt]
            aus.append(f"{einr}learn_elements:      [{', '.join(els)}]")
            aus.append(f"{einr}teach_weapon_tags:   [{', '.join(tags)}]")
    open(META, "w", encoding="utf-8").write("\n".join(aus))


if __name__ == "__main__":
    n_paar = len({(tuple(e), frozenset(t)) for e, t in lern.values()})
    print(f"{len(lern)} Fertigkeiten, {n_paar} verschiedene (Elemente, Waffen-Tags)")
    print("Elemente:", collections.Counter(e for els, _ in lern.values() for e in els))
    if "--pruefen" in sys.argv:
        for k, v in lern.items():
            print(k, v)
    else:
        schreiben()
        print(f"geschrieben: {META}")
