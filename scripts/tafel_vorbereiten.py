#!/usr/bin/env python3
"""Bereitet die Klassentafel für eine Stunde vor.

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

plan.json: {"thema": "...", "datum": "2026-12-09", "ziele": "...", "ablauf": "11:15 Einstieg\n..."}

Anmeldung: Umgebungsvariablen TAFEL_EMAIL und TAFEL_PASSWORT (Firebase-Konto mit
Schreibrecht laut firestore.rules). --probe schreibt nichts und zeigt nur, was passieren würde.

Was Jonas im Plan schon selbst eingetragen hat, wird nicht überschrieben.
Automatisch angelegte Elemente haben die Kennung auto-JJMMTT-NN. Ein zweiter Lauf
am selben Tag ersetzt sie, statt sie doppelt anzulegen.
"""
import argparse, base64, io, json, os, re, subprocess, sys, tempfile, time
from datetime import date
from urllib.parse import quote

import requests
from PIL import Image

HIER = os.path.dirname(os.path.abspath(__file__))
MAX_SRC = 850_000          # wie in index.html: Firestore erlaubt 1 MB pro Dokument
BLATT_BREITE = 600         # Breite eines Ausdrucks auf der Tafel, wie in index.html
ZETTEL_BREITE = 520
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--klasse", required=True, help="Name der Lerngruppe (z. B. GYQ1a) oder ihre Kennung")
    ap.add_argument("--plan", required=True, help="JSON mit thema, datum, ziele, ablauf")
    ap.add_argument("--pdf", nargs="*", default=[], help="Arbeitsblätter (PDF oder Bild)")
    ap.add_argument("--blatt", nargs=2, action="append", default=[], metavar=("PDF", "LINK"),
                    help="Arbeitsblatt mit Link zur Google-Docs-/Slides-Quelle (mehrfach möglich)")
    ap.add_argument("--probe", action="store_true", help="nichts schreiben, nur anzeigen")
    a = ap.parse_args()

    key, project = config()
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
    plan = {k: (alt.get(k) or "").strip() or (neu.get(k) or "").strip() for k in ("thema", "ziele", "ablauf")}
    plan["datum"] = datum

    ts = int(time.time() * 1000)
    items, y = [], 0
    if plan["ziele"]:
        items.append(zettel("Lernziele", plan["ziele"], 0, y, FARBE_ZIELE, by, ts))
        y += zeilen(plan["ziele"]) * 30 + 90
    if plan["ablauf"]:
        items.append(zettel("Ablauf", plan["ablauf"], 0, y, FARBE_ABLAUF, by, ts + 1))
    x = ZETTEL_BREITE + 80 if items else 0
    blaetter = [(f, None) for f in a.pdf] + [(f, link) for f, link in a.blatt]
    for f, link in blaetter:
        if link and not GOOGLE_LINK.match(link): sys.exit(f"Kein Google-Docs-/Slides-Link: {link}")
        for src, w, h in seiten(f):
            ih = round(BLATT_BREITE * h / w, 1)
            it = {"kind": "image", "src": src, "x": x, "y": 0, "iw": BLATT_BREITE, "ih": ih, "by": by, "ts": ts + len(items)}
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
