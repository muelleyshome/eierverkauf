import { cn } from "@/lib/utils";

/** Pillen-Umschalter für 2–3 Ansichten (Balken/Linie, Menge/Umsatz). */
export function Umschalter<T extends string>({
  optionen,
  wert,
  onChange,
  beschriftung,
  className,
}: {
  optionen: readonly { wert: T; label: string }[];
  wert: T;
  onChange: (wert: T) => void;
  /** Name der Gruppe für Screenreader. */
  beschriftung: string;
  className?: string;
}) {
  return (
    <div
      role="group"
      aria-label={beschriftung}
      className={cn("inline-flex rounded-full border border-rule bg-background p-1", className)}
    >
      {optionen.map((o) => (
        <button
          key={o.wert}
          type="button"
          aria-pressed={wert === o.wert}
          onClick={() => onChange(o.wert)}
          className={cn(
            "min-h-[36px] rounded-full px-4 text-xs transition active:scale-95",
            wert === o.wert ? "bg-brand text-brand-foreground" : "text-muted-foreground hover:text-ink",
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}
