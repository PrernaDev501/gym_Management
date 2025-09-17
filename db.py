from typing import Any, Dict, Iterable, List, Optional, Tuple
import mysql.connector
from mysql.connector import pooling, Error as MySQLError
from contextlib import contextmanager
from dataclasses import dataclass
from config import DB_CONFIG

class DatabaseError(Exception):
    pass

class ValidationError(Exception):
    def __init__(self, errors: Iterable[str]):
        super().__init__("\n".join(errors))
        self.errors = list(errors)

class DB:

    def __init__(self):
        try:
            self.pool = pooling.MySQLConnectionPool(
                pool_name=DB_CONFIG.get("pool_name", "default_pool"),
                pool_size=DB_CONFIG.get("pool_size", 5),
                **{k: v for k, v in DB_CONFIG.items() if k not in ("pool_name", "pool_size")}
            )
        except MySQLError as e:
            raise DatabaseError(f"Failed to create connection pool: {e}") from e

    @contextmanager
    def get_conn(self):
        conn = None
        try:
            conn = self.pool.get_connection()
            yield conn
        except MySQLError as e:
            raise DatabaseError(str(e)) from e
        finally:
            if conn:
                conn.close()
    
    def insert(self, sql: str, params=None) -> int:
        """Execute an INSERT and return the autoincrement id (lastrowid) from the same connection."""
        try:
            with self.get_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute(sql, params or ())
                    conn.commit()
                    return int(cur.lastrowid or 0)
        except MySQLError as e:
            raise DatabaseError(str(e)) from e
    
    def execute(self, sql: str, params: Optional[Tuple[Any, ...]] = None, commit: bool = False) -> int:
        """Execute INSERT/UPDATE/DELETE. Returns affected row count."""
        try:
            with self.get_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute(sql, params or ())
                    if commit:
                        conn.commit()
                    return cur.rowcount
        except MySQLError as e:
            raise DatabaseError(str(e)) from e

    def query_one(self, sql: str, params: Optional[Tuple[Any, ...]] = None) -> Optional[Tuple]:
        try:
            with self.get_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute(sql, params or ())
                    row = cur.fetchone()
                    return row
        except MySQLError as e:
            raise DatabaseError(str(e)) from e

    def query_all(self, sql: str, params: Optional[Tuple[Any, ...]] = None) -> List[Tuple]:
        try:
            with self.get_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute(sql, params or ())
                    rows = cur.fetchall()
                    return rows
        except MySQLError as e:
            raise DatabaseError(str(e)) from e

    def callproc(self, name: str, args: Tuple[Any, ...] = ()) -> None:
        """Call stored procedure (e.g., sp_close_stale_attendance)."""
        try:
            with self.get_conn() as conn:
                with conn.cursor() as cur:
                    cur.callproc(name, args)
                    conn.commit()
        except MySQLError as e:
            raise DatabaseError(f"Procedure {name} failed: {e}") from e
