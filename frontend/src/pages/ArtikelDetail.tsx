import { useCallback } from "react";
import { useParams } from "react-router-dom";
import {
  Bar, BarChart, Brush, CartesianGrid, Line, LineChart,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { FileSpreadsheet, FileText } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Geladen } from "@/components/Geladen";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow,
} from "@/components/ui/table";
import { TABELLE_STICKY_ERSTE_SPALTE, ZAHL } from "@/lib/tabelle";
import { LeerHinweis } from "@/components/EmptyState";
import { NichtGefunden } from "@/components/NichtGefunden";
import { ChartToggle } from "@/components/ChartToggle";
import { PageHeader, Panel } from "@/components/PageHeader";
import { exportExcelUrl, exportPdfUrl, getArtikelMonate } from "@/api/client";
import { useLaden } from "@/hooks/useLaden";
import { useKundenFilter } from "@/context/KundenFilterContext";
import { useZeitraum } from "@/context/ZeitraumContext";
import { artikelLabel, istBekannterArtikel } from "@/lib/artikel";
import { formatCentJeEi, formatEuro, formatMonat, formatZahl, mitMonatsLabel } from "@/lib/formatierung";
import { useChartFarben } from "@/lib/chart-farben";

export default function ArtikelDetail() {
  const { farben, tooltip, achse, raster } = useChartFarben();
  const { code } = useParams<{ code: string }>();
  const artikel = code ?? "";
  const { von, bis } = useZeitraum();
  const { kunden } = useKundenFilter();
  const monate = useLaden(
    useCallback(() => getArtikelMonate(artikel, { von, bis, kunden }), [artikel, von, bis, kunden]),
  );

  // Codes mit Verkäufen immer zeigen, auch wenn die Liste hier einmal nachhinkt.
  if (!istBekannterArtikel(artikel) && monate.zustand.status === "bereit" && monate.zustand.daten.length === 0) {
    return (
      <NichtGefunden
        titel="Artikel nicht gefunden"
        text={`Den Artikel „${artikel}“ gibt es nicht.`}
        zurueck={{ to: "/artikel", label: "Zur Artikelliste" }}
      />
    );
  }

  return (
    <div className="space-y-8 max-w-[1400px]">
      <PageHeader
        withKundenFilter
        back={{ to: "/artikel", label: "Zur Artikelliste" }}
        eyebrow="Artikel"
        title={<span className="tabular-nums">{artikelLabel(artikel)}</span>}
        actions={
          <>
            <Button asChild variant="outline" size="sm" className="border-rule">
              <a href={exportExcelUrl({ typ: "artikel_monate", von, bis, kunden, code: artikel })} target="_blank" rel="noreferrer">
                <FileSpreadsheet className="h-4 w-4" /> Excel
              </a>
            </Button>
            <Button asChild variant="outline" size="sm" className="border-rule">
              <a href={exportPdfUrl({ typ: "artikel_monate", von, bis, kunden, code: artikel })} target="_blank" rel="noreferrer">
                <FileText className="h-4 w-4" /> PDF
              </a>
            </Button>
          </>
        }
      />

      <Panel title="Monatsverlauf">
        <Geladen laden={monate} platzhalter={<Skeleton className="h-[350px]" />}>
          {(zeilen) => zeilen.length === 0 ? <LeerHinweis>Keine Verkäufe im gewählten Zeitraum.</LeerHinweis> : <ChartToggle render={(modus) => (
            <ResponsiveContainer width="100%" height={350}>
              {modus === "bar" ? (
                <BarChart data={mitMonatsLabel(zeilen)} margin={{ top: 10, right: 12, left: 0, bottom: 0 }}>
                  <CartesianGrid {...raster} vertical={false} />
                  <XAxis dataKey="monatLabel" stroke={farben.text} tick={achse} />
                  <YAxis tickFormatter={(v: number) => formatZahl(v)} stroke={farben.text} tick={achse} />
                  <Tooltip formatter={(v: number) => formatZahl(v)} contentStyle={tooltip} />
                  <Bar isAnimationActive={false} maxBarSize={56} dataKey="eier" fill={farben.eierFlaeche} radius={[4, 4, 0, 0]} />
                  <Brush dataKey="monatLabel" height={20} stroke={farben.eier} fill={farben.flaeche} />
                </BarChart>
              ) : (
                <LineChart data={mitMonatsLabel(zeilen)} margin={{ top: 10, right: 12, left: 0, bottom: 0 }}>
                  <CartesianGrid {...raster} vertical={false} />
                  <XAxis dataKey="monatLabel" stroke={farben.text} tick={achse} />
                  <YAxis tickFormatter={(v: number) => formatZahl(v)} stroke={farben.text} tick={achse} />
                  <Tooltip formatter={(v: number) => formatZahl(v)} contentStyle={tooltip} />
                  <Line isAnimationActive={false} type="monotone" dataKey="eier" stroke={farben.eier} strokeWidth={2} dot={{ fill: farben.eier, r: 3 }} />
                  <Brush dataKey="monatLabel" height={20} stroke={farben.eier} fill={farben.flaeche} />
                </LineChart>
              )}
            </ResponsiveContainer>
          )} />}
        </Geladen>
      </Panel>

      {monate.zustand.status === "bereit" && monate.zustand.daten.length > 0 && (
        <Panel title="Detailwerte">
          <div className="-mx-4 px-4 sm:-mx-6 sm:px-6 overflow-x-auto">
            <Table className={TABELLE_STICKY_ERSTE_SPALTE}>
              <TableHeader>
                <TableRow className="border-rule">
                  <TableHead className="tabular-nums text-xs">Monat</TableHead>
                  <TableHead className={`text-xs ${ZAHL}`}>Menge</TableHead>
                  <TableHead className={`text-xs ${ZAHL}`}>Eier</TableHead>
                  <TableHead className={`text-xs ${ZAHL}`}>Umsatz</TableHead>
                  <TableHead className={`text-xs ${ZAHL}`}>Umsatz/Ei</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {monate.zustand.daten.map((m) => (
                  <TableRow key={m.monat} className="border-rule">
                    <TableCell>{formatMonat(m.monat)}</TableCell>
                    <TableCell className={ZAHL}>{formatZahl(m.menge ?? 0, 2)}</TableCell>
                    <TableCell className={ZAHL}>{formatZahl(m.eier)}</TableCell>
                    <TableCell className={ZAHL}>{formatEuro(m.umsatz)}</TableCell>
                    <TableCell className={ZAHL}>{formatCentJeEi(m.eier_umsatz, m.eier)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </Panel>
      )}
    </div>
  );
}
