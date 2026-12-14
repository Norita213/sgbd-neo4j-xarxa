from fastapi import APIRouter, HTTPException, params

from db import run_query

from ..schemas import DAYS, AvailabilityIn, PersonUpdate, calculate_age, parse_birth_date

router = APIRouter(prefix="/persons", tags=["persons"])


def attach_person_age(person: dict) -> dict:
    birth_date = parse_birth_date(person.get("birth_date"))
    person["birth_date"] = birth_date.isoformat() if birth_date else None
    person["age"] = calculate_age(birth_date)
    return person


def require_person(person_id: str) -> None:
    if not run_query("MATCH (p:Person {id:$id}) RETURN p.id AS id", id=person_id):
        raise HTTPException(404, "Persona no trobada")


def set_activities_for(person_id: str, names: list[str]) -> int:
    """Substitueix els LIKES de la persona. Les activitats han d'existir."""
    rows = run_query(
        """MATCH (p:Person {id:$id})
           OPTIONAL MATCH (p)-[r:LIKES]->()
           DELETE r
           WITH DISTINCT p
           UNWIND $names AS n
           MATCH (a:Activity {name: n})
           MERGE (p)-[:LIKES]->(a)
           RETURN count(a) AS linked""",
        id=person_id, names=names,
    )
    return rows[0]["linked"] if rows else 0


@router.get("")
def list_persons():
    rows = run_query(
        """MATCH (p:Person)
           OPTIONAL MATCH (p)-[:LIVES_IN]->(z:Zone)
           RETURN p.id AS id, p.name AS name, p.surname AS surname,
                  p.username AS username, p.birthDate AS birth_date, z.name AS zone
           ORDER BY name"""
    )
    return [attach_person_age(row) for row in rows]


@router.get("/{person_id}")
def get_profile(person_id: str):
    """Pantalla 'El meu perfil': dades, activitats, comunitats i comptadors."""
    rows = run_query(
        """MATCH (p:Person {id:$id})
           OPTIONAL MATCH (p)-[:LIVES_IN]->(z:Zone)
           OPTIONAL MATCH (p)-[:LIKES]->(a:Activity)
           WITH p, z, collect(DISTINCT a.name) AS activities
           OPTIONAL MATCH (p)-[:CONNECTED_WITH]-(c:Person)
           WITH p, z, activities, count(DISTINCT c) AS connections
           OPTIONAL MATCH (p)-[:ATTENDS]->(e:Event)
           WITH p, z, activities, connections, count(DISTINCT e) AS events
           OPTIONAL MATCH (p)-[:MEMBER_OF]->(cm:Community)
           RETURN p.id AS id, p.name AS name, p.surname AS surname,
                  p.username AS username, p.email AS email, p.birthDate AS birth_date, z.name AS zone,
                  activities, connections, events,
                  collect(DISTINCT cm.name) AS communities""",
        id=person_id,
    )
    if not rows:
        raise HTTPException(404, "Persona no trobada")
    profile = rows[0]
    profile = attach_person_age(profile)
    profile["communities_count"] = len(profile["communities"])
    profile["available_slots"] = run_query(
        """MATCH (:Person {id:$id})-[:AVAILABLE_AT]->(s:Slot)
           RETURN s.day AS day, s.hour AS hour ORDER BY day, hour""",
        id=person_id,
    )
    return profile


@router.get("/{person_id}/public-profile")
def get_public_profile(person_id: str):
    rows = run_query(
        """MATCH (p:Person {id:$id})
           OPTIONAL MATCH (p)-[:LIVES_IN]->(z:Zone)
           OPTIONAL MATCH (p)-[:LIKES]->(a:Activity)
           RETURN p.id AS id, p.name AS name, p.surname AS surname,
                  p.username AS username, p.birthDate AS birth_date, z.name AS zone,
                  collect(DISTINCT a.name) AS activities""",
        id=person_id,
    )
    if not rows:
        raise HTTPException(404, "Persona no trobada")
    return attach_person_age(rows[0])


@router.put("/{person_id}")
def update_profile(person_id: str, body: PersonUpdate):
    """'Editar perfil': nom, cognoms, nom d'usuari, correu, contrasenya, edat, zona i activitats."""
    from .auth import hash_password, normalize_username, verify_password

    require_person(person_id)

    username = None
    if body.username is not None:
        username = normalize_username(body.username)
        conflict = run_query(
            "MATCH (p:Person {username:$username}) WHERE p.id <> $id RETURN p.id AS id",
            username=username,
            id=person_id,
        )
        if conflict:
            raise HTTPException(409, "Aquest nom d'usuari ja està en ús")

    email = None
    if body.email is not None:
        email = body.email.strip().lower()
        dup_email = run_query(
            "MATCH (p:Person {email:$email}) WHERE p.id <> $id RETURN p.id AS id",
            email=email,
            id=person_id,
        )
        if dup_email:
            raise HTTPException(409, "Ja existeix un compte amb aquest correu")

    password_hash = None
    if body.password is not None:
        existing = run_query(
            "MATCH (p:Person {id:$id}) RETURN p.passwordHash AS hash",
            id=person_id,
        )
        if not existing:
            raise HTTPException(404, "Usuari no trobat")
        if not verify_password(body.current_password or "", existing[0].get("hash")):
            raise HTTPException(403, "Contrasenya actual incorrecta")
        password_hash = hash_password(body.password)

    name = body.name.strip() if body.name is not None else None
    surname = body.surname.strip() if body.surname is not None else None
    birth_date_str = body.birth_date.isoformat() if body.birth_date is not None else None

    run_query(
        """MATCH (p:Person {id:$id})
           SET p.name = coalesce($name, p.name),
               p.surname = coalesce($surname, p.surname),
               p.username = coalesce($username, p.username),
               p.email = coalesce($email, p.email),
               p.passwordHash = coalesce($password_hash, p.passwordHash),
               p.birthDate = coalesce(date($birth_date), p.birthDate)""",
        id=person_id,
        name=name,
        surname=surname,
        username=username,
        email=email,
        password_hash=password_hash,
        birth_date=birth_date_str,
    )
    if body.zone is not None:
        run_query(
            """MATCH (p:Person {id:$id})
               OPTIONAL MATCH (p)-[r:LIVES_IN]->()
               DELETE r
               WITH DISTINCT p
               MATCH (z:Zone {name:$zone})
               MERGE (p)-[:LIVES_IN]->(z)""",
            id=person_id,
            zone=body.zone,
        )
    if body.activities is not None:
        set_activities_for(person_id, body.activities)
    return get_profile(person_id)


@router.put("/{person_id}/availability")
def set_availability(person_id: str, body: AvailabilityIn):
    """Substitueix AVAILABLE_AT. Accepta rangs de 'disponible' o, com a la maqueta,
    de 'NO disponible' (aleshores es calcula el complement entre day_start i day_end)."""
    require_person(person_id)
    given = {(s.day, h) for s in body.slots for h in range(s.from_hour, s.to_hour)}
    if body.mode == "available":
        chosen = given
    else:
        grid = {(d, h) for d in DAYS for h in range(body.day_start, body.day_end)}
        chosen = grid - given
    slots = [{"day": d, "hour": h} for d, h in sorted(chosen, key=lambda x: (DAYS.index(x[0]), x[1]))]
    rows = run_query(
        """MATCH (p:Person {id:$id})
           OPTIONAL MATCH (p)-[r:AVAILABLE_AT]->()
           DELETE r
           WITH DISTINCT p
           UNWIND $slots AS sl
           MERGE (s:Slot {day: sl.day, hour: sl.hour})
           MERGE (p)-[:AVAILABLE_AT]->(s)
           RETURN count(DISTINCT s) AS slots""",
        id=person_id, slots=slots,
    )
    return {"hourly_slots": rows[0]["slots"] if rows else 0}


# ---------- Connexions i sol·licituds ----------
# Totes les mutacions d'una parella bloquegen el mateix node fins a finalitzar
# la transacció, també quan els dos usuaris actuen en direccions oposades.
LOCK_CONNECTION_PAIR = """
MATCH (a:Person {id:$a}), (b:Person {id:$b})
WITH a, b, CASE WHEN a.id < b.id THEN a ELSE b END AS lock
SET lock._connectionLock = true
REMOVE lock._connectionLock
WITH a, b
"""


@router.get("/{person_id}/connections")
def list_connections(person_id: str):
    require_person(person_id)
    rows = run_query(
        """MATCH (:Person {id:$id})-[:CONNECTED_WITH]-(c:Person)
           OPTIONAL MATCH (c)-[:LIVES_IN]->(z:Zone)
           RETURN DISTINCT c.id AS id, c.name AS name, c.birthDate AS birth_date, z.name AS zone
           ORDER BY name""",
        id=person_id,
    )
    return [attach_person_age(row) for row in rows]


@router.post("/{person_id}/connections/{other_id}", status_code=201)
def request_connection(person_id: str, other_id: str):
    """Envia una sol·licitud o retorna l'estat de la relació existent."""
    if person_id == other_id:
        raise HTTPException(400, "No et pots connectar amb tu mateix")
    rows = run_query(
        LOCK_CONNECTION_PAIR
        + """WITH a, b, EXISTS { (a)-[:CONNECTED_WITH]-(b) } AS connected,
                       EXISTS { (b)-[:CONNECTION_REQUEST]->(a) } AS received
             FOREACH (_ IN CASE WHEN connected OR received THEN [] ELSE [1] END |
               MERGE (a)-[r:CONNECTION_REQUEST]->(b)
               ON CREATE SET r.createdAt = datetime()
             )
             RETURN CASE WHEN connected THEN 'connected' WHEN received THEN 'received'
                         ELSE 'sent' END AS status""",
        a=person_id, b=other_id,
    )
    if not rows:
        raise HTTPException(404, "Persona no trobada")
    return rows[0]


@router.get("/{person_id}/connection-requests")
def list_connection_requests(person_id: str):
    require_person(person_id)
    requests = run_query(
        """MATCH (p:Person {id:$id})-[r:CONNECTION_REQUEST]-(other:Person)
           WHERE NOT (p)-[:CONNECTED_WITH]-(other)
           OPTIONAL MATCH (other)-[:LIVES_IN]->(z:Zone)
           RETURN DISTINCT other.id AS id, other.name AS name, z.name AS zone,
                  endNode(r) = p AS received, toString(r.createdAt) AS created_at
           ORDER BY created_at DESC, name""",
        id=person_id,
    )
    result = {"received": [], "sent": []}
    for request in requests:
        direction = "received" if request["received"] else "sent"
        result[direction].append({key: request[key] for key in ("id", "name", "zone", "created_at")})
    return result


@router.post("/{person_id}/connection-requests/{sender_id}/accept")
def accept_connection_request(person_id: str, sender_id: str):
    rows = run_query(
        LOCK_CONNECTION_PAIR
        + """OPTIONAL MATCH (b)-[r:CONNECTION_REQUEST]->(a)
             WITH a, b, collect(r) AS requests
             WHERE size(requests) > 0 OR EXISTS { (a)-[:CONNECTED_WITH]-(b) }
             FOREACH (request IN requests | DELETE request)
             MERGE (a)-[connection:CONNECTED_WITH]-(b)
             ON CREATE SET connection.since = date()
             RETURN 'connected' AS status""",
        a=person_id, b=sender_id,
    )
    if not rows:
        raise HTTPException(404, "Ja no hi ha cap sol·licitud pendent d'aquesta persona")
    return rows[0]


@router.delete("/{person_id}/connection-requests/{sender_id}")
def reject_connection_request(person_id: str, sender_id: str):
    run_query(
        LOCK_CONNECTION_PAIR + "MATCH (b)-[r:CONNECTION_REQUEST]->(a) DELETE r",
        a=person_id, b=sender_id,
    )
    return {"rejected": True}


@router.delete("/{person_id}/connections/{other_id}")
def disconnect(person_id: str, other_id: str):
    run_query(
        LOCK_CONNECTION_PAIR + "MATCH (a)-[r:CONNECTED_WITH]-(b) DELETE r",
        a=person_id, b=other_id,
    )
    return {"disconnected": True}


# ---------- Les teves comunitats ----------
@router.get("/{person_id}/communities")
def my_communities(person_id: str):
    require_person(person_id)
    return run_query(
        """MATCH (:Person {id:$id})-[:MEMBER_OF]->(c:Community)-[:ABOUT]->(a:Activity)
           OPTIONAL MATCH (c)-[:IN]->(z:Zone)
           OPTIONAL MATCH (c)<-[:MEMBER_OF]-(m:Person)
           WITH c, a, z, count(DISTINCT m) AS members
           OPTIONAL MATCH (c)-[:HOSTS]->(e:Event) WHERE e.date IS NULL OR date(e.date) >= date()
           RETURN c.id AS id, c.name AS name, a.name AS activity, z.name AS zone,
                  members, count(DISTINCT e) AS upcoming_events
           ORDER BY name""",
        id=person_id,
    )
