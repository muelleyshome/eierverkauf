import { ReactNode } from "react";
import { RotateCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { Laden } from "@/hooks/useLaden";

/** Einheitlicher Fehlerzustand mit „Erneut versuchen" — innerhalb eines `<Panel>`. */
export function LadeFehler({ text, onErneut }: { text: string; onErneut: () => void }) {
  return (
    <div role="alert" className="flex flex-col items-center px-4 py-10 text-center">
      <p className="text-base font-medium text-ink">Daten konnten nicht geladen werden</p>
      <p className="mt-1 max-w-md text-sm text-muted-foreground">{text}</p>
      <Button variant="outline" onClick={onErneut} className="mt-5 h-11 border-rule">
        <RotateCw className="h-4 w-4" aria-hidden="true" /> Erneut versuchen
      </Button>
    </div>
  );
}

/** Zeigt je nach Ladezustand Platzhalter, Fehler oder den Inhalt. */
export function Geladen<T>({
  laden,
  platzhalter,
  children,
}: {
  laden: Laden<T>;
  platzhalter: ReactNode;
  children: (daten: T) => ReactNode;
}) {
  const { zustand, erneut } = laden;
  if (zustand.status === "laedt") return <>{platzhalter}</>;
  if (zustand.status === "fehler") return <LadeFehler text={zustand.text} onErneut={erneut} />;
  return <>{children(zustand.daten)}</>;
}
