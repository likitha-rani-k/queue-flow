
import json
import os

import psycopg
from psycopg.rows import dict_row


def get_database_dsn(env_var="QUEUEFLOW_DB"):
    dsn = os.environ.get(env_var, "").strip()
    if dsn == "":
        raise ValueError(
            "Database connection string missing. Set environment variable " + env_var + "."
        )
    return dsn


class Database:
    # Holds ALL SQL for QueueFlow. Every query is parameterised to prevent SQL injection.
    def __init__(self, dsn, connection=None):
        self.dsn = dsn
        self._conn = connection

    def connect(self):
        if self._conn is None or self._conn.closed or self._conn.broken:
            self._conn = psycopg.connect(self.dsn, autocommit=False, row_factory=dict_row)
        return self._conn

    def close(self):
        if self._conn is not None and not self._conn.closed:
            self._conn.close()

    def init_schema(self, schema_path):
        with open(schema_path, "r", encoding="utf-8") as file:
            sql_text = file.read()
        conn = self.connect()
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(sql_text)

    def insert_visit_with_event(self, visit_row, event_row):
        # Saves a brand-new visit and its REGISTER event atomically in one transaction.
        conn = self.connect()
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO visits (
                        service_date, token, name, phone, department_code, level,
                        declared_priority, priority_reason, priority_verified,
                        emergency_flag, status, in_review_queue,
                        registered_at, arrived_at, queued_time, called_at,
                        consult_started_at, completed_at, doctor_id,
                        miss_count, secret_code
                    ) VALUES (
                        %s, %s, %s, %s, %s, %s,
                        %s, %s, %s,
                        %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s, %s,
                        %s, %s
                    )
                    """,
                    (
                        visit_row["service_date"],
                        visit_row["token"],
                        visit_row["name"],
                        visit_row["phone"],
                        visit_row["department_code"],
                        visit_row["level"],
                        visit_row["declared_priority"],
                        visit_row["priority_reason"],
                        visit_row["priority_verified"],
                        visit_row["emergency_flag"],
                        visit_row["status"],
                        visit_row["in_review_queue"],
                        visit_row["registered_at"],
                        visit_row["arrived_at"],
                        visit_row["queued_time"],
                        visit_row["called_at"],
                        visit_row["consult_started_at"],
                        visit_row["completed_at"],
                        visit_row["doctor_id"],
                        visit_row["miss_count"],
                        visit_row["secret_code"],
                    ),
                )
                self._insert_event_cursor(cur, event_row)

    def update_visit_with_event(self, visit_row, event_row):
        # Updates one visit and appends its audit event atomically in one transaction.
        conn = self.connect()
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE visits SET
                        department_code = %s,
                        level = %s,
                        declared_priority = %s,
                        priority_reason = %s,
                        priority_verified = %s,
                        emergency_flag = %s,
                        status = %s,
                        in_review_queue = %s,
                        arrived_at = %s,
                        queued_time = %s,
                        called_at = %s,
                        consult_started_at = %s,
                        completed_at = %s,
                        doctor_id = %s,
                        miss_count = %s
                    WHERE service_date = %s AND token = %s
                    """,
                    (
                        visit_row["department_code"],
                        visit_row["level"],
                        visit_row["declared_priority"],
                        visit_row["priority_reason"],
                        visit_row["priority_verified"],
                        visit_row["emergency_flag"],
                        visit_row["status"],
                        visit_row["in_review_queue"],
                        visit_row["arrived_at"],
                        visit_row["queued_time"],
                        visit_row["called_at"],
                        visit_row["consult_started_at"],
                        visit_row["completed_at"],
                        visit_row["doctor_id"],
                        visit_row["miss_count"],
                        visit_row["service_date"],
                        visit_row["token"],
                    ),
                )
                self._insert_event_cursor(cur, event_row)

    def update_visits_batch_with_events(self, visit_rows, event_rows):
        # Used by Close day so all remaining tokens expire together or none do.
        conn = self.connect()
        with conn.transaction():
            with conn.cursor() as cur:
                i = 0
                while i < len(visit_rows):
                    row = visit_rows[i]
                    cur.execute(
                        """
                        UPDATE visits SET
                            status = %s,
                            in_review_queue = %s,
                            doctor_id = %s,
                            completed_at = %s
                        WHERE service_date = %s AND token = %s
                        """,
                        (
                            row["status"],
                            row["in_review_queue"],
                            row["doctor_id"],
                            row["completed_at"],
                            row["service_date"],
                            row["token"],
                        ),
                    )
                    i = i + 1
                j = 0
                while j < len(event_rows):
                    self._insert_event_cursor(cur, event_rows[j])
                    j = j + 1

    def insert_event(self, event_row):
        conn = self.connect()
        with conn.transaction():
            with conn.cursor() as cur:
                self._insert_event_cursor(cur, event_row)

    def _insert_event_cursor(self, cur, event_row):
        cur.execute(
            """
            INSERT INTO events (service_date, token, action, actor, details, created_at)
            VALUES (%s, %s, %s, %s, %s::jsonb, %s)
            """,
            (
                event_row["service_date"],
                event_row["token"],
                event_row["action"],
                event_row["actor"],
                json.dumps(event_row["details"]),
                event_row["created_at"],
            ),
        )

    def load_visits_for_date(self, service_date):
        conn = self.connect()
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    service_date, token, name, phone, department_code, level,
                    declared_priority, priority_reason, priority_verified,
                    emergency_flag, status, in_review_queue,
                    registered_at, arrived_at, queued_time, called_at,
                    consult_started_at, completed_at, doctor_id,
                    miss_count, secret_code
                FROM visits
                WHERE service_date = %s
                ORDER BY id ASC
                """,
                (service_date,),
            )
            return cur.fetchall()

    def load_events_for_date(self, service_date):
        conn = self.connect()
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, service_date, token, action, actor, details, created_at
                FROM events
                WHERE service_date = %s
                ORDER BY id ASC
                """,
                (service_date,),
            )
            return cur.fetchall()
