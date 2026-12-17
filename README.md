# AFINIT · Xarxa d'interessos amb Neo4j

Projecte de l'assignatura de Sistemes de Gestió de Bases de Dades (UdG).
AFINIT connecta persones de Girona i voltants que tenen interessos, horaris i zona en comú,
i permet organitzar quedades i formar comunitats. El SGBD és **Neo4j**: les relacions
(afinitats, connexions, disponibilitat, zones properes...) són el centre de l'aplicació.

- **Base de dades:** Neo4j AuraDB Free, una única instància al núvol compartida per tot l'equip
- **Backend:** Python + FastAPI + driver oficial `neo4j`
- **Frontend:** web mòbil en HTML + JavaScript simple, servida pel mateix FastAPI
- **Model de dades:** [`docs/model.md`](docs/model.md)

## Com arrencar-ho

1. Copiar `.env.example` a `.env` a l'arrel del repositori (no es puja a Git) i posar-hi les credencials d'Aura:
   ```
   NEO4J_URI=neo4j+s://XXXXXXXX.databases.neo4j.io
   NEO4J_USER=XXXXXXXX
   NEO4J_PASSWORD=...
   ```
   A les instàncies noves d'Aura l'usuari és l'id de la instància, no `neo4j`.
2. Crear l'entorn de Python a l'arrel (PowerShell):
   - `py -m venv .venv`
   - `.\.venv\Scripts\Activate.ps1`
   - `pip install -r backend\requirements.txt`
3. Carregar l'estructura i les dades fixes a Aura (només cal fer-ho una vegada per a tot l'equip;
   els scripts són idempotents):
   - `python data\load.py data\00_constraints.cypher data\01_dades_fixes.cypher data\exemple_inicial.cypher`
   - Comprovar-ho: `python data\load.py --param email=paula@example.com data\consultes_comprovacio.cypher`
4. Arrencar el backend des de la carpeta `backend`: `uvicorn app.main:app --reload`
5. Obrir l'app a http://localhost:8000 (redirigeix a `/app/`).
   S'entra amb el **nom d'usuari o el correu** i la **contrasenya**; els comptes nous es creen des de *Registre*.
6. Documentació interactiva de l'API a http://localhost:8000/docs

## Dades (`data/`)

| Fitxer | Què fa |
|---|---|
| `load.py` | Executa fitxers `.cypher` contra Aura en l'ordre indicat (`--dry-run`, `--param clau=valor`) |
| `00_constraints.cypher` | Restriccions d'unicitat (i índexs) |
| `01_dades_fixes.cypher` | Catàleg fix: activitats, zones, veïnatge (`NEAR`) i franges horàries |
| `exemple_inicial.cypher` | Paula (usuària de la demo) i Joana; només omple el que falta |
| `generar_dades_prova.py` | Genera persones, connexions, comunitats i quedades de prova (`--dry-run` per veure-ho sense escriure) |
| `consultes_comprovacio.cypher` | Consultes de només lectura per comprovar la càrrega |
| `comunitats_demo.cypher` | Dades fictícies per provar comunitats en una base de desenvolupament |

Tots els scripts són idempotents (`MERGE`, `IF NOT EXISTS`) i es poden tornar a executar.

## Backend (`backend/`)

- `db.py`: connexió amb Neo4j (llegeix el `.env`) i `run_query()`.
- `app/main.py`: aplicació FastAPI; serveix també el frontend a `/app/`.
- `app/routers/`: un fitxer per recurs: `auth` (registre i inici de sessió), `persons` (perfil,
  disponibilitat, connexions i sol·licituds), `recommendations` (persones afins i quedades *Per a tu*,
  *Totes a prop* i les que hi assisteixes), `events`, `communities`, `activities`, `zones` i `search`.
- `app/queries.py` i `app/schemas.py`: consultes Cypher compartides i models de dades (Pydantic).
- `tests/`: proves d'integració de l'assistència a quedades. Fan servir una instància de Neo4j
  **local** de proves (mai Aura); les instruccions són a la capçalera del fitxer.

## Frontend (`frontend/`)

HTML + JavaScript simple, sense compilar res:

- `css/afinit.css`: estils comuns. **Tots els colors són variables a `:root`**: per canviar la tonalitat només cal tocar aquell bloc.
- `js/afinit.js`: crides a l'API (`api()`), sessió, navegació inferior (`NAV_ITEMS`), dates i targetes.
- Un fitxer `js/` per a les pantalles amb més lògica (afins, cerca, comunitats, horari, perfil...).

| Pantalla | Fitxer |
|---|---|
| Inici de sessió | `index.html` |
| Registre | `registre.html` |
| Persones afins | `afins.html` |
| Cerca | `cerca.html` |
| Quedades (Per a tu / Totes a prop) | `quedades.html` |
| Detall de quedada (apuntar-s'hi / desapuntar-se'n) | `quedada.html` |
| Crear quedada | `nova-quedada.html` |
| Comunitats i detall de comunitat | `comunitats.html`, `detall-comunitats.html` |
| Perfil propi (amb calendari i connexions) | `perfil.html` |
| Editar perfil | `editar-perfil.html` |
| Perfil públic d'una altra persona | `perfil-public.html` |
| Llistes del perfil (connexions, membres...) | `perfil-llista.html` |
| Sol·licituds de connexió | `sollicituds.html` |

## Equip

- Lara
- Gemma
- Sara
- Nour
