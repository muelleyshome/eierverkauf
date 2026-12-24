"""FastAPI-Einstiegspunkt: initialisiert DB, mountet Router und Static Files."""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from api.auswertung_router import router as auswertung_router
from api.diagnose import LangsameAnfragenMiddleware, thread_dump_aktivieren
from api.export_router import router as export_router
from api.import_router import router as import_router
from api.konfiguration_router import router as konfiguration_router
from api.sicherheit import DEV_ORIGINS, SicherheitsMiddleware
from data.db import init_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # `systemctl kill -s USR1 eierverkauf` → Thread-Stacks ins Journal.
    thread_dump_aktivieren()
    init_db()
    Path("uploads").mkdir(parents=True, exist_ok=True)
    # backups/ verwaltet allein das root-Skript eierverkauf-helper.sh.
    yield


app = FastAPI(
    title="Eierverkauf-Auswertung",
    description="Auswertung von Eierverkäufen (Kerba Bio-Ei GbR).",
    version="1.17.0",
    lifespan=lifespan,
)

# CORS für Vite-Dev-Server. In Produktion liefert FastAPI das Frontend selbst.
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(DEV_ORIGINS),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# Zuletzt registriert = äußerste Schicht: Host-/Herkunftsprüfung greift vor
# allem anderen (siehe api/sicherheit.py).
app.add_middleware(SicherheitsMiddleware)
# Ganz außen: misst auch Zeit in der Sicherheitsschicht und meldet hängende
# Anfragen, die uvicorns Zugriffslog nie zeigt (siehe api/diagnose.py).
app.add_middleware(LangsameAnfragenMiddleware)

# API-Router VOR StaticFiles mounten.
app.include_router(import_router, prefix="/api")
app.include_router(auswertung_router, prefix="/api")
app.include_router(export_router, prefix="/api")
app.include_router(konfiguration_router, prefix="/api")


@app.get("/api/health")
def health() -> dict:
    # Version für die Anzeige in der Sidebar: zeigt, was der Server wirklich
    # ausführt (nicht, womit das Frontend gebaut wurde).
    return {"status": "ok", "version": app.version}


# Gehashte Vite-Bundles ändern bei jeder Änderung den Dateinamen → dauerhaft
# cachebar. Alles andere (v. a. index.html) muss der Browser bei jedem Aufruf
# revalidieren (ETag/304), sonst zeigt er nach einem Server-Update minutenlang
# die alte index.html mit toten Bundle-Verweisen — leere Seite direkt nach
# jedem Update, die sich nach Ablauf der Cache-Heuristik „von selbst" heilt.
_CACHE_ASSETS = "public, max-age=31536000, immutable"
_CACHE_REVALIDATE = "no-cache"


class SPAStaticFiles(StaticFiles):
    """StaticFiles mit SPA-Fallback und Cache-Headern für den React-BrowserRouter.

    Client-Routen (/import, /kunden/15.100.008, …) existieren nicht als
    Dateien — ohne Fallback liefert ein Seiten-Reload dort ein 404-JSON.
    Unbekannte Pfade bekommen deshalb index.html; das Routing übernimmt
    dann der Browser. Bewusst KEINE Datei-Endungs-Heuristik: Kundennummern
    enthalten Punkte. Stattdessen behalten nur `api/` (JSON-Fehler sollen
    Fehler bleiben) und `assets/` (fehlende Bundles nicht als HTML
    maskieren) ihr echtes 404.
    """

    async def get_response(self, path: str, scope):  # type: ignore[override]
        try:
            response = await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code == 404 and not path.startswith(("api/", "assets/")):
                response = await super().get_response("index.html", scope)
            else:
                raise
        response.headers["Cache-Control"] = (
            _CACHE_ASSETS if path.startswith("assets/") else _CACHE_REVALIDATE
        )
        return response


# Frontend-Build statisch ausliefern, falls vorhanden.
_dist = Path(__file__).resolve().parent / "frontend" / "dist"
if _dist.exists():
    app.mount("/", SPAStaticFiles(directory=str(_dist), html=True), name="static")
