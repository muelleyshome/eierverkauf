import { useCallback, useMemo } from "react";
import { useNavigate } from "react-router-dom";
import { ColumnDef } from "@tanstack/react-table";
import { DataTable } from "@/components/DataTable";
import { PageHeader, Panel } from "@/components/PageHeader";
import { Geladen } from "@/components/Geladen";
import { Skeleton } from "@/components/ui/skeleton";
import { useLaden } from "@/hooks/useLaden";
import { useZeitraum } from "@/context/ZeitraumContext";
import { useKundenFilter } from "@/context/KundenFilterContext";
import { getKunden, KundenZeile } from "@/api/client";
import { formatCentJeEi, formatDatum, formatEuro, formatZahl } from "@/lib/formatierung";

export default function Kunden() {
  const { von, bis } = useZeitraum();
  const { kunden } = useKundenFilter();
  const navigate = useNavigate();
  const liste = useLaden(
    useCallback(() => getKunden({ von, bis, kunden }), [von, bis, kunden]),
  );

  const anzahl = liste.zustand.status === "bereit" ? `${formatZahl(liste.zustand.daten.length)} ` : "";

  const columns = useMemo<ColumnDef<KundenZeile>[]>(
    () => [
      {
        accessorKey: "kundennummer",
        header: "Nr.",
        meta: { mobilePriority: "secondary", mobileLabel: "Nr." },
        cell: (i) => (
          <span className="tabular-nums text-xs text-muted-foreground">
            {i.getValue<string>()}
          </span>
        ),
      },
      {
        accessorKey: "kundenname",
        header: "Name",
        meta: { mobilePriority: "primary" },
        cell: (i) => <span className="text-ink">{i.getValue<string>()}</span>,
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
          <span className="tabular-nums">{formatEuro(i.getValue<number>())}</span>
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
      {
        accessorKey: "positionen",
        header: "Positionen",
        sortingFn: "basic",
        meta: { mobilePriority: "secondary", mobileLabel: "Pos." },
        cell: (i) => (
          <span className="tabular-nums text-muted-foreground">
            {formatZahl(i.getValue<number>())}
          </span>
        ),
      },
      {
        accessorKey: "letzter_kauf",
        header: "Letzter Kauf",
        meta: { mobilePriority: "secondary", mobileLabel: "Letzter Kauf" },
        cell: (i) => (
          <span className="tabular-nums text-xs text-muted-foreground">
            {formatDatum(i.getValue<string | null>())}
          </span>
        ),
      },
    ],
    [],
  );

  return (
    <div className="space-y-8 max-w-[1400px]">
      <PageHeader
        withKundenFilter
        eyebrow="Kunden"
        title="Wer hat bestellt"
        subtitle={`${anzahl}Kunden im gewählten Zeitraum.`}
      />
      <Panel title="Vollständige Liste">
        <Geladen laden={liste} platzhalter={<Skeleton className="h-96" />}>
          {(daten) => (
            <DataTable
              columns={columns}
              data={daten}
              filterPlatzhalter="Nach Name filtern…"
              initialSorting={[{ id: "eier", desc: true }]}
              onRowClick={(z) => navigate(`/kunden/${encodeURIComponent(z.kundennummer)}`)}
            />
          )}
        </Geladen>
      </Panel>
    </div>
  );
}
