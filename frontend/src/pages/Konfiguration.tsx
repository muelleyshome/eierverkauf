import { useMemo, useState } from "react";
import { toast } from "sonner";
import { Info } from "lucide-react";
import { PageHeader, Panel } from "@/components/PageHeader";
import { Geladen } from "@/components/Geladen";
import { Skeleton } from "@/components/ui/skeleton";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import {
  ArtikelEierKonfig,
  getArtikelEierKonfig,
  putArtikelEierKonfig,
} from "@/api/client";
import { useLaden } from "@/hooks/useLaden";
import { artikelLabel } from "@/lib/artikel";
import { fehlerText } from "@/lib/fehler";
import { leseFaktor, MAX_FAKTOR } from "@/lib/faktor";
import { formatZahl } from "@/lib/formatierung";

interface ZeilenHinweis {
  einheit_text: string;
  hinweis?: string;
}

// Klar lesbarer Hinweistext je Artikel-Code, was der Faktor bedeutet.
// Der Faktor greift nur bei Positionen mit Einheit PACK — stk-Positionen
// zählen immer 1:1 als Eier, kg-Positionen nie (siehe berechne_eier()).
const HINWEISE: Record<string, ZeilenHinweis> = {
  "10er Kvp":         { einheit_text: "Eier pro PACK" },
  "6er Kvp":          { einheit_text: "Eier pro PACK" },
  "Lose 180":         { einheit_text: "Eier pro PACK", hinweis: "Greift nur bei PACK-Positionen — Stück-Positionen zählen 1:1." },
  "Lose 20":          { einheit_text: "Eier pro PACK", hinweis: "Greift nur bei PACK-Positionen — Stück-Positionen zählen 1:1." },
  "Lose unsortiert":  { einheit_text: "Eier pro PACK", hinweis: "Greift nur bei PACK-Positionen — Stück-Positionen zählen 1:1." },
  "Gewicht (kg)":     { einheit_text: "Eier pro PACK", hinweis: "kg-Positionen erhalten nie eine Stückzahl. Leer lassen." },
  "Sonstige":         { einheit_text: "Eier pro PACK", hinweis: "Greift nur bei PACK-Positionen — Stück-Positionen zählen 1:1." },
};

function alsEingaben(daten: ArtikelEierKonfig[]): Record<string, string> {
  return Object.fromEntries(daten.map((e) => [e.artikel_code, e.faktor === null ? "" : String(e.faktor)]));
}

/** Formular über den geladenen Faktoren; Eingaben bleiben bis zum Speichern lokal. */
function FaktorenFormular({ start }: { start: ArtikelEierKonfig[] }) {
  const [daten, setDaten] = useState(start);
  const [werte, setWerte] = useState(() => alsEingaben(start));
  const [speichert, setSpeichert] = useState(false);

  const hatAenderung = useMemo(() => {
    return daten.some((eintrag) => {
      const aktuell = werte[eintrag.artikel_code] ?? "";
      const original = eintrag.faktor === null ? "" : String(eintrag.faktor);
      return aktuell.trim() !== original;
    });
  }, [daten, werte]);

  function setWert(artikel_code: string, value: string) {
    setWerte((prev) => ({ ...prev, [artikel_code]: value }));
  }

  async function handleSpeichern() {
    // Leeres Feld → faktor=null. Ungültige Eingabe → Toast + Abbruch.
    const payload: ArtikelEierKonfig[] = [];
    for (const eintrag of daten) {
      const faktor = leseFaktor(werte[eintrag.artikel_code] ?? "");
      if (faktor === undefined) {
        toast.error(`Ungültiger Wert für „${artikelLabel(eintrag.artikel_code)}“`, {
          description: `Bitte eine ganze Zahl von 0 bis ${formatZahl(MAX_FAKTOR)} eingeben oder leer lassen.`,
        });
        return;
      }
      payload.push({ artikel_code: eintrag.artikel_code, faktor });
    }
    setSpeichert(true);
    try {
      const antwort = await putArtikelEierKonfig(payload);
      toast.success("Konfiguration gespeichert", {
        description: `${formatZahl(antwort.neu_berechnete_belege)} Belege neu berechnet.`,
      });
      // Lokalen Daten-Snapshot aktualisieren, damit hatAenderung wieder false ist.
      setDaten(payload);
    } catch (e) {
      toast.error("Speichern fehlgeschlagen", { description: fehlerText(e) });
    } finally {
      setSpeichert(false);
    }
  }

  return (
    <>
      <div className="space-y-3">
        {daten.map((eintrag) => {
          const meta = HINWEISE[eintrag.artikel_code] ?? { einheit_text: "Eier pro Einheit" };
          return (
            <div
              key={eintrag.artikel_code}
              className="flex flex-col sm:flex-row sm:items-center gap-2 sm:gap-4 rounded-lg border border-rule bg-background/40 px-4 py-3"
            >
              <div className="flex-1 min-w-0">
                <div className="text-base text-ink truncate">
                  {artikelLabel(eintrag.artikel_code)}
                </div>
                {meta.hinweis && (
                  <div className="text-xs text-muted-foreground mt-0.5">
                    {meta.hinweis}
                  </div>
                )}
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <Input
                  // Textfeld: type="number" liefert bei „1,5" einen leeren Wert — das würde den Faktor löschen.
                  type="text"
                  inputMode="numeric"
                  value={werte[eintrag.artikel_code] ?? ""}
                  onChange={(e) => setWert(eintrag.artikel_code, e.target.value)}
                  placeholder="—"
                  className="h-11 w-24 tabular-nums text-right"
                  aria-label={`Faktor für ${artikelLabel(eintrag.artikel_code)}`}
                />
                <span className="text-xs tabular-nums text-muted-foreground whitespace-nowrap">
                  {meta.einheit_text}
                </span>
              </div>
            </div>
          );
        })}
      </div>

      <div className="mt-6 flex flex-col sm:flex-row sm:items-center sm:justify-end gap-3">
        {hatAenderung && !speichert && (
          <span className="text-xs tabular-nums text-muted-foreground">
            Ungespeicherte Änderungen
          </span>
        )}
        <Button
          onClick={handleSpeichern}
          disabled={speichert || !hatAenderung}
          className="h-11 min-w-[160px]"
        >
          {speichert ? "Speichert…" : "Speichern"}
        </Button>
      </div>
    </>
  );
}

export default function Konfiguration() {
  const konfiguration = useLaden(getArtikelEierKonfig);
  return (
    <div className="space-y-8 max-w-[1400px]">
      <PageHeader
        eyebrow="System"
        title="Eier-Konfiguration"
        subtitle="Faktoren für die Eier-Berechnung pro Artikel-Code."
        withZeitraumFilter={false}
      />

      <Panel title="Eier pro Einheit">
        <div className="mb-6 flex items-start gap-3 rounded-md border border-brand-strong/40 bg-brand/20 p-4 text-sm text-ink">
          <Info className="h-5 w-5 shrink-0 text-brand-strong mt-0.5" aria-hidden="true" />
          <p>
            Der Faktor gilt <strong>nur für Positionen mit Einheit PACK</strong> (Menge zählt
            Verpackungen). Stück-Positionen (stk) zählen immer 1:1 als Eier, kg-Positionen
            erhalten nie eine Stückzahl. Änderungen wirken{" "}
            <strong>sofort auf alle bisher importierten Belege</strong> — Dashboard und
            Auswertungen werden automatisch mit den neuen Faktoren neu berechnet.
          </p>
        </div>

        <Geladen laden={konfiguration} platzhalter={<Skeleton className="h-80" />}>
          {(daten) => <FaktorenFormular start={daten} />}
        </Geladen>
      </Panel>
    </div>
  );
}
