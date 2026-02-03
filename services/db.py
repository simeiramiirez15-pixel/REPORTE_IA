import psycopg2
from flask import g
import os

def get_db():
    if "db" not in g:
        g.db = psycopg2.connect(
            host=os.getenv("DB_HOST", "localhost"),
            database=os.getenv("DB_NAME", "reporte_ia"),
            user=os.getenv("DB_USER", "postgres"),
            password=os.getenv("DB_PASSWORD", "")
        )
    return g.db


def close_db(e=None):
    db = g.pop("db", None)
    if db:
        db.close()
