import { useCallback } from "react";
import { useParams } from "react-router-dom";
import { AlertTriangle, FileSpreadsheet } from "lucide-react";
import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow,
} from "@/components/ui/table";
import { TABELLE_STICKY_ERSTE_SPALTE } from "@/lib/tabelle";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Badge } from "@/components/ui/badge";
import { NichtGefunden } from "@/components/NichtGefunden";
import { LadeFehler } from "@/components/Geladen";
import { Skeleton } from "@/components/ui/skeleton";
import { PageHeader, Panel } from "@/components/PageHeader";
import { useLaden } from "@/hooks/useLaden";
import { formatDatumsbereich, formatZahl, formatZeitstempel } from "@/lib/formatierung";
import { getImportDetail } from "@/api/client";

export default function ImportDetail() {
  const { id } = useParams<{ id: string }>();
  const laden = useLaden(useCallback(() => getImportDetail(Number(id)), [id]));
  const { zustand } = laden;

  if (zustand.status === "laedt") {
    return (
      <div className="space-y-4 max-w-[1400px]">
        <Skeleton className="h-8 w-48" />
        <Skeleton className="h-32" />
        <Skeleton className="h-64" />
      </div>
    );
  }

  if (zustand.status === "fehler") {
    const zurueck = { to: "/import", label: "Zur Importhistorie" };
    if (zustand.nichtGefunden) {
      return <NichtGefunden titel="Import nicht gefunden" text="Dieser Import existiert nicht (mehr)." zurueck={zurueck} />;
    }
    return (
      <div className="space-y-8 max-w-[1400px]">
        <PageHeader back={zurueck} eyebrow="Import" title="Importdetails" withZeitraumFilter={false} />
        <Panel>
          <LadeFehler text={zustand.text} onErneut={laden.erneut} />
        </Panel>
      </div>
    );
  }

  const detail = zustand.daten;
  const keineDetails = detail.fehler.length === 0 && detail.duplikat.length === 0;
  const aelterer = keineDetails && (detail.zeilen_fehlerhaft > 0 || detail.zeilen_uebersprungen > 0);

  return (
    <div className="space-y-8 max-w-[1400px]">
      <PageHeader
        back={{ to: "/import", label: "Zur Importhistorie" }}
        eyebrow="Import"
        withZeitraumFilter={false}
        title={<span className="tabular-nums text-2xl">{detail.dateiname}</span>}
      />

      <Panel title="Kennzahlen">
        <dl className="grid grid-cols-1 md:grid-cols-2 gap-y-3 text-sm">
          <dt className="eyebrow self-center">Import-Datum</dt>
          <dd className="tabular-nums text-xs">{formatZeitstempel(detail.import_datum)}</dd>
          <dt className="eyebrow self-center">Datumsbereich</dt>
          <dd className="tabular-nums text-xs">{formatDatumsbereich(detail.datumsbereich)}</dd>
          <dt className="eyebrow self-center">Importiert</dt>
          <dd><Badge variant="success">{formatZahl(detail.zeilen_importiert)}</Badge></dd>
          <dt className="eyebrow self-center">Übersprungen</dt>
          <dd><Badge variant="warning">{formatZahl(detail.zeilen_uebersprungen)}</Badge></dd>
          <dt className="eyebrow self-center">Fehlerhaft</dt>
          <dd><Badge variant="destructive">{formatZahl(detail.zeilen_fehlerhaft)}</Badge></dd>
        </dl>
      </Panel>

      {aelterer && (
        <Panel>
          <p className="text-sm text-muted-foreground">
            <AlertTriangle className="mb-1 mr-1 inline h-4 w-4 text-brand-strong" />
            Dieser Import wurde mit einer älteren App-Version (vor v1.0.3) erstellt.
            Detail-Daten pro Zeile stehen erst für neue Importe zur Verfügung — die Zähler oben sind weiterhin korrekt.
          </p>
        </Panel>
      )}

      {!keineDetails && (
        <Tabs defaultValue={detail.fehler.length > 0 ? "fehler" : "duplikat"}>
          <TabsList className="bg-surface border border-rule">
            <TabsTrigger value="fehler">Fehlerhaft ({formatZahl(detail.fehler.length)})</TabsTrigger>
            <TabsTrigger value="duplikat">Übersprungen ({formatZahl(detail.duplikat.length)})</TabsTrigger>
          </TabsList>

          <TabsContent value="fehler" className="mt-6">
            <ProtokollPanel zeilen={detail.fehler} title="Fehlerhafte Zeilen" leerHinweis="Keine fehlerhaften Zeilen." />
          </TabsContent>
          <TabsContent value="duplikat" className="mt-6">
            <ProtokollPanel zeilen={detail.duplikat} title="Übersprungene Zeilen" leerHinweis="Keine Duplikate." />
          </TabsContent>
        </Tabs>
      )}

      {detail.zeilen_fehlerhaft === 0 && detail.zeilen_uebersprungen === 0 && (
        <Panel>
          <p className="text-center text-sm text-muted-foreground py-6">
            <FileSpreadsheet className="mb-1 inline h-4 w-4 text-positive mr-1" />
            Vollständig fehlerfrei — alle {formatZahl(detail.zeilen_importiert)} Zeilen importiert.
          </p>
        </Panel>
      )}
    </div>
  );
}

function ProtokollPanel({
  zeilen, title, leerHinweis,
}: {
  zeilen: { csv_zeile: number; grund: string; rohdaten: string }[];
  title: string;
  leerHinweis: string;
}) {
  if (zeilen.length === 0) {
    return <Panel><p className="text-center text-sm text-muted-foreground py-6">{leerHinweis}</p></Panel>;
  }
  return (
    <Panel title={title}>
      <div className="overflow-x-auto">
        <Table className={TABELLE_STICKY_ERSTE_SPALTE}>
          <TableHeader>
            <TableRow className="border-rule">
              <TableHead className="w-24 tabular-nums text-xs">CSV-Zeile</TableHead>
              <TableHead className="w-1/3 tabular-nums text-xs">Grund</TableHead>
              <TableHead className="tabular-nums text-xs">Rohdaten</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {zeilen.map((z) => (
              <TableRow key={z.csv_zeile} className="border-rule">
                <TableCell className="tabular-nums">{formatZahl(z.csv_zeile)}</TableCell>
                <TableCell className="text-sm">{z.grund}</TableCell>
                <TableCell className="tabular-nums text-xs text-muted-foreground">{z.rohdaten}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </Panel>
  );
}
