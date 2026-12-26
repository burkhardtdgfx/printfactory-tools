# Sammelliste PrimeView (bis 1.7.14 PageView)

Stand: 26.12.2026

- Aktuell: PrimeView 1.16.40 im Projekt unter `primeview/` und im GitHub-Repository `burkhardtdgfx/printfactory-tools`
  (26.12.2026 freigegeben, enthält 1.16.37–1.16.39: Punkte 351–355). Einzelheiten in `claude/VERSIONS.md`.
  Nächste Punktnummer: 356.
- Ältere Teile dieser Liste (Punkte 1–~309: Wünsche bis PrimeView 1.16.14, „Erledigt mit …“-Abschnitte 1.7.0–1.15.16,
  alte Kopfnotizen) stehen seit 25.12.2026 unverändert im Repository unter `docs/SAMMELLISTE-PrimeView-Archiv.md`.
  Noch offene Punkte daraus sind unten unter „Offen aus älteren Listen“ zusammengefasst.

## Offen aus älteren Listen (aus dem Archiv übernommen, noch nicht beauftragt)

- Punkt 161: Umbenennung in „PrimeWork“ – zurückgestellt (Empfehlung: PrimeView behalten, allenfalls zu 2.0).
- Punkt 237 (d) „Jede Seite als eigene Datei“ (CoCut-Übergabe) – offen seit 1.15.16 (210 Stufe 2: gebaut in 1.16.32, Punkt 345).
- Überfüllung: inhaltsbasiertes Auffüllen (KI) zurückgestellt (Nutzer 24.11.2026: bei 2–3 mm meist ohne Vorteil);
  Kantenlogik auch für Seiten ohne Schneidekontur (Foto ohne Beschnitt) – nur Idee.
- Real-ESRGAN: in realesrgan-ncnn-vulkan (nicht nur upscayl-bin) mit den Upscayl-Dateien testen.

## Offen nach 1.9.0 (Restpunkte, noch nicht beauftragt)

- Punkt 130 (b): Beschnitt aus dem überstehenden Bildteil beim Zuschneiden auf den Bildausschnitt nicht gebaut – der
  Clip in der Datei verdeckt den Überstand; bei Bedarf neu besprechen.
- Unter Windows noch nicht getestet (1.9.10): SAM-Klickpunkte mit echtem rembg, Lupe, Kontur auflösen per Maus.
- Unter Windows noch nicht getestet (1.9.11): Lupe in „Farbe anpassen“, Konturauswahl in der Ansicht „Lack / Weiß /
  Schnittkontur“, JPX-Bilder (Freistellen, Farbe anpassen, Hochrechnen, Überfüllung).
- Unter Windows noch nicht getestet (1.9.12/1.10.1): Raster beim Zoomen (Grundbild/Detail), „Media“ mit erweiterter Seite,
  „Linie übernehmen“, Kopierstempel (Retusche).
- ProofView: Namenserkennung Weiß/Lack und Schneidekontur vermutlich wie PrimeView vor 1.10.0/1.10.1 (Wortteile) – prüfen.

- Punkt 100: Häkchen „Doppelte Schnittkonturen entfernen“ gibt es nur in der Abfrage beim Öffnen; für „Farben ersetzen“
  mit Schneide-Spotfarbe und Punkt 83 („In PrimeView-Schneidekontur umwandeln“) noch nicht. Teilweise überlappende
  offene Linien bleiben stehen.
- Punkt 98: Werden beim Zerlegen innere Schneidekonturen behalten, wird die Überfüllung der Kontur nicht vergrößert.
- Unter Windows noch nicht getestet: Strg+Klick auf ein Gruppenmitglied, Rückfrage beim Kombinieren (Punkt 99).

## Wünsche nach PrimeView 1.16.15 (noch nicht bauen)

314 – Innere Flächen aufgelöster Kombinationen kennzeichnen (Nutzer, 17.12.2026, von ihm als „313“ nummeriert – 313 ist
schon vergeben (Miniaturen), daher 314): „Bei aufgelösten Kombinationen die inneren Flächen kennzeichnen. Als
Vorschlag: Aufgehellte Farbe der Ursprungsfläche, so wie bei der Überfüllung.“
- Verständnis: Nach „Kombination aufheben“ (Strg+K, nur Auswahl – `Document.sel_split`) sind Löcher/Punzen eigene
  Teile, auf der Seite aber leer (man sieht den Hintergrund) und daher schwer zu erkennen. Die Teile, die im
  ursprünglichen Objekt Löcher sind, werden in der Seitenansicht mit der Füllfarbe des Objekts aufgehellt gefüllt
  (wie die Anzeige der Überfüllung, 50 % abgesoftet) – nur Anzeige, nicht in der Datei.
- Nutzer: „Ok, dann als 314. Immer sichtbar solange die Kombination aufgelöst ist.“ → unabhängig vom Werkzeug,
  solange die Kombination aufgehoben ist; mit „Kombinieren“ verschwindet die Kennzeichnung. 314 GEKLÄRT, gebaut in 1.16.16.
315 – Trennen an zwei Knoten (Nutzer, 17.12.2026): „Beim trennen einer Kontur an 2 Punkten die Endpunkte wie früher mit
einer Linie verbinden und die Kontur schließen.“
- Hintergrund: seit 1.16.12 (294) werden offene Teilpfade einer Fläche beim Übernehmen zu offenen Konturen ohne
  Füllung. Vorher hat die Füllung im PDF die Stücke stillschweigend geschlossen (gerade Linie zwischen den Enden).
- Verständnis: Wird ein geschlossener Pfad an zwei Knoten getrennt, entstehen zwei Stücke; jedes bekommt eine gerade
  Linie zwischen seinen beiden Endpunkten und wird geschlossen – Fläche (und Kontur) bleiben wie beim Ausgangsobjekt.
  Trennen an nur einem Knoten bleibt ein offener Pfad (wie seit 1.16.12).
- Nutzer zu mehr als zwei Trennpunkten: „Bei mehr als 2 markierten Punkten macht die Funktion keinen Sinn. Deshalb dann
  die Konturen offen lassen.“ → Schließen nur bei genau zwei Trennpunkten; bei einem oder mehr als zwei bleiben die
  Stücke offen (wie seit 1.16.12).
- Nutzer zu reinen Konturen: „Auch bei Linien ohne Fläche.“ → auch reine Konturen werden bei genau zwei Trennpunkten
  je Stück mit einer geraden Linie geschlossen. 315 GEKLÄRT, gebaut in 1.16.16.
316 – Fang an der eigenen Kontur im Knotenmodus (Nutzer, 17.12.2026): „Sind die Fangpunkte im Knotenbearbeitungsmodus an
der eigenen Kontur noch aktiv?“ – Befund: nur die eigenen Knoten fangen (301); das bearbeitete Objekt ist aus den
Fangzielen der Seite herausgenommen (`app._edit_nodes_obj`: `cv.snapper(it, exclude={i})`), Kanten und Mitten der
eigenen Kontur fangen daher nicht. Bei PrimeView-Schneidekonturen (`_edit_nodes_cut`: `cv.snapper(it)`) bleibt
dagegen der Stand vom Beginn der Bearbeitung als Ziel (auch verschobene Kanten). Nutzer mit Screenshot (Porsche-Logo,
gezogener Knoten unter der Fläche): „Der Punkt rastet an allen anderen Objekten, aber nicht an der eigenen Kontur. Das
möchte ich ändern.“
- Umsetzung: Im Knotenmodus fangen auch Kanten und Kantenmitten der eigenen Kontur (wie bei anderen Objekten) – am
  aktuellen Stand der Bearbeitung, nicht am Ausgangsstand. Ausgenommen sind die Segmente, die am gezogenen Knoten
  (bzw. den gezogenen Knoten und ihren Zwillingen) hängen, sonst rastet der Knoten an sich selbst ein. Eigene Knoten
  wie bisher mit Vorrang. Für Schneidekonturen genauso: der veraltete Ausgangsstand der bearbeiteten Kontur zählt nicht
  mehr als Ziel. 316 GEKLÄRT, gebaut in 1.16.16.
GEBAUT in 1.16.16 (18.12.2026, ausgeliefert, freigegeben 20.12.2026 mit 1.16.17; Auftrag „Baue neu mit 314 bis 316“; Basis 1.16.15):
- 314: `canvas._draw_split_holes` / `refresh_split_holes` – für Objekte in `Document.split_of(...)[1]` (Fläche bzw.
  Fläche+Kontur, ≥ 2 Teile) werden Teile, die die Fläche des Objekts zu höchstens 5 % bedeckt (= Löcher/Punzen),
  mit der Füllfarbe (`objsel.color_rgb`, Alpha 110) gefüllt; Z 5,5 über dem Seitenbild, nicht anklickbar. Gezeichnet
  in `rebuild` und nach `app._split_sel`. Hinweis: die Kennzeichnung liegt über dem Seitenbild – Inhalte in der Punze
  (z. B. Text über einem Buchstaben) erscheinen dort ebenfalls aufgehellt.
- 315: `nodeedit.split_at`: genau zwei markierte Knoten auf demselben geschlossenen Teilpfad → beide Stücke
  geschlossen, Schlussstück gerade (Griffe an den Enden None); Statuszeile „An 2 Knoten getrennt – beide Stücke mit
  einer Geraden geschlossen“. Das Objekt bleibt EIN Objekt mit zwei Teilpfaden.
- 316: `nodeedit._own_edge_snap` (Kantenmitten als Punkt, Kanten als Linie; Bézier mit 16 Stützpunkten; ohne
  Segmente am gezogenen Knoten/Zwilling; Vorauswahl über Hüllrechteck), in `snap` nach den eigenen Knoten: Punkte
  vor Kanten, sonst der nähere. `app._edit_nodes_cut`: eigene Schneidekontur über `cv.cut_owner` aus den Fangzielen.
- Tests (offscreen): Design.pdf „30“ – Punze der „0“ und Innenraum des „A“ aufgehellt, Rückgängig/Wiederholen;
  Plakat: 2 Knoten → (geschlossen 3, geschlossen 103), übernommen als Fläche mit 2 Teilpfaden; 3 Knoten → offen;
  Fang Kantenmitte/Kante der eigenen Kontur, angrenzende Kanten ausgenommen; Regression gegen 1.16.15 ohne Abweichung.
## Wünsche nach PrimeView 1.16.16 (noch nicht bauen)

317 – Ausrichten mit Teilen aufgelöster Kombinationen (Nutzer, 18.12.2026, Wappen_ausr.pdf = ein Objekt mit 15
Teilpfaden: Schild außen/innen, Pferd, Auge, Buchstaben samt Punzen): „Warum werden Elemente nicht immer am zuletzt
markierten ausgerichtet, oder nur durch das Ausrichten wieder kombiniert?“ Nachgestellt (Strg+K, „U“ und äußeren
Schildrand markiert, Schildrand zuletzt, Ausrichten): Statuszeile „… am untersten Objekt“, danach `split_of` leer,
Schildrand als volle schwarze Fläche über dem Wappen.
- Ursachen in `app._detach_sel` (Teile werden vor Ausrichten/Verteilen/Anordnen/Transformieren als eigene Objekte
  herausgelöst, `vecedit.detach_parts`):
  1. `last` wird nur umgerechnet, wenn es ein ganzes Objekt ist – ein zuletzt angeklickter Teil (Objekt, Teil) bleibt
     auf der alten Nummer, `cv._sel_last` ("obj", alte Nummer) wird gar nicht umgerechnet → `_align_core` findet keinen
     Bezug und nimmt das unterste Objekt.
  2. Der Rest (nicht markierte Teile) bekommt eine neue Fassung; `_remap_split` verwirft dabei „Kombination
     aufgehoben“ → Rest wieder kombiniert.
  3. Herausgelöste Teile verlieren ihre Löcher (äußerer Schildrand ohne inneren Rand = volle Fläche) – Ausrichten
     ändert das Aussehen.
- Vorschlag (vom Nutzer auf die Liste gesetzt: „317 auf die Liste.“):
  a) beim Herauslösen das zuletzt angeklickte Element auch als Teil umrechnen (neue Objektnummer der Gruppe, die den
     Teil enthält) und `cv._sel_last` nachführen → Ausrichten zuverlässig am zuletzt angeklickten Element;
  b) der verbleibende Rest bleibt „Kombination aufgehoben“, solange er aus mehreren Teilen besteht (sel_split nach dem
     Herauslösen wieder setzen; Rest-Nummer aus `detach_parts`/`uncombine_object` zurückgeben);
  c) Löcher, die in einem herausgelösten Teil liegen, gehen mit ihm (gleiche Regel wie die Lochkennzeichnung 314:
     Teil, den die Objektfläche höchstens zu 5 % bedeckt und der innerhalb des herausgelösten Teils liegt) –
     Aussehen bleibt unverändert;
  gilt für alle Wege über `_detached_run` (Ausrichten, Verteilen, Anordnen, Verschieben/Skalieren/Drehen).
  317 GEKLÄRT, noch nicht bauen. → DURCH 318 ERSETZT (18.12.2026): mit echtem Trennen entfallen Herauslösen,
  Bezugsumrechnung und Löcher-Mitnahme; der Wappen-Fall ist beim Test von 318 nachzustellen.

318 – Kombination aufheben wie CorelDRAW (Nutzer, 18.12.2026): „Die Aufhellung der inneren Konturen wieder
herausnehmen und die Darstellung einheitlich gefüllt wie in Corel Draw. Die Auswahl muss dann im Umrissmodus erfolgen.
Oder hast du noch eine andere Idee?“ – Varianten A (echtes Trennen), B (nur Auswahl, Löcher voll gefüllt + Warnung),
C (Löcher gestrichelt umrandet) vorgeschlagen; Nutzer: „318 A, so hatte ich es auch gemeint.“
- Hinweis an den Nutzer: Umrissmodus zum Anklicken nicht nötig – ein Klick in eine Punze trifft schon heute zuerst den
  kleinsten Teil (das Loch liegt nach dem Trennen ohnehin über seiner Außenform).
- Umsetzung (Variante A):
  a) Strg+K trennt das Objekt wirklich in der Datei (nicht mehr nur Auswahl/`sel_split`): jeder Teilpfad wird ein
     eigenes Objekt mit gleicher Farbe, Kontur, Füllregel und Grafikzustand, voll gefüllt; Reihenfolge so, dass Löcher
     über ihren Außenformen liegen (Stapelung nach Fläche/Enthaltensein); ein Rückgängig-Schritt;
  b) Strg+L kombiniert die markierten Objekte wieder zu einem Pfad; Teilpfade behalten Laufrichtung, Füllregel des
     ersten (obersten Bezug-)Objekts → Löcher entstehen wieder wie im Original;
  c) die Lochaufhellung aus 314 (`canvas._draw_split_holes`/`refresh_split_holes`) entfällt; die bisherige
     Nur-Auswahl-Trennung (`sel_split`-Kombis, `_detach_sel`/`_detached_run` für Teile) wird für diesen Weg nicht mehr
     gebraucht – Altzustände (gespeicherte Auswahlregeln) beim Öffnen weiter lesbar halten;
  d) Bildschirm = Druck; Risiko wie in CorelDRAW: nicht wieder kombiniert → Löcher werden gefüllt gedruckt
     (keine Warnung vorgesehen, da gewollt);
  e) ersetzt 317 (Ausrichten am zuletzt angeklickten Teil, Rest bleibt getrennt, keine verlorenen Löcher).
  318 GEKLÄRT.
GEBAUT in 1.16.17 (18.12.2026, ausgeliefert, freigegeben 20.12.2026 mit 1.16.17; Auftrag „Ok, bauen“; Basis 1.16.16):
- `vecedit.stack_subpaths` (je Teilpfad eine Gruppe, Reihenfolge nach Verschachtelungstiefe: umgebende unten,
  enthaltene darüber) und `vecedit.break_apart(page, idxs)` (mehrere Objekte absteigend über `uncombine_object`,
  Pläne verkettet wie bei `_clip_group`; Plan mit „perm“ und neu „split“ = {altes Objekt: [neue Objekte]}).
- `app._split_sel`: Strg+K auf ganze Objekte → `app._break_apart` (`_vec_run`, Sperre beachtet, Auswahl = alle Teile,
  kein Bezug); Nur-Auswahl-Kombinationen älterer Stände (Tupel-Elemente) wie bisher; Strg+L unverändert
  (`combine_page`: Farbe/Malbefehl des zuletzt angeklickten → Füllregel und Löcher kommen zurück).
- `fitpage.remap_many` (Liste statt Einzelnummer, nutzt „split“); in `Document._adopt` für Zuweisungen, in
  `_remap_split` für Gruppen (`groups.remap` nimmt Listen an), in `_remap_adjust` für Sperren/Objekt-Eigenschaften.
- 314 entfernt (`canvas.py` wieder wie 1.16.15, Aufruf in `_split_sel` raus); Hilfetexte in `dialogs.py`/`app.py`.
- Tests (offscreen): Wappen_ausr 1 → 15 Objekte, Außenschild unten, Punzen oben; Klick in Punze trifft das Loch;
  317-Fall: Ausrichten „am zuletzt angeklickten Objekt“, 15 Objekte bleiben; alle wieder kombiniert → 1 Objekt mit
  15 Teilpfaden, pixelgleich zum Original. Wappen_pc1: 4 Objekte → 121, Gruppe und Weiß-Zuweisung auf alle Teile,
  Strg+Z → Ausgangsstand. Regression gegen 1.16.16: nur t296/tdel anders (setzen Nur-Auswahl-Trennen voraus).

## Wünsche nach PrimeView 1.16.17

319 – Trennen an 2 Knoten löst gleich auf (Nutzer, 20.12.2026): „Wird eine Kontur ein 2 markierten Punkten getrennt,
beim Trennen gleich die Kombination und Gruppierung des Objektes aufheben.“
- Gilt nur für den Fall aus 315 (genau zwei markierte Knoten auf demselben geschlossenen Teilpfad → zwei geschlossene
  Stücke); bei einem oder mehr als zwei Knoten wie bisher.
- Variante (b) (Nutzer): nur die beiden neuen Stücke werden eigene Objekte (Weg aus 318, `vecedit.uncombine_object`);
  übrige Teilpfade des Objekts bleiben als ein kombiniertes Objekt (ein Schriftzug zerfällt nicht).
- Löcher (Vorschlag, nicht widersprochen): ein Loch, das ganz in einem Stück liegt, geht mit diesem Stück mit und
  bleibt Loch (wie `group_subpaths`: Außenform + enthaltene Löcher); sonst bleibt es beim Rest.
- Gruppe (Nutzer bestätigt): die beiden Stücke kommen aus ihrer PrimeView-Gruppe heraus und liegen frei; die übrigen
  Gruppenmitglieder (und der Rest des Objekts) bleiben gruppiert.
- Ein Rückgängig-Schritt; Statuszeile nennt das Auflösen. Schneidekonturen: offen (nicht beantwortet) – beim Bauen
  gleich behandeln (zwei eigene Konturen), dort ohne Füllung/Löcher.
  319 GEKLÄRT – GEBAUT in 1.16.18 (siehe unten).

320 – Lineale mit Hilfslinien und Fang (Nutzer, 20.12.2026): „Lineale zum Einblenden mit herausziehbaren Hilfslinien
mit Fangfunktion.“
- Vorschlag (angelehnt an CorelDRAW): Lineale oben/links (auch geteilte Ansicht) über Ansicht-Menü und Strg+Alt+R
  ein-/ausblenden; Einheit mm, Nullpunkt Seite oben links, aus der Lineal-Ecke verschiebbar, Doppelklick auf die Ecke
  setzt zurück.
- Hilfslinien aus dem Lineal ziehen, verschieben, zurück ins Lineal ziehen oder Entf = löschen; Doppelklick → genaue
  Position in mm; sperrbar.
- Fang in beide Richtungen: Hilfslinie rastet beim Ziehen an Objekten, Seitenrand und -mitte; Objekte, Knoten und
  Zeichenwerkzeuge rasten an Hilfslinien (als weiteres Fangziel im vorhandenen `snap.Snapper`).
- Nutzer: Hilfslinien JE SEITE; beim Schließen VERWERFEN (nicht in der Datei speichern). Nie in Übergabe, Druck oder
  Speichern unter.
- Schräge Hilfslinien und Vorlagen (Mitte, Ränder) vorerst nicht (Vorschlag, nicht widersprochen).
  320 GEKLÄRT – GEBAUT in 1.16.18 (siehe unten).

321 – Transparenz für Objekte (Nutzer, 20.12.2026): „Objekten Transparenzen zuweisen.“
- Nur gleichmäßige Deckkraft in % (Nutzer) – keine Füllmethoden, keine Verlaufstransparenz. Fläche und Kontur getrennt
  einstellbar (Vorschlag; Anzeige „Deckkraft Fläche/Kontur“ gibt es schon, `objsel` liest /ca und /CA).
- Umsetzung: eigener Grafikzustand (ExtGState /ca, /CA) je Objekt im Inhalt.
- KEIN Einfluss auf Weiß und Lack (Nutzer): Weiß/Lack-Unterlegung bleibt voll deckend.
- Bilder: ja, wenn gut machbar (Nutzer) – /ca gilt auch für Bilder (Do).
- Schneidekonturen/CoCut: keine Transparenz (gesperrt). Vor Zusage prüfen: Übergabe an CorelDRAW, Verhalten mit
  Überdrucken und Spotfarben.
  321 GEKLÄRT – GEBAUT in 1.16.18 (siehe unten).

GEBAUT in 1.16.18 (20.12.2026, ausgeliefert, freigegeben 23.12.2026 mit 1.16.22; Auftrag „Freigabe für 1.16.17 und mit 319 - 321
neu bauen.“; Basis 1.16.17):
- 319: `nodeedit.split_at` markiert die beiden Stücke (`piece`); beim Übernehmen `app._split_pieces` →
  `vecedit.split_pieces` (über `piece_groups` + `uncombine_object`): die Stücke werden eigene Objekte, enthaltene Löcher
  gehen mit, der Rest bleibt ein Objekt. Plan mit `split_groups` – `fitpage.remap_many(…, groups=True)` nimmt die Stücke
  aus der Gruppe, der Rest bleibt drin. Schneidekonturen: `app._cut_parts` – je Stück eine eigene Kontur.
- 320: neues Modul `guides.py` (Store je Seiten-uid im PDF-Benutzerraum, `Ruler`/`Corner`/`CanvasFrame`, `GuideMixin`
  für PageCanvas). Lineale über Datei-Menü/Kontextmenü „Lineale“, Alt+Umschalt+R (Strg+Alt+R ist Seiten drehen –
  Abweichung vom Vorschlag), Einstellung `rulers_on`. Hilfslinien: aus dem Lineal ziehen, verschieben (Fang über
  `canvas.snapper`, Alt aus), ins Lineal = löschen, Entf, Doppelklick = Lage in mm, Rechtsklick-Menü (Position,
  Sperren, Löschen, alle der Seite/alle). `snap.SnapBase(guides=…)`: Hilfslinien als Kanten (Art „Hilfslinie“),
  Schnittpunkte untereinander und mit dem Seitenrand als Punkte („Schnittpunkt“). Nullpunkt je Seite aus der
  Lineal-Ecke, Doppelklick = Endformat oben links. Neu öffnen verwirft alles, „Speichern unter“ und Viewer→Bearbeiten
  übernehmen die Hilfslinien je Seitenposition.
- 321: `vecedit.set_opacity` (Block je Objekt mit eigenem ExtGState `/PVOpac…` nur mit ca/CA, Kennzeichen /PVOpac),
  `opacity_skip` (Schneidekontur, Weiß/Lack-Spotfarbe, ausgeblendet). Dialog „Deckkraft …“ im Objektmenü (Fläche/Bild
  und Kontur getrennt, „Deckend (100 %)“), Strg+R. `objsel` führt `fa0`/`sa0` ohne /PVOpac; `finishgen` (Methoden) und
  `recolor._color_element_pieces` rechnen damit, `_render_obj` entfernt ca/CA aus /PVOpac – Weiß/Lack unverändert.
  Bilder und Verläufe über ca. CorelDRAW/CoCut/PF-Editor-Übergabe geprüft: ca/CA bleiben, Konturen → Flächen mit CA.
- Tests: t319 (Plakat 11 → 12 Objekte, Gruppe gelöst, Weiß auf beiden Stücken, Strg+Z), t319c (Schneidekontur 3 → 4),
  t320 (Hilfslinien anlegen/ziehen/löschen, Fang, Sperre, Nullpunkt, Speichern-unter-Übernahme), t320b (Vergleich mit
  Linealen), t321/t321b/t321c (Fläche/Kontur/Bild, Wiederholen, Weiß-Methoden unverändert, Übergabe). Regression gegen
  1.16.17: nur t310 anders (neuer Menüeintrag „Deckkraft …“), t312 nur Zeiten.

## Wünsche nach PrimeView 1.16.18

322 – Weiß/Lack bei freigestellten Bildern nur unter der Freistellung (Nutzer, 20.12.2026): „Kannst du es irgendwie
einrichten, dass sich die Weiß/-Lack Generierung bei freigestellten Bildern nur auf das freigestellte Objekt
beschränken?“ Nutzer zeigte mit Bildern (Schmetterling über Wappen): Transparency erzeugt ein Rechteck – meine erste
Aussage, die Bildmethoden folgten der Freistellung schon, war falsch (Graustufenbild über das ganze Rechteck, 0-%-Pixel
werden gemalt → helles Rechteck in der Anzeige, im Druck löschen sie Weiß/Lack darunter, gleicher Kanal).
- Nutzer: Kante hart bei 50 %, kein Schwellwert im Dialog; Shape folgt der Freistellung IMMER (ohne Häkchen).
- Auftrag „Du kannst bauen.“ (zusammen mit 323).
323 – Schaltfläche für die Lineale in der Werkzeugleiste neben dem Messlineal (Nutzer, 20.12.2026).

GEBAUT in 1.16.19 (20.12.2026, ausgeliefert, freigegeben 23.12.2026 mit 1.16.22; Auftrag „322. 1. und 2. Hart bei 50% 3. Immer
323. … Du kannst bauen.“; Basis 1.16.18, die noch nicht freigegeben ist):
- 322: `finishgen.alpha_geoms` (Umriss über `bleed.alpha_geom`, 50 %, auf den sichtbaren Bildteil beschnitten),
  `alpha_groups`/`alpha_shape`. Shape mit Methode (`_build`) und ohne Methode (`document`: geoms und FILLPARTS) nehmen
  den Umriss statt des Bildrechtecks; `_visible_parts` nutzt ihn für Bilder (Graustufenbild eng beschnitten, Verdeckung
  nur unter der Freistellung). `recolor._materialize`: Graustufenbilder mit `/Mask [0 0]` (0-%-Pixel nicht gemalt).
  `imgedit.alpha_of` liest 1/2/4-Bit-SMasks über pikepdf (wirkt auch für Kontur aus Freistellung und Überfüllung).
  Rest: an weichen Kanten ersetzt der Kantenwert darunterliegendes Weiß (statt es zu ergänzen) – schmaler Saum.
- 323: Aktion `a_rulers` in der Werkzeugleiste nach „Messen“, eigenes Symbol `icons._rulers`.
- Tests: t322 (Testdatei Ellipse freigestellt über Rechteck, 1- und 8-Bit-Maske): Shape ohne Methode Weiß 120.000 →
  47.106 pt² (Ellipse 47.124), Choke −0,1 mm 46.882, Transparency Bild 1265 × 849 px statt ganzer Seite mit /Mask,
  Rechteck darunter nur außerhalb der Ellipse verdeckt; Übergabe CorelDRAW/PF/flach behält /Mask. t323 Schaltfläche.
  Regression gegen 1.16.18 inkl. t308b–d (Weiß/Lack): gleich, t312 nur Zeiten.

## Wünsche nach PrimeView 1.16.19

324 – Lange Ladezeit bei großen Vektordateien (Nutzer, 20.12.2026, „FRP_ERGO_Thomas-Dehler-Str_München.pdf“, 23 Seiten
Flucht- und Rettungspläne aus AutoCAD/Quartz, 8,7 MB, 90.000–320.000 Operatoren je Seite, ~27.000 Objekte je Seite):
„Diese Datei zu laden dauert mehrere Minuten. Kannst du die Zeit verkürzen?“
- Analyse (1.16.19, offscreen): open_file selbst 1,6 s (davon slim-Prüfung 1,5 s), Seitendarstellung (MuPDF) 0,1–0,3 s.
  Die Zeit geht in die Hintergrund-Hervorhebung der Schneidekonturen: je sichtbarer Seite `doc.cut_units` →
  `objsel.page_objects` (~17 s je Seite hier, auf dem Arbeitsplatz eher mehr; bei „Alle Seiten“ 23 Seiten → Minuten),
  obwohl die Datei keine Schneide-Spotfarbe und keine Schneide-Zuweisung hat.
- Vorschlag (Probe in /home/claude/pv11620_try, gemessen: keine Objektanalyse mehr nach dem Öffnen):
  `recolor.file_has_cut_cs` (vorsichtige Vorprüfung aller Objekte auf Separation/DeviceN mit Schneidename, im Zweifel
  True, je Datei und Stand gemerkt), `Document.cut_possible` (Schneide-Zuweisung auf der Seite, Farbregel nach
  Schneidekontur/Umwandlung, Schneide-Spotfarbe in der Datei); `_cut_units_all` und der Canvas-Job überspringen sonst
  `page_objects`.
- Bleibt: erstes Markieren/Bearbeiten auf einer solchen Seite braucht weiter die Objektanalyse (~17 s je Seite); Dateien
  mit Schneidekonturen laden wie bisher. Beschleunigung von `objsel.page_objects` (shapely-Geometrie je Objekt:
  Strich-/Flächenflächen, union_all, buffer) wäre ein eigener größerer Punkt.
- Auftrag „Ja, gleich bauen.“ (20.12.2026).

GEBAUT in 1.16.20 (20.12.2026, ausgeliefert, freigegeben 23.12.2026 mit 1.16.22; Basis 1.16.19):
- 324 wie oben vorgeschlagen (`recolor.file_has_cut_cs`, `Document.cut_possible`, `_cut_units_all`, Canvas-Job).
- Tests: t324 – ERGO-Datei: keine Objektanalyse im Hintergrund mehr, geladen nach ~2 s; Hervorhebung unverändert bei
  w.pdf (2 Linien), Plakat (4, mit Zuweisung 5), Testdatei ohne Schneide-Spotfarbe mit Schneide-Zuweisung (1).
  Regression gegen 1.16.19: gleich, t312 nur Zeiten.

Rückmeldung 20.12.2026: „Es dauert immer noch mehrere Minuten bis die Datei in PrimeView erscheint.“
- Ursache mit den Einstellungen des Nutzers gefunden (settings.json vom OmniBook gelesen, mit Freigabe): `page_box =
  all` (Ansicht „Alles“, 202) → `Document._all_variant` rechnet beim Öffnen SYNCHRON für alle 23 Seiten
  `objsel.page_objects` (nur für die Objektgrenzen) – nachgestellt 174 s. Dazu `objmgr_on = True`: der Objektmanager
  analysiert die aktuelle Seite im Hauptthread (12 s Blockade). 324 allein half deshalb nicht.

325 – Ansicht „Alles“: schnelle Vorprüfung mit MuPDF (`document._inside_media`): Begrenzungen aller Zeichenbefehle
  (`get_bboxlog`, Obermenge ohne Beschneidung); ragen sie über die MediaBox, werden die Streifen außerhalb der Seite mit
  Alphakanal gerendert (Displayliste, bis 4 px/pt). Nur wenn dort etwas sichtbar ist → wie bisher `page_objects`.
326 – Objektmanager: noch nicht analysierte Seite im Hintergrund (`objmgr._ready`, `objsel.is_cached`), Anzeige
  „Objekte der Seite werden analysiert …“, Fenster bleibt bedienbar.

GEBAUT in 1.16.21 (20.12.2026, ausgeliefert, freigegeben 23.12.2026 mit 1.16.22; Basis 1.16.20; Fortsetzung des Auftrags 324):
- 325, 326 wie oben.
- Tests mit den Einstellungen des Nutzers: ERGO-Datei open_file 174 s → 6 s, danach längste Blockade ~1 s
  (vorher 12 s), Objektmanager füllt sich nach ~8 s. „Alles“-Erweiterung gegen 1.16.20 auf 13 Dateien gleich, außer
  Unternehmensbroschüre (Bildstreifen hinter einer flächenlosen Beschneidung – unsichtbar, MuPDF richtig). Eigene
  Testdatei (überstehend, gedreht, beschnitten, unsichtbar, Strichüberstand 1,4 pt) gleich. Regression gegen 1.16.20
  gleich, t312 nur Zeiten.
- Bleibt: erstes Markieren/Bearbeiten auf so einer Seite braucht die Objektanalyse (~17 s).

## Wünsche nach PrimeView 1.16.21

327 – Fensteraufteilung speichern (Nutzer, 20./21.12.2026). Frage „Wie speichert PrimeView die Breite der 3 Fenster:
Linke Seitenleiste, Hauptfenster, Objektmanager?“ – Stand: gar nicht (Seitenleiste aus thumb_size, Objektmanager fest
420 px, Fenstergröße/-lage auch nicht). Vorschlag: beim Schließen saveState/saveGeometry in den Einstellungen,
beim Start wiederherstellen (Breiten, Andocken, Größe, Lage, Maximiert).
- 327.1: Breite der Seitenleiste unabhängig von der Miniaturgröße – letzte Einstellung speichern.
- 327.2: Vergleichsansicht weiter immer 50 : 50.
GEKLÄRT – GEBAUT in 1.16.22 (siehe unten).

328 – Überlappungen entfernen (Nutzer, 21.12.2026, Bild „Campus Mitte“ in Montserrat – Buchstaben aus überlappenden
Teilen, variable Schrift): „Wieso bestehen manche Schriften aus solchen Konturen? Und kannst du in PrimeView eine
Funktion einbauen, die wie in Corel Draw mit "Verschmelzen" das Problem behebt?“
- Heute schon möglich: Formen › „Aneinanderstoßende verschmelzen (Fugen schließen) …“ mit 0,001 mm auf EIN Objekt
  (an Testdatei geprüft: ein Objekt, Loch bleibt, Fläche gleich).
- Vorschlag (vom Nutzer „OK“): Formen › „Verschmelzen“ auch bei EINEM Objekt aktiv = Überlappungen innerhalb entfernen,
  ohne Dialog; bei mehreren markierten je Objekt bereinigen (bleiben getrennt); Strg+R; Text wird dabei Kurven.
  Kurven werden wie bei allen Formen über die Fläche neu angesetzt.
- 328.1: Schneidekonturen: Überlappungen AUTOMATISCH entfernen (beim Bau prüfen, ob die Kontur die Kurven der Vorlage
  übernimmt, 287).
- 328.2: Weiß/Lack: Nutzer „Eigentlich egal, mir fällt aber kein Grund ein warum die Überlappungen erhalten bleiben
  sollten.“ → ebenfalls ohne Überlappungen ausgeben.
GEKLÄRT – GEBAUT in 1.16.22.

GEBAUT in 1.16.22 (23.12.2026, ausgeliefert, freigegeben 23.12.2026 mit 1.16.22; Auftrag „Baue 1.6.22“ (= 1.16.22); Basis 1.16.21,
1.16.18–1.16.21 noch nicht freigegeben):
- 327: Einstellungen `win_geom` (saveGeometry Base64), `panel_w`, `objmgr_w`; `app._panel_width`/`_objmgr_width`
  (gespeichert, sonst aus thumb_size bzw. 420), `_remember_layout` (beim Schließen und vor dem Ausblenden per F9/F8),
  `restore_window` (main: gespeichert → show(), sonst showMaximized), `restore_dock_widths` (0 und 300 ms nach dem
  Anzeigen). Miniatur-Regler ändert die Breite nicht. Vergleich weiter 50 : 50.
- 328: `objsel.has_overlaps(o)` – Teilpfad mit echter Schleife (Fläche ≠ buffer(0)-Fläche), teilweise überlappende
  Teilpfade (Schnittfläche > 0,05 pt², nicht ganz innen) oder bei nonzero Umlaufzahl 2 (|Σ vorzeichenbehaftete Flächen|
  > gefüllte Fläche; Löcher und Inseln darin heben sich auf); bloßes Berühren zählt nicht (ERGO-Dreieckspaare).
  `vecedit.remove_overlaps(page, idxs)`: Pfad durch `geom_ops(Fläche, smooth=True)` ersetzt (inverse CTM, Malbefehl,
  Farbe, Kontur, Zustand bleiben; Beschneidungspfade, Konturen, Bilder übersprungen). Formen › „Überlappungen
  entfernen“ (`app._remove_overlaps`, Strg+R „overlaps“), „Verschmelzen“ bei einem Objekt aktiv und leitet dorthin.
  Weiß/Lack: `recolor.element_curve_ops` nimmt bei Überlappung nicht die Vorlage, sondern die Fläche. Schneidekonturen
  aus Objekten entstehen schon aus der vereinigten Fläche (geprüft: ohne Überlappung) – nichts zu ändern.
- Tests: Testdatei „t“-artig + Ring: 4 → 3 Teilpfade, Fläche gleich, zweiter Lauf „keine Überlappungen“; Weiß 4 → 3
  Teilpfade (1.16.21: 4); Colandis-Wörter: Form gleich. Erkennungsquote: Wappen_clean 1 (eo), Herbstmarkt 15, Colandis
  16, ERGO 3 von 11.415, Design/Broschüre 0. t327: Breiten/Fenster gespeichert und wiederhergestellt, F8 behält die
  Breite. Regression gegen 1.16.21 inkl. t308b–d gleich, t310 nur Menü, t312 Zeiten.
- Nebenbefund (nicht geändert): nach jeder Vektor-Bearbeitung fehlt der neuen Seitenfassung der Output Intent →
  CMYK-Farben werden danach in der Anzeige anders umgerechnet (Colandis CMYK 100/0/45/0 sichtbar heller); bekannt
  seit 1.8.31 („nach build_* fehlt … der Output Intent“). → Vorschlag 329.

329 – Output Intent nach Vektor-Bearbeitungen erhalten (Vorschlag 23.12.2026, Befund beim Testen von 328): Anzeige-
farben ändern sich nach Bearbeitungen in Dateien mit CMYK-Output-Intent. Noch nicht beauftragt.

330 – Vorgaben je Kunde/Material (Ideenliste 23.12.2026, Nr. 1; vom Nutzer auf die Liste gesetzt, noch nicht beauftragt):
benannte Vorgaben, die eine Aufbereitung mit einem Klick auf die markierten Seiten anwenden – z. B. Schneidekontur
(Spotfarbe, Abstand, Löcher, Ecken), Überfüllung (mm, Bildverfahren), Weiß/Lack (Art, nur freigestellte Bilder / alles),
optional Zuschneiden/Endformat und anschließende Übergabe (Layout, Editor, CoCut, Speichern). Erweiterung von Strg+R
„Befehl wiederholen“ zu ganzen Abläufen.
GEKLÄRT (Nutzer, 23.12.2026): Anlegen auf beiden Wegen – „Als Vorgabe speichern …“ in den Dialogen (Schneidekontur,
Weiß/Lack, Zuschneiden usw.; eine Vorgabe sammelt mehrere Schritte) UND ein Vorgaben-Editor zum Zusammenstellen und
Nachbearbeiten. Gespeichert in den Einstellungen (nur dieser Rechner, keine eigenen Dateien). Aufruf über Menü und
Rechtsklick („Vorgabe anwenden ▸“ im Seiten- und Objektmenü); keine eigene Werkzeugleisten-Schaltfläche, keine
Strg+1…9-Kürzel (über 332 frei belegbar bzw. in der Befehlspalette auffindbar).

331 – Produktionscheck mit Reparieren-Schaltflächen (Ideenliste Nr. 3; auf die Liste gesetzt, noch nicht beauftragt):
kompakte Ampel beim Öffnen bzw. auf Abruf, je Befund eine passende Aktion. Befunde aus vorhandenen Prüfungen:
niedrige Bildauflösung (`low_ppi` → „Bild hochrechnen …“), offene/fremde Schneidekonturen (→ schließen/umwandeln,
Punkte 89/146), doppelte Konturen (`outline.spot_doubles`), Haarlinien, RGB-Output-Intent, Spotfarben ohne
Bibliothekseintrag, Objekte außerhalb der Seite, kleine Schneidekonturen (125c). Zu klären: eigenes Dock/Panel oder
Dialog; automatisch beim Öffnen oder nur per Schaltfläche; Grenzwerte aus den Einstellungen.
GEKLÄRT (Nutzer, 23.12.2026): andockbares Panel wie der Objektmanager, aktualisiert sich nach jeder Änderung, Klick auf
einen Befund zeigt die Stelle. Prüfung beim Öffnen still im Hintergrund, nur eine Ampel in der Statuszeile; das Panel
öffnet sich erst per Klick auf die Ampel. Grenzwerte aus den Einstellungen.

332 – Befehlspalette Strg+Umschalt+P (Ideenliste Nr. 4; auf die Liste gesetzt, noch nicht beauftragt): Suchfeld über alle
Aktionen und Menüeinträge (auch Rechtsklick-Einträge), Treffer mit Kürzel und Menüpfad, nur ausführbare aktiv
(Zustand wie im Menü), Enter führt aus; dazu frei belegbare Tastenkürzel (Einstellungen). Zu klären: Rechtsklick-
Funktionen, die eine Objektauswahl brauchen, nur bei passender Auswahl anbieten.
GEKLÄRT (Nutzer, 23.12.2026): Tastenkürzel frei belegbar in den Einstellungen (Liste aller Befehle mit Kürzel, doppelte
Belegung wird gemeldet, „Zurücksetzen“). Vorgaben (330) erscheinen in der Befehlspalette und sind belegbar.

333 – Entgitterlinien und Entgitterrahmen (Ideenliste Nr. 7; auf die Liste gesetzt, noch nicht beauftragt): Rahmen mit
einstellbarem Abstand um die Schneidekonturen der Seite bzw. Auswahl, dazu Trennlinien zwischen weit auseinanderliegenden
Teilen, als Schneidekontur (CutPath) bzw. eigene Spotfarbe. Zu klären: Spotfarbe (CutPath oder eigene „Weed“-Farbe für
getrennte Plotterwerkzeuge), Lage der Trennlinien (waagerecht/senkrecht zwischen Zeilen/Spalten, Mindestabstand),
Verhalten bei Überfüllung und Gruppen, eigene Ebene.
GEKLÄRT (Nutzer, 23.12.2026): eigene Spotfarbe (Vorgabe „WeedLine“, Name in den Einstellungen änderbar), damit RIP/
Plotter sie auf ein eigenes Werkzeug bzw. einen eigenen Durchgang legen können. Trennlinien waagerecht und senkrecht als
durchgehende Linien in freien Streifen zwischen den Teilen, ab einstellbarem Mindestabstand zu den Konturen. Noch offen
(beim Bau vorschlagen): Verhalten bei Überfüllung (Abstand ab Überfüllungskante) und Ebene (vermutlich „Schnittkontur“).

334 – Objektkopien auf eigene Seite (Nutzer, 24.12.2026; auf die Liste gesetzt, noch nicht beauftragt): im
Rechtsklickmenü der Objektauswahl unter „Objekte sperren“ der Eintrag „Objektkopien auf eigene Seite …“. Öffnet den
Dialog „Zuschneiden und skalieren“; die markierten Elemente kommen als Kopie (Original bleibt) auf eine neue Seite mit
den im Dialog gewählten Einstellungen (Zuschneiden auf die Kopien, Größe, Ränder, Endformat, Überfüllung …).
Vorschlag zum Bau: neue Seite direkt hinter der Ausgangsseite, Zuweisungen der markierten Objekte (Schneidekontur,
Weiß/Lack) mit übertragen wie bei „In Einzelobjekte zerlegen“, ein Rückgängig-Schritt.

ZURÜCKGESTELLT (Nutzer, 24.12.2026 – erst Test direkt am Summa): zweiter Kiss-cut-Druck für Schneidekonturen auf
Weiß/Lack beim UV-Druck (mehr Druck auf Weiß/Lack als auf unbedruckter Folie). Ansatz aus dem Summa-Handbuch
(S Class 2, Abschnitt 4.3.1.7): FlexCut hat eigene Drücke („Volle Andruck“, „FlexCut pressure“) und eine eigene
„FlexCut Velocity“ – beide Drücke gleich setzen = durchgehender Kiss-cut mit eigenem Druck auf der Ebene „Flex-cut“
(PrintFactory: „Use plotter settings“; der Treiberdialog erlaubt nur Flex Length ≥ 0,2 mm, Cutting Length ≤ 100 mm);
Messertiefe wie bei Kiss-cut. Alternativen: zwei Schnittjobs, 8 Benutzerkonfigurationen des Summa. Möglicher
PrimeView-Teil danach: Konturen auf Weiß/Lack automatisch in eine zweite Spotfarbe legen (je Kontur oder je Abschnitt).

GEBAUT in 1.16.23 (23.12.2026, ausgeliefert, freigegeben 25.12.2026 mit 1.16.31; Auftrag „Ok, du kannst mit allen Punkten bauen.“;
Basis 1.16.22): 329–333. Geändert: LIESMICH, build.bat (hidden-import `primeview.palette`, `.presets`, `.check`,
`.checkdock`), `__init__`, `app.py`, `dialogs.py`, `document.py`, `finishdlg.py`, `fitpage.py`, `outline.py`, `settings.py`;
neu `palette.py`, `presets.py`, `check.py`, `checkdock.py`.
- 329: `fitpage.carry_oi(out, keep, doc, ref)` vor jedem Speichern in `build`/`build_deleted`/`build_recolored`/
  `build_cut_offset`/`build_combined`/`build_vectorized`/`build_vecedit` und in `Document.edit_images`; Quelle bleibt bis
  zum Speichern offen. `Source.oi_from` (Datei, deren Output Intent neue Fassungen erben; in `_adopt`/`split_objects`
  weitergereicht). `fitpage.copy_any` (copy_foreign auch für direkte Objekte – OutputIntents steht meist direkt im
  Katalog; `duplicate`, `extract_page` und `insert_blank` scheiterten daran still). Colandis: Deckkraft/Löschen behalten
  den Output Intent.
- 332: `palette.py` (`CommandPalette` Popup mit Suche ohne Umlaute/Groß-klein, Rang Titelanfang > Wortanfang > enthalten,
  ausgegraute Einträge nicht ausführbar; `ShortcutDialog` Liste aller Befehle, Zuweisen/Hinzufügen/Entfernen/Standard,
  doppelte Belegung rot, nur Abweichungen gespeichert). App: `a_palette` Strg+Umschalt+A (Strg+Umschalt+P ist „In
  ProofView anzeigen“), `_cmd_actions` (Aktionen am Fenster bzw. in benannten Menüs; ID = Attributname, `pv_cid` oder
  „t:Titel“), `_ctx_entries` (Rechtsklickmenü der aktuellen Auswahl wird mit einer QMenu-Unterklasse aufgebaut, nicht
  gezeigt), `_apply_shortcuts` (Standard je Aktion in `pv_default`), `edit_shortcuts`; Einstellung `shortcuts`
  ({ID: „Ctrl+…; …“, „-“ = ohne}); Schaltfläche „Tastenkürzel …“ in den Einstellungen, Datei-Menü.
- 330: `presets.py` (Schritte cut/finish/fit/weed/hand, `describe`, `merge_step` – gleiche Art ersetzt, Reihenfolge
  fit, cut, finish, weed, hand; `SaveStepDialog`, `PresetEditor` mit „zuletzt benutzte Werte“, `_CutStepDialog`,
  `_WeedStepDialog`). „Als Vorgabe speichern …“ in Schneidekontur-Dialog (nur Formen Objektkontur/Rechteck),
  `finishdlg.FinishDialog`, `FitDialog.add_preset_button`, Entgittern-Dialog. App: `preset_menu` (Datei, Rechtsklick
  Objekt und Seite), je Vorgabe eine Aktion am Fenster (`pv_cid` „preset:Name“ → Kürzel), `apply_preset` (markierte
  Seiten; Objektauswahl nur bei einer Seite, sonst alle sichtbaren Objekte ohne Schneidelinien der Datei und – Häkchen
  je Vorgabe – ohne seitengroßen Hintergrund; `_assign_apply` mit Platzhalter-PageItem; ein Rückgängig-Schritt über
  `squash_undo`; Übergaben zuletzt), `_last_step`. Einstellung `presets`.
- 331: `check.py` (ohne Qt; `analyze_source`: RGB-Output-Intent, nicht eingebettete Schriften aus den Ressourcen,
  fremde Schneide-Spotfarben, Spotfarben ohne Bibliothek; `analyze_page`: Bildauflösung, Haarlinien, offene
  Schneidelinien, Objekte außerhalb der MediaBox, doppelte Konturen über `outline.compute` nur bei Spot-Konturen und
  ≤ 4000 Objekten; Cache je Datei/mtime/Seite; Hintergrund analysiert neu höchstens 40 000 geschätzte Objekte und keine
  Seite über 15 000 – Rest als Hinweis „Vollständig prüfen“). `checkdock.py` (Ampel `Light`, `CheckPanel` mit
  „Beheben …“, „Neu prüfen“, „Prüfungen ▾“). App: `_build_check` (Dock „Produktionscheck“, `a_check`), `schedule_check`
  (aus `_update_actions`, entprellt 0,9 s), `run_check` (Thread, Ergebnis per Signal), `_check_done` (kleine
  Schneidekonturen nur auf schon analysierten Seiten), `check_show`, `check_fix`, `set_check_enabled`. Einstellungen
  `check_on`, `check_hair_mm` (0,1), `check_off`.
- 333: App `weed_plan` (Rahmen = Hüllrechteck aller Konturen + Abstand, auf die MediaBox begrenzt; waagerechte Linien
  durch freie Streifen ≥ Mindestabstand, senkrechte je Zeile), `_weed_apply` (offene Form-Kontur `cutshape.line_desc`
  mit Schlüssel CUT/Entgitter-Spotfarbe, ersetzt vorhandene der Seite), `weed_pages` (Rechtsklick Seite und
  Schneidekonturen), `_weed_target` (Lab aus Bibliothek, sonst grün 60/−55/45). `outline.EXTRA_CUT`/`set_extra_cut`:
  die Entgitter-Spotfarbe zählt als Schneide-Spotfarbe (CoCut/Editor-Aufbereitung lassen sie als Linie). Einstellungen
  `weed_spot` („WeedLine“), `weed_frame_mm` 5, `weed_gap_mm` 3, `weed_lines`. Überfüllung zählt nicht zum Abstand
  (Hüllrechteck der Schnittlinien); Ebene: wie alle Schneidekonturen.
Offscreen getestet: t329 (Output Intent nach Deckkraft/Löschen), t330/t330b/t330c (Vorgabe mit allen Schritten auf
Design.pdf, ein Rückgängig-Schritt, Speichern aus den Dialogen), t331/t331b/t331c (Testdatei mit allen Befunden, Beheben
ohne Absturz; ergo.pdf: Prüfung 2 s, 23 Seiten als „nicht geprüft“ gemeldet), t332/t332b (Palette, Kürzel), t333
(Colandis, Ersetzen, Rückgängig, Separation „WeedLine“ in der Ausgabe); Regression treg/t319/t321/t328b gleich 1.16.22.
Nicht unter Windows getestet.

GEBAUT in 1.16.24 (24.12.2026, ausgeliefert, freigegeben 25.12.2026 mit 1.16.31; Auftrag „baue 1.16.24 mit 334 und der
Geschwindigkeitssteigerung“; Basis 1.16.23, ebenfalls noch nicht freigegeben). Geändert gegenüber 1.16.23: LIESMICH,
`__init__`, `app.py`, `bleed.py`, `finishgen.py`.
- 334: Rechtsklick Objektauswahl unter „Objekte sperren“ › „Objektkopien auf eigene Seite …“ (`app._copies_to_page`):
  `Document.duplicate` der Seite → `delete_objects` aller nicht markierten Objekte auf der Kopie (Zuweisungen gehen über
  `_carry_extra`/`remap_index` mit) → `fit_pages(refs=[Kopie], title=…)` (jetzt mit Parametern, Rückgabe True/False) →
  `squash_undo` = ein Schritt; Abbrechen im Dialog macht alles rückgängig. Teile/Wörter: es zählt das ganze Objekt.
  Seitengroßer Hintergrund kommt nur mit, wenn markiert (sonst blendet „Zuschneiden“ ihn wie gewohnt aus).
- Geschwindigkeit nach Bearbeitungen (Anlass `_6171675_Verschieben.pdf`, 850 × 913 mm, Foto 5184 × 3888 mit Weiß
  gerastert + Spread und Bild-Überfüllung: Verschieben eines Vektorobjekts 35–40 s → 4–7 s, auch im Umrissmodus):
  `finishgen._spread_px` als trennbarer Maximum/Minimum-Filter in numpy (`_run_extreme`, Verdopplung der Fensterbreite;
  pixelgleich zur früheren Pillow-MaxFilter-Kette geprüft, 6000 × 8000 px Radius 24: 48 s → 0,6 s);
  `finishgen._raster_part` merkt das Ergebnis nach Inhalt (`_RASTER`, Schlüssel md5 des Einzelobjekt-PDFs ohne Trailer
  + Clip + Spec + Spread + dpi + sichtbarer Teil), `_render_obj` aufgeteilt in `_obj_pdf`/`_render_data`;
  `bleed.alpha_geom` mit Schlüssel aus SMask-Inhalt, Platzierung und Beschneidung statt Datei/mtime; `bleed._edge_ext`
  und `_notches` nach Geometrie gemerkt (`_EDGE_MEMO`, `_NOTCH_MEMO`, `_wkey`); `bleed._image_ext` nach Bild-/Maskeninhalt,
  Platzierung, Fläche und Verfahren (`_IMGX`, `_imgx_key`, `_imgx_rebuild`; Rechnung in `_image_ext_calc`). Ausgabe nach
  dem Verschieben byte-gleich zu 1.16.23 (XObjects, Weiß-Bild, Überfüllungsbild, Inhaltsstrom); Regression t308, t308c,
  t312, t321b, treg gleich. Nebenbei deutlich weniger Speicher (1.16.23 wurde im Test einmal wegen Speichermangel
  beendet). Restzeit entsteht, wenn das verschobene Objekt an der Schneidekontur liegt oder das Foto überdeckt (dann
  ändern sich Überfüllung bzw. Weiß wirklich). Möglicher späterer Punkt: Weiß/Überfüllung asynchron nachrechnen, das
  verschobene Objekt sofort zeigen.
Offscreen getestet (t334: Kopie mit Schneidekontur, Rückgängig, Abbrechen; tmove/tmove2), nicht unter Windows.

335 – CAD-Pläne: Linien zusammenfassen (Nutzer, 24.12.2026; Anlass `20250127_Datron_Nebau_OG_Halle.pdf`, Allplan,
A0, 39 MB Seiteninhalt, 485.237 einzelne Konturen in 1.099 Läufen ohne Zustandswechsel; Viewer-Modus zügig, „alles
bearbeiten“ machte PrimeView unbedienbar – Analyse 190 s, danach jede Aktion über 505.000 Objekte).

GEBAUT in 1.16.25 (24.12.2026, ausgeliefert, freigegeben 25.12.2026 mit 1.16.31; Auftrag „Mit 334 und 335 bauen“; Basis 1.16.24).
Geändert gegenüber 1.16.24: LIESMICH, `__init__`, `app.py`, `corel.py`, `slim.py`.
- 334 (Fix): mitgewanderte Schneidekonturen. Ursache: Form-Konturen (Rechteck, Bildumriss, Punkte, Linien,
  Entgittern) hängen nach `delete_objects` der nicht markierten Objekte an keinem Objekt mehr (`SHAPE_ONLY`) und blieben
  stehen. `app._drop_orphan_cuts`: solche CUT-Schlüssel der neuen Seite samt `sel_shape` entfernen (Weiß/Lack bleibt –
  „vorhandene Farbe ersetzen“ ist ebenfalls SHAPE_ONLY), ohne verbleibende Kontur auch `page_bleed` der Seite; alles im
  selben Rückgängig-Schritt. Farbregel-Konturen gelten weiter für alle Objekte ihrer Farbe.
- 335: `slim.merge_strokes` (aufeinanderfolgende S/s ohne anderen Befehl dazwischen → ein Pfad mit einem S; `s` → `h`;
  nur bei deckendem Zustand (`_opaque_gs`: CA = 1, BM Normal/Compatible, keine SMask; q/Q-Stapel), nicht nach W/W*, nicht
  in BT/ET, Inline-Bilder trennen; höchstens `MERGE_MAX = 400` Linien je Objekt), `stroke_count`, `needs_merge`
  (`MERGE_MIN = 20000` Konturen auf einer Seite), `merge_copy` (Kopie in `%TEMP%\PrimeView\Bereinigt`, nur wenn die Zahl
  der Konturen mindestens auf ein Fünftel sinkt, `MergeResult.message`). `app.open_file`: nach der Bereinigung (311) und
  nur wenn nicht im Viewer-Modus geöffnet wird → `_merge_pdf`; Statuszeile nennt vorher/nachher. `_viewer_off`: bei
  unverändertem Dokument mit einer Quelle und `needs_merge` neu öffnen mit `force_edit` (Seite und Hilfslinien bleiben);
  „Diese Seite bearbeiten“ läuft über `open_file` und fasst damit ebenfalls zusammen. `corel._stroke_area`: ab
  `MANY_STROKES = 50` Teilpfaden vektorisiert (`shapely.buffer` auf dem Array, `union_all`), bei halber Linienbreite
  < 1 pt mit `quad_segs = 4` (Abweichung ≤ 0,02 pt); darunter unverändert (Regression gleich). Ergebnis Datron-Plan:
  Zusammenfassen 8 s (danach Kopie gemerkt), Analyse 190 s → 115–127 s (Rest: Vereinigung der Linienbänder,
  Text in Kurven 25 s), danach Auswahl 0,04 s; Verschieben eines Blocks 64 s (Neuaufbau der 39-MB-Seite). Druckbild
  gleich (MuPDF ohne Kantenglättung bei 300 dpi pixelgleich); mit Kantenglättung bei kleinen Zooms minimal andere
  Kreuzungspunkte. Ein MultiLineString-Puffer war bei dichten CAD-Linien langsamer (258 s) und wurde verworfen.
Offscreen getestet (t334, t334b, t308, t335, treg gleich 1.16.24), nicht unter Windows.

336 – Dynamische Hilfslinien beim Verschieben wie in Affinity (Nutzer, 24.12.2026; auf die Liste gesetzt, noch nicht
beauftragt). GEKLÄRT (Nutzer, 24.12.2026): Bezüge = Kanten und Mitten anderer Objekte (links/Mitte/rechts,
oben/Mitte/unten); Kandidaten = sichtbare Objekte in der Nähe (nur sichtbarer Ausschnitt, die nächsten zuerst – auch
bei großen Dateien flüssig); beim Einrasten Linie zwischen bewegtem Objekt und Bezugsobjekt mit Abstand in mm an der
Linie; gilt auch beim Skalieren (Griffe rasten an denselben Bezügen ein); Schalter als eigener Haken im Fang-Menü,
Alt beim Ziehen schaltet wie bisher vorübergehend aus. Nicht gewählt: Seitenränder/-mitte, gleiche Abstände,
Schneidekonturen als Bezug. Beim Bau mit dem vorhandenen Fang (`snap.py`, `canvas._xf_contour`, Punkte 155/176/249)
zusammenführen, damit sich beide nicht widersprechen.

337 – Knoten numerisch und mit Pfeiltasten verschieben (Nutzer, 24.12.2026; auf die Liste gesetzt, noch nicht
beauftragt). Entschieden: in der Werkzeugleiste wie beim Bearbeiten von Objekten, nicht im Dialog. Im Knotenmodus
Felder X/Y: ein markierter Knoten → seine Position, Eingabe setzt ihn genau dorthin; mehrere → Position der Gruppe am
Bezugspunkt (wie bei Objekten), alle verschieben sich gemeinsam. Pfeiltasten verschieben die markierten Knoten um das
vorhandene Feld „Schritt“ (Umschalt ×10, Strg ×0,1), Bézier-Griffe gehen mit; Änderungen bleiben in der Vorschau des
Knoteneditors (ohne Neuaufbau der Seite je Tastendruck), ein Rückgängig-Schritt beim Übernehmen. Der Dialog „Markierte
Knoten transformieren“ bleibt für relative/zusammengesetzte Transformationen (versetzen um dx/dy, skalieren, drehen um
einen Punkt).

GEBAUT in 1.16.26 (24.12.2026, ausgeliefert, freigegeben 25.12.2026 mit 1.16.31; Auftrag „Mit beiden Punkten bauen.“ = 336, 337;
Basis 1.16.25). Geändert gegenüber 1.16.25: LIESMICH, `__init__`, `app.py`, `canvas.py`, `nodeedit.py`, `settings.py`.
- 336: `canvas._align_cands` (Hüllrechtecke wie angezeigt der sichtbaren Objekte im Ausschnitt + 15 % Rand, ohne
  bewegte und seitengroßen Hintergrund, Ebenenfilter, die nächsten `ALIGN_MAX = 300`; einmal je Zug in `_xf_drag`),
  `_align_best` (kleinste Korrektur über 3×3 Kante/Mitte-Paare, Toleranz = Fangtoleranz 8 px), `_align_lines` (Linie
  über beide Objekte, Abstand der Kanten in mm), `_xf_set_guides` (magenta 1,5 px, Beschriftung mit weißem Grund). Im
  Zug „move“: nur wenn `snap_at` keinen Punkt fängt (Knotenfang hat Vorrang), x/y unabhängig, Umschalt-Richtung bleibt.
  Beim Skalieren nach `_xf_scale_snap` ohne Treffer: gezogene Kante(n), Eckgriff proportional mit der kleineren
  Korrektur. Einstellung `snap_dyn`, `canvas.snap_dyn`; App: `a_snap_dyn` im Menü der Fang-Schaltfläche
  (`MenuButtonPopup`), Häkchen `xf_dyn` „Hilfslinien“ in der Objektleiste, `_set_snap_dyn`.
- 337: Leiste `nd_bar` (`_nd_bar`, `_nd_show` beim Start von `_edit_nodes_obj`/`_edit_cut_nodes`, verborgen in
  `_on_nodes_finished`): X/Y (`_nd_sync` über `NodeEditor.on_change` nach jedem `draw`, `_nd_ref` = Knoten bzw.
  Bezugspunkt am Hüllrechteck der markierten Knoten, `_nd_spin` → `NodeEditor.nudge`), Bezug-Auswahl (nur bei mehreren;
  gemeinsam mit `xf_anchor`), Schritt (`nudge_mm`, mit `xf_step` gekoppelt). `NodeEditor.step_mm`, `sel_points`;
  `key`: Schritt aus `step_mm`, Umschalt ×10, Strg ×0,1 (`handles_key` nimmt Strg+Pfeile an).
Offscreen getestet (t336: Kanteneinrasten −14,66 pt auf die Nachbarkante, Linie + „1,5 mm“, nach dem Loslassen weg;
t337: X +10 mm, Pfeil 0,5 / Umschalt 5 / Strg 0,05 mm, Gruppe am Bezugspunkt, Schritt gekoppelt, ein Rückgängig-Schritt);
Regression t315, t321, treg gleich 1.16.25. Nicht unter Windows getestet.

338 – Retusche: Kopierstempel mit Live-Mitnahme, Radierer (Nutzer, 24.12.2026; auf die Liste gesetzt, noch nicht
beauftragt). Bisher (137, `imgeditdlg.CloneCanvas`): beim Malen nur ein weißer halbtransparenter Strich, das Ergebnis
erst nach dem Loslassen (`imgedit.apply_retouch`). GEKLÄRT (Nutzer, 24.12.2026):
- Quelle in der Pinselspitze: schon beim Überfahren zeigt der Pinselkreis den Inhalt der Quelle (wie Photoshop/Affinity).
- Live beim Malen: kopierte Pixel erscheinen während des Ziehens sofort (Vorschau aus dem angezeigten Bild; genaue
  Rechnung wie bisher nach dem Loslassen).
- Größere Vorschau (Overlay): wie Photoshop „Überlagerung anzeigen“ – die Quelle halbtransparent über dem Ziel
  (schaltbar).
- Radierer = Bild transparent radieren (Pixel werden durchsichtig, wie Photoshop). Vorschlag zum Bau: nicht zerstörend
  als eigene Striche in den Anpassungswerten, beim Anwenden in die Freistellmaske (SMask) eingerechnet (Bild ohne Maske
  bekommt eine); Größe/Härte/Deckkraft wie der Stempel. Zu bedenken: Bildumriss-Schneidekontur und Weiß aus Bildern
  richten sich danach nach der neuen Transparenz.
- Strich rückgängig mit Strg+Z im Dialog (letzten Strich zurücknehmen, ohne den Dialog zu verlassen; Strg+Y wieder).
Nicht gewählt: Pinselgröße mit [ ], Quelle aus anderem Bild.
- Zoombare Darstellung im Reiter „Retusche“ (Nutzer, 24.12.2026, als Teil von 338). Vorschlag zum Bau, bedient wie
  die Seitenansicht (damit das Touchpad des OmniBook passt): Touchpad mit zwei Fingern auseinander/zusammen
  (NativeGesture wie `touch.py`) bzw. Strg+Mausrad zoomt zur Mausposition (bis 800 %); zwei Finger wischen bzw. Mausrad
  (Umschalt+Rad waagerecht) verschiebt den Ausschnitt, ebenso Leertaste + Ziehen bzw. mittlere Maustaste; Doppelklick auf die Hand bzw. Taste 0 = einpassen, Taste 1 = 100 % (1 Bildpixel = 1 Bildschirmpixel);
  Zoomstufe sichtbar. Beim Hineinzoomen wird der Ausschnitt aus dem Bild in höherer Auflösung nachgeladen (wie die Lupe
  in „Bild bearbeiten“), damit Details scharf sind. Striche bleiben in normierten Bildkoordinaten (Format unverändert),
  Pinselgröße bezogen auf das Bild, d. h. sie wächst mit dem Zoom am Bildschirm mit. Die vorhandene Lupe bleibt
  zusätzlich schaltbar.

GEBAUT in 1.16.27 (24.12.2026, ausgeliefert, freigegeben 25.12.2026 mit 1.16.31; Auftrag „Ok, dann baue neu mit Retusche-Umbau.“ =
338; Basis 1.16.26). Geändert gegenüber 1.16.26: LIESMICH, `__init__`, `app.py`, `document.py`, `imgedit.py`,
`imgeditdlg.py`, `settings.py`.
- `imgeditdlg.CloneCanvas` neu: Ansicht mit `_zoom` (1 = eingepasst) und `_center`; `zoom_to/zoom_by` zum Anker,
  `zoom_fit` (Taste 0), `zoom_100` (Taste 1, über `full_px` = Originalpixel des angezeigten Ausschnitts), `ZOOM_MAX` 8 =
  800 % der Originalpixel, `pan_by`; Eingabe: NativeGesture-Zoom in `event()`, Strg+Rad zoomt, Rad/pixelDelta
  verschiebt (Umschalt waagerecht; eingepasst geht das Rad an den Dialog), Leertaste/mittlere Taste ziehen.
  `regionWanted` (entprellt 180 ms), sobald ein Vorschaupixel > 1,15 Bildschirmpixel ist → Dialog
  `_retouch_region` holt den sichtbaren Ausschnitt über `crop(…, grain=False)` (Originalauflösung, höchstens 16 MP,
  auf Bildschirmgröße verkleinert) → `set_region`. Zeichnen: `_draw_img` (Grundbild + Ausschnitt, verschiebbar),
  `_paint_live` (Stempel: Quelle um den Versatz verschoben im Pinselkreis bzw. im Strichpfad
  `QPainterPathStroker`, mit Deckkraft; Radierer: Schachbrett), Überlagerung 40 %, Zoomstufe unten links; Lupe zeichnet
  denselben Inhalt vergrößert. Werkzeug `tool` "stamp"/"erase"; Radierer-Strich `(0, 0, Größe, Härte, Deckkraft,
  Punkte, "e")`.
- `imgedit`: `ERASE`, `is_erase`, `norm_retouch` mit 7. Element; `_stroke_mask` (gemeinsame Pinselmaske, auch für
  `apply_retouch`, das Radierer-Striche überspringt); `erase_mask`, `erased_alpha`; `apply_adjust(…, pdf=None)` →
  `_erase_smask`: SMask = Maske des Ausgangsbildes × (1 − Radiermaske), gekennzeichnet `/PVErase`; ohne Radierer wird
  nur eine so gekennzeichnete Maske zurückgesetzt (fremde Masken bleiben). `describe_vals` zählt Radierer getrennt.
  `document.adjust_images` übergibt das PDF.
- App: Vorschau, Lupe (`hi`) und `crop` zeigen die radierte Transparenz (`erased_alpha`).
- Dialog: Werkzeug Kopierstempel/Radierer (Tasten S/E), „Überlagerung“ (Einstellung `retouch_overlay`), Zurück /
  Wiederholen / Alle löschen (`rredo` je Bild; Strg+Z, Strg+Y bzw. Strg+Umschalt+Z; „Alle löschen“ per Strg+Y
  zurückholbar), Ansicht „Einpassen“/„1:1“ mit Zoomstufe, Info zählt Stempel- und Radierer-Striche.
Tests: t338 (Stempel unverändert, Radierer lässt Pixel, Maske; Dialog: Radierer-Strich per Maus, Strg+Z/Strg+Y,
Schachbrett in der Vorschau, Ausschnitt nachgeladen bei 800 %, Anwenden → SMask mit /PVErase, Löschen → Maske weg;
Zoom fit/1:1/800 %, Anker bleibt, Pan, Taste 0), t338b (Bild mit vorhandener Maske: radiert, nach Löschen
Originalmaske zurück); Regression treg, t308, t312, t315, t321, t334, t336, t337 gleich 1.16.26 (nur Zeiten);
pyflakes ohne neue Meldungen. Nicht unter Windows getestet (Touchpad-Zoom am OmniBook).

339 – Überfüllung bei Bildumriss-Kontur mit niedriger Schwelle (Nutzer, 25.12.2026; auf die Liste gesetzt, noch nicht
beauftragt). Anlass: Butterfly_Bleed.pdf – freigestelltes JPEG (5232 × 3904 px, weicher Maskenrand), Kontur „Schneidekontur
aus Bildumriss“ mit Schwelle 10 %, Glätten 1, Abstand 0 (nachgerechnet: Fläche identisch, Abweichung 0,0 pt). Die Linie
liegt im fast durchsichtigen Saum (Deckung an der Linie Median 3 %, max. 12 %), rund 1 mm (0,8–3,2 mm) außerhalb des
50-%-Umrisses. Folgen:
- gerastert (`raster_ops`, in der Datei `PVBlR1`): die fast durchsichtigen Pixel innen an der Linie werden auf Weiß
  gerendert und nach außen verlängert → weißer, streifiger Rand statt Motivfarben;
- automatisch/Vektor (`page_ops`): `alpha_geom` (Schwelle 0,5) berührt die Kontur nicht (`at_contour`, TOL 0,5 pt) → das
  Bild ist kein Kandidat, 0 Objekte überfüllt.
Gegenprobe: Kontur auf dem 50-%-Umriss → Vektorweg mit Farbwachstum (`_image_ext` grow), Überfüllung farbig.
Vorschlag zum Bau:
- Bei einer Bildumriss-Kontur verwendet die Überfüllung dieselbe Schwelle wie die Kontur (Schwelle mit der Zuweisung
  merken; `alpha_geom` mit dieser Schwelle bzw. Kandidat, wenn der Umriss innerhalb der Kontur bis zur Saumbreite liegt).
- Farben wachsen von den deckenden Pixeln (≥ 50 %, 2 px eingezogen wie bisher) über den Saum bis in die Überfüllung;
  die halbtransparenten Saumpixel werden nicht als Quelle verlängert.
- Freigestelltes Bild an der Kontur → nie der gerasterte Weg (auch bei Einstellung „gerastert“ für dieses Bild den
  Transparenz-Weg nehmen oder dort ebenso die Saumpixel ersetzen).
Offen beim Bau: ob die Saumpixel innerhalb der Linie (im Druck sichtbar) unverändert bleiben (Vorschlag: ja, nur
außerhalb der Linie überfüllen bzw. unter dem Bild füllen, der Saum mischt sich dann mit den gewachsenen Farben statt mit
Papierweiß).
- Ergänzung (Nutzer, 25.12.2026): Überfüllung auch bei negativem Abstand der Schneidekontur zulassen; positiver Abstand
  bleibt ohne Überfüllung (dort liegt Papierweiß an der Linie, Überfüllung nicht nötig). Überfüllung gemessen ab der
  Schnittlinie; der Überstand des Motivs zählt mit (Bilder: echte Pixel im Überstand, danach Farbwachstum; Vektor:
  gleichfarbige Verlängerung). Freigestellte Bilder werden über ihren inneren Teil an der Linie erkannt (`at_contour`).
  Umzustellen von „abs(off) < 0,05“ auf „off < 0,05“: Freigabe im Konturdialog (`upd`), `_assign_apply`
  (`with_cut_bleed`), „Linie übernehmen“ (`convert_file_cuts`, bl), „Kontur versetzen“ (Bearbeiten-Dialog), Statusmeldungen
  bzw. `_bleed_note`, Hinweistexte/Tooltip. Zu beachten: beim Einschrumpfen entfallene schmale Teile bekommen keine
  Überfüllung (liegen im Abfall); der gerasterte Weg verwischt den Überstand (Abfall).

340 – Progressive Schrittweite in Zahlenfeldern (Nutzer, 25.12.2026; auf die Liste gesetzt, noch nicht beauftragt).
„Bei den Eingabefeldern, die mit 0,001 beginnen, die Schrittweite praxisgerecht, progressiv steigern und nicht im nächsten
Schritt auf 1,001 springen.“ Ursache: Felder mit kleinem Minimum, aber Qt-Standardschritt 1 (Pfeile/Mausrad).
Gefunden (Stand 1.16.27):
- „Aneinanderstoßende verschmelzen“ – Fugen schließen bis (`_weld_gap`, `QInputDialog.getDouble` 0,001–2 mm, 3 Stellen):
  0,001 → 1,001 (der gemeldete Fall);
- Transformieren-Leiste Breite/Höhe (`_mm_spin(0,01, …)`, Schritt 1) und Schritt-Felder der Transformieren- und
  Knoten-Leiste (`xf_step`, Knoten-Schritt, 0,01–100 mm, Schritt 1): 0,01 → 1,01;
- Zeichnen-Leiste Breite/Höhe (`_mm_spin(0,1, …)`, 1 Stelle): 0,1 → 1,1; Konturbreite (0–50 mm, 2 Stellen, Schritt 1);
- weitere Felder mit 2 Stellen und Schritt 1: Kopien-Abstand/Versatz, Bildumriss „Kleinste Fläche“ (mm²).
Vorschlag: eine gemeinsame gestufte Schrittweite für alle diese Felder (Erweiterung von `StepSpin` aus 303 nach unten,
dekadisch wie Affinity/Qt-„adaptiv“): unter 0,01 je 0,001 · bis 0,1 je 0,01 · bis 1 je 0,1 · bis 10 je 0,5 · darüber
je 1 (Grenzen beim Herunterzählen jeweils inklusive, Wert auf die Stufe gerundet wie in 303); feinste Stufe nie feiner
als die Nachkommastellen des Feldes. Strg+Rad (×10, Qt) bleibt. `getDouble` durch einen eigenen kleinen Dialog mit
StepSpin ersetzen. Felder mit fester, sinnvoller Schrittweite (z. B. Linienstärke 0,05, Glätten-Toleranz 0,01, Grad,
Prozent, ppi) bleiben unverändert. Offen beim Bau: Stufen bestätigen; ggf. auch Linienstärke/Toleranz progressiv.

GEBAUT in 1.16.28 (25.12.2026, ausgeliefert, freigegeben 25.12.2026 mit 1.16.31; Auftrag „Ok, baue wie von dir vorgeschlagen mit
339 und 340 neu“; Basis 1.16.27). Geändert gegenüber 1.16.27: LIESMICH, `__init__`, `app.py`, `bleed.py`,
`dialogs.py`, `document.py`, `imgeditdlg.py`, `presets.py`, `recolor.py`.
- 339 Saum: `bleed.alpha_geom(…, thr)` (Schwelle im Cache-Schlüssel); `SAUM_THR` 0,02, `SAUM_MAX` 15 pt,
  `_saum_gap` (98-%-Wert des Abstands Schnittlinie im Saum – deckende Fläche). In `page_ops`: berührt der 50-%-Umriss die
  Kontur nicht, Kandidat über den Saum-Umriss (`saum[idx] = (gap, g)`); ext = rundum außen + innen der Saum bis 2 pt in
  die deckende Fläche (`region_b.buffer(gap + TOL + 2,5)` minus `g.buffer(−2)`); grow + gap; `_image_ext(…, mix=True)`:
  Pixel = Deckung × Original + (1 − Deckung) × gewachsene Farbe (keine helle Naht). Freigestelltes Bild an der Kontur →
  immer Vektorweg (auch Einstellung „gerastert“). Butterfly (Schwelle 10 %): farbige Überfüllung, Saum auf Bildfarben.
- 339 negativer Abstand: `abs(off) < 0,05` → `off < 0,05` in `_cut_dialog.upd` (Überfüllung frei; „Ecken abrunden“ jetzt
  `abs(off) >= 0,05`), `_assign_apply`, Statusmeldung, „Linie übernehmen“, „Kontur bearbeiten“ (own, new_bleed, Meldung,
  n0-Meldung), `document.convert_file_cuts`, `presets`-Beschreibung; `recolor`: SEL `sp[2] >= 0,05` und SELG
  `off_m >= 0,05` überspringen, `_own_bleed_pages` entsprechend. Tooltips/Hilfe angepasst.
- 340: `StepSpin` (app) mit Stufen `STEPS` ((0,01; 0,001), (0,1; 0,01), (1; 0,1), (10; 0,5)), sonst 1; nie feiner als
  10^−Nachkommastellen; negative Werte nach Betrag (vom Nullpunkt weg/zum Nullpunkt hin). `step_value()` ersetzt
  `getDouble` bei „Aneinanderstoßende verschmelzen“. `_mm_spin` liefert StepSpin bei 0 ≤ Minimum < 1 und Einheit mm
  (Breite/Höhe und Schritt der Transformieren-/Knoten-Leiste, Zeichnen-Leiste, Konturbreite); Kopien-Abstand und
  Bildumriss „Kleinste Fläche“ ebenfalls StepSpin.
Tests: t339a (page_ops Butterfly auto/raster: Bild-Überfüllung, Saum gemischt), t339b (App: Bildumriss 10 %/Abstand 0,
50 %/−0,3 mm → Bild-Überfüllung, +1 mm → keine; auch mit „gerastert“; 1.16.27 rasterte bei 10 %), t339c (Abstand 0 auf dem
50-%-Umriss und Rechteckbild auto/raster/vector byte-gleich 1.16.27), t340 (Stufen hoch/runter, 1 Stelle, negativ);
Regression treg, t308, t312, t315, t321, t334, t336, t337, t338 gleich 1.16.27 (nur Zeiten); pyflakes ohne neue Meldungen.

FEHLER in 1.16.28 (Nutzer, 25.12.2026, Butterfly_Bleed_1.pdf: Schmetterling über Porsche-Wappen, Einstellung
„gerastert“): Überfüllung dunkler, zackig und unter dem Schmetterling-Rechteck unterbrochen. Ursache: `alpha_at` prüfte
das Bildrechteck – das Rechteck des Schmetterlings kreuzt die Wappenkontur, der Inhalt nicht → ganze Seite Vektorweg;
am Wappenrand liegen zwei schwarze Grundflächen mit Verlauf darüber und eine braune Schattenfläche, deren einzelne
Verlängerungen durchscheinen. 1.16.27 rasterte (hell, sauber). Zusätzlich (schon vorher, im Vektorweg): `blocker` und
221-Zone nahmen bei freigestellten Bildern das Rechteck → Überfüllung darunter ausgespart.

341 – Freigestellte Bilder decken in der Überfüllung nur mit ihrem Inhalt ab (Nutzer, 25.12.2026, mit der Korrektur
oben beauftragt: „Ja, 1.16.29 mit beiden Korrekturen bauen“).

GEBAUT in 1.16.29 (25.12.2026, ausgeliefert, freigegeben 25.12.2026 mit 1.16.31; Basis 1.16.28). Geändert: LIESMICH, `__init__`,
`bleed.py`.
- `_alpha_shapes(src, index, po, near)`: freigestellte Bilder, deren Rechteck die Zone um die Kontur (b + 2 TOL + 1 pt)
  schneidet → (Umriss 50 %, Saum-Umriss 2 %) über `alpha_geom` (gemerkt).
- `alpha_at` nur noch, wenn der Saum-Umriss die Kontur auf ≥ MIN_EDGE berührt; in der Auto-Prüfung auf Raster werden
  diese Bilder übersprungen.
- 341: `blocker(o)` und die 221-Zone verwenden für diese Bilder den 50-%-Umriss statt des Rechtecks.
Tests: t341b (Porsche-Seite „gerastert“ und auto → gerastert, Bild pixelgleich 1.16.27), t341 (Scheibe mit Kontur,
darüber freigestelltes Bild, Rechteck kreuzt: Überfüllung rundum, 1.16.22/1.16.28 unterbrochen), t339a/b/c wie 1.16.28
(Abstand 0 und Rechteckbild byte-gleich), Regression treg, t308, t312, t315, t321, t334, t336, t337, t338 gleich 1.16.28
(nur Zeiten); pyflakes ohne neue Meldungen.

342 – Gerastert/Vektor je Abschnitt der Schnittlinie statt je Überfüllungswert (Nutzer, 25.12.2026; Anlass: gemeinsame
Kontur Wappen + über den Rand ragender Schmetterling → Überfüllung dunkel, weil das Bild den ganzen Streifen auf Vektor
schaltete; Umgehung mit 2,0/2,1 mm und „Werte behalten, nur verschmelzen“ funktionierte). Dabei gefunden: Anzeige der
Überfüllung nur beim ersten Überfüllungswert aufgehellt.
343 – Schrittweite der Überfüllung bis 3 mm je 0,1, darüber je 0,5 mm (Nutzer, 25.12.2026).
Auftrag: „Du kannst direkt 1.16.30 mit 342 bauen“.

GEBAUT in 1.16.30 (25.12.2026, ausgeliefert, freigegeben 25.12.2026 mit 1.16.31; Basis 1.16.29). Geändert: LIESMICH, build.bat
(hidden-import spin), `__init__`, `app.py`, `bleed.py`, `dialogs.py`, `presets.py`, `render.py`, `splitdlg.py`; neu
`spin.py`.
- 342: `page_ops(…, _only_alpha=False)`; ergibt die Wahl „gerastert“ (Einstellung oder Auto wegen Verlauf/Bild an der
  Kontur) und berührt ein freigestelltes Bild die Kontur (`alpha_at`), dann `_hybrid_ops`: Vektorweg nur für die
  freigestellten Bilder (`_only_alpha`, übrige Objekte nicht in `touch`), deren Überfüllungsfläche als `counts["_aext"]`;
  liegt außerhalb davon (Kantenzone minus `_aext`+1 pt) ein anderes Objekt an der Kontur (≥ MIN_EDGE), `raster_ops(…,
  omit=_aext.buffer(−HYB_OVERLAP))` (HYB_OVERLAP 0,3 pt; omit auch vom inneren 0,3-pt-Streifen) und Befehle gerastert +
  Bild (Bild oben); sonst ganz Vektor wie 1.16.29. Fehlschlag → Vektor.
- Anzeige: `render._soft_bleed` klammert jeden Block `/PVbleed BMC … EMC` als Ganzes (`q /PVsoft gs … Q`,
  Verschachtelung gezählt); alte `/PVLueb BDC q`-Form (bis 1.9.3) wie bisher.
- 343: `spin.py` (StepSpin, `step_value` aus app verschoben, app importiert sie weiter; `TOP`-Stufe), `BleedSpin`
  (STEPS ((3,0; 0,1),), TOP 0,5) für die Überfüllung im Konturdialog, „Zuschneiden und skalieren“, „Aufteilen“, Vorgaben.
Tests: t342 (Wappen-Kontur 20 pt eingezogen ∪ Bildumriss Schmetterling, eine Kontur: 1.16.30 gerastert + Bild, 1.16.29
nur Vektor), t341/t341b/t339a/b/c wie 1.16.29 (Porsche „gerastert“ pixelgleich, Schmetterling allein weiter Vektor,
Abstand 0/Rechteckbild byte-gleich), Anzeige: zwei Überfüllungsblöcke beide 50 % (1.16.29 nur der erste), t343
(0,1…3,0 je 0,1, dann 3,5 … ; 3,0 runter 2,9), t340 unverändert; Regression treg, t308, t312, t315, t321, t334, t336,
t337, t338 gleich 1.16.29 (nur Zeiten); pyflakes ohne neue Meldungen.

344 – Bild-Überfüllung zuschneiden (Nutzer, 25.12.2026; Anlass Wappen_clean_Butterfly_GS.pdf: in ProofView mit
Ghostscript 10.08.0 Pixelrauschen am überstehenden Flügel, in PrimeView, PrintFactory Editor und GS 10.02 korrekt –
nicht nachstellbar mit GS 10.02: tiffsep, tiff32nc mit/ohne Überdrucksimulation, CMYK-Ausgabeprofil, tiff48nc, mit
ProofView-Aufbereitung Weiß/Lack → /None). An der Stelle: `PVBlImg1/2` in voller Originalgröße 5232 × 3904 mit SMask,
genutzt 0,4 bzw. 1 %. Auftrag „Ja, beides“ (1.16.31 + Testdatei für einen GS-Fehlerbericht).

GEBAUT in 1.16.31 (25.12.2026, ausgeliefert, freigegeben 25.12.2026 mit 1.16.31; Basis 1.16.30). Geändert: LIESMICH, `__init__`,
`bleed.py`.
- `_image_ext_calc`: nach `keep` (Überfüllungsfläche + 2 px) nur der Ausschnitt `cr` = Hüllrechteck von `keep` wird
  geschrieben (Bild, gewachsene Farben, SMask); Lage `pl2 = pl − c0`, `pb2 = r1 − pt − h`; Cache `_IMGX` speichert die
  Ausschnittgröße und cm mit.
- Testdatei `GS_SMask_Test.pdf` (aus der Nutzerdatei, nur PVBlImg2): S. 1 großes Bild mit Beschneidung (wie 1.16.30),
  S. 2 großes Bild ohne Beschneidung, S. 3 zugeschnitten (384 × 554) mit Beschneidung (wie 1.16.31); GS 10.02: alle drei
  gleich.
Tests: Bilddaten des Ausschnitts = Original-Ausschnitt (Bild und Maske identisch), GS 10.02 bei Bildauflösung (120 dpi)
pixelgleich 1.16.30, MuPDF bei anderen Auflösungen nur Abtastunterschiede; Rechteckbild-Test (t341) und Porsche
(„gerastert“) pixelgleich; t342 gerastert + Bild; Regression treg, t308, t312, t315, t321, t334, t336, t337, t338 gleich
1.16.30 (nur Zeiten); pyflakes ohne neue Meldungen.

345 – Behälter Stufe 2 (= 210 Stufe 2; Nutzer, 25.12.2026, „Ok, baue wie vorgeschlagen“): (1) Inhalt im Behälter
bearbeiten (Doppelklick, übrige Seite abgeblendet, Esc), (2) fremde Bildrahmen erkennen – zunächst nur der einfache Fall
„ein Bild mit genau einer Beschneidung direkt davor“, (3) Objektmanager: Behälter als Knoten.

GEBAUT in 1.16.32 (25.12.2026, ausgeliefert, freigegeben 25.12.2026 mit 1.16.33; Basis 1.16.31). Geändert: LIESMICH, `__init__`,
`app.py`, `canvas.py`, `objmgr.py`, `vecedit.py`.
- vecedit: `transform(…, inside=)` – Inhalte im Bearbeitungsmodus bleiben an ihrer Stelle der Behältergruppe, Block per
  `_inside_block`: Matrix erst nach dem Behälterpfad (X = C·M·C⁻¹, C = CTM nach dem Pfad). `box_info` (Pfad + volles
  Inhaltsrechteck), `box_tree` (ein Durchlauf, nur mit /PVbox in den Ressourcen; Blöcke innerhalb der Gruppe nicht
  doppelt, Kontur-Kopie über /PVboxS). Fremde Rahmen: `_clip_events`, `_frame_of` (nur Beschneidungen, die vom Bild
  etwas abschneiden UND deren q…Q-Gruppe nur dieses Bild malt; Seitenrand-Beschneidungen wie bei Canva zählen nicht),
  `clip_frames`, `adopt_clip` (Gruppe → /PVbox-Gruppe ohne Form wie 215, Pfad aus der Beschneidung, außen offene
  Markierungen nicht verdoppelt).
- canvas: `box_edit_requested`, `box_hit`-Rückruf, `set_box_edit`/`end_box_edit` (Abblendung 10.5, Inhaltsumriss magenta,
  Rahmen blau), Klick/Rahmenauswahl nur auf Inhalte (auch verdeckter Teil), Klick daneben/Auswahl außerhalb beendet;
  Doppelklick auf Behälter/Bildrahmen statt „gleiche Farbe“.
- app: `_box_edit_start/_show/_finish`, `_box_adopt`, `_frames`, `_box_struct`, `_box_tree_of` (Cache), Menü
  „Inhalt bearbeiten“, „Bildrahmen als Behälter übernehmen (n)“; Einpassen/Entnehmen/Zuschneiden übernehmen fremde
  Rahmen automatisch (`_box_sel`), ein Rückgängig-Schritt (`_box_squash`); Esc zuerst für den Modus; kein Platzhalter
  beim Verändern im Behälter.
- objmgr: `_nest_box` (Behälter: / Kontur des Behälters: / Inhalt:, „Behälter-Gruppe“, Knoten „Behälter ohne sichtbare
  Form“), Vorsilben bleiben beim Teil-Neuzeichnen.
Tests: Übernahme an echten Dateien pixelgleich (Unternehmensbroschüre, Plakat Frühlingskonzert, zs_cmyk 5 Rahmen mit
Markierungen, h_30_raster, GS_SMask_Test); Canva Herbstmarkt: nur Seitenrand-Beschneidungen → nichts übernommen;
GUI offscreen: Doppelklick → Modus/Abblendung, Ziehen im Rahmen, Klick auf verdeckten Teil, Klick daneben beendet,
Doppelklick auf Fläche weiter „gleiche Farbe“, Esc markiert die Behältergruppe, Einpassen/Entnehmen/Zuschneiden mit
Übernahme je ein Rückgängig-Schritt, eigener Behälter mit Kontur-Kopie (Inhalt verschieben, Gruppe verschieben),
Objektmanager-Baum; Regression treg, t304, t308, t312, t315, t321, t334, t336, t337, t338, tmove, tmove2 gleich 1.16.31
(nur Zeiten, Verschiebe-Tempo unverändert); pyflakes ohne neue Meldungen.

346 – Selektive Farbkorrektur in „Bild bearbeiten › Farbe und Tonwert“ (Nutzer, 25.12.2026; noch nicht bauen, auf die
Liste). Als aufklappbarer Abschnitt unter der Gradationskurve (Nutzerwahl, kein eigener Reiter). Vorschlag wie
Photoshop: Farbbereiche Rot, Gelb, Grün, Cyan, Blau, Magenta, Weiß, Neutral, Schwarz; je Bereich Regler C/M/Y/K
−100…+100 %; Methode relativ/absolut; CMYK-Bilder direkt auf den Kanälen (Schwarzaufbau bleibt), RGB über C = 1−R usw.;
weiche Übergänge zwischen den Bereichen; Pipette „Bereich wählen“ im Bild „vorher“, „Bereich zurücksetzen“;
Reihenfolge nach Tonwert/Kurve, vor Körnung/Retusche; Werte in den Anpassungswerten (norm_vals, describe_vals),
Vorschau/Lupe wie bisher. Ausbau (Vorschlag 25.12.2026, beauftragt): feste Bereiche + „Eigener Bereich“ (Pipette,
Farbtonbalken mit vier Griffen, Mindestsättigung, Helligkeitsbereich, „Auswahl zeigen“), je Bereich Farbton/Sättigung/
Helligkeit und C/M/Y/K relativ/absolut, Auswahl in LCh, mehrere Bereiche gleichzeitig.

347 – Alle Ansichten in „Bild bearbeiten“ so ausgerichtet wie die Hauptanzeige, nicht um 90° gedreht (Nutzer,
25.12.2026; noch nicht bauen). Befund: imgeditdlg zeigt die Pixel in Speicherrichtung, Bildmatrix (Drehung/Spiegelung
im PDF) und Seitendrehung (ref.rot) bleiben unberücksichtigt. Umsetzung: Ausrichtung aus CTM × Seitendrehung auf
0/90/180/270° (+ Spiegelung) runden, Vorschau vorher/nachher, Lupe, Körnung, Retusche/Radierer, Freistellen, Umriss
gedreht anzeigen; Klicks/Pinselstriche/Pipette/Ausschnittmitte zurück in Bildkoordinaten rechnen (gespeicherte Werte
bleiben in Bildkoordinaten, also kompatibel).

348 – Deckkraftverläufe (Fläche mit Luminanz-Verlaufsmaske im Grafikzustand, z. B. InDesign-Verlaufsweiche) im Menü
„Verlauf“ erkennen: „Deckkraftverlauf bearbeiten …“ (Deckkraft Anfang/Ende) und „Maske entfernen“ (Fläche wieder voll
deckend) (Nutzer, 25.12.2026; Anlass FlowFactory-Gradient.pdf: rote Fläche C30 M100 Y90 über dem Foto, /GS1 mit
/SMask /Luminosity, Gruppe = axialer Grauverlauf Weiß→Schwarz). Auftrag: „als 348 auf die Liste, und gleich zusammen
mit 346 wie von dir vorgeschlagen und 347 bauen“ → 1.16.33.

GEBAUT in 1.16.33 (25.12.2026, ausgeliefert, freigegeben 25.12.2026 „Freigabe für 1.16.32 und 1.16.33“; Basis 1.16.32): 346, 347, 348 + Korrektur
Einsetzen von Formen mit weicher Maske. Geändert: LIESMICH, `__init__`, `app.py`, `corel.py`, `gradient.py`,
`imgedit.py`, `imgeditdlg.py`.
- 346: `imgedit` – Anpassungswerte um 7. Element (Selektive Farbe) erweitert (`norm_selective`, `sel_entry`,
  `SEL_KEYS`), feste Bereiche über RGB-Anteile (`_fixed_weight`, wie Photoshop: Primärfarbe max−mitte, Mischfarbe
  mitte−min, Weiß/Schwarz/Neutral), eigene über LCh (`_custom_weight`: Farbtonabstand innen/außen, Mindest-Chroma,
  L-Bereich, weich), `apply_selective` nach den Farbstufen vor der Körnung; CMYK mit Profil: Lab-Umweg, übertragen wird
  nur new − base (Schwarzaufbau bleibt), C/M/Y/K direkt; RGB über 1 − Kanal. `sel_probe` (Pipette), `selective_weight`
  (Auswahl zeigen). `imgeditdlg`: `HueBar`, `SelectiveSection` (aufklappbar unter der Kurve, Seite 1 in QScrollArea
  ohne waagerechte Leiste), Pipette „sel“ über `_set_pick`/`_picked`, `_sel_overlay`.
- 347: `imgedit.orient_dims/orient_box/unorient_uv/orient_vals` (Körnungs- und Retusche-Striche, Versatz als Vektor);
  app `_adjust_sel`: `e["ori"]` aus CTM + Seitendrehung, small/mid/full/alpha/Ursprung aufrecht, `e["udims"]`,
  `e["vbox"]` aufrecht (`vbox_s` gespeicherte Lage), Werte beim Öffnen orient_vals, beim Übernehmen zurück;
  Dialog `_dims` statt `sinfo.w/h`.
- 348: `gradient.opacity_mask/opacity_masks/set_opacity_mask/remove_opacity_mask` (Luminanz-Maske, Gruppe malt genau
  einen Typ-2/3-Grauverlauf; neuer Grafikzustand /PVmkN nur für die markierten Objekte, Zustandsverlauf im Block
  ersetzt); app Menü „Verlauf“ erweitert, `_mask_edit` (Anfang/Ende %, Richtung umkehren), `_mask_remove`.
- Korrektur `corel._inline_once`: Aufrufer-SMask verfolgen (`sm`, mit q/Q); innere Grafikzustände mit `/SMask /None`
  verlieren den Schlüssel; keep_groups behält solche Formen. Typprüfung (nur ExtGState-Dictionaries).
Tests: FlowFactory: Verschieben eines Buchstabens – Verlauf bleibt (1.16.32: Fotostreifen Abweichung 40, 1.16.33 0,02),
Deckkraft 100 → 50 % und Entfernen, Strg+Z; Aufbereitung aller lokalen PDFs mit SMask + Formen per MuPDF gegen das
Original: Unternehmensbroschüre 1,22 → 0,0; Ghostscript-Eigenheit bei CMYK-Maskengruppe (Minimaltest Grau-Gruppe gleich).
Selektive Farbe: Gewichte je Bereich, relativ/absolut, RGB/CMYK mit und ohne Profil (reines Schwarz bleibt 0/0/0/100),
GUI: Pipette eigener Bereich (Grün 140°), Auswahl zeigen, Anwenden auf um 90° gedrehtem Bild (Rot +60° Farbton, Grün
entsättigt), Radierer in aufrechter Ansicht → gespeichert (0,95/0,05), Vorschau-Ecken wie auf der Seite; Dialog-
Screenshots; Behälter-Tests 1.16.32 unverändert; Regression treg, t304, t308, t312, t315, t321, t334, t336, t337, t338
gleich 1.16.32 (nur Zeiten); pyflakes ohne neue Meldungen.

349 – Zahlenfelder wie in CorelDRAW: zwischen Pfeil hoch und Pfeil runter eine waagerechte Griffleiste, mit der sich
der Wert durch Hoch-/Runterziehen schnell ändern lässt (Nutzer, 25.12.2026; alle fünf Programme → pf_style.py, überall
gleich). Muster in der Design-Fläche „Zahlenfelder mit Ziehleiste“ vom Nutzer bestätigt („Das passt mit den Pfeilen“):
Pfeile 11 × 6 px, Spalte 24 px, Linie 12 × 2 px (beim Greifen 3 px, blau), Greifzone 12 px. Auftrag „bauen mit 349“. Vorschlag: Griff als Linie zwischen den Pfeilen (QProxyStyle, CC_SpinBox), Zeiger ↕ beim
Überfahren; Ziehen nach oben = größer, 1 Schritt je 4 px über `stepBy` (PrimeView: progressive Schrittweiten 340/343
gelten mit), Umschalt = 10×, Strg = 1/10 Schritt (bei Kommazahlen), Esc während des Ziehens = zurück auf den Startwert;
über den Mausrad-/Eingabe-Helfer `install_input_helper`, damit es für alle Zahlenfelder ohne Änderung der Programme
wirkt. Neue Versionen aller fünf Programme nötig (STYLE_VERSION 4).

GEBAUT mit PrimeView 1.16.34 (25.12.2026, ausgeliefert, freigegeben 25.12.2026 mit 1.16.36; Basis 1.16.33) und gleichzeitig
PMM-Analyzer 2.8.2, ProofView 2.1.8, ArgyllCal 2.1.1, SpotPalette 1.5.3 (je nur pf_style.py, Version, LIESMICH, dazu die
Ausblend-Hilfen der Zahlenfelder ohne Pfeile).
- `pf_style.py` STYLE_VERSION 4 (identisch in allen fünf): `SPIN_BTN_W = 24`, `DRAG_PX = 4`, `_THEME`; Stylesheet
  `QAbstractSpinBox::up/down-button` (24 px, linke Trennlinie, Hover-Hintergrund), Pfeile `_spin_arrow` (11 × 6 px in
  13 × 13, zur Außenkante versetzt; normal/hover/gesperrt bzw. am Anschlag), `padding-right` 28 px.
  `_InputHelper`: Paint-Ereignis des Zahlenfelds – erst `sb.event(ev)`, dann die Linie (12 × 2 px, beim Greifen 3 px
  blau) zwischen den Pfeilen, nur unter der Maus; Lage der Pfeile über `style().subControlRect(CC_SpinBox, …)`
  (`_buttons`), Felder mit ausgeblendeten Pfeilen (Breite < 12) ohne Linie; Hover/MouseMove setzt `_hot` und Zeiger ↕;
  Druck in der Greifzone (Mitte ± max(3, 16 % der Höhe)) startet das Ziehen (Ereignis verbraucht), Bewegen →
  `stepBy` je 4 px (Umschalt ×10), Strg bei `QDoubleSpinBox` Zehntelschritt über `setValue`; Loslassen beendet, Esc
  (auch am Textfeld) setzt den Startwert.
- Ausblend-Hilfen: `QSpinBox::up-arrow, ::down-arrow { image: none; width: 0; height: 0; }` ergänzt in PrimeView
  `app._hide_spin_buttons` und `printdialog.py` (dort auch `padding-right: 8px`), ProofView Seitenfeld, ArgyllCal
  `_hide_spin_buttons`, SpotPalette `match_dialog._hide_spin_buttons`.
Tests: offscreen QDoubleSpinBox/QSpinBox/StepSpin dunkel und hell (20 px hoch = +5 Schritte, Umschalt, Esc, Pfeilklick wie
bisher, StepSpin über eigene Schrittweite, Feld ohne Pfeile ohne Linie und ohne Pfeilreste, gesperrt blass); alle fünf
Programme starten (STYLE_VERSION 4); Werkzeugleiste PrimeView passt; Regression PrimeView treg, t304, t308, t312,
t315, t321, t334, t337, t338 gleich 1.16.33, t336 zählt einen Ausrichtungskandidaten weniger (Ansicht durch breitere
Felder minimal kleiner).

Nachbesserung (Nutzer, 25.12.2026, „Gibt es die Pfeile auch eine Nummer kleiner, so wie in deinem Muster …“ – „Ja,
unbedingt“): GEBAUT mit PrimeView 1.16.35, ProofView 2.1.9, PMM-Analyzer 2.8.3, ArgyllCal 2.1.2, SpotPalette 1.5.4
(25.12.2026, ausgeliefert, freigegeben 25.12.2026 „Freigabe für alle Programme“; enthalten 1.16.34 usw.). `pf_style._spin_arrow`: Dreieck 9 × 5 px
in 13 × 13, Abstand ≈ 4 px zu Rand und Linie (die Felder sind 28 px hoch, das Muster 34 px); Dateiname `pfspin2_…`,
damit keine alten Bilder aus dem Temp-Ordner verwendet werden. Sonst nur Versionen und LIESMICH.

350 – „Färben“ wie in Photoshop (Farbton/Sättigung › Färben) in der selektiven Farbkorrektur (Nutzer, 25.12.2026; Auftrag „Du kannst bauen“).
Vorschlag: Häkchen „Färben“ je Bereich in der Ansicht „Farbton/Sättigung“; dann gilt Farbton absolut
0–360° und Sättigung absolut 0–100 (Vorgabe 25 wie Photoshop), Helligkeit −100…+100 wie bisher – die Pixel des Bereichs
bekommen alle diesen einen Farbton (Helligkeit bleibt), gewichtet mit der Auswahl (weiche Übergänge). Dazu ein neuer
Bereich „Alle Farben“ (ganzes Bild) für Sepia-/Duplex-Looks. Farbvorschau des gewählten Tons neben den Reglern; Pipette
„Ton übernehmen“ (Farbton/Sättigung einer Stelle im Bild). CMYK-Bilder: über Lab mit Profil, nur die Änderung je Kanal
übertragen (wie 346); ohne Profil Näherung. Gerechnet in LCh: h = gewählter Ton, C = Sättigung × Faktor, L wie Helligkeit.

GEBAUT in 1.16.36 (25.12.2026, ausgeliefert, freigegeben 25.12.2026 „Freigabe für alle Programme“; Basis 1.16.35). Geändert: LIESMICH, `__init__`,
`imgedit.py`, `imgeditdlg.py`. Eintrag der selektiven Farbe um Elemente 15–17 (Färben, Farbton 0–360 auf der
Photoshop-Skala, Sättigung 0–100) erweitert, ältere Einträge werden aufgefüllt; Bereich `SEL_ALL` „Alle Farben“
(Gewicht 1); `_lch_adjust` beim Färben: L wie Helligkeit, Ziel-Buntheit `COLORIZE_C` 0,8 × Sättigung × (1 − |L/50 − 1|),
Farbton `ps_hue_to_lch` (sRGB-Farbe des HSB-Tons → Lab-Farbton), a/b mit dem Gewicht gemischt; `lch_to_ps_hue` für die
Pipette. Dialog: Häkchen „Färben“, Farbfeld, „⌖ Ton übernehmen“ (Pipette „tone“), Regler Farbton/Sättigung schalten
auf 0–359°/0–100 um. Tests: Sepia (35/25) auf Rot/Grün/Grau/Weiß/Schwarz (Weiß und Schwarz bleiben neutral), Rot →
Blau nur im Bereich Rot, CMYK mit Profil, alte Einträge ohne Färben unverändert, GUI auf gedrehtem Bild (Sepia auf allen
vier Feldern, Pipette auf Blau → 224°/100), Regression t12/t338.

351 – (a) Fenstergröße von „Bild bearbeiten“ beim Verlassen speichern und beim nächsten Öffnen wiederherstellen (PrimeView,
Einstellung z. B. `adjust_geom`, auch Position; Bildschirm prüfen). (b) Doppelklick in ein Zahlenfeld setzt den Wert auf den
Neutralwert – alle fünf Programme über `pf_style.py` (Nutzer, 25.12.2026; Auswahl „Alle fünf Programme“, „Neutralwert“; Auftrag
„Nur PrimeView neu bauen. Und bei den anderen in der nächsten Revision“). Vorschlag: `_InputHelper` fängt MouseButtonDblClick im Textfeld eines Zahlenfelds ab; Neutralwert aus der
Widget-Eigenschaft `pfNeutral`, die Programme dort setzen, wo 0 nicht neutral ist (Bild bearbeiten: Weißpunkt 255, Gamma
1,00, Körnung Vorgaben; Überfüllung/Abstände usw.: Vorgabe aus den Einstellungen), sonst 0, wenn 0 im erlaubten Bereich
liegt, sonst der Wert beim ersten Anzeigen des Felds; danach Text markiert (Tippen ersetzt), ein Rückgängig-Schritt wie
eine normale Änderung. Felder ohne Pfeile (Seitennummer) und schreibgeschützte ausgenommen. Bisher markierte der
Doppelklick ein Wort im Feld.

GEBAUT in 1.16.37 (25.12.2026, freigegeben 26.12.2026 mit 1.16.40; Basis 1.16.36). Geändert: LIESMICH, `__init__`,
`app.py` (pfNoReset an X/Y/B/H der Objekt- und Beschnittleiste, pfNeutral 2 mm an der Überfüllung „Zuschneiden und
skalieren“), `imgeditdlg.py` (Fenstergröße/-lage `adjust_geom` mit restoreGeometry/saveGeometry in `store`;
pfNeutral für Weißpunkt 255, Gamma 1, Körnung, Ansicht, Retusche, eigener Bereich, Färben-Sättigung 25), `settings.py`
(`adjust_geom`), `spin.py` (BleedSpin pfNeutral 2,0), `pf_style.py` STYLE_VERSION 5 (in alle fünf Ordner kopiert; ProofView,
PMM-Analyzer, ArgyllCal, SpotPalette übernehmen ihn mit ihrer nächsten Version): `_InputHelper.neutral_of`, `_reset`,
Doppelklick (MouseButtonDblClick) im Textfeld bzw. außerhalb der Pfeilspalte, `_pf_first` beim ersten Show.
Tests: Doppelklick 0-Fallback, pfNeutral, Erstwert bei Bereich ohne 0, pfNoReset, Feld ohne Pfeile, BleedSpin 2 mm,
Doppelklick auf Pfeil = Schritt; Dialog-Größe gespeichert und beim nächsten Öffnen wiederhergestellt; Regression treg,
t308, t321, t334, t338 gleich 1.16.36.

352 – Selektive Farbe prüfen (Nutzer, 25.12.2026: „Überprüfe die Funktion …“, Screenshot „Da stimmt etwas nicht!“, Testdatei
Bärenfamilie-Rollup, Auftrag „Du kannst direkt neu bauen“). Befund: Bereiche wurden nacheinander gerechnet, der spätere
überschrieb den früheren (Eigener Bereich 3 mit Farbton −122 über Eigener Bereich 1 mit Färben 291/59 → Shirt Mint statt
Violett); „Auswahl zeigen“ zeigte das Ergebnis aller Bereiche. Dazu aus der Prüfung: (a) CMYK mit Profil – feste Bereiche
aus farbmetrischem sRGB, M100 zu 42 % „Rot“, C100 zu 27 % „Blau“; (b) eigener Bereich – nachgezogenes „± Übergang“ bzw.
„Helligkeit bis“ wurde im Feld nicht angezeigt; (c) CMYK – scheiterte die Profilumrechnung, passierte stillschweigend
nichts. Offen/Idee: Färben für Graustufenbilder (bräuchte Umwandlung nach RGB/CMYK).

GEBAUT in 1.16.38 (25.12.2026, freigegeben 26.12.2026 mit 1.16.40; Basis 1.16.37). Geändert: LIESMICH, `__init__`,
`imgedit.py` (`apply_selective` parallel: alle Bereiche vom selben Ausgangsbild, Lab-Umrechnung einmal, Änderung je
Bereich = Gerät(neu) − Gerät(Rückweg); Farbton/Sättigung/Helligkeit/Färben durch max(1, Σ Gewicht) geteilt, C/M/Y/K
addiert; `_cmyk_dev_rgb` für feste Bereiche bei CMYK auch mit Profil; Profilfehler → Näherung mit Hinweis; neu
`sel_overlaps`), `imgeditdlg.py` (`_preview`: „Auswahl zeigen“ mit nur dem gewählten Bereich, `_after_rgb`,
`_sel_overlap_note`; „Ton übernehmen“ auch im Bild „nachher“ über `_RGB_INFO`; `_custom_spins` zieht die Felder nach).
Tests: Rechentests RGB/CMYK mit und ohne Profil (Einzelbereiche wie 1.16.37, nur feste CMYK-Bereiche und RGB-Pixel außerhalb
geändert wie beabsichtigt), Nutzerfall Rollup (Reihenfolge egal, Überlappung gemittelt, Hinweis), GUI (Hinweis, Auswahl
zeigen nur Bereich 1 → 322°, Ton aus „nachher“, Feldabgleich), t12/t13/t15 gleich 1.16.37, Regression treg, t308, t321,
t334, t338 gleich 1.16.37.

353 – Eigener Bereich: Farbtonbalken links und rechts entkoppeln (Nutzer, 25.12.2026, Screenshot Farbtonbalken; noch nicht
bauen). Vorschlag: Eintrag um rechte Breiten erweitern (Elemente 18/19 = voll rechts, Übergang rechts; 10/11 = links; alte
Einträge ohne 18/19 symmetrisch wie bisher). Griff ziehen ändert nur seine Seite, mit Umschalt beide Seiten gleich (wie
bisher); Mitte ziehen oder „Farbton“ ändern verschiebt den Bereich mit beiden Breiten. Felder: „voll links / rechts“,
„Übergang links / rechts“ statt „± voll“/„± Übergang“. Pipette mit Umschalt/Alt erweitert bzw. verkleinert nur die Seite,
auf der der angeklickte Farbton liegt. `_custom_weight` mit getrennten Breiten für d < 0 und d > 0.

353 – Eigener Bereich: Farbtonbereich links und rechts der Mitte getrennt einstellen (Nutzer, 25.12.2026, Screenshot
Farbtonbalken: „Kannst du die Einstellungen hier für links und rechts entkoppeln?“). Vorschlag: Eintrag um „voll rechts“ und
„Übergang rechts“ erweitern (Elemente 18/19; fehlen sie – alte Bearbeitungen –, gelten die linken Werte, also wie bisher
symmetrisch); `_custom_weight` mit Abstand vorzeichenbehaftet (links Elemente 10/11, rechts 18/19). Farbtonbalken: alle vier
Griffe einzeln ziehbar, Umschalt beim Ziehen = beide Seiten gleich (bisheriges Verhalten), Ziehen in der Mitte verschiebt
alles. Felder statt „± voll/± Übergang“: „Voll: links … rechts …“ und „Übergang: links … rechts …“. Pipette „Wählen“ mit
Umschalt/Alt erweitert bzw. verkleinert nur die Seite, auf der die angeklickte Farbe liegt. „Farbton“ bleibt die Mitte
(Bezug für den Balken). Auftrag „Ok, bauen.“

GEBAUT in 1.16.39 (25.12.2026, freigegeben 26.12.2026 mit 1.16.40; Basis 1.16.38). Geändert: LIESMICH, `__init__`,
`imgedit.py` (`sel_entry` 20 Elemente, 18/19 = voll/Übergang rechts, fehlend = links; `_custom_weight` mit vorzeichen-
behaftetem Abstand; `selective_weight` ergänzt Einträge < 20), `imgeditdlg.py` (`HueBar` mit `hin_r`/`hout_r`, Griffe
`in_l/out_l/in_r/out_r`, Umschalt = beide Seiten; Felder `sp_hin_r`/`sp_hout_r` mit Präfix L/R in „Voll“/„Übergang“;
`_load`, `_hue_changed`, `_custom_spins` (Felder nachziehen je Seite), `picked` mit Umschalt/Alt nur auf der Seite der
Farbe). Tests: Gewichte symmetrisch wie bisher und asymmetrisch (L 12/35, R 40/70), alte Einträge → rechts = links,
Balken: rechter Übergang, linkes voll, Umschalt beide, Mitte verschieben; Feld R voll > Übergang zieht nach; Pipette
Umschalt links/rechts, Alt rechts; Rechentests gleich 1.16.38; t12/t13/t15 nur um die zwei neuen Werte/Meldung anders,
Pixel gleich; Regression treg, t308, t321, t334, t338 gleich 1.16.38.

354 – Farbtonbalken: übereinanderliegende Griffe (Nutzer, 26.12.2026: „baue deinen Vorschlag in die nächste Version ein“;
Fehler selbst nicht mehr nachstellbar). (1) Liegen innerer und äußerer Griff einer Seite übereinander (beide im Fangbereich),
entscheidet die erste Zugrichtung: nach außen = äußerer, nach innen = innerer (bisher links immer der äußere – nach innen
ging nichts –, rechts immer der innere). (2) Äußeren Griff nach innen über den inneren ziehen schiebt den inneren mit
(Gegenstück zu „innerer schiebt äußeren“).

355 – Farbtonbalken per Pfeilschaltflächen verschieben (Nutzer, 26.12.2026). Vorschlag: kleine ◀/▶-Schaltflächen links
und rechts am Balken (Stil wie die Pfeile der Zahlenfelder), Klick verschiebt die Mitte des Bereichs um 1°, Umschalt+Klick
um 10°, Gedrückthalten wiederholt mit steigender Schrittweite; ◀ = Bereich zu den Farben links (Farbton −), der Balken läuft
mit. Zusätzlich Pfeiltasten ←/→, wenn der Balken den Fokus hat. Breiten links/rechts bleiben dabei erhalten. Auftrag „Du kannst bauen“ (26.12.2026).

GEBAUT in 1.16.40 (354 und 355; 26.12.2026, freigegeben 26.12.2026 mit 1.16.40; Basis 1.16.39). Geändert: LIESMICH,
`__init__`, `imgeditdlg.py` (`HueBar`: `_hits` – Griffe im Fangbereich gleichauf ±2 px, `_choose` nach Zugrichtung,
Auflösung bei der ersten Bewegung ≥ 1 px; äußerer Griff schiebt inneren nach innen; `shift`, `keyPressEvent` ←/→,
ClickFocus; `_side_arrow`; SelectiveSection `b_hl`/`b_hr` mit autoRepeat 350/60 ms, `_nudge` 1°/2° ab 10/5° ab 25
Wiederholungen, Umschalt 10°, Zähler über `isDown`). Tests: alle vier Griffe auf 30 → links nach innen 10/30, links
übereinander nach außen 30/60, rechts übereinander nach außen 30/60, äußerer über inneren nach innen 10/10, beide inneren
auf 0 nach rechts → rechts; ◀ −1, ▶ +1, Umschalt ▶ +10, 2,5 s gehalten 300 → 35, Umlauf 359 → 0, ←/Umschalt+←;
353-Tests, Rechentests, t12/t13/t15 und Regression treg, t308, t321, t334, t338 gleich 1.16.39.

## Vorschlag, noch nicht beauftragt

- ProofView: Bibliotheksauswahl beim Öffnen der Einstellungen neu aus der Datei lesen – sonst schreibt ein laufendes
  ProofView beim OK in seinen Einstellungen eine in PageView geänderte Auswahl wieder zurück.

## Nur Idee, weit hinten

- Android-Viewer als eigene App (Kotlin + MuPDF, ISO-Coated-Darstellung), deutlich reduzierter Funktionsumfang.
