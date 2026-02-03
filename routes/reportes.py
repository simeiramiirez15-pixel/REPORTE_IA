from datetime import date
from services.db import get_db

def obtener_reportes():
    db = get_db()
    cursor = db.cursor()

    cursor.execute("""
        SELECT id, fecha, area, novedad
        FROM reportes
        ORDER BY id DESC
    """)

    columnas = [col[0] for col in cursor.description]
    reportes = [dict(zip(columnas, fila)) for fila in cursor.fetchall()]

    cursor.close()
    return reportes


def crear_reporte(area, novedad):
    db = get_db()
    cursor = db.cursor()

    cursor.execute("""
        INSERT INTO reportes (fecha, area, novedad)
        VALUES (%s, %s, %s)
    """, (date.today(), area, novedad))

    db.commit()
    cursor.close()
