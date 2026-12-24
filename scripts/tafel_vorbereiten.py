#!/usr/bin/env python3
"""Bereitet die Klassentafel für eine Stunde vor und archiviert sie danach.

Schreibt Thema, Datum, Lernziele und Ablauf in den Plan der Lerngruppe und legt
auf die Tafel: einen Notizzettel „Lernziele“, einen Notizzettel „Ablauf“ und alle
Seiten der Arbeitsblätter als Ausdrucke daneben. Gedacht für die geplante Aufgabe,
die eine Stunde vor Unterrichtsbeginn läuft.

Aufruf:
  python3 scripts/tafel_vorbereiten.py --klasse GYQ1a --plan plan.json [--pdf a.pdf b.pdf] [--probe]
  python3 scripts/tafel_vorbereiten.py --klasse GYQ1a --plan plan.json --blatt a.pdf https://docs.google.com/document/d/…

--blatt PDF LINK legt das Arbeitsblatt wie --pdf auf die Tafel und hängt den Link zur
Google-Docs-/Slides-Quelle im Klassenordner an. Über dem Ausdruck erscheint dann der Knopf
„Google Docs öffnen“ bzw. „Google Slides öffnen“ mit der aktuellen Fassung.

Weitere Aufrufe:
  … --archivieren --klasse GYQ1a [--datum 2026-12-09]     Tafel nach der Stunde ins Archiv legen und leeren
  … --termine woche.json                                  Stunden laut Kalender eintragen: {"GYQ1a": ["2027-01-13", …], …}
  … --ausfall --klasse GYQ1a --tage 2027-01-13 …          Ausfall eintragen (--findet-statt nimmt ihn zurück)
  … --status                                              Kurse mit Terminen, Ausfällen und Tafelstand als JSON

Beim Vorbereiten gilt: Fällt die Stunde laut "ausfall" aus, passiert nichts. Liegt noch die Tafel
einer früheren Stunde da, wird sie zuerst archiviert. Archivieren heißt: jedes Element kopieren,
Kopien nachzählen, erst dann das Original löschen.

plan.json: {"thema": "...", "datum": "2026-12-09", "ziele": "...", "ablauf": "11:15 Einstieg\n..."}

Anmeldung: Umgebungsvariablen TAFEL_EMAIL und TAFEL_PASSWORT (Firebase-Konto mit
Schreibrecht laut firestore.rules). --probe schreibt nichts und zeigt nur, was passieren würde.

Was Jonas im Plan schon selbst eingetragen hat, wird nicht überschrieben.
Automatisch angelegte Elemente haben die Kennung auto-JJMMTT-NN. Ein zweiter Lauf
am selben Tag ersetzt sie, statt sie doppelt anzulegen.
"""
import argparse, base64, hashlib, io, json, mimetypes, os, re, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from urllib.parse import quote

import requests
from PIL import Image

HIER = os.path.dirname(os.path.abspath(__file__))
MAX_SRC = 850_000          # wie in index.html: Firestore erlaubt 1 MB pro Dokument
BLATT_BREITE = 600         # Breite eines Ausdrucks auf der Tafel, wie in index.html
ZETTEL_BREITE = 520
DATEI_MAX = 8 * 1024 * 1024  # wie FILE_MAX in index.html
STUECK = 900_000             # wie CHUNK in index.html: Zeichen (Base64) pro Dokument
GOOGLE_LINK = re.compile(r"^https://(docs\.google\.com/(document|presentation|spreadsheets)/d/[\w-]{20,}|drive\.google\.com/)")
FARBE_ZIELE, FARBE_ABLAUF = "#bbf7d0", "#fef08a"


def config():
    text = open(os.path.join(HIER, "..", "config.js"), encoding="utf-8").read()
    key = re.search(r'apiKey:\s*"([^"]+)"', text).group(1)
    project = re.search(r'projectId:\s*"([^"]+)"', text).group(1)
    return key, project


# ---------- Firestore-REST: Werte umwandeln ----------
def fs_val(v):
    if isinstance(v, bool): return {"booleanValue": v}
    if isinstance(v, int): return {"integerValue": str(v)}
    if isinstance(v, float): return {"doubleValue": v}
    if isinstance(v, str): return {"stringValue": v}
    if v is None: return {"nullValue": None}
    if isinstance(v, list): return {"arrayValue": {"values": [fs_val(x) for x in v]}}
    if isinstance(v, dict): return {"mapValue": {"fields": {k: fs_val(x) for k, x in v.items()}}}
    raise TypeError(type(v))


def py_val(v):
    (t, x), = v.items()
    if t == "integerValue": return int(x)
    if t == "mapValue": return {k: py_val(y) for k, y in x.get("fields", {}).items()}
    if t == "arrayValue": return [py_val(y) for y in x.get("values", [])]
    return x


class Tafel:
    def __init__(self, project, token):
        self.base = f"https://firestore.googleapis.com/v1/projects/{project}/databases/(default)/documents"
        self.h = {"Authorization": f"Bearer {token}"} if token else {}

    def get(self, path):
        r = requests.get(f"{self.base}/{path}", headers=self.h, timeout=30)
        if r.status_code == 404: return None
        r.raise_for_status()
        return {k: py_val(v) for k, v in r.json().get("fields", {}).items()}

    def list_ids(self, col):
        ids, tok = [], None
        while True:
            r = requests.get(f"{self.base}/{col}", headers=self.h, params={"pageSize": 300, "mask.fieldPaths": "ts", **({"pageToken": tok} if tok else {})}, timeout=30)
            r.raise_for_status(); j = r.json()
            ids += [d["name"].rsplit("/", 1)[1] for d in j.get("documents", [])]
            tok = j.get("nextPageToken")
            if not tok: return ids

    def klassen(self):
        r = requests.get(f"{self.base}/classes", headers=self.h, params={"pageSize": 300, "mask.fieldPaths": "name"}, timeout=30)
        r.raise_for_status()
        return [(d["name"].rsplit("/", 1)[1], py_val(d.get("fields", {}).get("name", {"stringValue": ""}))) for d in r.json().get("documents", [])]

    def finde_klasse(self, wunsch):
        """Kennung (z. B. gyq1a-k8nc) oder Anfang des Namens (z. B. GYQ1a). Die Kennung ändert sich,
        wenn die Lerngruppe neu angelegt wird, der Name bleibt."""
        alle = self.klassen()
        for cid, _ in alle:
            if cid == wunsch: return cid
        w = wunsch.lower().strip()
        treffer = [cid for cid, name in alle if name.lower().startswith(w)]
        if len(treffer) == 1: return treffer[0]
        namen = ", ".join(f"{n} ({c})" for c, n in alle)
        sys.exit(f"Lerngruppe „{wunsch}“ nicht eindeutig gefunden ({len(treffer)} Treffer). Vorhanden: {namen}")

    def patch(self, path, fields, mask=None):
        params = [("updateMask.fieldPaths", m) for m in (mask or [])]
        r = requests.patch(f"{self.base}/{path}", headers=self.h, params=params,
                           json={"fields": {k: fs_val(v) for k, v in fields.items()}}, timeout=60)
        if not r.ok: raise RuntimeError(f"{path}: {r.status_code} {r.text[:300]}")

    def delete(self, path):
        requests.delete(f"{self.base}/{path}", headers=self.h, timeout=30).raise_for_status()

    def elemente(self, cid):
        """Alle Tafelelemente als Rohdaten (ohne die Stücke der Originaldateien): {Kennung: (fields, updateTime)}"""
        q = {"structuredQuery": {"from": [{"collectionId": "items"}], "select": {"fields": [{"fieldPath": "kind"}]}}}
        r = requests.post(f"{self.base}/classes/{cid}:runQuery", headers=self.h, json=q, timeout=60)
        r.raise_for_status()
        ids = [z["document"]["name"].rsplit("/", 1)[1] for z in r.json()
               if "document" in z and py_val(z["document"].get("fields", {}).get("kind", {"stringValue": ""})) != "chunk"]
        def hole(i):
            r = requests.get(f"{self.base}/classes/{cid}/items/{i}", headers=self.h, timeout=60)
            if r.status_code == 404: return None
            r.raise_for_status(); d = r.json()
            return i, (d.get("fields", {}), d["updateTime"])
        with ThreadPoolExecutor(8) as ex: return dict(x for x in ex.map(hole, ids) if x)

    def patch_roh(self, path, fields):
        r = requests.patch(f"{self.base}/{path}", headers=self.h, json={"fields": fields}, timeout=60)
        if not r.ok: raise RuntimeError(f"{path}: {r.status_code} {r.text[:300]}")

    def delete_wenn_gleich(self, path, stand):
        """Löscht nur, wenn sich das Dokument seit dem Lesen nicht geändert hat."""
        name = f"{self.base.split('/v1/', 1)[1]}/{path}"
        r = requests.post(f"{self.base}:commit", headers=self.h, timeout=30,
                          json={"writes": [{"delete": name, "currentDocument": {"updateTime": stand}}]})
        if not r.ok and r.json().get("error", {}).get("status") not in ("FAILED_PRECONDITION", "NOT_FOUND", "ABORTED"): r.raise_for_status()
        return r.ok


def anmelden(key):
    mail, pw = os.environ.get("TAFEL_EMAIL"), os.environ.get("TAFEL_PASSWORT")
    if not (mail and pw):
        sys.exit("TAFEL_EMAIL und TAFEL_PASSWORT fehlen in der Umgebung.")
    r = requests.post(f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key={key}",
                      json={"email": mail, "password": pw, "returnSecureToken": True}, timeout=30)
    if not r.ok: sys.exit(f"Anmeldung fehlgeschlagen: {r.json().get('error', {}).get('message', r.status_code)}")
    j = r.json(); return j["idToken"], j["localId"]


# ---------- PDF/Bild zu JPEG-Seiten wie in index.html ----------
def seiten(pfad, max_seiten=12):
    if pfad.lower().endswith(".pdf"):
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(["pdftoppm", "-r", "150", "-l", str(max_seiten), "-png", pfad, os.path.join(d, "s")], check=True)
            bilder = [Image.open(os.path.join(d, f)).convert("RGB") for f in sorted(os.listdir(d))]
    else:
        bilder = [Image.open(pfad).convert("RGB")]
    out = []
    for im in bilder:
        w, q = min(1400, im.width), 75
        while True:
            klein = im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
            buf = io.BytesIO(); klein.save(buf, "JPEG", quality=q)
            src = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
            if len(src) < MAX_SRC or w < 500: break
            w, q = round(w * 0.8), max(50, q - 5)
        out.append((src, klein.width, klein.height))
    return out


def zettel(titel, text, x, y, farbe, by, ts):
    return {"kind": "text", "x": x, "y": y, "text": f"{titel}\n{text.strip()}", "size": 24, "w": ZETTEL_BREITE,
            "color": "#111827", "font": "sans", "b": False, "i": False, "u": False, "align": "start",
            "bg": farbe, "by": by, "ts": ts}


def zeilen(text, breite_zeichen=38):
    n = 0
    for z in text.split("\n"): n += max(1, -(-len(z) // breite_zeichen))
    return n


# ---------- Archiv: gleiche Ablage wie „Stunde dokumentieren“ in index.html ----------
def archivieren(t, cid, plan, datum, probe=False):
    """Legt die Tafel als Tag ins Archiv und leert sie. Gibt die Zahl der Elemente zurück."""
    alle = t.elemente(cid)
    if not alle: return 0
    if probe: return len(alle)
    sid = "auto-" + datum[2:].replace("-", "")
    ses = f"classes/{cid}/sessions"
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(lambda e: t.patch_roh(f"{ses}/{sid}--{e[0]}", {**e[1][0], "of": fs_val(sid)}), alle.items()))
    da = {i for i in t.list_ids(ses) if i.startswith(sid + "--")}
    fehlt = [i for i in alle if f"{sid}--{i}" not in da]
    if fehlt: sys.exit(f"Archiv unvollständig ({len(fehlt)} Elemente fehlen). Die Tafel bleibt unverändert.")
    werte = [{k: py_val(v) for k, v in f.items() if k in ("kind", "text", "ts")} for f, _ in alle.values()]
    texte = [w["text"] for w in sorted(werte, key=lambda w: w.get("ts") or 0) if w.get("kind") == "text" and w.get("text")]
    alt = t.get(f"{ses}/{sid}") or {}   # zweiter Lauf am selben Tag: ergänzen statt überschreiben
    tag = {"datum": datum, "thema": plan.get("thema") or alt.get("thema") or "", "ziele": plan.get("ziele") or alt.get("ziele") or "",
           "ablauf": plan.get("ablauf") or alt.get("ablauf") or "", "texte": (alt.get("texte") or []) + [x for x in texte if x not in (alt.get("texte") or [])],
           "elemente": len(da), "kopie": True, "auto": True, "ts": int(time.time() * 1000)}
    if not alt: tag.update({"reflexion": "", "hausaufgaben": "", "naechste": ""})
    t.patch(f"{ses}/{sid}", tag, mask=list(tag))
    t.patch(f"classes/{cid}", {"plan": {"thema": "", "datum": "", "ziele": "", "ablauf": ""}}, mask=["plan"])
    with ThreadPoolExecutor(8) as ex:
        weg = list(ex.map(lambda e: t.delete_wenn_gleich(f"classes/{cid}/items/{e[0]}", e[1][1]), alle.items()))
    if not all(weg): print(f"  {weg.count(False)} Elemente wurden währenddessen geändert und bleiben auf der Tafel.")
    return len(alle)


def nach_der_stunde(t, cid, datum, probe):
    plan = (t.get(f"classes/{cid}") or {}).get("plan") or {}
    if (plan.get("datum") or "") > datum:
        return print(f"{cid}: schon für den {plan['datum']} vorbereitet, bleibt so.")
    if plan.get("datum") != datum: plan = {"thema": plan.get("thema")}   # Ziele und Ablauf stammen von einer anderen Stunde
    n = archivieren(t, cid, plan, datum, probe)
    if not n: print(f"{cid}: Tafel ist leer, nichts zu archivieren.")
    elif probe: print(f"{cid}: {n} Elemente würden unter {datum} archiviert.")
    else: print(f"{cid}: {n} Elemente unter {datum} archiviert.")


# ---------- Termine und Ausfälle ----------
def termine_eintragen(t, datei):
    neu = json.load(open(datei, encoding="utf-8"))
    alle = [date.fromisoformat(d) for ds in neu.values() for d in ds]
    if not alle: return print("Keine Termine in der Datei.")
    wochen = {d - timedelta(days=d.weekday()) for d in alle}
    grenze = (date.today() - timedelta(days=14)).isoformat()
    for name, ds in neu.items():
        cid = t.finde_klasse(name)
        alt = (t.get(f"classes/{cid}") or {}).get("termine") or []
        # Die genannten Wochen werden ersetzt, andere bleiben stehen, Altes fällt weg
        bleibt = [d for d in alt if d >= grenze and date.fromisoformat(d) - timedelta(days=date.fromisoformat(d).weekday()) not in wochen]
        t.patch(f"classes/{cid}", {"termine": sorted(set(bleibt + ds))}, mask=["termine"])
        print(f"{name}: {', '.join(sorted(ds)) or 'keine Stunde'}")


def ausfall_eintragen(t, cid, tage, statt):
    tage = [date.fromisoformat(d).isoformat() for d in tage]
    alt = set((t.get(f"classes/{cid}") or {}).get("ausfall") or [])
    neu = sorted(alt - set(tage) if statt else alt | set(tage))
    t.patch(f"classes/{cid}", {"ausfall": neu}, mask=["ausfall"])
    print(f"{cid}: {'findet statt' if statt else 'Ausfall'} {', '.join(tage)}")


def status(t):
    ab = date.today().isoformat(); out = {}
    for cid, name in t.klassen():
        k = t.get(f"classes/{cid}") or {}; plan = k.get("plan") or {}
        out[name] = {"kennung": cid, "termine": [d for d in k.get("termine") or [] if d >= ab],
                     "ausfall": [d for d in k.get("ausfall") or [] if d >= ab],
                     "tafel_datum": plan.get("datum") or "", "thema": plan.get("thema") or ""}
    print(json.dumps(out, ensure_ascii=False, indent=1))


# ---------- Originaldatei neben dem Ausdruck (wie storeFile in index.html) ----------
def datei_ablegen(t, cid, pfad, by, ts):
    roh = open(pfad, "rb").read()
    if len(roh) > DATEI_MAX:
        print(f"  {os.path.basename(pfad)}: über 8 MB, nur der Ausdruck kommt auf die Tafel"); return None
    h = hashlib.sha1(roh).hexdigest()[:20]
    b64 = base64.b64encode(roh).decode()
    teile = [b64[i:i + STUECK] for i in range(0, len(b64), STUECK)]
    if t:
        for n, x in enumerate(teile):
            t.patch(f"classes/{cid}/items/datei-{h}-{n:02d}", {"kind": "chunk", "file": h, "n": n, "data": x, "by": by, "ts": ts})
    return {"kind": "file", "name": os.path.basename(pfad)[:120], "mime": mimetypes.guess_type(pfad)[0] or "application/octet-stream",
            "size": len(roh), "file": h, "fc": cid, "parts": len(teile)}


def unterkante(elemente):
    """Tiefster Punkt der vorhandenen Elemente, damit Neues darunter statt darüber landet."""
    y = [0]
    for f, _ in elemente.values():
        i = {k: py_val(v) for k, v in f.items() if k != "src"}
        yy = [i.get("y", 0) + (i.get("ih") or 0), i.get("y1") or 0, i.get("y2") or 0] + (i.get("pts") or [])[1::2]
        if i.get("kind") == "text": yy.append(i.get("y", 0) + zeilen(i.get("text", "")) * (i.get("size") or 28) * 1.25)
        y.append(max(yy) + (i.get("dy") or 0))
    return max(y)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--klasse", help="Name der Lerngruppe (z. B. GYQ1a) oder ihre Kennung")
    ap.add_argument("--plan", help="JSON mit thema, datum, ziele, ablauf")
    ap.add_argument("--pdf", nargs="*", default=[], help="Arbeitsblätter (PDF oder Bild)")
    ap.add_argument("--blatt", nargs=2, action="append", default=[], metavar=("PDF", "LINK"),
                    help="Arbeitsblatt mit Link zur Google-Docs-/Slides-Quelle (mehrfach möglich)")
    ap.add_argument("--probe", action="store_true", help="nichts schreiben, nur anzeigen")
    ap.add_argument("--archivieren", action="store_true", help="Tafel nach der Stunde archivieren und leeren")
    ap.add_argument("--datum", default=date.today().isoformat(), help="Tag der Stunde für --archivieren (Vorgabe: heute)")
    ap.add_argument("--termine", metavar="JSON", help="Stunden laut Kalender eintragen")
    ap.add_argument("--ausfall", action="store_true", help="--tage als Ausfall eintragen")
    ap.add_argument("--findet-statt", action="store_true", help="Ausfall an --tage zurücknehmen")
    ap.add_argument("--tage", nargs="+", default=[], metavar="JJJJ-MM-TT")
    ap.add_argument("--status", action="store_true", help="Kurse, Termine und Ausfälle anzeigen")
    a = ap.parse_args()

    key, project = config()
    if a.status or a.termine or a.archivieren or a.ausfall or a.findet_statt:
        t = Tafel(project, anmelden(key)[0])
        if a.status: return status(t)
        if a.termine: return termine_eintragen(t, a.termine)
        if not a.klasse: ap.error("--klasse fehlt")
        cid = t.finde_klasse(a.klasse)
        if a.archivieren: return nach_der_stunde(t, cid, date.fromisoformat(a.datum).isoformat(), a.probe)
        if not a.tage: ap.error("--tage fehlt")
        return ausfall_eintragen(t, cid, a.tage, a.findet_statt)
    if not (a.klasse and a.plan): ap.error("--klasse und --plan werden zum Vorbereiten gebraucht")
    neu = json.load(open(a.plan, encoding="utf-8"))
    datum = neu.get("datum") or date.today().isoformat()
    tag = datum[2:].replace("-", "")

    if a.probe:
        token, by = None, "probe"
    else:
        token, by = anmelden(key)
    t = Tafel(project, token)

    if token: a.klasse = t.finde_klasse(a.klasse)
    klasse = t.get(f"classes/{a.klasse}") if token else {}
    if token and klasse is None: sys.exit(f"Lerngruppe {a.klasse} gibt es nicht.")
    alt = (klasse or {}).get("plan") or {}
    if datum in ((klasse or {}).get("ausfall") or []):
        return print(f"Ausfall: {a.klasse} hat am {datum} keinen Unterricht. Es wurde nichts vorbereitet.")
    # Liegt noch die Tafel einer früheren Stunde da, kommt sie zuerst ins Archiv
    # Nur wenn an dem Tag wirklich Stunde war (oder er länger her ist). Sonst hat Jonas z. B. am Sonntag für heute vorbereitet
    vorher = alt.get("datum") or ""
    if token and vorher and vorher < datum and (vorher in (klasse.get("termine") or []) or (date.fromisoformat(datum) - date.fromisoformat(vorher)).days >= 7):
        n = archivieren(t, a.klasse, alt, vorher)
        if n: print(f"Vorige Stunde ({vorher}) archiviert: {n} Elemente")
        alt = {}
    plan = {k: (alt.get(k) or "").strip() or (neu.get(k) or "").strip() for k in ("thema", "ziele", "ablauf")}
    plan["datum"] = datum

    ts = int(time.time() * 1000)
    # Was sonst noch auf der Tafel liegt (von Hand vorbereitet), bleibt stehen, Neues kommt darunter
    fremd = {i: e for i, e in t.elemente(a.klasse).items() if not i.startswith(f"auto-{tag}-")} if token else {}
    oben = round(unterkante(fremd)) + 260 if fremd else 0
    items, y = [], oben
    if plan["ziele"]:
        items.append(zettel("Lernziele", plan["ziele"], 0, y, FARBE_ZIELE, by, ts))
        y += zeilen(plan["ziele"]) * 30 + 90
    if plan["ablauf"]:
        items.append(zettel("Ablauf", plan["ablauf"], 0, y, FARBE_ABLAUF, by, ts + 1))
    x = ZETTEL_BREITE + 80 if items else 0
    blaetter = [(f, None) for f in a.pdf] + [(f, link) for f, link in a.blatt]
    for f, link in blaetter:
        if link and not GOOGLE_LINK.match(link): sys.exit(f"Kein Google-Docs-/Slides-Link: {link}")
        d = datei_ablegen(t if token else None, a.klasse, f, by, ts)
        if d: items.append({**d, "x": x, "y": oben - 135, "by": by, "ts": ts + len(items)})
        for src, w, h in seiten(f):
            ih = round(BLATT_BREITE * h / w, 1)
            it = {"kind": "image", "src": src, "x": x, "y": oben, "iw": BLATT_BREITE, "ih": ih, "by": by, "ts": ts + len(items)}
            if link: it["link"] = link
            items.append(it)
            x += BLATT_BREITE + 40

    print(f"Lerngruppe: {a.klasse}")
    print(f"Thema: {plan['thema'] or '(leer)'}  |  Datum: {datum}")
    print(f"Lernziele: {'ja' if plan['ziele'] else 'nein'}  |  Ablauf: {'ja' if plan['ablauf'] else 'nein'}  |  Ausdrucke: {sum(1 for i in items if i['kind'] == 'image')} Seiten, davon mit Google-Link: {sum(1 for i in items if i.get('link'))}")
    for k in ("thema", "ziele", "ablauf"):
        if alt.get(k) and neu.get(k) and str(alt[k]).strip() != str(neu[k]).strip(): print(f"  {k}: bereits von Hand eingetragen, bleibt so")
    if a.probe: return

    t.patch(f"classes/{a.klasse}", {"plan": plan}, mask=["plan"])
    col = f"classes/{a.klasse}/items"
    ids = [f"auto-{tag}-{n:02d}" for n in range(len(items))]
    for i, it in zip(ids, items): t.patch(f"{col}/{i}", it)
    for alt_id in t.list_ids(col):
        if alt_id.startswith(f"auto-{tag}-") and alt_id not in ids: t.delete(f"{col}/{alt_id}")
    print(f"Fertig: Plan gespeichert, {len(items)} Elemente auf der Tafel.")


if __name__ == "__main__":
    main()
