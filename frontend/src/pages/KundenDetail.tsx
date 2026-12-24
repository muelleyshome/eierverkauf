import { useCallback, useState } from "react";
import { useParams } from "react-router-dom";
import {
  Bar, BarChart, Brush, CartesianGrid, ComposedChart, Line, LineChart,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { FileSpreadsheet, FileText } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Geladen } from "@/components/Geladen";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Select } from "@/components/ui/select";
import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow,
} from "@/components/ui/table";
import { TABELLE_STICKY_ERSTE_SPALTE, ZAHL } from "@/lib/tabelle";
import { LeerHinweis } from "@/components/EmptyState";
import { NichtGefunden } from "@/components/NichtGefunden";
import { ChartToggle } from "@/components/ChartToggle";
import { PageHeader, Panel } from "@/components/PageHeader";
import {
  exportExcelUrl, exportPdfUrl, getKundeJahresvergleich,
  getKundeMonate, getKundeStamm,
} from "@/api/client";
import { useLaden } from "@/hooks/useLaden";
import { useZeitraum } from "@/context/ZeitraumContext";
import { formatCentJeEi, formatEuro, formatMonat, formatZahl, monatsKurz, mitMonatsLabel } from "@/lib/formatierung";
import { useChartFarben } from "@/lib/chart-farben";

export default function KundenDetail() {
  const { farben, tooltip, achse, raster } = useChartFarben();
  const params = useParams<{ nr: string }>();
  const nr = params.nr ?? "";
  const { von, bis } = useZeitraum();
  const [jahr, setJahr] = useState<number>(new Date().getFullYear());
  const stamm = useLaden(useCallback(() => getKundeStamm(nr), [nr]));
  const monate = useLaden(useCallback(() => getKundeMonate(nr, { von, bis }), [nr, von, bis]));
  const vergleich = useLaden(useCallback(() => getKundeJahresvergleich(nr, jahr), [nr, jahr]));

  const aktuellesJahr = new Date().getFullYear();
  const jahrOptionen = Array.from({ length: 6 }, (_, i) => aktuellesJahr - i);

  if (stamm.zustand.status === "fehler" && stamm.zustand.nichtGefunden) {
    return (
      <NichtGefunden
        titel="Kunde nicht gefunden"
        text={`Zur Kundennummer „${nr}“ gibt es keine Verkäufe.`}
        zurueck={{ to: "/kunden", label: "Zur Kundenliste" }}
      />
    );
  }

  return (
    <div className="space-y-8 max-w-[1400px]">
      <PageHeader
        back={{ to: "/kunden", label: "Zur Kundenliste" }}
        eyebrow={`Kunde · ${nr}`}
        title={stamm.zustand.status === "bereit" ? stamm.zustand.daten.kundenname : nr}
        actions={
          <>
            <Button asChild variant="outline" size="sm" className="border-rule">
              <a href={exportExcelUrl({ typ: "kunde_monate", von, bis, kunde_nr: nr })} target="_blank" rel="noreferrer">
                <FileSpreadsheet className="h-4 w-4" /> Excel
              </a>
            </Button>
            <Button asChild variant="outline" size="sm" className="border-rule">
              <a href={exportPdfUrl({ typ: "kunde_monate", von, bis, kunde_nr: nr })} target="_blank" rel="noreferrer">
                <FileText className="h-4 w-4" /> PDF
              </a>
            </Button>
          </>
        }
      />

      <Tabs defaultValue="monatsverlauf">
        <TabsList className="bg-surface border border-rule">
          <TabsTrigger value="monatsverlauf">Monatsverlauf</TabsTrigger>
          <TabsTrigger value="jahresvergleich">Jahresvergleich</TabsTrigger>
        </TabsList>

        <TabsContent value="monatsverlauf" className="space-y-6 mt-6">
          <Panel title="Eier pro Monat">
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
                      <TableHead className={`text-xs ${ZAHL}`}>Eier</TableHead>
                      <TableHead className={`text-xs ${ZAHL}`}>Umsatz</TableHead>
                      <TableHead className={`text-xs ${ZAHL}`}>Umsatz/Ei</TableHead>
                      <TableHead className={`text-xs ${ZAHL}`}>Positionen</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {monate.zustand.daten.map((m) => (
                      <TableRow key={m.monat} className="border-rule">
                        <TableCell>{formatMonat(m.monat)}</TableCell>
                        <TableCell className={ZAHL}>{formatZahl(m.eier)}</TableCell>
                        <TableCell className={ZAHL}>{formatEuro(m.umsatz)}</TableCell>
                        <TableCell className={ZAHL}>{formatCentJeEi(m.eier_umsatz, m.eier)}</TableCell>
                        <TableCell className={`${ZAHL} text-muted-foreground`}>{formatZahl(m.positionen ?? 0)}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            </Panel>
          )}
        </TabsContent>

        <TabsContent value="jahresvergleich" className="space-y-6 mt-6">
          <Panel
            title={`${jahr} vs. ${jahr - 1}`}
            actions={
              <Select value={String(jahr)} onChange={(e) => setJahr(Number(e.target.value))} className="h-11 w-32 border-rule" aria-label="Jahr wählen">
                {jahrOptionen.map((j) => <option key={j} value={j}>{j}</option>)}
              </Select>
            }
          >
            <Geladen laden={vergleich} platzhalter={<Skeleton className="h-[350px]" />}>
              {(zeilen) => <ResponsiveContainer width="100%" height={350}>
                <ComposedChart
                  data={zeilen.map((v) => ({ ...v, monatLabel: monatsKurz(v.monat) }))}
                  margin={{ top: 10, right: 12, left: 0, bottom: 0 }}
                >
                  <CartesianGrid {...raster} vertical={false} />
                  <XAxis dataKey="monatLabel" stroke={farben.text} tick={achse} />
                  <YAxis tickFormatter={(v: number) => formatZahl(v)} stroke={farben.text} tick={achse} />
                  <Tooltip formatter={(v: number) => formatZahl(v)} contentStyle={tooltip} />
                  <Bar isAnimationActive={false} maxBarSize={56} dataKey="jahr" name={String(jahr)} fill={farben.eierFlaeche} radius={[4, 4, 0, 0]} />
                  <Line isAnimationActive={false} type="monotone" dataKey="vorjahr" name={String(jahr - 1)} stroke={farben.vorjahr} strokeWidth={2} dot={{ fill: farben.vorjahr, r: 3 }} />
                </ComposedChart>
              </ResponsiveContainer>}
            </Geladen>
          </Panel>

          {vergleich.zustand.status === "bereit" && (
            <Panel title="Differenz">
              <div className="-mx-4 px-4 sm:-mx-6 sm:px-6 overflow-x-auto">
                <Table className={TABELLE_STICKY_ERSTE_SPALTE}>
                  <TableHeader>
                    <TableRow className="border-rule">
                      <TableHead className="tabular-nums text-xs">Monat</TableHead>
                      <TableHead className={`text-xs ${ZAHL}`}>Eier {jahr}</TableHead>
                      <TableHead className={`text-xs ${ZAHL}`}>Eier {jahr - 1}</TableHead>
                      <TableHead className={`text-xs ${ZAHL}`}>Δ</TableHead>
                      <TableHead className={`text-xs ${ZAHL}`}>Umsatz {jahr}</TableHead>
                      <TableHead className={`text-xs ${ZAHL}`}>Δ €</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {vergleich.zustand.daten.map((v) => (
                      <TableRow key={v.monat} className="border-rule">
                        <TableCell>{monatsKurz(v.monat)}</TableCell>
                        <TableCell className={ZAHL}>{formatZahl(v.jahr)}</TableCell>
                        <TableCell className={ZAHL}>{formatZahl(v.vorjahr)}</TableCell>
                        <TableCell className={`${ZAHL} font-medium ${v.differenz > 0 ? "text-positive" : v.differenz < 0 ? "text-negative" : ""}`}>
                          {v.differenz > 0 ? "+" : ""}{formatZahl(v.differenz)}
                        </TableCell>
                        <TableCell className={ZAHL}>{formatEuro(v.jahr_umsatz)}</TableCell>
                        <TableCell className={`${ZAHL} font-medium ${v.differenz_umsatz > 0 ? "text-positive" : v.differenz_umsatz < 0 ? "text-negative" : ""}`}>
                          {v.differenz_umsatz > 0 ? "+" : ""}{formatEuro(v.differenz_umsatz)}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            </Panel>
          )}
        </TabsContent>
      </Tabs>
    </div>
  );
}
