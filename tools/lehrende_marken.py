#!/usr/bin/env python3
"""Lehrende Gegnermarken je Kampffertigkeit festlegen.

    python3 tools/lehrende_marken.py          # schreibt die Metadaten
    python3 tools/lehrende_marken.py --pruefen # nur zeigen, nichts schreiben

Schreibt in prophecy/data/skills/combat_skill_metadata.yml zu jeder
Fertigkeit eine Zeile `teach_enemy_tags: [a, b]`: zwei Marken aus
prophecy/data/tags/enemies/combat.txt, an denen man diese Fertigkeit lernt
(Entscheidung Nikolai, 14.12.2026).  Abgeleitet, nicht von Hand: aus
Element, Kategorie, Spielweise (skill_tags) und den Merkmalen is_aoe,
is_status, is_ranged, je in dieser Reihenfolge thematisch (fleeing ->
Fernkampf, weak_to_blunt -> schwere Waffen, pack_hunter -> Flaeche ...).
Unter den Paaren wird das erste genommen, das bei gleichem Fundament und
gleicher Waffe noch keine andere Fertigkeit traegt; so legt der Beutel aus
Fundament, Waffe und Gegnermarken die Fertigkeit fast immer fest.

korpusgen (`kampf_zeile`) legt diese Marken in den Kampfbeutel statt zufaellig
gezogener; im Spiel kommen sie von den Marken des besiegten Gegners
(datacreatures, build_combat_tag_bag).  Wiederholbar: eine vorhandene Zeile
wird ersetzt, das Ergebnis haengt nur von den Metadaten ab.
"""
import collections
import itertools
import os
import re
import sys

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
META = os.path.join(ROOT, "prophecy/data/skills/combat_skill_metadata.yml")
TAGDATEI = os.path.join(ROOT, "prophecy/data/tags/enemies/combat.txt")
d = yaml.safe_load(open(META, encoding="utf-8"))["skills"]
TAGS = [l.strip() for l in open(TAGDATEI, encoding="utf-8") if l.strip() and not l.startswith("#")]

EL={'fire':['weak_to_fire','cold_aspect'],'water':['weak_to_cold','fire_aspect'],'air':['shock_aspect','fast'],'earth':['shard_aspect','crystal_armored'],'aether':['ethereal','phasing','undead']}
ST={'shock_aspect':['shock_aspect'],'ice_aspect':['weak_to_cold'],'fire_aspect':['weak_to_fire'],'shadow_aspect':['shadow_aspect'],'psychic_aspect':['qbit_aspect','phasing'],'holy_aspect':['undead'],
 'neutral_aspect':['no_known_weakness'],'bleed_on_hit':['unarmored','biological'],'stagger_chance':['large','giant'],'finisher':['high_threat','boss_tier'],'opener':['ambush','solitary'],
 'tank':['aggressive','pack_hunter'],'hit_and_run':['fleeing','darting'],'duelist':['solitary','quick'],'defensive':['aggressive','ambush'],'critical_chance_bonus':['weak_to_piercing','sluggish'],
 'dodge_bonus':['quick','darting'],'on_flanking':['patrolling','guarding'],'long_cooldown':['slow','territorial'],'short_cooldown':['moderate_speed','fast'],'damage_multiplier':['hide_armor','scale_plated'],
 'flat_damage_bonus':['chitin_shelled'],'on_defend':['guarding'],'on_attack':['territorial'],'counter_attack':['aggressive'],'medium_cooldown':['medium_size']}
CAT={'cataclysm':['boss_tier','giant'],'arcane':['weak_to_runic','ethereal'],'nature':['biological','territorial'],'realmbreaker':['high_threat','qbit_aspect'],'melee_strike':['medium_threat'],
 'melee_finesse':['weak_to_piercing'],'melee_heavy':['weak_to_blunt','scale_plated'],'ranged':['fleeing','fast'],'mobility':['darting','patrolling'],'defense':['aggressive','high_threat'],
 'elemental':['elemental'],'tech':['construct','qbit_aspect'],'beast':['pack_hunter','biological']}
FL=[('is_aoe',['pack_hunter','small']),('is_status',['large','sluggish']),('is_ranged',['fast','fleeing'])]
def kandidaten(s):
    k=[]
    for e in s['element_tags']: k+=EL.get(e,[])
    k+=CAT[s['category']]
    for t in s['skill_tags']: k+=ST.get(t,[])
    for f,ts in FL:
        if s[f]: k+=ts
    seen=[];[seen.append(x) for x in k if x in TAGS and x not in seen]
    return seen
# eindeutige Signatur: je Kategorie+Waffen-Gruppe moeglichst verschiedene Paare
sig={}
benutzt=collections.defaultdict(set)  # schluessel (foundation, waffe) -> paare
for s in d:
    k=kandidaten(s)
    paare=list(itertools.combinations(k,2)) or [(k[0],)]
    best=None
    for p in paare:
        konflikt=sum(1 for w in s['item_name_required'] if frozenset(p) in benutzt[(s['foundation'],w)])
        if best is None or konflikt<best[0]: best=(konflikt,p)
        if konflikt==0: break
    if best[0]>0:
        # Fuelle mit beliebigem dritten Tag aus allen Tags
        for t in TAGS:
            p=best[1]+(t,) if t not in best[1] else None
            if p is None: continue
            p=(best[1][0],t)
            if all(frozenset(p) not in benutzt[(s['foundation'],w)] for w in s['item_name_required']):
                best=(0,p);break
    sig[s['id']]=best[1]
    for w in s['item_name_required']: benutzt[(s['foundation'],w)].add(frozenset(best[1]))


def zeilen_schreiben():
    text = open(META, encoding="utf-8").read().split("\n")
    aus, akt = [], None
    for z in text:
        m = re.match(r"\s*- id:\s*(\S+)", z)
        if m:
            akt = m.group(1)
        if re.match(r"\s*teach_enemy_tags:", z):
            continue
        aus.append(z)
        m2 = re.match(r"(\s*)skill_tags:", z)
        if m2 and akt in sig:
            einr = m2.group(1)
            aus.append(f"{einr}teach_enemy_tags:    [{', '.join(sig[akt])}]")
    open(META, "w", encoding="utf-8").write("\n".join(aus))


if __name__ == "__main__":
    n_vers = len(set(map(frozenset, sig.values())))
    print(f"{len(sig)} Fertigkeiten, {n_vers} verschiedene Markenpaare")
    if "--pruefen" in sys.argv:
        for k, v in sig.items():
            print(k, v)
    else:
        zeilen_schreiben()
        print(f"geschrieben: {META}")
