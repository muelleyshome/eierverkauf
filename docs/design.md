# Design-Regeln „Buchenhof"

Einzige Quelle für Gestaltungsregeln der Oberfläche. Gilt seit v1.16.0.

## Grundlagen

- Farben von buchenhof.de: Hellgrün `#B5D556`, Anthrazit `#353535`. Logos liegen lokal
  (offline): `src/assets/buchenhof-wortmarke.png` (weiße Schrift, nur auf Anthrazit),
  `public/favicon.png`, `export/assets/buchenhof-baum.png` (PDF). Nutzung ist freigegeben.
- Schrift: nur `Inter Variable` über `@fontsource-variable/inter`. Bei Änderungen `main.tsx`,
  `--font-sans` in `index.css` und `fontFamily` in `tailwind.config.ts` synchron halten.
- Zahlen mit `tabular-nums`, keine Monospace-Schrift. UI-Texte deutsch.

## Farben

Stehen nur in `frontend/src/index.css` als RGB-Kanäle, hell unter `:root`, dunkel unter
`:root[data-theme="dunkel"]`. In Komponenten keine Hex-Werte und kein `bg-white/…`.

| Token | Verwendung |
|---|---|
| `brand` | Flächen, Balken, aktive Pillen; Text darauf `text-brand-foreground` |
| `brand-strong` | grüner Text und Icons (`brand` ist als Textfarbe zu hell) |
| `chrome` | Navigation, Hero-Karte |
| `canvas`, `surface`, `ink`, `muted-foreground`, `rule` | Grund, Karten, Text, Linien |
| `positive`, `negative` | Veränderungen, Fehler |

- `.chrome-flaeche` für Navigation auf Anthrazit (sichtbarer Fokusring),
  `.flaeche-dunkel` für die Hero-Karte: beide setzen Tokens lokal um.
- Hell/Dunkel: `lib/farbschema.ts`; `public/farbschema.js` setzt das Attribut vor dem ersten
  Rendern. Beide synchron halten.
- Excel und PDF nutzen dieselbe Palette als Konstanten (`export/*.py`).

## Bausteine

| Zweck | Baustein |
|---|---|
| Seitenkopf, Filter, Excel-Knopf | `PageHeader` (`withZeitraumFilter`, `withKundenFilter`, `exportHref`) |
| Karte | `Panel`, einziger Karten-Wrapper, kein Eyebrow darüber |
| Laden, Fehler | `useLaden` + `Geladen` bzw. `LadeFehler`; Daten nie über einen Filterwechsel hinweg behalten |
| Leer | `LeerHinweis` in Karten, `EmptyState` mit Illustration |
| Unbekannte Adresse oder Nummer | `NichtGefunden` |
| Liste mit Suche und Sortierung | `DataTable`; Zeilenlink über `zeilenZiel`, Dialog über `onRowClick` |
| Rohe Tabelle | `TABELLE_STICKY_ERSTE_SPALTE` und `ZAHL` aus `lib/tabelle.ts` |
| Umschalter | `Umschalter` (setzt `aria-pressed`) |
| Kennzahl | `KPICard`, höchstens eine `variant="hero"` je Seite |
| Jahres- und Zeitraumvergleich | `VergleichsAnsicht` |

Filter nur zeigen, wenn sie auf der Seite wirken. `components/ui/` sind shadcn-Dateien: über
die CLI erneuern, Abweichungen per `className` am Einsatzort.

## Tabellen

- Zahlen rechtsbündig, Text linksbündig.
- **Zahlenspalten brauchen `sortingFn: "basic"`**, sonst sortiert TanStack alphabetisch
  (1, 10, 2). `DataTable` richtet diese Spalten auch rechts aus.
- Unter `md` zeigt `DataTable` Karten; Steuerung über `meta.mobilePriority`.

## Diagramme

- Farben, Tooltip, Achse, Raster aus `useChartFarben()`. Balken `eierFlaeche`, Linien `eier`.
- `isAnimationActive={false}`, `axisLine={false} tickLine={false}`, responsive Höhe.
- Achsen mit vielen Punkten: `interval="preserveEnd"`, `minTickGap={8}`, bei Flächen
  `padding={{ left: 18, right: 18 }}`. Nicht `preserveStartEnd`: Damit fehlen Monate.

## Bedienbarkeit

- Text mindestens 4,5:1 Kontrast, Fokusring und Bedienelemente 3:1, hell und dunkel.
- Alles per Tastatur erreichbar; klickbare Zeilen enthalten einen echten Link oder Knopf.
- Felder und Icon-Knöpfe haben einen Namen (`Label` oder `aria-label`).
- Dialoge ohne Radix-Trigger geben den Fokus über `onCloseAutoFocus` zurück.
- Hauptaktionen mindestens 44 px hoch. Ab 390 px kein seitliches Scrollen der Seite.
- Layout: Seitenleiste ab `lg`, Drawer `md`–`lg`, Tab-Leiste unter `md`. Grenzen in
  JavaScript über `useIstMobil()`.
