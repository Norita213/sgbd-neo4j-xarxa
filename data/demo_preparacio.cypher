// =====================================================================
// AFINIT - Preparació de la demo (executar abans de cada assaig i abans
// de presentar). Deixa la Paula i la Joana com al principi de la demo i
// crea una quedada futura que a la Paula li surt a "Per a tu".
//
// Ús (des de l'arrel del repositori, amb el venv activat):
//   python data\load.py --param data=2026-12-21 data\demo_preparacio.cypher
//
// "data" ha de ser un dia de DILLUNS a DIJOUS posterior a la presentació
// (la Paula només està lliure a les 19 h d'aquests dies). Millor si és del
// mateix mes, perquè es vegi al calendari sense canviar de mes.
// =====================================================================

// 1. Treure la sol·licitud o connexió entre la Paula i la Joana
MATCH (p:Person {email: 'paula@example.com'}), (j:Person {email: 'joana@example.com'})
OPTIONAL MATCH (p)-[r:CONNECTION_REQUEST|CONNECTED_WITH]-(j)
DELETE r;

// 2. Desapuntar la Paula de la quedada de la demo (si l'assaig l'hi va apuntar)
MATCH (p:Person {email: 'paula@example.com'})-[r:ATTENDS]->(:Event {id: 'demo-quedada-devesa'})
DELETE r;

// 3. Crear (o moure de data) la quedada de la demo, organitzada per la Joana
MATCH (j:Person {email: 'joana@example.com'})
MATCH (a:Activity {name: 'Córrer'}), (z:Zone {name: 'Girona'})
WITH j, a, z, date($data) AS d
MATCH (s:Slot {id: ['Dl', 'Dm', 'Dc', 'Dj', 'Dv', 'Ds', 'Dg'][d.dayOfWeek - 1] + '-19'})
MERGE (e:Event {id: 'demo-quedada-devesa'})
SET e.title = 'Rodatge per la Devesa',
    e.description = 'Uns 5 km a ritme suau. Ens trobem a l’entrada del parc.',
    e.date = d,
    e.startTime = '19:00',
    e.endTime = '20:00',
    e.place = 'Parc de la Devesa',
    e.capacity = 10,
    e.createdAt = coalesce(e.createdAt, datetime())
MERGE (j)-[:ORGANIZES]->(e)
MERGE (j)-[:ATTENDS]->(e)
MERGE (e)-[:OF_TYPE]->(a)
MERGE (e)-[:IN]->(z)
MERGE (e)-[:AT]->(s)
WITH e, s
MATCH (e)-[old:AT]->(x:Slot)
WHERE x <> s
DELETE old;

// 4. Comprovació: la Paula pot iniciar sessió?
MATCH (p:Person {email: 'paula@example.com'})
RETURN p.name AS persona, p.username AS usuari,
       p.passwordHash IS NOT NULL AS te_contrasenya;

// 5. Comprovació: la Joana surt a les persones afins de la Paula?
MATCH (p:Person {email: 'paula@example.com'})-[:LIKES]->(a:Activity)<-[:LIKES]-(o:Person {email: 'joana@example.com'})
MATCH (p)-[:LIVES_IN]->(:Zone)-[:NEAR*0..1]-(:Zone)<-[:LIVES_IN]-(o)
MATCH (p)-[:AVAILABLE_AT]->(s:Slot)<-[:AVAILABLE_AT]-(o)
RETURN o.name AS afi, collect(DISTINCT a.name) AS activitats,
       count(DISTINCT s) AS hores_en_comu,
       EXISTS { (p)-[:CONNECTED_WITH|CONNECTION_REQUEST]-(o) } AS ja_connectades;

// 6. Comprovació: la quedada de la demo està ben preparada?
MATCH (p:Person {email: 'paula@example.com'})
MATCH (e:Event {id: 'demo-quedada-devesa'})-[:AT]->(s:Slot)
RETURN e.title AS quedada, e.date AS dia, s.id AS franja,
       e.date >= date() AS es_futura,
       EXISTS { (p)-[:AVAILABLE_AT]->(s) } AS paula_disponible,
       EXISTS { (p)-[:ATTENDS]->(e) } AS paula_ja_apuntada;
