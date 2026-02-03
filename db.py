def crear_tablas():
    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS usuarios (
        id_usuario SERIAL PRIMARY KEY,
        correo VARCHAR(150) UNIQUE NOT NULL,
        password TEXT NOT NULL,
        nombre VARCHAR(100),
        appaterno VARCHAR(100),
        apmaterno VARCHAR(100),
        rol VARCHAR(20) DEFAULT 'usuario',
        activo BOOLEAN DEFAULT TRUE,
        fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS reportes (
        id_reporte SERIAL PRIMARY KEY,
        id_usuario INTEGER REFERENCES usuarios(id_usuario),
        area TEXT,
        ubicacion TEXT,
        actividad TEXT,
        acciones TEXT,
        incidencias TEXT,
        observaciones TEXT,
        fecha_envio TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    conn.commit()
    cur.close()
    conn.close()
