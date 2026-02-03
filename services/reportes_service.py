from services.db import get_db

def crear_reporte(data):
    db = get_db()
    cursor = db.cursor()

    cursor.execute("""
        INSERT INTO reportes (
            planta_area, novedad, observaciones, acciones_novedad,
            problema, causa, acciones_problema, responsable_problema,
            plazo_problema, status_problema,
            necesidad, impacto_esperado, apoyo_requerido,
            responsable_necesidad, plazo_necesidad, status_necesidad,
            usuario_id
        )
        VALUES (
            %(planta_area)s, %(novedad)s, %(observaciones)s, %(acciones_novedad)s,
            %(problema)s, %(causa)s, %(acciones_problema)s, %(responsable_problema)s,
            %(plazo_problema)s, %(status_problema)s,
            %(necesidad)s, %(impacto_esperado)s, %(apoyo_requerido)s,
            %(responsable_necesidad)s, %(plazo_necesidad)s, %(status_necesidad)s,
            %(usuario_id)s
        )
    """, data)

    db.commit()
    cursor.close()


def obtener_reportes(filtros=None):
    db = get_db()
    cursor = db.cursor()

    query = "SELECT * FROM reportes WHERE 1=1"
    params = {}

    if filtros:
        if filtros.get("fecha"):
            query += " AND DATE(fecha_hora) = %(fecha)s"
            params["fecha"] = filtros["fecha"]

        if filtros.get("mes"):
            query += " AND TO_CHAR(fecha_hora, 'YYYY-MM') = %(mes)s"
            params["mes"] = filtros["mes"]

        if filtros.get("anio"):
            query += " AND EXTRACT(YEAR FROM fecha_hora) = %(anio)s"
            params["anio"] = filtros["anio"]

        if filtros.get("texto"):
            query += " AND (planta_area ILIKE %(txt)s OR novedad ILIKE %(txt)s)"
            params["txt"] = f"%{filtros['texto']}%"

    query += " ORDER BY fecha_hora DESC"

    cursor.execute(query, params)
    columnas = [c[0] for c in cursor.description]
    data = [dict(zip(columnas, row)) for row in cursor.fetchall()]
    cursor.close()

    return data
