# PRD Vorgeschichte

Die Rahmenkapitel aus der Zeit der Emergent-Sandbox, wortgleich
übernommen. **Sie sind Altbestand und werden nicht mehr gepflegt** —
der aktuelle Stand steht in [CLAUDE.md](../../CLAUDE.md):

| hier | aktuell in |
|---|---|
| Architecture | CLAUDE.md §2 (Tech-Stack) |
| Credentials | CLAUDE.md §5.8 (Test-Login der Integrationstests) |
| Backlog | CLAUDE.md §10 (offene Punkte) |

Der Eintrag „1-55. Vorherige Features“ trägt kein Datum; die
Einzelheiten dazu sind nie festgehalten worden.

---

# Business Central ERP - Product Requirements Document

## Original Problem Statement
Inventory management system ("Lager") with complete overhaul, core data model refactoring, and logistics module rebuild.

## Core Requirements (Summary)
### 1-55. Vorherige Features - COMPLETED

## Architecture
- **Frontend:** React + Shadcn UI
- **Backend:** FastAPI + MongoDB
- **3rd Party:** Resend (Email), WeasyPrint (PDF), Make.com (Webhooks)

## Credentials
- Email: admin@test.de / Password: admin123

## Backlog
- **P1:** E-Rechnung (XRechnung/ZUGFeRD) Generierung fertigstellen (Button ausgeblendet, Backend teilweise vorhanden)
- **P2:** PDF/Email-Vorschau vor Senden (Modal mit gerendertem PDF, um Layoutfehler sofort zu erkennen)
- **P2:** Export/Import (CSV, XML, DATEV, EDIFACT)
- **P2:** Component Library / Style Guide
- **P3:** DB-Query-Optimierung (Pagination für Kunden-History, Credit Notes, Packing Lists)
