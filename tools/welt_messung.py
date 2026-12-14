#!/usr/bin/env python3
"""Welt-Messung: Auftrag schreiben und Ergebnis auswerten.

    python3 tools/welt_messung.py auftrag  berichte/welt_auftrag.tsv [--klein]
    ./prophecy_welt_messung
    python3 tools/welt_messung.py auswerten berichte/ [--github]

Gemessen wird an den Gewichten, die prophecy_welt_messung laedt
(prophecy_transformer_weights im AIONDB_PATH).  Drei Fragen:

* Kollaps: findet die Welt immer dasselbe, lernt eine Kreatur immer dieselbe
  Fertigkeit?  Anteil des haeufigsten Ergebnisses, Zahl verschiedener
  Ergebnisse, normierte Entropie; dazu feste Beutel mit vielen Saaten.
* Erreichbarkeit: welche Rezeptzutaten tauchen als Ertrag einer Entdeckung
  auf, und wie viele der 259 Rezepte sind damit vollstaendig bedienbar?
  Wie viele erzeugte Rezepte haben vier oder mehr Zutaten?
* Treue zu den Trainingsdaten: trifft die Erzeugung das Ziel des Beutels,
  und wie gut sagt das Modell echte Trainingsfolgen hinter dem Beutel
  vorher (Lehrerzwang)?

Einstellungen (Temperatur, top_k, Budget fuer <mat>):
  alt  -- Stand bis 14.12.2026: Entdeckung T 1,2 / top_k 10, <mat> 6
  neu  -- Entdeckung T 1,3 / top_k 100, Fertigkeit und Kampf T 0,7 / top_k 5,
          <mat> 16 (Vorgabe in erzeuger.aiml)
  e_k40 -- nur Entdeckung, T 1,0 / top_k 40
  z_t10 -- nur Fertigkeit und Kampf, T 1,0 / top_k 10
"""
import collections
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Mit WELT_ZURUECK=<verz> (tools/zurueckhalten.py) kommen Beutel und Ziele aus
# den zurueckgehaltenen Zeilen, die das Training nie gesehen hat; die Korpora
# im Arbeitsverzeichnis sind dann die Trainingsmenge.
ZURUECK = os.environ.get("WELT_ZURUECK", "")
QUELLE = os.path.abspath(ZURUECK) if ZURUECK else ROOT
ITEMS = os.path.join(QUELLE, "itemgen/data/items_augmented.txt")
DISC = os.path.join(QUELLE, "discovergen/data/discoveries_augmented.txt")
SKILL = os.path.join(QUELLE, "data/skill_corpus.txt")
COMBAT = os.path.join(QUELLE, "data/combat_skill_corpus.txt")

REZ, ENT, FRT, KPF = "<a:rezept>", "<a:entdeckung>", "<a:fertigkeit>", "<a:kampf>"

# (Temperatur, top_k) je Aufgabe und Budget fuer <mat>
EINSTELLUNGEN = {
    "alt":   {REZ: (1.4, 20), ENT: (1.2, 10), FRT: (1.4, 40), KPF: (1.6, 40), "mat": 6},
    "neu":   {REZ: (1.4, 20), ENT: (1.3, 100), FRT: (0.7, 5), KPF: (0.7, 5), "mat": 16},
    "e_k40": {ENT: (1.0, 40), "mat": 16},
    "e_t13": {ENT: (1.3, 100), "mat": 16},
    "e_t16": {ENT: (1.6, 200), "mat": 16},
    # Fertigkeit und Kampf mit kuehlerer Ziehung: wieviel Beuteltreue
    # kostet die Temperatur?
    "z_t10": {FRT: (1.0, 10), KPF: (1.0, 10), "mat": 16},
}


def zeilen(pfad, art):
    for roh in open(pfad, encoding="utf-8"):
        if roh.startswith("#") or not roh.strip():
            continue
        teile = [t.strip() for t in roh.rstrip("\n").split("|")]
        if teile[0] == art:
            yield teile


def mengenliste(feld):
    """'fire_essence x1, ruby x2' -> ['fire_essence', 'ruby']"""
    aus = []
    for stueck in feld.split(","):
        worte = stueck.split()
        if worte:
            aus.append(worte[0])
    return aus


def lade_korpora():
    rezepte = {}
    for t in zeilen(ITEMS, "recipe"):
        rezepte[t[1]] = {"out": t[2].split()[0], "mats": mengenliste(t[4]), "tools": [w.strip() for w in t[5].split(",") if w.strip()]}
    samples = collections.defaultdict(list)
    for t in zeilen(ITEMS, "sample"):
        samples[t[2]].append(t[1])
    ent = list(zeilen(DISC, "discover"))
    frt = list(zeilen(SKILL, "sample"))
    kpf = list(zeilen(COMBAT, "combat"))
    return rezepte, samples, ent, frt, kpf


def jede_n(liste, anzahl):
    if len(liste) <= anzahl:
        return list(liste)
    schritt = len(liste) / anzahl
    return [liste[int(i * schritt)] for i in range(anzahl)]


def auftrag(pfad, klein=False):
    rezepte, samples, ent, frt, kpf = lade_korpora()
    n_rez_bags = 1 if klein else 2
    n_ent = 40 if klein else 1500
    n_frt = 20 if klein else 506
    n_kpf = 20 if klein else 332
    n_fest = 3 if klein else 50
    lfd = 0
    out = []

    def zeile(einst, aufgabe, beutel, saat, ziel):
        nonlocal lfd
        t, k = EINSTELLUNGEN[einst][aufgabe]
        out.append(f"{lfd}\t{einst}\t{aufgabe}\t{t}\t{k}\t{EINSTELLUNGEN[einst]['mat']}\t{beutel}\t{saat}\t{ziel}\n")
        lfd += 1

    rez_ids = sorted(rezepte)
    if klein:
        rez_ids = rez_ids[:20]
    for einst in ("alt", "neu"):
        for rid in rez_ids:
            for j, bag in enumerate(samples[rid][:n_rez_bags]):
                zeile(einst, REZ, bag, 1000 + j, rid)
    ent_wahl = jede_n(ent, n_ent)
    for einst in ("alt", "neu", "e_k40", "e_t13", "e_t16"):
        for i, t in enumerate(ent_wahl):
            zeile(einst, ENT, t[1], 2000 + i, t[2])
    for einst in ("alt", "z_t10", "neu"):
        for i, t in enumerate(jede_n(frt, n_frt)):
            zeile(einst, FRT, t[1], 3000 + i, t[3])
        for i, t in enumerate(jede_n(kpf, n_kpf)):
            zeile(einst, KPF, t[1], 4000 + i, t[2])
    # Feste Beutel, viele Saaten: kollabiert ein Beutel auf ein Ergebnis?
    fest = {
        # Nur Rezepte mit Beispielzeilen: zurueckgehalten hat nicht jedes eine.
        REZ: [samples[r][0] for r in jede_n([r for r in rez_ids if samples[r]], 4)],
        ENT: [t[1] for t in jede_n(ent, 4)],
        FRT: [t[1] for t in jede_n(frt, 4)],
        KPF: [t[1] for t in jede_n(kpf, 4)],
    }
    for aufgabe, beutel_liste in fest.items():
        for b_nr, bag in enumerate(beutel_liste):
            for s in range(n_fest):
                zeile("neu", aufgabe, bag, 5000 + s, f"fest{b_nr}")
    with open(pfad, "w", encoding="utf-8") as f:
        f.writelines(out)
    print(f"{lfd} Auftraege nach {pfad}")


def entropie(zaehler):
    n = sum(zaehler.values())
    if n == 0 or len(zaehler) < 2:
        return 0.0
    h = -sum(c / n * math.log(c / n) for c in zaehler.values())
    return h / math.log(len(zaehler))


def kollaps_zeile(name, werte):
    z = collections.Counter(werte)
    if not z:
        return f"| {name} | 0 | – | – | – |"
    top, n_top = z.most_common(1)[0]
    return f"| {name} | {len(werte)} | {len(z)} | {100 * n_top / len(werte):.1f} % ({top}) | {entropie(z):.2f} |"


def zurueck_abschnitt(erg, rezepte, zeilen_md, notizen):
    """Treue auf zurueckgehaltenen Beuteln, getrennt nach: kommt derselbe
    Beutel (als Menge) auch im Training vor, oder ist er neu?  Fuer gesehene
    Beutel steht daneben, wie oft die haeufigste Trainingsantwort zu diesem
    Beutel das Ziel trifft (mehr kann ein Modell dort nicht erwarten)."""
    def menge(bag):
        return frozenset(bag.split())

    lern = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    for t in zeilen(os.path.join(ROOT, "itemgen/data/items_augmented.txt"), "sample"):
        lern[REZ][menge(t[1])][t[2]] += 1
    for t in zeilen(os.path.join(ROOT, "discovergen/data/discoveries_augmented.txt"), "discover"):
        lern[ENT][menge(t[1])][t[2]] += 1
    for t in zeilen(os.path.join(ROOT, "data/skill_corpus.txt"), "sample"):
        lern[FRT][menge(t[1])][t[3]] += 1
    for t in zeilen(os.path.join(ROOT, "data/combat_skill_corpus.txt"), "combat"):
        lern[KPF][menge(t[1])][t[2]] += 1
    out_nach_rid = {rid: r["out"] for rid, r in rezepte.items()}

    def trifft(aufgabe, e):
        if aufgabe == REZ:
            return e["out"].split()[:1] == [out_nach_rid.get(e["ziel"], "?")]
        if aufgabe == ENT:
            return e["art"] == e["ziel"]
        return e["skill"] == e["ziel"]

    zeilen_md.append("## Verallgemeinerung (zurückgehaltene Beutel, Einstellung neu)\n")
    zeilen_md.append("| Aufgabe | Beutel | davon im Training gesehen | Ziel getroffen: gesehen | Obergrenze gesehen (Korpus-Mehrheit) | Ziel getroffen: neu |")
    zeilen_md.append("|---|---|---|---|---|---|")
    for name, aufgabe in (("Rezept", REZ), ("Entdeckung (Fundart)", ENT), ("Fertigkeit", FRT), ("Kampf", KPF)):
        w = [e for e in erg if e["einstellung"] == "neu" and e["aufgabe"] == aufgabe
             and not e.get("ziel", "").startswith("fest") and e["gueltig"] == "1"]
        ges = [e for e in w if menge(e["beutel"]) in lern[aufgabe]]
        neu = [e for e in w if menge(e["beutel"]) not in lern[aufgabe]]
        tr_g = sum(1 for e in ges if trifft(aufgabe, e))
        tr_n = sum(1 for e in neu if trifft(aufgabe, e))
        ober = 0
        for e in ges:
            z = lern[aufgabe][menge(e["beutel"])]
            if z.most_common(1)[0][0] == e["ziel"]:
                ober += 1
        p_g = f"{100 * tr_g / len(ges):.1f} %" if ges else "–"
        p_o = f"{100 * ober / len(ges):.1f} %" if ges else "–"
        p_n = f"{100 * tr_n / len(neu):.1f} %" if neu else "–"
        zeilen_md.append(f"| {name} | {len(w)} | {len(ges)} | {p_g} | {p_o} | {p_n} ({len(neu)}) |")
        notizen.append(f"Zurueck {name}: neu {p_n} von {len(neu)}, gesehen {p_g} von {len(ges)} (Obergrenze {p_o})")
    zeilen_md.append("")


def auswerten(verz, github=False):
    rezepte, samples, ent, frt, kpf = lade_korpora()
    auftr = {}
    for roh in open(os.path.join(verz, "welt_auftrag.tsv"), encoding="utf-8"):
        t = roh.rstrip("\n").split("\t")
        auftr[t[0]] = {"beutel": t[6], "ziel": t[8]}
    erg = []
    with open(os.path.join(verz, "welt_ergebnis.tsv"), encoding="utf-8") as f:
        kopf = f.readline().rstrip("\n").split("\t")
        for roh in f:
            t = roh.rstrip("\n").split("\t")
            d = dict(zip(kopf, t))
            d.update(auftr.get(d["lfd"], {}))
            erg.append(d)
    alle_zutaten = sorted({m for r in rezepte.values() for m in r["mats"]})
    out_nach_rid = {rid: r["out"] for rid, r in rezepte.items()}
    rid_nach_out = collections.defaultdict(set)
    for rid, o in out_nach_rid.items():
        rid_nach_out[o].add(rid)
    lang = sum(1 for r in rezepte.values() if len(r["mats"]) >= 4)

    def wahl(einst, aufgabe, fest=False):
        return [e for e in erg if e["einstellung"] == einst and e["aufgabe"] == aufgabe
                and e.get("ziel", "").startswith("fest") == fest]

    zeilen_md = []
    notizen = []
    zeilen_md.append("# Welt-Messung\n")
    if ZURUECK:
        zeilen_md.append("Gemessen an **zurückgehaltenen** Zeilen (tools/zurueckhalten.py): das Training hat diese Folgen nie gesehen.\n")
        zurueck_abschnitt(erg, rezepte, zeilen_md, notizen)

    # ── Lehrerzwang ──
    lehrer_pfad = os.path.join(verz, "welt_lehrer.tsv")
    if os.path.exists(lehrer_pfad):
        zeilen_md.append("## Treue zu den Trainingsdaten (Lehrerzwang, nur hinter dem Beutel)\n" if not ZURUECK else "## Lehrerzwang auf zurückgehaltenen Folgen (nur hinter dem Beutel)\n")
        zeilen_md.append("| Aufgabe | Folgen | Token richtig | Folgen ganz richtig | Verlust |")
        zeilen_md.append("|---|---|---|---|---|")
        with open(lehrer_pfad, encoding="utf-8") as f:
            f.readline()
            for roh in f:
                a, n, pos, tr, ganz, verl = roh.rstrip("\n").split("\t")
                n, pos, tr, ganz = int(n), int(pos), int(tr), int(ganz)
                p_tok = 100 * tr / max(pos, 1)
                p_ganz = 100 * ganz / max(n, 1)
                zeilen_md.append(f"| {a} | {n} | {p_tok:.1f} % | {p_ganz:.1f} % | {float(verl):.3f} |")
                notizen.append(f"Lehrerzwang {a}: {p_tok:.1f} % Token, {p_ganz:.1f} % ganze Folgen, Verlust {float(verl):.3f}")
        zeilen_md.append("")

    # ── Rezepte ──
    zeilen_md.append("## Rezepte\n")
    zeilen_md.append(f"Korpus: 259 Rezepte, davon {lang} mit vier oder mehr Zutaten.\n")
    zeilen_md.append("| Einstellung | Erzeugt | gültig | Ausgabe = Ziel des Beutels | verschiedene Ausgaben | Rezepte getroffen | mit ≥ 4 Zutaten | Zutaten max |")
    zeilen_md.append("|---|---|---|---|---|---|---|---|")
    for einst in ("alt", "neu"):
        w = wahl(einst, REZ)
        g = [e for e in w if e["gueltig"] == "1"]
        treffer = sum(1 for e in g if e["out"].split()[:1] == [out_nach_rid.get(e["ziel"], "?")])
        outs = collections.Counter(e["out"].split()[0] for e in g if e["out"].split())
        getroffen = {rid for o in outs for rid in rid_nach_out.get(o, ())}
        n_mats = [len(e["mat"].split()) // 2 for e in g]
        lang_g = sum(1 for n in n_mats if n >= 4)
        zeilen_md.append(f"| {einst} | {len(w)} | {100 * len(g) / max(len(w), 1):.1f} % | {100 * treffer / max(len(g), 1):.1f} % | {len(outs)} | {len(getroffen)} von 259 | {lang_g} ({100 * lang_g / max(len(g), 1):.1f} %) | {max(n_mats or [0])} |")
        notizen.append(f"Rezepte {einst}: {100 * len(g) / max(len(w), 1):.1f} % gueltig, Ziel {100 * treffer / max(len(g), 1):.1f} %, {lang_g} mit >=4 Zutaten, max {max(n_mats or [0])}")
    zeilen_md.append("")

    # ── Entdeckungen und Erreichbarkeit ──
    zeilen_md.append("## Entdeckungen und Erreichbarkeit\n")
    zeilen_md.append("Bedienbar heißt: jede Zutat des Rezepts kommt in mindestens einem Ertrag vor.\n")
    zeilen_md.append("| Quelle | Beutel | gültig | Fundart = Ziel | verschiedene Funde (Name) | Zutaten gesehen | Rezepte bedienbar |")
    zeilen_md.append("|---|---|---|---|---|---|---|")
    ent_ziel = {t[1]: t for t in ent}

    def bedienbar(gesehen):
        return sum(1 for r in rezepte.values() if all(m in gesehen for m in r["mats"]))

    # Korpus fuer dieselben Beutel
    w_neu = wahl("neu", ENT)
    korpus_gesehen, korpus_namen = set(), set()
    for e in w_neu:
        t = ent_ziel.get(e["beutel"])
        if t:
            korpus_gesehen.update(mengenliste(t[4]))
            korpus_namen.add(t[6])
    kg = korpus_gesehen & set(alle_zutaten)
    zeilen_md.append(f"| Korpus selbst | {len(w_neu)} | – | – | {len(korpus_namen)} | {len(kg)} von {len(alle_zutaten)} | {bedienbar(korpus_gesehen)} |")
    for einst in ("alt", "neu", "e_k40", "e_t13", "e_t16"):
        w = wahl(einst, ENT)
        if not w:
            continue
        g = [e for e in w if e["gueltig"] == "1"]
        art_tr = sum(1 for e in g if e["art"] == e["ziel"])
        gesehen = set()
        for e in g:
            gesehen.update(e["ertrag"].split()[0::2])
        namen = collections.Counter(e["name"] for e in g)
        zg = gesehen & set(alle_zutaten)
        bd = bedienbar(gesehen)
        t, k = EINSTELLUNGEN[einst][ENT]
        zeilen_md.append(f"| {einst} (T {t}, top_k {k}) | {len(w)} | {100 * len(g) / max(len(w), 1):.1f} % | {100 * art_tr / max(len(g), 1):.1f} % | {len(namen)} | {len(zg)} von {len(alle_zutaten)} | {bd} |")
        notizen.append(f"Entdeckung {einst} (T {t}, k {k}): {100 * len(g) / max(len(w), 1):.1f} % gueltig, Fundart {100 * art_tr / max(len(g), 1):.1f} %, {len(namen)} Funde, {len(zg)} Zutaten, {bd} Rezepte bedienbar (Korpus {bedienbar(korpus_gesehen)})")
    zeilen_md.append("")

    # ── Kollaps ──
    zeilen_md.append("## Kollaps\n")
    zeilen_md.append("| Was | Ziehungen | verschieden | häufigstes | Entropie (0–1) |")
    zeilen_md.append("|---|---|---|---|---|")
    zeilen_md.append(kollaps_zeile("Rezept-Ausgabe (neu)", [e["out"] for e in wahl("neu", REZ) if e["gueltig"] == "1"]))
    zeilen_md.append(kollaps_zeile("Fundart (neu)", [e["art"] for e in wahl("neu", ENT) if e["gueltig"] == "1"]))
    zeilen_md.append(kollaps_zeile("Fundname (alt)", [e["name"] for e in wahl("alt", ENT) if e["gueltig"] == "1"]))
    zeilen_md.append(kollaps_zeile("Fundname (neu)", [e["name"] for e in wahl("neu", ENT) if e["gueltig"] == "1"]))
    zeilen_md.append(kollaps_zeile("Ertrag-Stoff (alt)", [w for e in wahl("alt", ENT) if e["gueltig"] == "1" for w in e["ertrag"].split()[0::2]]))
    zeilen_md.append(kollaps_zeile("Ertrag-Stoff (neu)", [w for e in wahl("neu", ENT) if e["gueltig"] == "1" for w in e["ertrag"].split()[0::2]]))
    zeilen_md.append(kollaps_zeile("Ertrag-Stoff (Korpus)", [m for e in wahl("neu", ENT) for m in mengenliste(ent_ziel.get(e["beutel"], ["", "", "", "", ""])[4])]))
    zeilen_md.append(kollaps_zeile("Fertigkeit (neu)", [e["skill"] for e in wahl("neu", FRT) if e["gueltig"] == "1"]))
    zeilen_md.append(kollaps_zeile("Kampffertigkeit (neu)", [e["skill"] for e in wahl("neu", KPF) if e["gueltig"] == "1"]))
    zeilen_md.append("")
    zeilen_md.append("## Fertigkeit und Kampf je Ziehung\n")
    zeilen_md.append("| Aufgabe | Einstellung | Ziehungen | gültig | Ziel des Beutels | Klassen gesehen | häufigstes |")
    zeilen_md.append("|---|---|---|---|---|---|---|")
    for name, aufgabe, feld, korpus, ziel_idx in (("Fertigkeit", FRT, "skill", frt, 3), ("Kampffertigkeit", KPF, "skill", kpf, 2)):
        klassen = {t[ziel_idx] for t in korpus}
        for einst in ("alt", "z_t10", "neu"):
            w = wahl(einst, aufgabe)
            if not w:
                continue
            g = [e for e in w if e["gueltig"] == "1"]
            gesehen = {e[feld] for e in g}
            tr = sum(1 for e in g if e[feld] == e["ziel"])
            z = collections.Counter(e[feld] for e in g)
            top = f"{100 * z.most_common(1)[0][1] / len(g):.1f} %" if g else "–"
            t, k = EINSTELLUNGEN[einst][aufgabe]
            zeilen_md.append(f"| {name} | {einst} (T {t}, top_k {k}) | {len(w)} | {100 * len(g) / max(len(w), 1):.1f} % | {100 * tr / max(len(g), 1):.1f} % | {len(gesehen & klassen)} von {len(klassen)} | {top} |")
            notizen.append(f"{name} {einst} (T {t}, k {k}): Ziel {100 * tr / max(len(g), 1):.1f} %, {len(gesehen & klassen)}/{len(klassen)} Klassen, haeufigstes {top}")
    zeilen_md.append("")
    zeilen_md.append("## Feste Beutel (Einstellung neu, gleiche Eingabe, viele Saaten)\n")
    zeilen_md.append("| Aufgabe | Beutel | Ziehungen | gültig | verschieden | häufigstes |")
    zeilen_md.append("|---|---|---|---|---|---|")
    feld_je = {REZ: "out", ENT: "name", FRT: "skill", KPF: "skill"}
    for aufgabe in (REZ, ENT, FRT, KPF):
        fest = [e for e in erg if e["aufgabe"] == aufgabe and e.get("ziel", "").startswith("fest")]
        for b in sorted({e["ziel"] for e in fest}):
            w = [e for e in fest if e["ziel"] == b]
            g = [e[feld_je[aufgabe]] for e in w if e["gueltig"] == "1"]
            z = collections.Counter(g)
            top = f"{100 * z.most_common(1)[0][1] / len(g):.0f} % ({z.most_common(1)[0][0]})" if g else "–"
            zeilen_md.append(f"| {aufgabe} | {b} | {len(w)} | {len(g)} | {len(z)} | {top} |")
    zeilen_md.append("")
    text = "\n".join(zeilen_md)
    with open(os.path.join(verz, "welt_messung.md"), "w", encoding="utf-8") as f:
        f.write(text)
    print(text)
    if github:
        # GitHub zeigt je Schritt hoechstens zehn Notizen: darum je Abschnitt
        # EINE, mit Zeilenumbruechen (%0A) -- die Tabellen sind so auch ueber
        # die API lesbar, ohne das Artefakt zu laden.
        abschnitte, akt = [], None
        for z in zeilen_md:
            if z.startswith("## "):
                akt = [z[3:].strip()]
                abschnitte.append(akt)
            elif akt is not None and z.strip():
                akt.append(z.strip())
        for ab in abschnitte[:9]:
            text = "%0A".join(x.replace("%", "%25") for x in ab)
            print(f"::notice title=Welt-Messung::{text}")
        print("::notice title=Welt-Messung::Kurzfassung%0A" + "%0A".join(n.replace("%", "%25") for n in notizen))


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in ("auftrag", "auswerten"):
        print(__doc__)
        sys.exit(2)
    if sys.argv[1] == "auftrag":
        auftrag(sys.argv[2], klein="--klein" in sys.argv)
    else:
        auswerten(sys.argv[2], github="--github" in sys.argv)
