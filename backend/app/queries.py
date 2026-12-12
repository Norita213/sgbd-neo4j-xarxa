"""Fragments de Cypher per a les llistes de quedades i les inscripcions.

Els prefixos defineixen `e` (les quedades candidates) i aquest tros final les
converteix en la 'targeta' que mostra l'app. Necessita el paràmetre $viewer
(id de qui mira, o None) per calcular `attending`.
"""

# El bloqueig d'escriptura del node es manté fins que acaba la transacció,
# encara que la propietat temporal s'elimini abans de llegir les inscripcions.
LOCK_EVENT_ATTENDANCE = """
SET e._capacity_lock_ = true
REMOVE e._capacity_lock_
WITH p, e
"""

# També es reutilitza des del generador de dades, amb p i e ja localitzats.
MERGE_EVENT_ATTENDANCE = LOCK_EVENT_ATTENDANCE + """
WHERE EXISTS { (p)-[:ATTENDS]->(e) }
   OR e.capacity IS NULL
   OR COUNT { MATCH (e)<-[:ATTENDS]-(attendee:Person) RETURN DISTINCT attendee } < e.capacity
MERGE (p)-[:ATTENDS]->(e)
"""

MATCH_EVENT_AND_PERSON = "MATCH (p:Person {id:$pid}), (e:Event {id:$eid})\n"
ATTEND_EVENT = MATCH_EVENT_AND_PERSON + MERGE_EVENT_ATTENDANCE + "RETURN e.id AS event_id"
UNATTEND_EVENT = MATCH_EVENT_AND_PERSON + LOCK_EVENT_ATTENDANCE + """
MATCH (p)-[r:ATTENDS]->(e)
DELETE r
"""


EVENT_FIELDS = """
WITH DISTINCT e
MATCH (e)-[:OF_TYPE]->(a:Activity)
MATCH (e)-[:IN]->(z:Zone)
OPTIONAL MATCH (c:Community)-[:HOSTS]->(e)
OPTIONAL MATCH (e)<-[:ATTENDS]-(att:Person)
WITH e, a, z, c, count(DISTINCT att) AS participants, collect(DISTINCT att) AS attendees
RETURN e.id AS id, e.title AS title, toString(e.date) AS date,
       e.startTime AS start_time, e.endTime AS end_time, e.place AS place,
       e.description AS description, e.capacity AS capacity,
       a.name AS activity, z.name AS zone, c.name AS community, c.id AS community_id,
       participants, coalesce($viewer IN [x IN attendees | x.id], false) AS attending,
       size([x IN attendees WHERE $viewer IS NOT NULL
             AND EXISTS { (x)-[:CONNECTED_WITH]-(:Person {id: $viewer}) }]) AS connections_attending
"""

EVENT_TAIL = EVENT_FIELDS + "ORDER BY e.date, e.startTime\n"
