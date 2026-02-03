CREATE TABLE IF NOT EXISTS reportes (
    id SERIAL PRIMARY KEY,

    -- =====================
    -- DATOS GENERALES
    -- =====================
    fecha_hora TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    planta_area VARCHAR(150) NOT NULL,

    -- =====================
    -- 1. NOVEDAD DEL DÍA
    -- =====================
    novedad TEXT NOT NULL,
    observaciones TEXT,
    acciones_novedad TEXT,

    -- =====================
    -- 2. PROBLEMA PRESENTADO
    -- =====================
    problema TEXT,
    causa TEXT,
    acciones_problema TEXT,
    responsable_problema VARCHAR(150),
    plazo_problema DATE,
    status_problema VARCHAR(30),

    -- =====================
    -- 3. NECESIDAD
    -- =====================
    necesidad TEXT,
    impacto_esperado TEXT,
    apoyo_requerido TEXT,
    responsable_necesidad VARCHAR(150),
    plazo_necesidad DATE,
    status_necesidad VARCHAR(30),

    -- =====================
    -- CONTROL
    -- =====================
    usuario_id INTEGER,
    creado_en TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
