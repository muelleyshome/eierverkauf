import { ReactNode, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ColumnDef,
  flexRender,
  getCoreRowModel,
  getFilteredRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  SortingState,
  useReactTable,
} from "@tanstack/react-table";
import { ArrowDown, ArrowUp, ChevronsLeft, ChevronsRight, Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { LeerHinweis } from "@/components/EmptyState";
import { cn } from "@/lib/utils";

/**
 * Spalten-Metadaten zur Steuerung der Mobile-Card-Ansicht. Optional —
 * unkonfigurierte Spalten greifen auf eine Heuristik (Index-basiert) zurück.
 */
export interface MobileColumnMeta {
  /** Label-Text in der Mobile-Card (Default: Spalten-Header) */
  mobileLabel?: string;
  /**
   * Sichtbarkeit in der Card:
   *  - "primary": gross dargestellt (Titel oben / Wert rechts oben)
   *  - "secondary": als Label/Wert-Paar im Card-Body
   *  - "hidden": auf Mobile ausblenden
   */
  mobilePriority?: "primary" | "secondary" | "hidden";
  /**
   * Diese Spalte trägt in der Tabelle den Link/Knopf der Zeile (Tastatur,
   * Screenreader). Ohne Angabe: die erste „primary"-Spalte.
   */
  zeilenAktion?: boolean;
}

const SORTIERUNG_ARIA = { asc: "ascending", desc: "descending" } as const;

function spaltenMeta<TData>(spalte: ColumnDef<TData, unknown>): MobileColumnMeta {
  return (spalte.meta as MobileColumnMeta | undefined) ?? {};
}

/** Zahlenspalten tragen immer `sortingFn: "basic"` (siehe CLAUDE.md) und stehen rechtsbündig. */
function istZahlenspalte<TData>(spalte: ColumnDef<TData, unknown>): boolean {
  return spalte.sortingFn === "basic";
}

/** Inhalt der Aktionsspalte als echter Link bzw. Knopf, damit die Zeile per Tastatur erreichbar ist. */
function ZeilenAktion({ ziel, onClick, children }: { ziel?: string; onClick?: () => void; children: ReactNode }) {
  const klassen = "rounded text-left underline-offset-4 hover:underline";
  if (ziel) {
    // stopPropagation: sonst navigiert zusätzlich der Klick auf die Zeile.
    return (
      <Link to={ziel} onClick={(e) => e.stopPropagation()} className={klassen}>
        {children}
      </Link>
    );
  }
  return (
    <button
      type="button"
      onClick={(e) => {
        e.stopPropagation();
        onClick?.();
      }}
      className={klassen}
    >
      {children}
    </button>
  );
}

const KARTE = "block w-full space-y-3 rounded-xl border border-rule bg-surface p-4 text-left transition";
const KARTE_AKTIV = "cursor-pointer hover:border-brand-strong hover:bg-brand/[0.03] active:scale-[0.99]";

/** Mobile Karte einer Zeile: Link, Knopf oder reine Anzeige. */
function ZeilenKarte({ ziel, onClick, children }: { ziel?: string; onClick?: () => void; children: ReactNode }) {
  if (ziel) return <Link to={ziel} className={cn(KARTE, KARTE_AKTIV)}>{children}</Link>;
  if (onClick) {
    return <button type="button" onClick={onClick} className={cn(KARTE, KARTE_AKTIV)}>{children}</button>;
  }
  return <div className={KARTE}>{children}</div>;
}

interface DataTableProps<TData> {
  columns: ColumnDef<TData>[];
  data: TData[];
  filterPlatzhalter?: string;
  filterColumnId?: string;
  /** Zeile führt zu dieser Adresse (echter Link, auch „in neuem Tab öffnen"). */
  zeilenZiel?: (row: TData) => string;
  /** Zeile löst eine Aktion aus (z. B. Dialog); nicht zusammen mit `zeilenZiel`. */
  onRowClick?: (row: TData) => void;
  initialSorting?: SortingState;
  pageSize?: number;
}

export function DataTable<TData>({
  columns,
  data,
  filterPlatzhalter,
  filterColumnId,
  zeilenZiel,
  onRowClick,
  initialSorting,
  pageSize = 20,
}: DataTableProps<TData>) {
  const [sorting, setSorting] = useState<SortingState>(initialSorting ?? []);
  const [globalFilter, setGlobalFilter] = useState("");

  const table = useReactTable({
    data,
    columns,
    state: { sorting, globalFilter },
    onSortingChange: setSorting,
    onGlobalFilterChange: setGlobalFilter,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
    initialState: { pagination: { pageSize } },
  });

  const navigate = useNavigate();
  const zeileKlick = zeilenZiel ? (zeile: TData) => navigate(zeilenZiel(zeile)) : onRowClick;
  // Über die Tabelle suchen: TanStack kopiert die ColumnDefs, ein Objektvergleich träfe nie.
  const spalten = table.getAllLeafColumns();
  const aktionsSpalteId = (
    spalten.find((c) => spaltenMeta(c.columnDef).zeilenAktion) ??
    spalten.find((c) => spaltenMeta(c.columnDef).mobilePriority === "primary")
  )?.id;
  const leerText = globalFilter ? `Keine Treffer für „${globalFilter}“.` : "Keine Daten im gewählten Zeitraum.";

  return (
    <div className="space-y-4">
      {filterPlatzhalter && (
        <div className="relative w-full md:max-w-sm">
          <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-muted-foreground" />
          <Input
            placeholder={filterPlatzhalter}
            aria-label={filterPlatzhalter.replace("…", "")}
            value={
              filterColumnId
                ? ((table.getColumn(filterColumnId)?.getFilterValue() as string) ?? "")
                : globalFilter
            }
            onChange={(e) => {
              if (filterColumnId) {
                table.getColumn(filterColumnId)?.setFilterValue(e.target.value);
              } else {
                setGlobalFilter(e.target.value);
              }
            }}
            className="pl-9 h-11 bg-surface border-rule tabular-nums text-xs"
          />
        </div>
      )}

      {/* Desktop/Tablet: klassische Tabelle ab md */}
      <div className="hidden md:block overflow-hidden rounded-lg border border-rule bg-surface">
        <Table>
          <TableHeader>
            {table.getHeaderGroups().map((hg) => (
              <TableRow key={hg.id} className="border-rule hover:bg-transparent">
                {hg.headers.map((header) => {
                  const sortDir = header.column.getIsSorted();
                  const sortable = header.column.getCanSort();
                  const inhalt = flexRender(header.column.columnDef.header, header.getContext());
                  const istZahl = istZahlenspalte(header.column.columnDef);
                  return (
                    <TableHead
                      key={header.id}
                      aria-sort={sortable ? (sortDir ? SORTIERUNG_ARIA[sortDir] : "none") : undefined}
                      className={cn("bg-background/40 text-xs tabular-nums text-muted-foreground", istZahl && "text-right")}
                    >
                      {header.isPlaceholder ? null : !sortable ? inhalt : (
                        <button
                          type="button"
                          onClick={header.column.getToggleSortingHandler()}
                          className="inline-flex select-none items-center gap-1 transition hover:text-ink"
                        >
                          {inhalt}
                          {sortDir === "asc" && <ArrowUp className="h-3 w-3 text-brand-strong" />}
                          {sortDir === "desc" && <ArrowDown className="h-3 w-3 text-brand-strong" />}
                        </button>
                      )}
                    </TableHead>
                  );
                })}
              </TableRow>
            ))}
          </TableHeader>
          <TableBody>
            {table.getRowModel().rows.length === 0 ? (
              <TableRow>
                <TableCell colSpan={columns.length} className="h-24 text-center text-muted-foreground">
                  {leerText}
                </TableCell>
              </TableRow>
            ) : (
              table.getRowModel().rows.map((row) => (
                <TableRow
                  key={row.id}
                  onClick={zeileKlick ? () => zeileKlick(row.original) : undefined}
                  className={cn("border-rule", zeileKlick && "cursor-pointer transition hover:bg-brand/10")}
                >
                  {row.getVisibleCells().map((cell) => {
                    const inhalt = flexRender(cell.column.columnDef.cell, cell.getContext());
                    return (
                      <TableCell
                        key={cell.id}
                        className={cn("text-sm", istZahlenspalte(cell.column.columnDef) && "text-right tabular-nums")}
                      >
                        {zeileKlick && cell.column.id === aktionsSpalteId ? (
                          <ZeilenAktion ziel={zeilenZiel?.(row.original)} onClick={() => zeileKlick(row.original)}>
                            {inhalt}
                          </ZeilenAktion>
                        ) : (
                          inhalt
                        )}
                      </TableCell>
                    );
                  })}
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </div>

      {/* Mobile: Card-Liste unter md */}
      <div className="md:hidden space-y-2">
        {table.getRowModel().rows.length === 0 ? (
          <div className="rounded-lg border border-rule bg-surface">
            <LeerHinweis>{leerText}</LeerHinweis>
          </div>
        ) : (
          table.getRowModel().rows.map((row) => {
            const visibleCells = row.getVisibleCells();
            // Heuristik: ohne meta-Hint => Spalte 0 = Title, Spalte 1 = Value, Rest = secondary.
            const cellsMeta = visibleCells.map((cell, idx) => {
              const meta = spaltenMeta(cell.column.columnDef);
              let prio = meta.mobilePriority;
              if (!prio) {
                if (idx === 0) prio = "primary";
                else if (idx === 1) prio = "primary";
                else prio = "secondary";
              }
              return { cell, meta, prio };
            });
            const primaries = cellsMeta.filter((c) => c.prio === "primary");
            const secondaries = cellsMeta.filter((c) => c.prio === "secondary");
            return (
              <ZeilenKarte
                key={row.id}
                ziel={zeilenZiel?.(row.original)}
                onClick={onRowClick ? () => onRowClick(row.original) : undefined}
              >
                {primaries.length > 0 && (
                  <div className="flex items-start justify-between gap-3">
                    {primaries[0] && (
                      <div className="min-w-0 flex-1 text-base text-ink leading-tight break-words">
                        {flexRender(primaries[0].cell.column.columnDef.cell, primaries[0].cell.getContext())}
                      </div>
                    )}
                    {primaries[1] && (
                      <div className="shrink-0 max-w-[45%] tabular-nums text-sm text-ink text-right break-words">
                        {flexRender(primaries[1].cell.column.columnDef.cell, primaries[1].cell.getContext())}
                      </div>
                    )}
                  </div>
                )}
                {secondaries.length > 0 && (
                  <dl className="grid grid-cols-2 gap-x-4 gap-y-2.5 min-[480px]:grid-cols-3">
                    {secondaries.map(({ cell, meta }) => {
                      const headerNode = cell.column.columnDef.header;
                      const label =
                        meta.mobileLabel ??
                        (typeof headerNode === "string" ? headerNode : cell.column.id);
                      return (
                        <div key={cell.id} className="min-w-0">
                          <dt className="truncate text-xs text-muted-foreground">{label}</dt>
                          <dd className="min-w-0 break-words text-sm tabular-nums text-ink">
                            {flexRender(cell.column.columnDef.cell, cell.getContext())}
                          </dd>
                        </div>
                      );
                    })}
                  </dl>
                )}
              </ZeilenKarte>
            );
          })
        )}
      </div>

      {/* Pagination — touch-fest */}
      <div className="flex items-center justify-between gap-3">
        <span className="tabular-nums text-xs text-muted-foreground">
          {table.getState().pagination.pageIndex + 1} / {Math.max(table.getPageCount(), 1)} ({table.getFilteredRowModel().rows.length} Zeilen)
        </span>
        <div className="flex gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => table.previousPage()}
            disabled={!table.getCanPreviousPage()}
            className="border-rule min-h-[44px] min-w-[44px]"
            aria-label="Vorherige Seite"
          >
            <ChevronsLeft className="h-4 w-4" />
            <span className="hidden sm:inline">Zurück</span>
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => table.nextPage()}
            disabled={!table.getCanNextPage()}
            className="border-rule min-h-[44px] min-w-[44px]"
            aria-label="Nächste Seite"
          >
            <span className="hidden sm:inline">Weiter</span>
            <ChevronsRight className="h-4 w-4" />
          </Button>
        </div>
      </div>
    </div>
  );
}
