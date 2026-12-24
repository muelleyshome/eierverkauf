import { useCallback, useMemo, useRef, useState } from "react";
import { ColumnDef } from "@tanstack/react-table";
import { DataTable } from "@/components/DataTable";
import { PageHeader, Panel } from "@/components/PageHeader";
import { Geladen } from "@/components/Geladen";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { TABELLE_STICKY_ERSTE_SPALTE } from "@/lib/tabelle";
import { useLaden } from "@/hooks/useLaden";
import { useZeitraum } from "@/context/ZeitraumContext";
import { useKundenFilter } from "@/context/KundenFilterContext";
import {
  BelegeZeile,
  exportExcelUrl,
  getBelege,
  getBelegPositionen,
} from "@/api/client";
import { cn } from "@/lib/utils";
import { artikelLabel } from "@/lib/artikel";
import { formatCentJeEi, formatDatum, formatEuro, formatZahl } from "@/lib/formatierung";

/** Am Handy enger, damit alle Zahlenspalten ohne Wischen in den Dialog passen. */
const TABELLE_KOMPAKT_MOBIL =
  "max-sm:[&_td]:px-1.5 max-sm:[&_td]:text-xs max-sm:[&_th]:px-1.5 [&_td.text-right]:whitespace-nowrap";

function einheitLabel(einheit: string | null, packCode: number | null): string {
  if (!einheit) return "—";
  const e = einheit.toUpperCase();
  if (e === "PACK" && packCode === 110) return "PACK (10er)";
  if (e === "PACK" && packCode === 111) return "PACK (6er)";
  return einheit;
}

/** Einzelpositionen des gewählten Belegs (im Dialog). */
function BelegPositionen({ beleg }: { beleg: BelegeZeile }) {
  const positionen = useLaden(useCallback(() => getBelegPositionen(beleg), [beleg]));
  return (
    <Geladen laden={positionen} platzhalter={<Skeleton className="h-64" />}>
      {(zeilen) => zeilen.length === 0 ? (
        <div className="text-sm text-muted-foreground py-4">Keine Positionen gefunden.</div>
      ) : (
        <div className="overflow-hidden rounded-lg border border-rule">
          <Table className={cn(TABELLE_STICKY_ERSTE_SPALTE, TABELLE_KOMPAKT_MOBIL)}>
            <TableHeader>
              <TableRow className="border-rule hover:bg-transparent">
                <TableHead className="tabular-nums text-xs text-muted-foreground">
                  Artikel
                </TableHead>
                <TableHead className="hidden text-xs text-muted-foreground sm:table-cell">
                  Beschreibung
                </TableHead>
                <TableHead className="tabular-nums text-xs text-muted-foreground text-right">
                  Menge
                </TableHead>
                <TableHead className="hidden text-xs text-muted-foreground sm:table-cell">
                  Einheit
                </TableHead>
                <TableHead className="tabular-nums text-xs text-muted-foreground text-right">
                  Eier
                </TableHead>
                <TableHead className="tabular-nums text-xs text-muted-foreground text-right">
                  Preis
                </TableHead>
                <TableHead className="tabular-nums text-xs text-muted-foreground text-right">
                  Gesamt
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {zeilen.map((p, idx) => (
                <TableRow key={idx} className="border-rule">
                  <TableCell className="text-sm text-ink">
                    {artikelLabel(p.artikel_code)}
                    <span className="block text-xs text-muted-foreground sm:hidden">
                      {[p.beschreibung, einheitLabel(p.einheit, p.pack_code)].filter(Boolean).join(" · ")}
                    </span>
                  </TableCell>
                  <TableCell className="hidden text-xs text-muted-foreground sm:table-cell">
                    {p.beschreibung ?? "—"}
                  </TableCell>
                  <TableCell className="text-sm tabular-nums text-right">
                    {formatZahl(p.menge, p.menge % 1 === 0 ? 0 : 2)}
                  </TableCell>
                  <TableCell className="hidden text-xs text-muted-foreground sm:table-cell">
                    {einheitLabel(p.einheit, p.pack_code)}
                  </TableCell>
                  <TableCell className="text-sm tabular-nums text-right">
                    {p.eier_stueck === null ? "—" : formatZahl(p.eier_stueck)}
                  </TableCell>
                  <TableCell className="text-sm tabular-nums text-right text-muted-foreground">
                    {formatEuro(p.preis_einheit)}
                  </TableCell>
                  <TableCell className="text-sm tabular-nums text-right text-positive">
                    {formatEuro(p.gesamt)}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </Geladen>
  );
}

export default function Belege() {
  const { von, bis } = useZeitraum();
  const { kunden } = useKundenFilter();
  const liste = useLaden(
    useCallback(() => getBelege({ von, bis, kunden }), [von, bis, kunden]),
  );
  const [ausgewaehlt, setAusgewaehlt] = useState<BelegeZeile | null>(null);
  // Der Dialog hat keinen Radix-Trigger — Ausgangselement merken, damit der Fokus zurückkehrt.
  const ausloeser = useRef<Element | null>(null);

  const anzahl = liste.zustand.status === "bereit" ? `${formatZahl(liste.zustand.daten.length)} ` : "";

  const columns = useMemo<ColumnDef<BelegeZeile>[]>(
    () => [
      {
        accessorKey: "rechnungsdatum",
        header: "Datum",
        meta: { mobilePriority: "secondary", mobileLabel: "Datum" },
        cell: (i) => (
          <span className="tabular-nums text-xs text-muted-foreground">
            {formatDatum(i.getValue<string>())}
          </span>
        ),
      },
      {
        accessorKey: "rechnungsnummer",
        header: "Beleg-Nr.",
        meta: { mobilePriority: "secondary", mobileLabel: "Beleg-Nr.", zeilenAktion: true },
        cell: (i) => (
          <span className="tabular-nums text-xs text-ink">{i.getValue<string | null>() ?? "ohne Nr."}</span>
        ),
      },
      {
        accessorKey: "kundennummer",
        header: "Kunden-Nr.",
        meta: { mobilePriority: "secondary", mobileLabel: "Kd.-Nr." },
        cell: (i) => (
          <span className="tabular-nums text-xs text-muted-foreground">
            {i.getValue<string>()}
          </span>
        ),
      },
      {
        accessorKey: "kundenname",
        header: "Kunde",
        meta: { mobilePriority: "primary" },
        cell: (i) => <span className="text-ink">{i.getValue<string>()}</span>,
      },
      {
        accessorKey: "positionen",
        header: "Pos.",
        sortingFn: "basic",
        meta: { mobilePriority: "secondary", mobileLabel: "Pos." },
        cell: (i) => (
          <span className="tabular-nums text-muted-foreground">
            {formatZahl(i.getValue<number>())}
          </span>
        ),
      },
      {
        accessorKey: "eier",
        header: "Eier",
        sortingFn: "basic",
        meta: { mobilePriority: "secondary", mobileLabel: "Eier" },
        cell: (i) => (
          <span className="tabular-nums">{formatZahl(i.getValue<number>())}</span>
        ),
      },
      {
        accessorKey: "umsatz",
        header: "Umsatz",
        sortingFn: "basic",
        meta: { mobilePriority: "primary" },
        cell: (i) => (
          <span className="tabular-nums text-positive">
            {formatEuro(i.getValue<number>())}
          </span>
        ),
      },
      {
        id: "umsatz_pro_ei",
        accessorFn: (z) => (z.eier ? (z.eier_umsatz / z.eier) * 100 : null),
        header: "Umsatz/Ei",
        sortingFn: "basic",
        meta: { mobilePriority: "secondary", mobileLabel: "Umsatz/Ei" },
        cell: (i) => (
          <span className="tabular-nums">
            {formatCentJeEi(i.row.original.eier_umsatz, i.row.original.eier)}
          </span>
        ),
      },
    ],
    [],
  );

  const exportUrl = exportExcelUrl({ typ: "belege", von, bis, kunden });

  return (
    <div className="space-y-8 max-w-[1400px]">
      <PageHeader
        withKundenFilter
        eyebrow="Belege"
        title="Eiermengen je Beleg"
        subtitle={`${anzahl}Belege im gewählten Zeitraum. Klick auf eine Zeile zeigt die Einzelpositionen.`}
        exportHref={exportUrl}
      />
      <Panel title="Alle Belege">
        <Geladen laden={liste} platzhalter={<Skeleton className="h-96" />}>
          {(daten) => (
            <DataTable
              columns={columns}
              data={daten}
              filterPlatzhalter="Nach Beleg-Nr. oder Kunde filtern…"
              initialSorting={[{ id: "eier", desc: true }]}
              onRowClick={(z) => {
                ausloeser.current = document.activeElement;
                setAusgewaehlt(z);
              }}
            />
          )}
        </Geladen>
      </Panel>

      <Dialog open={ausgewaehlt !== null} onOpenChange={(o) => !o && setAusgewaehlt(null)}>
        {/* Mobil Rand zum Bildschirm; minmax(0,1fr), damit die Tabelle scrollt statt abzuschneiden. */}
        <DialogContent
          className="w-[calc(100vw-2rem)] grid-cols-[minmax(0,1fr)] p-4 sm:p-6"
          onCloseAutoFocus={(e) => {
            e.preventDefault();
            if (ausloeser.current instanceof HTMLElement) ausloeser.current.focus();
          }}
        >
          <DialogHeader>
            <div className="eyebrow">Beleg-Detail</div>
            <DialogTitle>
              {ausgewaehlt?.rechnungsnummer ?? "Ohne Belegnummer"}{" "}
              <span className="text-muted-foreground tabular-nums text-base font-normal">
                · {formatDatum(ausgewaehlt?.rechnungsdatum)}
              </span>
            </DialogTitle>
            <DialogDescription>
              {ausgewaehlt?.kundenname}{" "}
              <span className="tabular-nums text-xs">
                ({ausgewaehlt?.kundennummer})
              </span>{" "}
              · {formatZahl(ausgewaehlt?.positionen ?? 0)} Positionen ·{" "}
              {formatZahl(ausgewaehlt?.eier ?? 0)} Eier ·{" "}
              {formatEuro(ausgewaehlt?.umsatz ?? 0)}
            </DialogDescription>
          </DialogHeader>

          {ausgewaehlt && <BelegPositionen beleg={ausgewaehlt} />}
        </DialogContent>
      </Dialog>
    </div>
  );
}
