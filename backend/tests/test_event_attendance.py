"""Proves d'integració amb una instància de Neo4j local dedicada a proves.

Des de backend, configura AFINIT_TEST_NEO4J_URI (bolt://127.0.0.1:PORT)
i AFINIT_TEST_NEO4J_PASSWORD, i executa:
    python -m unittest discover -s tests -p test_event_attendance.py -v

Les proves creen i eliminen exclusivament els nodes marcats amb el seu ID
d'execució. Cal un usuari local amb accés a SHOW TRANSACTIONS.
"""

import os
import runpy
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from time import monotonic, sleep
from unittest.mock import patch
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import HTTPException
from neo4j import GraphDatabase


class EventAttendanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        uri = os.environ.get("AFINIT_TEST_NEO4J_URI")
        if not uri:
            raise unittest.SkipTest("Configura AFINIT_TEST_NEO4J_URI per executar les proves amb Neo4j.")
        target = urlsplit(uri)
        if target.scheme != "bolt" or target.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError("Les proves necessiten una instància Neo4j local i dedicada.")

        user = os.environ.get("AFINIT_TEST_NEO4J_USER", "neo4j")
        password = os.environ["AFINIT_TEST_NEO4J_PASSWORD"]
        cls.driver = GraphDatabase.driver(uri, auth=(user, password), max_transaction_retry_time=5)
        cls.addClassCleanup(cls.driver.close)
        # Importar el backend tampoc ha de crear un driver cap a AuraDB.
        with patch.dict(os.environ, {
            "NEO4J_URI": uri, "NEO4J_USER": user, "NEO4J_PASSWORD": password,
        }), patch.object(GraphDatabase, "driver", return_value=cls.driver):
            import db
            from app.routers import events

        cls.events = events
        driver_patch = patch.object(db, "driver", cls.driver)
        driver_patch.start()
        cls.addClassCleanup(driver_patch.stop)
        cls.driver.verify_connectivity()

    def setUp(self):
        self.test_run = uuid4().hex
        self.people = [f"{self.test_run}-person-{i}" for i in range(16)]
        self.addCleanup(
            self.driver.execute_query,
            "MATCH (n:AttendanceTestFixture {test_run:$run}) DETACH DELETE n",
            run=self.test_run,
        )
        self.driver.execute_query(
            """UNWIND $people AS pid
               CREATE (:Person:AttendanceTestFixture {id:pid, test_run:$run})""",
            people=self.people, run=self.test_run,
        )

    def make_event(self, capacity, initial=(), community=False):
        eid = uuid4().hex
        self.driver.execute_query(
            """CREATE (e:Event:AttendanceTestFixture {id:$eid, test_run:$run, capacity:$cap})
               FOREACH (_ IN CASE WHEN $community THEN [1] ELSE [] END |
                   CREATE (:Community:AttendanceTestFixture {test_run:$run})-[:HOSTS]->(e)
               )
               WITH e
               UNWIND $initial AS pid
               MATCH (p:Person:AttendanceTestFixture {id:pid, test_run:$run})
               CREATE (p)-[:ATTENDS]->(e)""",
            eid=eid, run=self.test_run, cap=capacity, initial=list(initial), community=community,
        )
        return eid

    def attendees(self, eid):
        records, _, _ = self.driver.execute_query(
            """MATCH (e:Event {id:$eid})
               OPTIONAL MATCH (p:Person)-[:ATTENDS]->(e)
               RETURN collect(p.id) AS people, e._capacity_lock_ AS lock""",
            eid=eid,
        )
        self.assertIsNone(records[0]["lock"])
        return records[0]["people"]

    def try_attend(self, eid, pid):
        try:
            return self.events.attend(eid, pid)
        except HTTPException as error:
            return error.status_code

    def attend_in_transaction(self, tx, eid, pid):
        return tx.run(self.events.ATTEND_EVENT, eid=eid, pid=pid).single(strict=False) is not None

    def attend_in_separate_session(self, eid, pid, marker):
        with self.driver.session() as session:
            with session.begin_transaction(metadata={"attendance_test": marker}, timeout=15) as tx:
                attended = self.attend_in_transaction(tx, eid, pid)
                tx.commit()
                return attended

    def wait_until_blocked(self, marker):
        deadline = monotonic() + 8
        with self.driver.session() as observer:
            while monotonic() < deadline:
                records = observer.run(
                    """SHOW TRANSACTIONS YIELD metaData, status
                       WHERE metaData.attendance_test = $marker
                       RETURN status""",
                    marker=marker,
                )
                if any(record["status"].lower().startswith("blocked") for record in records):
                    return
                sleep(0.05)
        self.fail("Neo4j no ha mostrat la segona transacció bloquejada.")

    def test_attend_and_leave_community_event(self):
        eid = self.make_event(2, self.people[:1], community=True)
        self.assertEqual(self.events.attend(eid, self.people[1]), {"attending": True})
        self.assertCountEqual(self.attendees(eid), self.people[:2])
        self.assertEqual(self.events.unattend(eid, self.people[1]), {"attending": False})
        self.assertEqual(self.attendees(eid), self.people[:1])

    def test_full_event_returns_conflict(self):
        eid = self.make_event(2, self.people[:2])
        self.assertEqual(self.try_attend(eid, self.people[2]), 409)
        self.assertCountEqual(self.attendees(eid), self.people[:2])

    def test_duplicate_at_capacity_is_idempotent(self):
        eid = self.make_event(2, self.people[:2])
        self.assertEqual(self.events.attend(eid, self.people[1]), {"attending": True})
        self.assertCountEqual(self.attendees(eid), self.people[:2])

    def test_two_users_compete_for_last_place(self):
        eid = self.make_event(10, self.people[:9])
        with ThreadPoolExecutor(max_workers=1) as pool, self.driver.session() as session:
            with session.begin_transaction(timeout=15) as first:
                self.assertTrue(self.attend_in_transaction(first, eid, self.people[9]))
                pending = pool.submit(self.attend_in_separate_session, eid, self.people[10], eid)
                self.wait_until_blocked(eid)
                first.commit()
            self.assertFalse(pending.result(timeout=10))
        self.assertCountEqual(self.attendees(eid), self.people[:10])

    def test_multiple_users_compete_for_three_places(self):
        eid = self.make_event(4, self.people[:1])
        contenders = self.people[1:13]
        start = Barrier(len(contenders), timeout=10)

        def compete(pid):
            start.wait()
            return self.try_attend(eid, pid)

        with ThreadPoolExecutor(max_workers=len(contenders)) as pool:
            results = list(pool.map(compete, contenders, timeout=30))
        self.assertEqual(results.count({"attending": True}), 3)
        self.assertEqual(results.count(409), 9)
        winners = [pid for pid, outcome in zip(contenders, results) if outcome == {"attending": True}]
        self.assertCountEqual(self.attendees(eid), [self.people[0], *winners])

    def test_two_requests_by_same_user_create_one_relationship(self):
        eid = self.make_event(2, self.people[:1])
        pid = self.people[1]
        with ThreadPoolExecutor(max_workers=1) as pool, self.driver.session() as session:
            with session.begin_transaction(timeout=15) as first:
                self.assertTrue(self.attend_in_transaction(first, eid, pid))
                pending = pool.submit(self.attend_in_separate_session, eid, pid, eid)
                self.wait_until_blocked(eid)
                first.commit()
            self.assertTrue(pending.result(timeout=10))
        self.assertCountEqual(self.attendees(eid), self.people[:2])

    def test_other_event_completes_while_first_is_locked(self):
        first_event, second_event = self.make_event(2), self.make_event(2)
        with ThreadPoolExecutor(max_workers=1) as pool, self.driver.session() as session:
            with session.begin_transaction(timeout=15) as first:
                self.assertTrue(self.attend_in_transaction(first, first_event, self.people[0]))
                pending = pool.submit(self.events.attend, second_event, self.people[1])
                self.assertEqual(pending.result(timeout=8), {"attending": True})
                first.commit()
        self.assertEqual(self.attendees(first_event), self.people[:1])
        self.assertEqual(self.attendees(second_event), self.people[1:2])

    def test_rollback_releases_last_place(self):
        eid = self.make_event(2, self.people[:1])
        with ThreadPoolExecutor(max_workers=1) as pool, self.driver.session() as session:
            with session.begin_transaction(timeout=15) as first:
                self.assertTrue(self.attend_in_transaction(first, eid, self.people[1]))
                pending = pool.submit(self.attend_in_separate_session, eid, self.people[2], eid)
                self.wait_until_blocked(eid)
                first.rollback()
            self.assertTrue(pending.result(timeout=10))
        self.assertCountEqual(self.attendees(eid), [self.people[0], self.people[2]])

    def test_demo_import_does_not_overfill_an_existing_event(self):
        eid = self.make_event(2, self.people[:1])
        script = Path(__file__).resolve().parents[2] / "data" / "generar_dades_prova.py"
        with patch.object(sys, "path", sys.path.copy()):
            queries = runpy.run_path(str(script))["QUERIES"]
        self.driver.execute_query(
            queries["assistents"],
            rows=[{"id": eid, "attendees": self.people[1:4]}],
        )
        attendees = self.attendees(eid)
        self.assertEqual(len(attendees), 2)
        self.assertIn(self.people[0], attendees)
        self.assertTrue(set(attendees).issubset(self.people[:4]))

        self.driver.execute_query(
            """CREATE (:Activity:AttendanceTestFixture {name:$run, test_run:$run}),
                      (:Zone:AttendanceTestFixture {name:$run, test_run:$run})""",
            run=self.test_run,
        )
        self.driver.execute_query(
            queries["quedades"],
            rows=[{"id": eid, "organizer": self.people[4], "activity": self.test_run,
                   "zone": self.test_run, "slots": []}],
        )
        self.assertCountEqual(self.attendees(eid), attendees)

    def test_event_without_capacity_still_accepts_attendance(self):
        eid = self.make_event(None, self.people[:4])
        self.assertEqual(self.events.attend(eid, self.people[4]), {"attending": True})
        self.assertCountEqual(self.attendees(eid), self.people[:5])


if __name__ == "__main__":
    unittest.main()
