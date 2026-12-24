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
import { ArtikelZeile, getArtikel } from "@/api/client";
import { artikelLabel } from "@/lib/artikel";
import { formatCentJeEi, formatEuro, formatZahl } from "@/lib/formatierung";

export default function Artikel() {
  const { von, bis } = useZeitraum();
  const { kunden } = useKundenFilter();
  const navigate = useNavigate();
  const liste = useLaden(
    useCallback(() => getArtikel({ von, bis, kunden }), [von, bis, kunden]),
  );

  const anzahl = liste.zustand.status === "bereit" ? `${formatZahl(liste.zustand.daten.length)} ` : "";

  const columns = useMemo<ColumnDef<ArtikelZeile>[]>(
    () => [
      {
        accessorKey: "artikel_code",
        header: "Artikel",
        meta: { mobilePriority: "primary" },
        cell: (i) => <span className="tabular-nums text-xs">{artikelLabel(i.getValue<string>())}</span>,
      },
      {
        accessorKey: "menge",
        header: "Menge",
        sortingFn: "basic",
        meta: { mobilePriority: "secondary", mobileLabel: "Menge" },
        cell: (i) => (
          <span className="tabular-nums">{formatZahl(i.getValue<number>(), 2)}</span>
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
    ],
    [],
  );

  return (
    <div className="space-y-8 max-w-[1400px]">
      <PageHeader
        withKundenFilter
        eyebrow="Artikel"
        title="Was verkauft wurde"
        subtitle={`${anzahl}Artikel im gewählten Zeitraum.`}
      />
      <Panel title="Vollständige Liste">
        <Geladen laden={liste} platzhalter={<Skeleton className="h-96" />}>
          {(daten) => (
            <DataTable
              columns={columns}
              data={daten}
              filterPlatzhalter="Artikel filtern…"
              initialSorting={[{ id: "umsatz", desc: true }]}
              onRowClick={(z) => navigate(`/artikel/${encodeURIComponent(z.artikel_code)}`)}
            />
          )}
        </Geladen>
      </Panel>
    </div>
  );
}
