import { useState, ReactNode } from "react";
import { Umschalter } from "@/components/Umschalter";

export type ChartModus = "bar" | "line";

interface ChartToggleProps {
  /** Render-Prop, das den aktuellen Modus erhält. */
  render: (modus: ChartModus) => ReactNode;
  initial?: ChartModus;
}

const MODI = [
  { wert: "bar", label: "Balken" },
  { wert: "line", label: "Linie" },
] as const;

/** Diagramm mit Umschalter Balken/Linie. */
export function ChartToggle({ render, initial = "bar" }: ChartToggleProps) {
  const [modus, setModus] = useState<ChartModus>(initial);
  return (
    <div className="space-y-4">
      <Umschalter optionen={MODI} wert={modus} onChange={setModus} beschriftung="Diagrammart" />
      {render(modus)}
    </div>
  );
}
