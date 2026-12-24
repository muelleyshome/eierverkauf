import { useCallback, useMemo, useState } from "react";
import { Select } from "@/components/ui/select";
import { Geladen } from "@/components/Geladen";
import { Skeleton } from "@/components/ui/skeleton";
import { PageHeader, Panel } from "@/components/PageHeader";
import {
  ExportKnoepfe,
  VergleichsDiagramm,
  VergleichsLegende,
  VergleichsTabelle,
} from "@/components/VergleichsAnsicht";
import { exportExcelUrl, exportPdfUrl, getJahresvergleich } from "@/api/client";
import { zeilenAusJahresvergleich } from "@/lib/vergleich";
import { useLaden } from "@/hooks/useLaden";
import { useKundenFilter } from "@/context/KundenFilterContext";

const ANZAHL_JAHRE_AUSWAHL = 6;

export default function Jahresvergleich() {
  const aktuellesJahr = new Date().getFullYear();
  const { kunden } = useKundenFilter();
  const [jahr, setJahr] = useState<number>(aktuellesJahr);
  const laden = useLaden(useCallback(() => getJahresvergleich(jahr, kunden), [jahr, kunden]));
  const daten = laden.zustand.status === "bereit" ? laden.zustand.daten : null;
  const zeilen = useMemo(() => (daten ? zeilenAusJahresvergleich(daten) : []), [daten]);
  const jahrOptionen = Array.from({ length: ANZAHL_JAHRE_AUSWAHL }, (_, i) => aktuellesJahr - i);
  const beschriftung = { labelAktuell: String(jahr), labelVorjahr: String(jahr - 1) };

  return (
    <div className="max-w-[1400px] space-y-4 md:space-y-6">
      <PageHeader
        title="Jahresvergleich"
        subtitle="Ganzes Kalenderjahr im Vergleich zum Vorjahr, Monat für Monat."
        withZeitraumFilter={false}
        withKundenFilter
      />

      <Panel
        title={<>{jahr} vs. {jahr - 1}</>}
        actions={
          <div className="flex items-center gap-3">
            <VergleichsLegende {...beschriftung} />
            <Select
              value={String(jahr)}
              onChange={(e) => setJahr(Number(e.target.value))}
              className="h-8 w-24 border-rule text-xs tabular-nums"
              aria-label="Jahr wählen"
            >
              {jahrOptionen.map((j) => <option key={j} value={j}>{j}</option>)}
            </Select>
            <ExportKnoepfe
              excelHref={exportExcelUrl({ typ: "jahresvergleich", jahr, kunden })}
              pdfHref={exportPdfUrl({ typ: "jahresvergleich", jahr, kunden })}
            />
          </div>
        }
      >
        <Geladen laden={laden} platzhalter={<Skeleton className="h-[260px] sm:h-[360px]" />}>
          {() => <VergleichsDiagramm zeilen={zeilen} {...beschriftung} />}
        </Geladen>
      </Panel>

      {laden.zustand.status !== "fehler" && (
        <Panel>
          {laden.zustand.status === "laedt" ? <Skeleton className="h-72" /> : (
            <VergleichsTabelle zeilen={zeilen} ersteSpalte="Monat" {...beschriftung} />
          )}
        </Panel>
      )}
    </div>
  );
}
