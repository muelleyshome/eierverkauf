/**
 * Axios-Client für alle Backend-Endpunkte. Strikt typisiert, keine `any`.
 */
import axios, { AxiosInstance } from "axios";
import type { VerlaufGranularitaet } from "@/lib/formatierung";

export const api: AxiosInstance = axios.create({
  baseURL: "/api",
  timeout: 60_000,
});

// ---------------------------------------------------------------------------
// Typen
// ---------------------------------------------------------------------------

export interface DashboardKPIs {
  gesamt_eier: number;
  umsatz: number;
  anzahl_kunden: number;
  anzahl_positionen: number;
  /** Verkäufe ohne Retouren (Brutto) — für den Beleg-Abgleich. */
  brutto_eier: number;
  /** Retouren/Gutschriften als negativer Wert; 0 wenn keine im Zeitraum. */
  retouren_eier: number;
  brutto_umsatz: number;
  retouren_umsatz: number;
}

export interface KundeTop {
  kundennummer: string;
  kundenname: string;
  eier: number;
  umsatz: number;
}

export interface ArtikelTop {
  artikel_code: string;
  eier: number;
  menge: number;
  umsatz: number;
}

export interface DashboardResponse {
  kpis: DashboardKPIs;
  /** KPIs für denselben Zeitraum ein Jahr zurück; null wenn ohne Filter. */
  vorjahres_kpis: DashboardKPIs | null;
  top5_kunden: KundeTop[];
  top5_artikel: ArtikelTop[];
}

export interface KundenZeile {
  kundennummer: string;
  kundenname: string;
  eier: number;
  umsatz: number;
  /** Umsatz nur aus Positionen mit Eier-Stückzahl (Basis für Umsatz/Ei). */
  eier_umsatz: number;
  positionen: number;
  letzter_kauf: string | null;
}

export interface KundeOption {
  kundennummer: string;
  kundenname: string;
}

export interface KundeStamm {
  kundennummer: string;
  kundenname: string;
  erster_kauf: string | null;
  letzter_kauf: string | null;
  positionen: number;
}

export interface MonatsZeile {
  monat: string;
  eier: number;
  umsatz: number;
  /** Umsatz nur aus Positionen mit Eier-Stückzahl (Basis für Umsatz/Ei). */
  eier_umsatz: number;
  positionen?: number;
  menge?: number;
}

export interface JahresvergleichZeile {
  monat: number;
  jahr: number;
  vorjahr: number;
  differenz: number;
  jahr_umsatz: number;
  vorjahr_umsatz: number;
  differenz_umsatz: number;
  /** Umsatz nur aus Positionen mit Eier-Stückzahl (Basis für Umsatz/Ei). */
  jahr_eier_umsatz: number;
  vorjahr_eier_umsatz: number;
}

export interface VerlaufPunkt {
  /** Bucket-Start (ISO-Datum). */
  start: string;
  eier: number;
  umsatz: number;
  /** Umsatz nur aus Positionen mit Eier-Stückzahl (Basis für Umsatz/Ei). */
  eier_umsatz: number;
  /** Positionsgleicher Vorjahres-Bucket; null ohne Zeitraum-Filter. */
  vorjahr_eier: number | null;
  vorjahr_umsatz: number | null;
  vorjahr_eier_umsatz: number | null;
}

export interface ZeitraumGrenzen {
  von: string;
  bis: string;
}

/** Antwort von `/api/verlauf` — Übersichts-Grafik und Zeitraumvergleich. */
export interface ZeitraumVerlauf {
  granularitaet: VerlaufGranularitaet;
  punkte: VerlaufPunkt[];
  /** Tatsächlich ausgewerteter Zeitraum; null ohne Daten. */
  zeitraum: ZeitraumGrenzen | null;
  /** Um ein Jahr verschobener Zeitraum; null ohne Zeitraum-Filter. */
  vorjahreszeitraum: ZeitraumGrenzen | null;
}

export interface ArtikelZeile {
  artikel_code: string;
  menge: number;
  eier: number;
  umsatz: number;
  /** Umsatz nur aus Positionen mit Eier-Stückzahl (Basis für Umsatz/Ei). */
  eier_umsatz: number;
  positionen: number;
}

export interface RankingZeile {
  kundennummer: string;
  kundenname: string;
  eier: number;
  umsatz: number;
  /** Umsatz nur aus Positionen mit Eier-Stückzahl (Basis für Umsatz/Ei). */
  eier_umsatz: number;
}

export interface BelegeZeile {
  /** null, wenn der Export keine Rechnungsnummer enthielt. */
  rechnungsnummer: string | null;
  /** ISO YYYY-MM-DD */
  rechnungsdatum: string;
  kundennummer: string;
  kundenname: string;
  eier: number;
  umsatz: number;
  /** Umsatz nur aus Positionen mit Eier-Stückzahl (Basis für Umsatz/Ei). */
  eier_umsatz: number;
  positionen: number;
}

export interface BelegPosition {
  artikel_code: string | null;
  beschreibung: string | null;
  menge: number;
  einheit: string | null;
  pack_code: number | null;
  eier_stueck: number | null;
  preis_einheit: number | null;
  gesamt: number | null;
}

export interface ImportProtokollEintrag {
  id: number;
  import_datum: string;
  dateiname: string;
  datumsbereich: string | null;
  zeilen_importiert: number;
  zeilen_uebersprungen: number;
  zeilen_fehlerhaft: number;
  /** true solange die Hintergrund-Löschung dieses Imports läuft. */
  wird_geloescht: boolean;
}

export interface ImportErgebnis {
  import_id: number;
  zeilen_importiert: number;
  zeilen_uebersprungen: number;
  zeilen_fehlerhaft: number;
  datumsbereich: string;
  dateiname: string;
  /** Bis zu 50 Detail-Gründe, warum einzelne Zeilen verworfen wurden. */
  fehler_details: string[];
  /** Backend-Warnungen, wenn wichtige Spalten (z.B. Gesamt) im Header
   *  nicht erkannt wurden. Wird prominent oberhalb des Protokolls angezeigt. */
  header_warnungen: string[];
}

export interface ImportProtokollZeile {
  csv_zeile: number;
  grund: string;
  rohdaten: string;
}

export interface ImportDetail extends ImportProtokollEintrag {
  fehler: ImportProtokollZeile[];
  duplikat: ImportProtokollZeile[];
}

export interface VorschauResponse {
  zeilen: Record<string, string>[];
  anzahl: number;
}

// ---------------------------------------------------------------------------
// Helper
// ---------------------------------------------------------------------------

export interface Zeitraum {
  von?: string; // ISO YYYY-MM-DD
  bis?: string;
  /** Kundenfilter: Kundennummern (leer/undefined = alle Kunden). */
  kunden?: string[];
}

function params(z: Zeitraum, extra: Record<string, string | number | undefined> = {}): URLSearchParams {
  const sp = new URLSearchParams();
  if (z.von) sp.set("von", z.von);
  if (z.bis) sp.set("bis", z.bis);
  for (const [k, v] of Object.entries(extra)) {
    if (v !== undefined && v !== null && v !== "") sp.set(k, String(v));
  }
  // Mehrfachauswahl als wiederholter Parameter: ?kunden=a&kunden=b
  for (const nr of z.kunden ?? []) sp.append("kunden", nr);
  return sp;
}

// ---------------------------------------------------------------------------
// Endpunkte
// ---------------------------------------------------------------------------

export interface HealthResponse {
  status: string;
  version: string;
}

export async function getHealth(): Promise<HealthResponse> {
  const { data } = await api.get<HealthResponse>("/health");
  return data;
}

export async function getDashboard(z: Zeitraum): Promise<DashboardResponse> {
  const { data } = await api.get<DashboardResponse>(`/dashboard?${params(z)}`);
  return data;
}

export async function getKunden(z: Zeitraum): Promise<KundenZeile[]> {
  const { data } = await api.get<KundenZeile[]>(`/kunden?${params(z)}`);
  return data;
}

export async function getKundeStamm(nr: string): Promise<KundeStamm> {
  const { data } = await api.get<KundeStamm>(`/kunden/${encodeURIComponent(nr)}`);
  return data;
}

export async function getKundeMonate(nr: string, z: Zeitraum): Promise<MonatsZeile[]> {
  const { data } = await api.get<MonatsZeile[]>(
    `/kunden/${encodeURIComponent(nr)}/monate?${params(z)}`,
  );
  return data;
}

export async function getKundeJahresvergleich(nr: string, jahr: number): Promise<JahresvergleichZeile[]> {
  const { data } = await api.get<JahresvergleichZeile[]>(
    `/kunden/${encodeURIComponent(nr)}/jahresvergleich?jahr=${jahr}`,
  );
  return data;
}

export async function getArtikel(z: Zeitraum): Promise<ArtikelZeile[]> {
  const { data } = await api.get<ArtikelZeile[]>(`/artikel?${params(z)}`);
  return data;
}

export async function getArtikelMonate(code: string, z: Zeitraum): Promise<MonatsZeile[]> {
  const { data } = await api.get<MonatsZeile[]>(
    `/artikel/${encodeURIComponent(code)}/monate?${params(z)}`,
  );
  return data;
}

export async function getRanking(z: Zeitraum, sort: "menge" | "umsatz"): Promise<RankingZeile[]> {
  const { data } = await api.get<RankingZeile[]>(`/ranking?${params(z, { sort })}`);
  return data;
}

export async function getBelege(z: Zeitraum): Promise<BelegeZeile[]> {
  const { data } = await api.get<BelegeZeile[]>(`/belege?${params(z)}`);
  return data;
}

export async function getBelegPositionen(
  beleg: Pick<BelegeZeile, "rechnungsnummer" | "rechnungsdatum" | "kundennummer">,
): Promise<BelegPosition[]> {
  const filter = params({}, {
    datum: beleg.rechnungsdatum,
    kundennummer: beleg.kundennummer,
    rechnungsnummer: beleg.rechnungsnummer ?? undefined,
  });
  const { data } = await api.get<BelegPosition[]>(`/belege/positionen?${filter}`);
  return data;
}

/** Ohne `granularitaet` wählt das Backend Tag/Woche/Monat nach Zeitraumlänge. */
export async function getVerlauf(
  z: Zeitraum,
  granularitaet?: VerlaufGranularitaet,
): Promise<ZeitraumVerlauf> {
  const { data } = await api.get<ZeitraumVerlauf>(`/verlauf?${params(z, { granularitaet })}`);
  return data;
}

export async function getJahresvergleich(
  jahr: number,
  kunden: string[] = [],
): Promise<JahresvergleichZeile[]> {
  const { data } = await api.get<JahresvergleichZeile[]>(
    `/jahresvergleich?${params({ kunden }, { jahr })}`,
  );
  return data;
}

/** Alle Kunden des Bestands für die Auswahlliste des Kundenfilters. */
export async function getKundenAuswahl(): Promise<KundeOption[]> {
  const { data } = await api.get<KundeOption[]>("/kundenauswahl");
  return data;
}

export async function uploadImport(file: File): Promise<ImportErgebnis> {
  const fd = new FormData();
  fd.append("file", file);
  const { data } = await api.post<ImportErgebnis>("/import", fd, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return data;
}

export async function uploadVorschau(file: File): Promise<VorschauResponse> {
  const fd = new FormData();
  fd.append("file", file);
  const { data } = await api.post<VorschauResponse>("/import/preview", fd, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return data;
}

export async function getImportHistorie(): Promise<ImportProtokollEintrag[]> {
  const { data } = await api.get<ImportProtokollEintrag[]>("/imports");
  return data;
}

export async function getImportDetail(id: number): Promise<ImportDetail> {
  const { data } = await api.get<ImportDetail>(`/imports/${id}`);
  return data;
}

export async function deleteImport(id: number): Promise<void> {
  // Antwort kommt sofort — die eigentliche Löschung läuft serverseitig im
  // Hintergrund (Status: wird_geloescht in der Historie).
  await api.delete(`/imports/${id}`);
}

// Konfiguration: Eier-pro-Artikel-Faktoren -----------------------------------
export interface ArtikelEierKonfig {
  artikel_code: string;
  faktor: number | null;
}

export interface KonfigSpeichernAntwort {
  aktualisiert: number;
  neu_berechnete_belege: number;
}

export async function getArtikelEierKonfig(): Promise<ArtikelEierKonfig[]> {
  const { data } = await api.get<ArtikelEierKonfig[]>("/konfiguration/artikel-eier");
  return data;
}

export async function putArtikelEierKonfig(
  eintraege: ArtikelEierKonfig[],
): Promise<KonfigSpeichernAntwort> {
  const { data } = await api.put<KonfigSpeichernAntwort>(
    "/konfiguration/artikel-eier",
    eintraege,
  );
  return data;
}

// Export-URLs (Browser-Download via <a href>) -------------------------------
export interface ExportOptionen extends Zeitraum {
  typ:
    | "kunden"
    | "artikel"
    | "ranking"
    | "belege"
    | "kunde_monate"
    | "artikel_monate"
    | "jahresvergleich"
    | "zeitraumvergleich";
  kunde_nr?: string;
  code?: string;
  jahr?: number;
  sort?: "menge" | "umsatz";
}

export function exportExcelUrl(opt: ExportOptionen): string {
  const sp = params(opt, {
    typ: opt.typ,
    kunde_nr: opt.kunde_nr,
    code: opt.code,
    jahr: opt.jahr,
    sort: opt.sort,
  });
  return `/api/export/excel?${sp}`;
}

export function exportPdfUrl(opt: ExportOptionen): string {
  const sp = params(opt, {
    typ: opt.typ,
    kunde_nr: opt.kunde_nr,
    code: opt.code,
    jahr: opt.jahr,
    sort: opt.sort,
  });
  return `/api/export/pdf?${sp}`;
}
