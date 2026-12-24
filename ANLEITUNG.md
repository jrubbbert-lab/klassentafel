# Klassentafel einrichten

Die Tafel ist eine eigene kleine Web-App. Schülerinnen und Schüler öffnen sie auf dem iPad per QR-Code, ohne Konto und ohne Anmeldung. Nur du meldest dich mit E-Mail und Passwort an. Die Inhalte werden live über Google Firebase gespeichert.

Einmalige Einrichtung, etwa 20 Minuten. Alles läuft im Browser auf deinem MacBook, du musst nichts installieren.

## Dateien in diesem Ordner

| Datei | Wofür |
|---|---|
| `index.html` | die App selbst |
| `config.example.js` | Vorlage für deine Firebase-Zugangsdaten |
| `firestore.rules` | Zugriffsregeln: wer was lesen und schreiben darf |

## Schritt 1: Firebase-Projekt anlegen

1. Öffne https://console.firebase.google.com und melde dich mit einem Google-Konto an.
2. „Projekt hinzufügen“, Name z. B. `klassentafel`. Google Analytics kannst du ausschalten.
3. **Authentication** → „Jetzt starten“ → unter „Anmeldemethode“ zwei Methoden aktivieren:
   - **E-Mail/Passwort** (für dich)
   - **Anonym** (für die Schüler)
4. Authentication → **Nutzer** → „Nutzer hinzufügen“: deine E-Mail und ein Passwort. Das ist dein Lehrer-Login.
5. **Firestore Database** → „Datenbank erstellen“ → Standort **europe-west3 (Frankfurt)** → Produktionsmodus.
6. Firestore → Reiter **Regeln**: den Inhalt von `firestore.rules` hineinkopieren, `deine.adresse@schule.de` durch deine Lehrer-E-Mail ersetzen, „Veröffentlichen“.

## Schritt 2: Zugangsdaten eintragen

1. In Firebase: Zahnrad → **Projekteinstellungen** → unten „Meine Apps“ → Web-Symbol `</>` → App registrieren (Hosting-Haken nicht nötig).
2. Firebase zeigt dir einen Block `firebaseConfig = { apiKey: …, … }`.
3. Kopiere `config.example.js` zu einer neuen Datei **`config.js`** im selben Ordner. Trage dort die Werte aus dem Block und deine Lehrer-E-Mail ein.

Die Werte in `config.js` sind nicht geheim. Geschützt werden die Daten durch die Regeln aus Schritt 1.

## Schritt 3: Online stellen (GitHub Pages)

Die Tafel liegt im Repository https://github.com/jrubbbert-lab/klassentafel und ist über **GitHub Pages** online:

**https://jrubbbert-lab.github.io/klassentafel/**

Ohne `config.js` läuft sie dort im Demo-Modus (nichts wird gespeichert). So kommt deine `config.js` dazu:

1. Öffne das Repository auf GitHub → „Add file“ → „Upload files“.
2. Ziehe deine `config.js` hinein → „Commit changes“.
3. Nach etwa einer Minute ist die Seite aktualisiert.

Achtung: Das Repository ist öffentlich. Die Firebase-Werte sind nicht geheim, aber deine Lehrer-E-Mail steht dann sichtbar in `config.js`.

Bei Änderungen an der App lädt Claude die neue `index.html` direkt ins Repository.

## Schritt 4: Im Unterricht nutzen

1. Öffne deine Adresse auf dem MacBook und melde dich an.
2. Lege deine Lerngruppen an, am besten genau wie im Kalender „08_Stundenplan“ (Klasse – Fach): GQY1a – GW, GYEFb – DV, BFMAGd – DV, BSFR2b – PK, HBG12c – PK, BSFR3a – WL, BSFR3b – WL, HBG11a – GPP, HBG11c – GPP, HBG12a – GPP.
3. **Vorbereiten:** Thema, Lernziele, Ablauf, Material.
4. **QR-Code zeigen** am Beamer. Die Schüler scannen mit der iPad-Kamera und landen direkt auf der Tafel ihrer Klasse.
   Den Schülerlink (unter dem QR-Code) kannst du auch auf TaskCards in die Spalte der Klasse legen.
5. **Tafelbild für TaskCards:** Unter der Tafel „Tafelbild speichern“ lädt ein PNG herunter, das du auf das TaskCards-Board der Klasse hochlädst.
6. **Nachbereiten:** Reflexion und Hausaufgaben eintragen, „Stunde dokumentieren“. Tafelbild und Notizen gehen ins Archiv, das nur du siehst. Das Protokoll gehört in dein Google Drive, nicht auf TaskCards. Das Thema der nächsten Stunde steht danach schon im neuen Plan.

## Bedienung der Tafel

Oben wählst du die Lerngruppe im Dropdown. Die Werkzeugleiste hat zwei Zeilen: oben die Werkzeuge, darunter die Optionen des gerade gewählten Werkzeugs, wie in Goodnotes. Seltener Gebrauchtes steckt rechts unter „Mehr“: Hintergrund (ohne/liniert/kariert), „Finger scrollt“, „Tafelbild speichern“ und „Tafel leeren“.

| Werkzeug | Optionen |
|---|---|
| Lasso | Bereich umkreisen oder antippen, dann verschieben (überall innerhalb des blauen Rahmens greifen), duplizieren, kopieren/einfügen, Farbe ändern, nach vorne/hinten, löschen. Auf Arbeitsblättern startet ein Lasso; kurzes Antippen wählt das Blatt selbst |
| Stift | Kugelschreiber oder Füller (Strichbreite folgt dem Druck des Apple Pencil), 6 Farben + eigene Farbe, Stärke 1–20 |
| Textmarker | 5 Farben + eigene, Stärke, „Gerade Linie“ |
| Radierer | ganze Striche oder nur Textmarker |
| Form | „Erkennen“ (freihand zeichnen, wird begradigt), Linie, Pfeil, Rechteck, Kreis, Dreieck, Füllung |
| Text | Schriftart, Größe, fett/kursiv/unterstrichen, Ausrichtung, Farbe, Hintergrund (Notizzettel). Runder Eckgriff unten rechts: nach unten/oben ändert die Schriftgröße, nach rechts/links die Breite und damit den Umbruch. Der schmale Griff rechts ändert nur die Breite |
| Laser | rote Spur, die verblasst und nicht gespeichert wird |
| Markieren (beim Lasso) | Nummern (in Leserichtung, „Nummerieren“), Emoji (✅ ❌ ❓ ❗ ⭐ 💡 👍 👎 ⚠️ 📌) und Kommentar an jedes Element hängen: Textfelder, Arbeitsblätter, Formen, Striche. Die Markierungen wandern beim Verschieben mit und erscheinen auch im Tafelbild |

| Aktion | MacBook | iPad |
|---|---|---|
| Tafel verschieben | zwei Finger auf dem Trackpad, Leertaste + ziehen, „Hand“ | zwei Finger, „Hand“ oder „Finger scrollt“ |
| Zoomen | Trackpad auseinanderziehen, +/− unten rechts | zwei Finger auseinanderziehen |
| Alles zeigen | Prozentanzeige unten rechts | ebenso |
| Rückgängig / Wiederholen | ⌘Z / ⇧⌘Z oder ↶ ↷ | ↶ ↷ |
| Tastenkürzel | V Lasso, H Hand, P Stift, M Textmarker, E Radierer, S Form, T Text, L Laser, ⌘D duplizieren, ⌘C/⌘V, ⌘A alles, Entf löschen | – |

„Finger scrollt“ bedeutet: Auf dem iPad schreibt nur der Apple Pencil, der Finger verschiebt die Tafel.

## Kursliste

Links steht die Liste deiner Kurse, wie die Abschnitte in OneNote. Unter jedem Kurs kommt zuerst die aktuelle Tafel, darunter die archivierten Tage als JJMMTT mit Thema, die neuesten oben. ☰ im Kopf (im Vollbild „Kurse“ unten links) blendet sie ein und aus. Schüler sehen die Liste nicht.

Ein archivierter Tag öffnet sich als richtige Tafel: Du kannst weiterschreiben und Dateien öffnen. Die Änderungen landen im Archiv, die Klasse sieht sie nicht. Unter „Nachbereiten“ trägst du für den geöffneten Tag Reflexion und Hausaufgaben nach. Stunden, die vor dieser Version dokumentiert wurden, gibt es nur als Bild.

## Dateien

„Dokument“ legt PDFs und Bilder als Ausdruck auf die Tafel. Darüber liegt das Dateisymbol mit „Öffnen ↗“ für das Original. Andere Dateien (Word, PowerPoint …) erscheinen nur als Symbol und werden beim Öffnen geladen. Auch Schüler können die Originale öffnen, also keine Lösungen auf die Tafel legen. Grenze: 8 MB pro Datei; darüber kommt nur der Ausdruck auf die Tafel. Der kostenlose Firebase-Speicher fasst insgesamt 1 GB.

## Timer

„Timer“ in der Werkzeugleiste: Zeit antippen oder Minuten eingeben. Er erscheint auf der Tafel und auf allen iPads der Klasse. Du kannst ihn verschieben, pausieren, um eine Minute verlängern und beenden. Die letzte Minute ist rot, am Ende ertönt auf deinem Gerät ein Ton.

## Ausfälle

„Ausfälle planen“ unter der Kursliste, direkt erreichbar unter https://jrubbbert-lab.github.io/klassentafel/#ausfall (auch auf dem Handy). Angetippte Tage fallen aus, für sie wird keine Tafel vorbereitet.

## Arbeitsblätter in Google Docs oder Slides öffnen

Ein Ausdruck auf der Tafel ist ein Foto des Arbeitsblatts. Damit du und die Klasse trotzdem immer die aktuelle Fassung aus dem Klassenordner (Google Drive) erreicht, kann jeder Ausdruck einen Link zu seinem Google Doc oder seinen Google Slides tragen. Über dem Blatt erscheint dann der Knopf **„Google Docs öffnen ↗“** bzw. **„Google Slides öffnen ↗“**.

- **Du** (angemeldet) öffnest die Datei zum Bearbeiten. Was du dort änderst, speichert Google direkt im Klassenordner.
- **Schüler** öffnen eine reine Ansicht (Vorschau) und können die Vorlage im Klassenordner nicht verändern.
- **Link setzen von Hand:** Ausdruck mit dem Lasso antippen → Feld „Google-Link“ → Link aus Google Docs/Slides einfügen → Enter. Bei mehrseitigen Blättern alle Seiten zusammen auswählen. „Entfernen“ nimmt den Link wieder weg.
- **Automatisch:** Die geplante Vorbereitung legt die Arbeitsblätter mit `--blatt datei.pdf LINK` auf die Tafel und hängt den Link zum gleichnamigen Google Doc bzw. den Google Slides im Klassenordner an.
- **Freigabe:** Damit Schüler-iPads die Datei ohne Google-Konto öffnen können, muss sie in Drive auf „Jeder mit dem Link: Betrachter“ stehen. Sonst sehen die Schüler eine Anmeldeseite.
- Der Ausdruck selbst ist der Stand von der Vorbereitung. Änderst du das Doc später, zeigt der Knopf die neue Fassung; das Foto auf der Tafel erneuert sich beim nächsten Vorbereitungslauf.

## Wer darf was

| | Lehrkraft | Schüler (über QR) |
|---|---|---|
| Tafel ansehen, schreiben, Notizen | ja | ja |
| Eigene Striche und Notizen löschen | ja | ja |
| Fremde Inhalte löschen, Tafel leeren | ja | nein |
| Klassen und Stundenplan ändern | ja | nein, nur lesen |
| Archiv und Protokolle | ja | nein |

## Datenschutz

- Schüler bleiben anonym: Firebase vergibt nur eine zufällige Kennung pro iPad, Namen werden nicht erfasst.
- Die Daten liegen in Frankfurt (europe-west3). Anbieter ist trotzdem Google.
- Bitte stimme den Einsatz vorab mit der oder dem Datenschutzbeauftragten deiner Schule ab, und bitte die Schüler, keine Namen auf die Tafel zu schreiben.
- Wer den Schülerlink kennt, kann die Tafel dieser Klasse sehen und darauf schreiben. Teile ihn also nur in der Klasse.

## Automatische Vorbereitung (geplante Aufgabe)

Eine geplante Aufgabe füllt die Tafel eine Stunde vor Unterrichtsbeginn: Thema, Lernziele, Ablauf und die Arbeitsblätter der Stunde als Ausdrucke. Das erledigt `scripts/tafel_vorbereiten.py`.

- Was du im Plan schon selbst eingetragen hast (z. B. „Thema der nächsten Stunde“ beim Nachbereiten), bleibt stehen.
- Lernziele und Ablauf erscheinen als grüner und gelber Notizzettel links, die Arbeitsblätter daneben.
- Die automatisch angelegten Elemente heißen `auto-JJMMTT-NN`. Ein zweiter Lauf am selben Tag ersetzt sie.

Nach der Stunde legt `--archivieren` die Tafel als Tag ins Archiv und leert sie: Alle Elemente werden kopiert, die Kopien gezählt, erst dann verschwinden die Originale. Hat das nicht stattgefunden, holt es die nächste Vorbereitung nach. Mit `--ausfall`, `--termine` und `--status` pflegt die Aufgabe Ausfälle und Stunden; alle Aufrufe stehen am Anfang des Skripts.

Einmalig einrichten: In den Projekteinstellungen der Cloud-Umgebung die Variablen `TAFEL_EMAIL` (deine Lehrer-E-Mail) und `TAFEL_PASSWORT` (dein Tafel-Passwort) anlegen. Die Aufgabe meldet sich damit wie du an. An den Regeln in Firebase ändert sich nichts.
