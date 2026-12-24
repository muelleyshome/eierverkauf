import { Link, useLocation } from "react-router-dom";
import { PageHeader, Panel } from "@/components/PageHeader";
import { Button } from "@/components/ui/button";

/** Seite für unbekannte Adressen, Kunden, Artikel und Importe. */
export function NichtGefunden({
  titel = "Seite nicht gefunden",
  text,
  zurueck = { to: "/", label: "Zur Übersicht" },
}: {
  titel?: string;
  text?: string;
  zurueck?: { to: string; label: string };
}) {
  const { pathname } = useLocation();
  return (
    <div className="max-w-[1400px] space-y-8">
      <PageHeader title={titel} withZeitraumFilter={false} />
      <Panel>
        <div className="flex flex-col items-center px-4 py-10 text-center">
          <p className="max-w-md break-words text-sm text-muted-foreground">
            {text ?? `Unter der Adresse „${pathname}“ gibt es keine Seite.`}
          </p>
          <Button asChild className="mt-5 h-11">
            <Link to={zurueck.to}>{zurueck.label}</Link>
          </Button>
        </div>
      </Panel>
    </div>
  );
}
