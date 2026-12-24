import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { FileRejection, useDropzone } from "react-dropzone";
import { AlertTriangle, FileSpreadsheet, Info, Loader2, Trash2, UploadCloud } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow,
} from "@/components/ui/table";
import { TABELLE_STICKY_ERSTE_SPALTE, ZAHL } from "@/lib/tabelle";
import { Badge } from "@/components/ui/badge";
import { PageHeader, Panel } from "@/components/PageHeader";
import { LadeFehler } from "@/components/Geladen";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/EmptyState";
import { Hen } from "@/components/illustrations/Hen";
import {
  deleteImport, getImportHistorie, ImportErgebnis, ImportProtokollEintrag,
  uploadImport, uploadVorschau, VorschauResponse,
} from "@/api/client";
import { fehlerText } from "@/lib/fehler";
import { formatDateigroesse, formatDatumsbereich, formatZahl, formatZeitstempel } from "@/lib/formatierung";

export default function Import() {
  const [vorschau, setVorschau] = useState<VorschauResponse | null>(null);
  const [datei, setDatei] = useState<File | null>(null);
  const [protokoll, setProtokoll] = useState<ImportErgebnis | null>(null);
  const [historie, setHistorie] = useState<ImportProtokollEintrag[] | null>(null);
  const [historieFehler, setHistorieFehler] = useState<string | null>(null);
  const [importiert, setImportiert] = useState(false);
  const [loading, setLoading] = useState(false);
  const [loeschtId, setLoeschtId] = useState<number | null>(null);

  const ladeHistorie = useCallback(async () => {
    try {
      setHistorie(await getImportHistorie());
      setHistorieFehler(null);
    } catch (e) {
      console.error("Importhistorie konnte nicht geladen werden", e);
      setHistorieFehler(fehlerText(e));
    }
  }, []);

  useEffect(() => { void ladeHistorie(); }, [ladeHistorie]);

  // Solange eine Hintergrund-Löschung läuft, Historie regelmäßig nachladen.
  // Erfolg erst melden, wenn die Zeile wirklich aus der Historie verschwunden
  // ist — kippt nur das Flag und die Zeile bleibt, ist die Löschung
  // serverseitig fehlgeschlagen (partielle Daten, erneut löschen nötig).
  const laeuftLoeschung = historie?.some((h) => h.wird_geloescht) ?? false;
  const vorherInLoeschung = useRef<number[]>([]);

  useEffect(() => {
    if (!historie) return;
    const inLoeschung = historie.filter((h) => h.wird_geloescht).map((h) => h.id);
    for (const id of vorherInLoeschung.current) {
      if (inLoeschung.includes(id)) continue;
      if (historie.some((h) => h.id === id)) {
        toast.error("Löschung unvollständig", {
          description: "Der Import ist noch (teilweise) vorhanden — bitte erneut löschen.",
        });
      } else {
        toast.success("Import gelöscht");
      }
    }
    vorherInLoeschung.current = inLoeschung;
  }, [historie]);

  useEffect(() => {
    if (!laeuftLoeschung) return;
    const timer = setInterval(() => { void ladeHistorie(); }, 4_000);
    return () => clearInterval(timer);
  }, [laeuftLoeschung, ladeHistorie]);

  const onDrop = useCallback(async (files: File[]) => {
    const file = files[0];
    if (!file) return;
    setDatei(file);
    setProtokoll(null);
    setImportiert(false);
    setLoading(true);
    try {
      setVorschau(await uploadVorschau(file));
    } catch (e) {
      toast.error("Vorschau fehlgeschlagen", { description: fehlerText(e) });
      setVorschau(null);
    } finally { setLoading(false); }
  }, []);

  const onDropRejected = useCallback((rejections: FileRejection[]) => {
    const erste = rejections[0];
    if (!erste) return;
    toast.error("Datei abgelehnt", {
      description: `${erste.file.name}: ${erste.errors[0]?.message ?? "nicht akzeptiert."}`,
    });
  }, []);

  const importieren = async () => {
    if (!datei) return;
    setLoading(true);
    try {
      const ergebnis = await uploadImport(datei);
      setProtokoll(ergebnis);
      setImportiert(true);
      if (ergebnis.zeilen_importiert === 0) {
        toast.warning(`Keine Zeile importiert (${formatZahl(ergebnis.zeilen_fehlerhaft)} fehlerhaft, ${formatZahl(ergebnis.zeilen_uebersprungen)} Duplikate)`);
      } else {
        toast.success(
          `Import abgeschlossen: ${formatZahl(ergebnis.zeilen_importiert)} Zeilen` +
            (ergebnis.zeilen_fehlerhaft > 0 ? ` — ${formatZahl(ergebnis.zeilen_fehlerhaft)} fehlerhaft` : ""),
        );
      }
      await ladeHistorie();
    } catch (e) {
      toast.error("Import fehlgeschlagen", { description: fehlerText(e) });
    } finally { setLoading(false); }
  };

  const loeschen = async (id: number) => {
    if (!confirm("Diesen Import inkl. aller Positionen wirklich löschen?")) return;
    setLoeschtId(id);
    try {
      await deleteImport(id);
      toast.info("Löschung läuft im Hintergrund", {
        description: "Der Eintrag verschwindet aus der Historie, sobald alles entfernt ist.",
      });
      // Sofort als "in Löschung" vormerken: schlägt die Hintergrund-Löschung
      // fehl, bevor ein Reload das wird_geloescht-Flag je gesehen hat, würde
      // der Ergebnis-Effekt sie sonst nie bemerken (kein Toast, Zeile bleibt).
      vorherInLoeschung.current = [...vorherInLoeschung.current, id];
      await ladeHistorie();
    } catch (e) {
      toast.error("Löschen fehlgeschlagen", { description: fehlerText(e) });
    } finally {
      setLoeschtId(null);
    }
  };

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop, onDropRejected,
    accept: {
      "text/csv": [".csv"],
      "text/plain": [".csv"],
      "application/vnd.ms-excel": [".csv"],
      "application/csv": [".csv"],
    },
    multiple: false,
  });

  return (
    <div className="space-y-8 max-w-[1400px]">
      <PageHeader
        eyebrow="Import"
        title="Neue CSV einlesen"
        subtitle="Semikolon-getrennt, UTF-8-BOM. Kopfzeile wird automatisch erkannt."
        withZeitraumFilter={false}
      />

      <Panel title="Datei wählen">
        <div
          {...getRootProps()}
          className={`flex flex-col items-center justify-center rounded-lg border-2 border-dashed p-6 sm:p-12 transition cursor-pointer ${
            isDragActive
              ? "border-brand-strong bg-brand/20 ring-2 ring-inset ring-brand/40"
              : "border-rule hover:border-brand-strong/60 hover:bg-brand/10"
          }`}
        >
          <input {...getInputProps()} />
          <UploadCloud className={`h-10 w-10 mb-3 ${isDragActive ? "text-brand-strong" : "text-muted-foreground"}`} />
          <p className="text-lg sm:text-xl text-ink text-center">
            {isDragActive ? "Loslassen zum Hochladen…" : "Datei hierher ziehen"}
          </p>
          <p className="mt-1 text-sm text-muted-foreground text-center">oder tippen zum Auswählen</p>
          <div className="mt-5 max-w-2xl space-y-1 border-t border-rule pt-4 text-xs sm:text-sm text-muted-foreground text-center">
            <p>
              Auswertung aus Agrarmonitor: Eierverkäufe nach Rechnungsposition (gespeicherte Auswertung).
            </p>
            <p>
              Filter: <strong className="font-semibold text-ink">Datumsbereich</strong>; Firma: Kerba Bio-Ei GbR;
              Artikel Eier mit Unterwarengruppen; nach Leistungsdatum; alle Ein- und Verkäufe
            </p>
          </div>
        </div>
        {datei && (
          <div className="mt-5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 rounded-lg border border-rule bg-background/40 px-4 py-3">
            <div className="flex items-center gap-3 text-sm min-w-0">
              <FileSpreadsheet className="h-4 w-4 text-brand-strong shrink-0" />
              <span className="tabular-nums truncate">{datei.name}</span>
              <Badge variant="outline" className="border-rule tabular-nums text-xs shrink-0">
                {formatDateigroesse(datei.size)}
              </Badge>
            </div>
            <Button
              onClick={importieren}
              disabled={loading || importiert}
              className="bg-brand text-brand-foreground hover:bg-brand/90 w-full sm:w-auto"
            >
              {importiert ? "Importiert" : loading ? "Verarbeite…" : "Importieren"}
            </Button>
          </div>
        )}
      </Panel>

      {vorschau && (
        <Panel title={`Erste ${vorschau.anzahl} Zeilen`}>
          <div className="overflow-x-auto">
            <Table className={TABELLE_STICKY_ERSTE_SPALTE}>
              <TableHeader>
                <TableRow className="border-rule">
                  {Object.keys(vorschau.zeilen[0] ?? {}).map((k) => (
                    <TableHead key={k} className="tabular-nums text-xs">{k}</TableHead>
                  ))}
                </TableRow>
              </TableHeader>
              <TableBody>
                {vorschau.zeilen.map((zeile, idx) => (
                  <TableRow key={idx} className="border-rule">
                    {Object.keys(zeile).map((k) => (
                      <TableCell key={k} className="tabular-nums text-xs">{String(zeile[k] ?? "")}</TableCell>
                    ))}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </Panel>
      )}

      {protokoll && (
        <Panel title="Ergebnis">
          <div className="space-y-5">
            {protokoll.header_warnungen?.length > 0 && (
              <div className="rounded-lg border border-brand-strong/40 bg-brand/20 p-4">
                <div className="mb-2 flex items-center gap-2 text-sm font-medium text-ink">
                  <Info className="h-4 w-4 text-brand-strong" />
                  Hinweise zur Datei
                </div>
                <ul className="space-y-1 text-xs text-muted-foreground tabular-nums">
                  {protokoll.header_warnungen.map((w, i) => <li key={i}>• {w}</li>)}
                </ul>
              </div>
            )}

            <dl className="grid grid-cols-1 md:grid-cols-2 gap-y-2 text-sm">
              <dt className="eyebrow self-center">Datei</dt>
              <dd>
                <Link to={`/import/${protokoll.import_id}`} className="text-brand-strong hover:underline tabular-nums">
                  {protokoll.dateiname}
                </Link>
              </dd>
              <dt className="eyebrow self-center">Datumsbereich</dt>
              <dd className="tabular-nums text-xs">{formatDatumsbereich(protokoll.datumsbereich)}</dd>
              <dt className="eyebrow self-center">Importiert</dt>
              <dd><Badge variant="success">{formatZahl(protokoll.zeilen_importiert)}</Badge></dd>
              <dt className="eyebrow self-center">Übersprungen</dt>
              <dd><Badge variant="warning">{formatZahl(protokoll.zeilen_uebersprungen)}</Badge></dd>
              <dt className="eyebrow self-center">Fehlerhaft</dt>
              <dd><Badge variant="destructive">{formatZahl(protokoll.zeilen_fehlerhaft)}</Badge></dd>
            </dl>

            {protokoll.fehler_details.length > 0 && (
              <div className="rounded-lg border border-negative/30 bg-negative/5 p-4">
                <div className="mb-2 flex items-center gap-2 text-sm font-medium text-negative">
                  <AlertTriangle className="h-4 w-4" />
                  Fehlerprotokoll
                  {protokoll.zeilen_fehlerhaft > protokoll.fehler_details.length && (
                    <span className="text-xs font-normal text-muted-foreground">
                      (erste {protokoll.fehler_details.length} von {formatZahl(protokoll.zeilen_fehlerhaft)})
                    </span>
                  )}
                </div>
                <ul className="space-y-1 tabular-nums text-xs">
                  {protokoll.fehler_details.map((z, i) => <li key={i}>{z}</li>)}
                </ul>
              </div>
            )}
          </div>
        </Panel>
      )}

      <Panel title="Frühere Importe">
        {historieFehler ? (
          <LadeFehler text={historieFehler} onErneut={() => void ladeHistorie()} />
        ) : !historie ? (
          <Skeleton className="h-64" />
        ) : historie.length === 0 ? (
          <EmptyState
            illustration={<Hen />}
            title="Noch keine Importe"
            description="Sobald eine CSV erfolgreich verarbeitet wurde, erscheint sie hier."
          />
        ) : (
          <>
            {/* Tablet/Desktop: klassische Tabelle */}
            <div className="hidden md:block">
              <Table className={TABELLE_STICKY_ERSTE_SPALTE}>
                <TableHeader>
                  <TableRow className="border-rule">
                    <TableHead className="tabular-nums text-xs">Datum</TableHead>
                    <TableHead className="tabular-nums text-xs">Datei</TableHead>
                    <TableHead className="tabular-nums text-xs">Zeitraum</TableHead>
                    <TableHead className={`text-xs ${ZAHL}`}>Importiert</TableHead>
                    <TableHead className={`text-xs ${ZAHL}`}>Übersprungen</TableHead>
                    <TableHead className={`text-xs ${ZAHL}`}>Fehlerhaft</TableHead>
                    <TableHead className="w-12" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {historie.map((h) => (
                    <TableRow key={h.id} className="border-rule">
                      <TableCell className="tabular-nums text-xs">{formatZeitstempel(h.import_datum)}</TableCell>
                      <TableCell>
                        <Link to={`/import/${h.id}`} className="text-brand-strong hover:underline tabular-nums">
                          {h.dateiname}
                        </Link>
                      </TableCell>
                      <TableCell className="tabular-nums text-xs text-muted-foreground">{formatDatumsbereich(h.datumsbereich)}</TableCell>
                      <TableCell className={ZAHL}>{formatZahl(h.zeilen_importiert)}</TableCell>
                      <TableCell className={`${ZAHL} text-muted-foreground`}>{formatZahl(h.zeilen_uebersprungen)}</TableCell>
                      <TableCell className={`${ZAHL} ${h.zeilen_fehlerhaft > 0 ? "text-negative" : "text-muted-foreground"}`}>
                        {formatZahl(h.zeilen_fehlerhaft)}
                      </TableCell>
                      <TableCell>
                        <Button
                          variant="ghost"
                          size="icon"
                          onClick={() => loeschen(h.id)}
                          disabled={loeschtId !== null || h.wird_geloescht}
                          aria-label={
                            loeschtId === h.id || h.wird_geloescht
                              ? `Import ${h.dateiname} wird gelöscht`
                              : `Import ${h.dateiname} löschen`
                          }
                        >
                          {loeschtId === h.id || h.wird_geloescht ? (
                            <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />
                          ) : (
                            <Trash2 className="h-4 w-4 text-negative" />
                          )}
                        </Button>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>

            {/* Mobile: Card-Liste */}
            <div className="md:hidden space-y-2">
              {historie.map((h) => (
                <div
                  key={h.id}
                  className="rounded-lg border border-rule bg-surface p-4 space-y-3"
                >
                  <div className="flex items-start justify-between gap-3">
                    <Link
                      to={`/import/${h.id}`}
                      className="min-w-0 flex-1 tabular-nums text-sm text-brand-strong hover:underline truncate"
                    >
                      {h.dateiname}
                    </Link>
                    <button
                      type="button"
                      onClick={() => loeschen(h.id)}
                      disabled={loeschtId !== null || h.wird_geloescht}
                      className="shrink-0 inline-flex items-center justify-center h-11 w-11 rounded-md text-negative hover:bg-negative/10 active:scale-95 transition disabled:pointer-events-none disabled:opacity-50"
                      aria-label={
                        loeschtId === h.id || h.wird_geloescht
                          ? `Import ${h.dateiname} wird gelöscht`
                          : `Import ${h.dateiname} löschen`
                      }
                    >
                      {loeschtId === h.id || h.wird_geloescht ? (
                        <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />
                      ) : (
                        <Trash2 className="h-4 w-4" />
                      )}
                    </button>
                  </div>
                  <div className="tabular-nums text-[11px] text-muted-foreground">
                    {formatZeitstempel(h.import_datum)} · {formatDatumsbereich(h.datumsbereich)}
                  </div>
                  <dl className="grid grid-cols-3 gap-2 text-center">
                    <div>
                      <dt className="eyebrow">Importiert</dt>
                      <dd className="tabular-nums text-sm text-ink">{formatZahl(h.zeilen_importiert)}</dd>
                    </div>
                    <div>
                      <dt className="eyebrow">Übersprungen</dt>
                      <dd className="tabular-nums text-sm text-muted-foreground">{formatZahl(h.zeilen_uebersprungen)}</dd>
                    </div>
                    <div>
                      <dt className="eyebrow">Fehlerhaft</dt>
                      <dd className={`tabular-nums text-sm ${h.zeilen_fehlerhaft > 0 ? "text-negative" : "text-muted-foreground"}`}>
                        {formatZahl(h.zeilen_fehlerhaft)}
                      </dd>
                    </div>
                  </dl>
                </div>
              ))}
            </div>
          </>
        )}
      </Panel>
    </div>
  );
}
