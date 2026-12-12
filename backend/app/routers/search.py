import re
import unicodedata
from difflib import SequenceMatcher
from typing import Annotated, Literal

from fastapi import APIRouter, Query

from db import run_query

router = APIRouter(tags=["search"])

SEARCH_QUERIES = {
    "people": """
        MATCH (p:Person) WHERE p.id IS NOT NULL AND p.name IS NOT NULL
        OPTIONAL MATCH (p)-[:LIVES_IN]->(z:Zone)
        OPTIONAL MATCH (p)-[:LIKES]->(a:Activity)
        RETURN p.id AS id, p.name AS name, p.surname AS surname, p.username AS username,
               z.name AS zone, collect(DISTINCT a.name) AS activities
    """,
    "communities": """
        MATCH (c:Community) WHERE c.id IS NOT NULL AND c.name IS NOT NULL
        OPTIONAL MATCH (c)-[:IN]->(z:Zone)
        OPTIONAL MATCH (c)-[:ABOUT]->(a:Activity)
        RETURN c.id AS id, c.name AS name, z.name AS zone,
               collect(DISTINCT a.name) AS activities
    """,
    "events": """
        MATCH (e:Event)
        WHERE e.id IS NOT NULL AND e.title IS NOT NULL AND e.date IS NOT NULL
        WITH e, date(e.date) AS event_date, localdatetime({timezone: 'Europe/Madrid'}) AS now,
             split(toString(e.startTime), ':') AS start_time,
             split(toString(e.endTime), ':') AS end_time
        WHERE event_date >= date(now) - duration({days: 1})
        WITH e, event_date, now,
             toIntegerOrNull(start_time[0]) * 60 + toIntegerOrNull(start_time[1]) AS start_minute,
             toIntegerOrNull(end_time[0]) * 60 + toIntegerOrNull(end_time[1]) AS end_minute
        // Si passa de mitjanit, el final és l'endemà. Sense hora final, fem servir l'inici.
        WITH e, event_date, now,
             coalesce(end_minute + CASE WHEN end_minute < start_minute THEN 1440 ELSE 0 END,
                      start_minute, 1440) AS cutoff
        WHERE localdatetime({date: event_date, time: localtime('00:00')})
              + duration({minutes: cutoff}) > now
        OPTIONAL MATCH (e)-[:IN]->(z:Zone)
        OPTIONAL MATCH (e)-[:OF_TYPE]->(a:Activity)
        RETURN e.id AS id, e.title AS name, z.name AS zone, e.place AS place,
               toString(e.date) AS date, e.startTime AS start_time,
               false AS past,
               collect(DISTINCT a.name) AS activities
    """,
}

# Noms i variants dels sectors del mapa municipal: https://www.girona.cat/opendata/dataset/sectors
GIRONA_NEIGHBORHOODS = (
    "Barri Vell", "Eixample", "Mercadal", "Montilivi", "Santa Eugènia", "Sant Narcís",
    "Devesa", "Güell", "Can Gibert del Pla", "Fontajau", "Pont Major", "Pedret",
    "Montjuïc", "Sant Daniel", "Campdorà", "Gavarres", "Germans Sàbat",
    "Mas Catofa", "Torre de Taialà", "Domeny", "Taialà", "Sant Ponç",
    "Figuerola", "Bonastruc", "Pujada la Torrassa", "Torre Gironella", "Carme",
    "Vista Alegre", "Pedreres", "Font de la Pólvora", "Mas Ramada", "Vila-roja",
    "Pla de Palau", "Palau Sacosta", "Palau", "Sant Pau", "La Creueta",
    "Mas Xirgu", "Avellaneda",
)
# https://www.viladesalt.cat/participacio/consells-de-barri/
SALT_NEIGHBORHOODS = ("Barri Vell", "Escriptors", "Veïnat", "Massana", "Maçana", "Mas Masó", "Sant Cugat")
CONNECTORS = {"a", "al", "als", "d", "de", "del", "dels", "el", "els", "i", "l", "la", "les"}
LOCATION_FILLER = CONNECTORS | {"barri", "zona", "sector"}
PAGE_SIZE = 24


def words(value: str | None, ignored=LOCATION_FILLER) -> tuple[str, ...]:
    plain = "".join(
        char for char in unicodedata.normalize("NFKD", (value or "").casefold())
        if not unicodedata.combining(char)
    )
    return tuple(word for word in re.findall(r"[^\W_]+", plain) if word not in ignored)


def find_location(terms, zones):
    locations = [(zone, zone, False) for zone in zones]
    for municipality, catalog in (("Girona", GIRONA_NEIGHBORHOODS), ("Salt", SALT_NEIGHBORHOODS)):
        if municipality in zones:
            locations.extend((name, municipality, True) for name in catalog)

    matches = []
    for location in locations:
        name, municipality, is_neighborhood = location
        phrase = words(name)
        city = words(municipality)
        if not phrase:
            continue
        for start in range(len(terms) - len(phrase) + 1):
            end = start + len(phrase)
            sample = terms[start:end]
            exact = sample == phrase
            prefix = end == len(terms) and len(sample[-1]) >= 3 and sample[:-1] == phrase[:-1] and phrase[-1].startswith(sample[-1])
            if exact or prefix:
                before = start >= len(city) and terms[start - len(city):start] == city
                after = terms[end:end + len(city)] == city
                qualified = is_neighborhood and (before or after)
                first = start - len(city) if qualified and before else start
                last = end + len(city) if qualified and after else end
                matches.append(((qualified, exact, len(phrase), is_neighborhood), location, first, last))
    if not matches:
        return None, terms

    rank = max(match[0] for match in matches)
    best = [match for match in matches if match[0] == rank]
    if len({match[1] for match in best}) > 1:
        return None, terms
    _, location, start, end = best[0]
    return location, terms[:start] + terms[end:]


def word_score(needle, candidate, allow_typos):
    if needle == candidate:
        return 3
    if candidate.startswith(needle):
        return 2
    if allow_typos and len(needle) >= 4 and abs(len(needle) - len(candidate)) <= 1:
        if SequenceMatcher(None, needle, candidate).ratio() >= 0.8:
            return 1
    return 0


def location_score(row, location, zones):
    if location is None:
        return 0, None
    name, municipality, is_neighborhood = location
    zone = row["zone"]
    if zone == municipality:
        phrase = words(name)
        for value in (row.get("place"), row["name"]):
            tokens = words(value)
            if any(tokens[i:i + len(phrase)] == phrase for i in range(len(tokens))):
                return 3, "local"
        return (2, "municipality") if is_neighborhood else (3, "local")
    if zone in zones[municipality]:
        return 1, "nearby"
    return 0, None


@router.get("/search")
def search(
    q: Annotated[str, Query(min_length=2, max_length=96)],
    kind: Literal["people", "communities", "events"] = "people",
    offset: Annotated[int, Query(ge=0)] = 0,
):
    terms = words(q)
    if not terms:
        return {"results": [], "location": None, "total": 0}

    zones = {
        row["name"]: set(row["neighbors"])
        for row in run_query("""
            MATCH (z:Zone) WHERE z.name IS NOT NULL
            OPTIONAL MATCH (z)-[:NEAR]-(n:Zone)
            RETURN z.name AS name, collect(DISTINCT n.name) AS neighbors
        """)
    }
    location, query = (None, terms) if q.lstrip().startswith("@") else find_location(terms, zones)
    allow_typos = kind != "people"
    ranked = []
    for row in run_query(SEARCH_QUERIES[kind]):
        proximity, label = location_score(row, location, zones)
        if location and not proximity:
            continue
        fields = (
            (row["name"], 4), (row.get("surname"), 4), (row.get("username"), 5),
            (row["zone"], 2), (row.get("place"), 3),
            *((activity, 3) for activity in row["activities"]),
        )
        indexed = [(candidate, weight) for value, weight in fields for candidate in words(value, CONNECTORS)]
        scores = [
            max((word_score(term, candidate, allow_typos) * weight for candidate, weight in indexed), default=0)
            for term in query
        ]
        if not all(scores):
            continue
        ranked.append(((-proximity, -sum(scores), row.get("date") or "9999",
                        words(row["name"]), row["id"]),
                       {**row, "proximity": label}))

    ranked.sort(key=lambda result: result[0])
    return {
        "results": [row for _, row in ranked[offset:offset + PAGE_SIZE]],
        "location": {"name": location[0], "municipality": location[1]} if location else None,
        "total": len(ranked),
    }
