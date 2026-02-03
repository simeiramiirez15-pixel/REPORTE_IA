import psycopg2
from psycopg2.extras import RealDictCursor
from flask import Flask, render_template, request, flash, redirect, url_for, session, jsonify
import language_tool_python
from datetime import datetime
import re
import requests
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from flask import send_file
import io
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import Image
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer, Image
)
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
)
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm

from reportlab.lib.colors import HexColor
from reportlab.platypus import Image
from reportlab.platypus import Table, TableStyle
from reportlab.lib import colors
from flask import send_file, redirect, url_for, flash, session
from psycopg2.extras import RealDictCursor

from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.security import check_password_hash
from psycopg2 import errors
from psycopg2.extras import RealDictCursor
from psycopg2 import errors
from werkzeug.security import generate_password_hash


# =========================
# APP
# =========================
app = Flask(__name__)
app.secret_key = "clave_secreta_temporal"

tool = language_tool_python.LanguageTool('es')

# =========================
# CONEXIÓN A POSTGRESQL
# =========================
def get_db_connection():
    return psycopg2.connect(
        host=os.getenv("DB_HOST"),
        database=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        port=os.getenv("DB_PORT", 5432),
        cursor_factory=RealDictCursor
    )

# =========================
# FUNCIÓN ÚNICA DE CORRECCIÓN
# =========================
import requests
import re
def ia_generativa(texto):
    if not texto or len(texto.strip()) < 4:
        return texto or ""

    prompt = f"""
Corrige ÚNICAMENTE la ortografía y acentuación del texto.

REGLAS ESTRICTAS:
- NO agregues encabezados.
- NO agregues títulos.
- NO agregues frases como "El texto corregido es".
- NO expliques nada.
- NO cambies el significado.
- NO reformules.
- NO cambies palabras técnicas ni nombres propios.
- Devuelve SOLO el texto corregido, sin comillas.

Texto:
{texto}
"""

    try:
        response = requests.post(
            "http://localhost:11434/api/generate",
            json={
                "model": "llama3",
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": 0.01,
                    "num_predict": 120   # 🔥 límite duro de tokens
                }
            },
            timeout=25  # ⏱️ reduce espera máxima
        )

        salida = response.json().get("response", "").strip()

        # 🧹 LIMPIEZA FINAL (por si se pone rebelde)
        basura = [
            r'(?i)el texto corregido es:? ?',
            r'(?i)observaciones:? ?',
            r'(?i)acciones implementadas:? ?',
            r'(?i)nota:? ?',
            r'\*.*'
        ]

        for b in basura:
            salida = re.sub(b, '', salida)

        salida = salida.strip()

        return salida if salida else texto

    except Exception as e:
        print("IA ERROR:", e)
        return texto

# =========================
# IA GENERATIVA (BATCH – ADMIN)
# =========================
def ia_generativa_batch(campos: dict):
    texto_unido = "\n\n".join(
        f"{k.upper()}:\n{v}"
        for k, v in campos.items()
        if v and len(v.strip()) > 3
    )

    prompt = f"""
Corrige SOLO ortografía y acentuación.
NO cambies el significado.
NO agregues títulos ni explicaciones.
NO agregues notas ni encabezados.

Texto:
{texto_unido}
"""

    try:
        response = requests.post(
            "http://localhost:11434/api/generate",
            json={
                "model": "llama3",
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": 0.01,
                    "num_predict": 250
                }
            },
            timeout=30
        )

        salida = response.json().get("response", "").strip()

        bloques = salida.split("\n\n")
        resultado = {}

        for b in bloques:
            if ":" in b:
                k, v = b.split(":", 1)
                resultado[k.lower()] = v.strip()

        return resultado

    except Exception as e:
        print("IA batch error:", e)
        return campos

# =========================
# LOGIN
# =========================
from werkzeug.security import check_password_hash

@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        correo = request.form.get("correo")
        password = request.form.get("password")

        if not correo or not password:
            flash("Completa todos los campos", "error")
            return redirect(url_for("login"))

        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)

        cur.execute("""
            SELECT
                id_usuario,
                correo,
                password,
                rol,
                activo
            FROM usuarios
            WHERE correo = %s
        """, (correo,))

        usuario = cur.fetchone()
        cur.close()
        conn.close()

        # ❌ Usuario no existe
        if not usuario:
            flash("Correo o contraseña incorrectos", "error")
            return redirect(url_for("login"))

        # ❌ Usuario inactivo
        if not usuario["activo"]:
            flash("Usuario inactivo. Contacta al administrador.", "error")
            return redirect(url_for("login"))

        # ❌ Contraseña incorrecta
        if not check_password_hash(usuario["password"], password):
            flash("Correo o contraseña incorrectos", "error")
            return redirect(url_for("login"))

        # ✅ LOGIN CORRECTO
        session.clear()
        session["id_usuario"] = usuario["id_usuario"]
        session["correo"] = usuario["correo"]
        session["rol"] = usuario["rol"]

        flash("Bienvenido al sistema", "success")

        # 🔥 REDIRECCIÓN CORRECTA
        return redirect(url_for("lista_reportes"))

    return render_template("login.html")


# =========================
# LISTA DE REPORTES
# =========================
@app.route("/reportes")
def lista_reportes():

    if "id_usuario" not in session:
        return redirect(url_for("login"))

    # =================== FILTROS GET ===================
    buscar = request.args.get("buscar", "").strip()
    estatus = request.args.get("estatus", "").strip()
    fecha_inicio = request.args.get("fecha_inicio")
    fecha_fin = request.args.get("fecha_fin")

    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    sql = """
        SELECT
            id,
            fecha_hora,
            planta_area,
            novedad,
            responsable_problema,
            plazo_problema,
            status_problema,
            apoyo_requerido
        FROM reportes
        WHERE 1=1
    """
    params = []

    # 🔍 BUSCAR TEXTO
    if buscar:
        sql += """
            AND (
                novedad ILIKE %s OR
                planta_area ILIKE %s OR
                responsable_problema ILIKE %s
            )
        """
        like = f"%{buscar}%"
        params.extend([like, like, like])

    # 🏷️ ESTATUS
    if estatus:
        sql += " AND status_problema ILIKE %s"
        params.append(f"%{estatus}%")

    # 📅 FECHAS
    if fecha_inicio:
        sql += " AND fecha_hora::date >= %s"
        params.append(fecha_inicio)

    if fecha_fin:
        sql += " AND fecha_hora::date <= %s"
        params.append(fecha_fin)

    sql += " ORDER BY fecha_hora DESC"

    cur.execute(sql, params)
    reportes = cur.fetchall()

    cur.close()
    conn.close()

    # =================== VISTA SEGÚN ROL ===================
    if session.get("rol") == "admin":
        return render_template(
            "reportes/lista_reportes_admin.html",
            reportes=reportes
        )
    else:
        return render_template(
            "reportes/lista_reportes.html",
            reportes=reportes
        )

# =========================
# CREAR REPORTE
# =========================
@app.route("/reportes/nuevo", methods=["GET", "POST"])
def crear_reporte_usuario():
    if "id_usuario" not in session:
        return redirect(url_for("login"))

    if request.method == "POST":
        conn = get_db_connection()
        cur = conn.cursor()

        # 🔧 CAMBIO: usar SOLO columnas reales de la BD
        cur.execute("""
            INSERT INTO reportes (
                fecha_hora,
                planta_area,

                novedad,
                observaciones,
                acciones_novedad,

                problema,
                causa,
                acciones_problema,
                responsable_problema,
                plazo_problema,
                status_problema,

                necesidad,
                impacto_esperado,
                apoyo_requerido,
                responsable_necesidad,
                plazo_necesidad,
                status_necesidad,

                usuario_id
            ) VALUES (
                %s,%s,
                %s,%s,%s,
                %s,%s,%s,%s,%s,%s,
                %s,%s,%s,%s,%s,%s,
                %s
            )
        """, (
            datetime.now(),
            request.form.get("planta_area"),

            ia_generativa(request.form.get("novedad_dia")),
            ia_generativa(request.form.get("novedad_observaciones")),
            ia_generativa(request.form.get("novedad_acciones")),

            ia_generativa(request.form.get("problema_descripcion")),
            ia_generativa(request.form.get("problema_causa")),
            ia_generativa(request.form.get("problema_acciones")),
            request.form.get("problema_responsable"),
            request.form.get("problema_plazo") or None,
            request.form.get("problema_status"),

            ia_generativa(request.form.get("necesidad_descripcion")),
            ia_generativa(request.form.get("necesidad_impacto")),
            ia_generativa(request.form.get("necesidad_apoyo")),
            request.form.get("necesidad_responsable"),
            request.form.get("necesidad_plazo") or None,
            request.form.get("necesidad_status"),

            session["id_usuario"]
        ))

        conn.commit()
        cur.close()
        conn.close()

        flash("Reporte enviado correctamente.", "success")
        return redirect(url_for("lista_reportes"))

    return render_template(
        "reportes/crear_reporte.html",
        fecha_actual=datetime.now()
    )

#_-------------------------------
@app.route("/admin/reportes/guardar", methods=["POST"])
def guardar_reporte_admin():
    if "id_usuario" not in session or session.get("rol") != "admin":
        return redirect(url_for("login"))

    conn = get_db_connection()
    cur = conn.cursor()

    # 🔧 CAMBIO: usar SOLO columnas reales de la BD
    cur.execute("""
        INSERT INTO reportes (
            fecha_hora,
            planta_area,

            novedad,
            observaciones,
            acciones_novedad,

            problema,
            causa,
            acciones_problema,
            responsable_problema,
            plazo_problema,
            status_problema,

            necesidad,
            impacto_esperado,
            apoyo_requerido,
            responsable_necesidad,
            plazo_necesidad,
            status_necesidad,

            usuario_id
        ) VALUES (
            %s,%s,
            %s,%s,%s,
            %s,%s,%s,%s,%s,%s,
            %s,%s,%s,%s,%s,%s,
            %s
        )
    """, (
        datetime.now(),
        request.form.get("planta_area"),

        # 🔥 YA VIENEN CORREGIDOS DESDE LA VISTA PREVIA
        request.form.get("novedad_dia"),
        request.form.get("novedad_observaciones"),
        request.form.get("novedad_acciones"),

        request.form.get("problema_descripcion"),
        request.form.get("problema_causa"),
        request.form.get("problema_acciones"),
        request.form.get("problema_responsable"),
        request.form.get("problema_plazo") or None,
        request.form.get("problema_status"),

        request.form.get("necesidad_descripcion"),
        request.form.get("necesidad_impacto"),
        request.form.get("necesidad_apoyo"),
        request.form.get("necesidad_responsable"),
        request.form.get("necesidad_plazo") or None,
        request.form.get("necesidad_status"),

        session["id_usuario"]
    ))

    conn.commit()
    cur.close()
    conn.close()

    flash("Reporte guardado correctamente.", "success")
    return redirect(url_for("lista_reportes"))

# =========================
# VISTA PREVIA
# =========================
@app.route("/reportes/vista-previa", methods=["POST"])
def vista_previa_reporte():
    if "id_usuario" not in session or session.get("rol") != "admin":
        return redirect(url_for("login"))

    # 🔹 Textos originales (normalizados)
    textos = {
        "novedad_dia": request.form.get("novedad_dia") or "",
        "novedad_observaciones": request.form.get("novedad_observaciones") or "",
        "novedad_acciones": request.form.get("novedad_acciones") or "",
        "problema_descripcion": request.form.get("problema_descripcion") or "",
        "problema_causa": request.form.get("problema_causa") or "",
        "problema_acciones": request.form.get("problema_acciones") or "",
        "necesidad_descripcion": request.form.get("necesidad_descripcion") or "",
        "necesidad_impacto": request.form.get("necesidad_impacto") or "",
        "necesidad_apoyo": request.form.get("necesidad_apoyo") or "",
    }

    # 🔥 Corrección con IA (batch)
    corregidos = ia_generativa_batch(textos) or {}

    # 🔐 Fallback seguro y explícito
    datos_corregidos = {}
    for k, v in textos.items():
        datos_corregidos[k] = corregidos.get(k, v)

    # 📦 Datos finales para el template
    datos = {
        "fecha": datetime.now().strftime("%d/%m/%Y"),
        "hora": datetime.now().strftime("%H:%M"),
        "planta_area": request.form.get("planta_area"),

        **datos_corregidos,

        "problema_responsable": request.form.get("problema_responsable"),
        "problema_plazo": request.form.get("problema_plazo"),
        "problema_status": request.form.get("problema_status"),
        "necesidad_responsable": request.form.get("necesidad_responsable"),
        "necesidad_plazo": request.form.get("necesidad_plazo"),
        "necesidad_status": request.form.get("necesidad_status"),
    }

    return render_template(
        "reportes/vista_previa.html",
        datos=datos,
        modo_admin=True,
        previo=True
    )


# =========================
# CONFIGURACIÓN
# =========================
@app.route("/configuracion")
def configuracion():
    if "id_usuario" not in session:
        return redirect(url_for("login"))

    return render_template("dashboard/configuracion.html")


@app.route("/admin/reportes/<int:id>/pdf")
def descargar_reporte_pdf(id):

    if "id_usuario" not in session or session.get("rol") != "admin":
        return redirect(url_for("login"))

    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    cur.execute("""
        SELECT
            id AS id_reporte,
            fecha_hora,
            planta_area,
            novedad AS novedad_dia,
            observaciones AS novedad_observaciones,
            acciones_novedad AS novedad_acciones,
            problema AS problema_descripcion,
            causa AS problema_causa,
            acciones_problema AS problema_acciones,
            responsable_problema,
            plazo_problema,
            status_problema,
            necesidad AS necesidad_descripcion,
            impacto_esperado AS necesidad_impacto,
            apoyo_requerido AS necesidad_apoyo,
            responsable_necesidad,
            plazo_necesidad,
            status_necesidad
        FROM reportes
        WHERE id = %s
    """, (id,))

    r = cur.fetchone()
    cur.close()
    conn.close()

    if not r:
        flash("Reporte no encontrado", "error")
        return redirect(url_for("lista_reportes"))

    buffer = io.BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=2 * cm,
        leftMargin=2 * cm,
        topMargin=4 * cm,
        bottomMargin=3 * cm
    )

    styles = getSampleStyleSheet()
    elementos = []

    # ===================== DATOS GENERALES =====================
    elementos.append(Paragraph(
        f"<b>Área / Planta:</b> {r['planta_area']}", styles["Normal"]
    ))

    elementos.append(Paragraph(
        f"<b>Fecha:</b> {r['fecha_hora'].strftime('%d/%m/%Y')} &nbsp;&nbsp;"
        f"<b>Hora:</b> {r['fecha_hora'].strftime('%H:%M')}",
        styles["Normal"]
    ))

    elementos.append(Spacer(1, 12))

    # ===================== FUNCIONES AUX =====================
    def encabezado_seccion(texto):
        t = Table([[texto]], colWidths=[16 * cm])
        t.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,-1), colors.HexColor("#1f3c88")),
            ('TEXTCOLOR', (0,0), (-1,-1), colors.white),
            ('FONT', (0,0), (-1,-1), 'Helvetica-Bold'),
            ('PADDING', (0,0), (-1,-1), 8),
        ]))
        elementos.append(t)

    def fila(titulo, valor):
        return [
            Paragraph(f"<b>{titulo}</b>", styles["Normal"]),
            Paragraph(valor or "—", styles["Normal"])
        ]

    def tabla(filas):
        t = Table(filas, colWidths=[5 * cm, 11 * cm])
        t.setStyle(TableStyle([
            ('GRID', (0,0), (-1,-1), 1, colors.black),
            ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ]))
        elementos.append(t)
        elementos.append(Spacer(1, 12))

    # ===================== 1. NOVEDAD =====================
    encabezado_seccion("1. Novedad del día")
    tabla([
        fila("Descripción", r["novedad_dia"]),
        fila("Observaciones", r["novedad_observaciones"]),
        fila("Acciones implementadas", r["novedad_acciones"]),
    ])

    # ===================== 2. PROBLEMA =====================
    encabezado_seccion("2. Problema presentado")
    tabla([
        fila("Descripción", r["problema_descripcion"]),
        fila("Causa", r["problema_causa"]),
        fila("Acciones", r["problema_acciones"]),
        fila("Responsable", r["responsable_problema"]),
        fila("Plazo", r["plazo_problema"]),
        fila("Estatus", r["status_problema"]),
    ])

    # ===================== 3. NECESIDADES =====================
    encabezado_seccion("3. Necesidades")
    tabla([
        fila("Descripción", r["necesidad_descripcion"]),
        fila("Impacto esperado", r["necesidad_impacto"]),
        fila("Apoyo requerido", r["necesidad_apoyo"]),
        fila("Responsable", r["responsable_necesidad"]),
        fila("Plazo", r["plazo_necesidad"]),
        fila("Estatus", r["status_necesidad"]),
    ])

    # ===================== BUILD PDF =====================
    doc.build(
        elementos,
        onFirstPage=encabezado_pie,
        onLaterPages=encabezado_pie
    )

    buffer.seek(0)
    fecha = r["fecha_hora"].strftime("%Y-%m-%d")
    nombre_pdf = f"Reporte_Diario_{r['planta_area']}_{fecha}_ID{id}.pdf"
    return send_file(
    buffer,
    as_attachment=True,
    download_name=nombre_pdf,
    mimetype="application/pdf"
)



def tabla_reporte(r, styles):
    data = [
        [f"Número de reporte: {r['id']}"],
        ["Área:", r["planta_area"]],
        ["Marca temporal: Fecha:", r["fecha_hora"].strftime("%d/%m/%Y"),
         "Hora:", r["fecha_hora"].strftime("%H:%M")],
        ["Novedad del día:", r["novedad_dia"]],
        ["Resumen del reporte:"],
        [r.get("novedad_observaciones", "—")]
    ]

    table = Table(data, colWidths=[5*cm, 5*cm, 3*cm, 3*cm])
    table.setStyle(TableStyle([
        ("SPAN", (0,0), (-1,0)),
        ("SPAN", (0,1), (-1,1)),
        ("SPAN", (0,4), (-1,4)),
        ("SPAN", (0,5), (-1,5)),

        ("BACKGROUND", (0,0), (-1,0), colors.lightblue),
        ("BACKGROUND", (0,4), (-1,4), colors.HexColor("#5b9bd5")),

        ("TEXTCOLOR", (0,4), (-1,4), colors.white),

        ("BOX", (0,0), (-1,-1), 1, colors.black),
        ("INNERGRID", (0,0), (-1,-1), 0.5, colors.black),

        ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
        ("FONTNAME", (0,4), (-1,4), "Helvetica-Bold"),

        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("LEFTPADDING", (0,0), (-1,-1), 6),
        ("RIGHTPADDING", (0,0), (-1,-1), 6),
        ("TOPPADDING", (0,0), (-1,-1), 6),
        ("BOTTOMPADDING", (0,0), (-1,-1), 6),
    ]))

    return table

@app.route("/admin/reportes/pdf/masivo", methods=["POST"])
def descargar_reportes_pdf_masivo():

    if "id_usuario" not in session or session.get("rol") != "admin":
        return redirect(url_for("login"))

    # ===================== DATOS DEL FORM =====================
    ids = request.form.getlist("ids[]")
    modo = request.form.get("modo_exportacion")  # None | "filtrados"
    texto = request.form.get("filtro_buscar", "").strip()
    estatus = request.form.get("filtro_estatus", "").strip()
    fecha_inicio = request.form.get("filtro_fecha_inicio")
    fecha_fin = request.form.get("filtro_fecha_fin")
    nombre_pdf = request.form.get("nombre_pdf") or "Reporte_Multiple.pdf"

    # ===================== SQL BASE =====================
    sql = """
        SELECT
            id AS id_reporte,
            fecha_hora,
            planta_area,
            novedad AS novedad_dia,
            observaciones AS novedad_observaciones,
            acciones_novedad AS novedad_acciones,
            problema AS problema_descripcion,
            causa AS problema_causa,
            acciones_problema AS problema_acciones,
            responsable_problema,
            plazo_problema,
            status_problema,
            necesidad AS necesidad_descripcion,
            impacto_esperado AS necesidad_impacto,
            apoyo_requerido AS necesidad_apoyo,
            responsable_necesidad,
            plazo_necesidad,
            status_necesidad
        FROM reportes
        WHERE 1=1
    """

    params = []

    # ===================== MODO SELECCIONADOS =====================
    if modo != "filtrados":
        if not ids:
            flash("No se seleccionaron reportes", "warning")
            return redirect(url_for("lista_reportes_admin"))
        sql += " AND id = ANY(%s)"
        params.append(ids)

    # ===================== FILTRO TEXTO =====================
    if texto:
        sql += """
            AND (
                novedad ILIKE %s OR
                observaciones ILIKE %s OR
                problema ILIKE %s OR
                necesidad ILIKE %s
            )
        """
        like = f"%{texto}%"
        params.extend([like, like, like, like])

    # ===================== FILTRO ESTATUS =====================
    if estatus:
        sql += " AND status_problema ILIKE %s"
        params.append(f"%{estatus}%")

    # ===================== FILTRO FECHAS =====================
    if fecha_inicio:
        sql += " AND fecha_hora::date >= %s"
        params.append(fecha_inicio)

    if fecha_fin:
        sql += " AND fecha_hora::date <= %s"
        params.append(fecha_fin)

    sql += " ORDER BY fecha_hora"

    # ===================== EJECUTAR =====================
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(sql, params)
    reportes = cur.fetchall()
    cur.close()
    conn.close()

    if not reportes:
        flash("No hay reportes con los filtros seleccionados", "warning")
        return redirect(url_for("lista_reportes_admin"))

    # ===================== GENERAR PDF =====================
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        topMargin=4 * cm,
        bottomMargin=3 * cm,
        leftMargin=2 * cm,
        rightMargin=2 * cm
    )

    styles = getSampleStyleSheet()
    elementos = []

    # ===== UTILIDADES =====
    def color_status(valor):
        if not valor:
            return colors.lightgrey
        v = valor.lower()
        if "critico" in v:
            return colors.HexColor("#f8d7da")
        if "proceso" in v:
            return colors.HexColor("#fff3cd")
        if "resuelto" in v or "cerrado" in v:
            return colors.HexColor("#d4edda")
        return colors.lightgrey

    def encabezado_seccion(texto):
        t = Table([[texto]], colWidths=[16 * cm])
        t.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,-1), colors.HexColor("#1f3c88")),
            ('TEXTCOLOR', (0,0), (-1,-1), colors.white),
            ('FONT', (0,0), (-1,-1), 'Helvetica-Bold'),
            ('PADDING', (0,0), (-1,-1), 8),
        ]))
        elementos.append(t)

    def fila(titulo, valor):
        return [
            Paragraph(f"<b>{titulo}</b>", styles["Normal"]),
            Paragraph(valor or "—", styles["Normal"])
        ]

    def tabla(filas, status_color=None):
        t = Table(filas, colWidths=[5 * cm, 11 * cm])
        estilo = [
            ('GRID', (0,0), (-1,-1), 1, colors.black),
            ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ]
        if status_color:
            estilo.append(('BACKGROUND', (1, -1), (1, -1), status_color))
        t.setStyle(TableStyle(estilo))
        elementos.append(t)
        elementos.append(Spacer(1, 14))

    # ===== CONSTRUIR PDF =====
    for i, r in enumerate(reportes):

        elementos.append(Paragraph(
            f"<b>Área / Planta:</b> {r['planta_area']}", styles["Normal"]
        ))
        elementos.append(Paragraph(
            f"<b>Fecha:</b> {r['fecha_hora'].strftime('%d/%m/%Y')} &nbsp;&nbsp;"
            f"<b>Hora:</b> {r['fecha_hora'].strftime('%H:%M')}",
            styles["Normal"]
        ))
        elementos.append(Spacer(1, 12))

        encabezado_seccion("1. Novedad del día")
        tabla([
            fila("Descripción", r["novedad_dia"]),
            fila("Observaciones", r["novedad_observaciones"]),
            fila("Acciones implementadas", r["novedad_acciones"]),
        ])

        encabezado_seccion("2. Problema presentado")
        tabla([
            fila("Descripción", r["problema_descripcion"]),
            fila("Causa", r["problema_causa"]),
            fila("Acciones", r["problema_acciones"]),
            fila("Responsable", r["responsable_problema"]),
            fila("Plazo", r["plazo_problema"]),
            ["<b>Estatus</b>", r["status_problema"] or "—"],
        ], color_status(r["status_problema"]))

        encabezado_seccion("3. Necesidades")
        tabla([
            fila("Descripción", r["necesidad_descripcion"]),
            fila("Impacto esperado", r["necesidad_impacto"]),
            fila("Apoyo requerido", r["necesidad_apoyo"]),
            fila("Responsable", r["responsable_necesidad"]),
            fila("Plazo", r["plazo_necesidad"]),
            ["<b>Estatus</b>", r["status_necesidad"] or "—"],
        ], color_status(r["status_necesidad"]))

        if i < len(reportes) - 1:
            elementos.append(PageBreak())

    doc.build(
        elementos,
        onFirstPage=encabezado_pie,
        onLaterPages=encabezado_pie
    )

    buffer.seek(0)

    return send_file(
        buffer,
        as_attachment=True,
        download_name=nombre_pdf,
        mimetype="application/pdf"
    )

#====================
@app.route("/admin/reportes/exportar-pdf", methods=["POST"])
def exportar_pdf():
    if "id_usuario" not in session or session.get("rol") != "admin":
        return redirect(url_for("login"))

    # 🔧 CAMBIO 1: leer checkboxes
    ids = request.form.getlist("reportes_ids")

    fecha_inicio = request.form.get("fecha_inicio")
    fecha_fin = request.form.get("fecha_fin")
    area = request.form.get("planta_area")

    filtros = []
    valores = []

    # 🔧 CAMBIO 2: si hay IDs seleccionados, tienen prioridad
    if ids:
        filtros.append("id = ANY(%s)")
        valores.append(ids)
    else:
        if fecha_inicio:
            filtros.append("fecha_hora >= %s")
            valores.append(fecha_inicio)

        if fecha_fin:
            filtros.append("fecha_hora <= %s")
            valores.append(fecha_fin + " 23:59:59")

        if area:
            filtros.append("planta_area ILIKE %s")
            valores.append(f"%{area}%")

    where = " AND ".join(filtros)
    if where:
        where = "WHERE " + where

    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    # 🔧 CAMBIO 3: alias para no romper el PDF
    cur.execute(f"""
        SELECT
            id AS id_reporte,
            fecha_hora,
            planta_area,
            novedad AS novedad_dia,
            observaciones AS novedad_observaciones,
            acciones_novedad,
            problema,
            causa,
            acciones_problema,
            responsable_problema,
            plazo_problema,
            status_problema,
            necesidad,
            impacto_esperado,
            apoyo_requerido
        FROM reportes
        {where}
        ORDER BY fecha_hora
    """, valores)

    reportes = cur.fetchall()
    cur.close()
    conn.close()

    if not reportes:
        flash("No hay reportes para exportar.", "warning")
        return redirect(url_for("lista_reportes"))

    buffer = io.BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=2*cm,
        leftMargin=2*cm,
        topMargin=4*cm,
        bottomMargin=2.5*cm
    )

    styles = getSampleStyleSheet()
    elementos = []

    # PERIODO
    elementos.append(Paragraph(
        f"<b>PERIODO DE INICIO:</b> {fecha_inicio or '—'}<br/>"
        f"<b>PERIODO FINAL:</b> {fecha_fin or '—'}",
        styles["Normal"]
    ))
    elementos.append(Spacer(1, 12))

    for r in reportes:
        bg_color = color_por_estatus(r["status_problema"])

        tabla = Table([
            [f"Número de reporte: {r['id_reporte']}", ""],
            ["Área:", r["planta_area"]],
            ["Marca temporal:", r["fecha_hora"].strftime("%d/%m/%Y %H:%M")],
            ["Novedad del día:", r["novedad_dia"]],
            ["Resumen del reporte:", r["novedad_observaciones"]],
        ], colWidths=[6*cm, 9*cm])

        tabla.setStyle(TableStyle([
            ("GRID", (0,0), (-1,-1), 0.5, colors.grey),
            ("BACKGROUND", (0,0), (-1,0), colors.lightblue),
            ("BACKGROUND", (0,1), (-1,-1), bg_color),
            ("FONT", (0,0), (0,-1), "Helvetica-Bold"),
            ("VALIGN", (0,0), (-1,-1), "TOP"),
        ]))

        elementos.append(tabla)
        elementos.append(Spacer(1, 18))

    doc.build(
        elementos,
        onFirstPage=encabezado_y_pie,
        onLaterPages=encabezado_y_pie
    )

    buffer.seek(0)

    return send_file(
        buffer,
        as_attachment=True,
        download_name="reportes_oleopalma.pdf",
        mimetype="application/pdf"
    )

    
def color_por_estatus(estatus):
    """
    Devuelve un color ReportLab según el estatus del reporte.
    """

    if not estatus:
        return colors.whitesmoke

    estatus = estatus.strip().lower()

    if "finalizado" in estatus:
        return colors.lightgreen

    if "proceso" in estatus:
        return colors.lightgoldenrodyellow

    if "no" in estatus or "pendiente" in estatus:
        return colors.salmon

    # Estatus desconocido
    return colors.whitesmoke

#====================
@app.route("/admin/reportes/<int:id>")
def ver_reporte_admin(id):
    if "id_usuario" not in session or session.get("rol") != "admin":
        return redirect(url_for("login"))

    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    cur.execute("SELECT * FROM reportes WHERE id = %s", (id,))
    reporte = cur.fetchone()

    cur.close()
    conn.close()

    if not reporte:
        flash("Reporte no encontrado", "error")
        return redirect(url_for("lista_reportes_admin"))

    return render_template(
        "reportes/ver_reporte_admin.html",
        r=reporte
    )
#========================
def encabezado_pie(canvas, doc):
    canvas.saveState()

    # Logo
    logo_path = "static/img/logo_oleopalma.png"
    canvas.drawImage(
        logo_path,
        2 * cm,
        27 * cm,
        width=3 * cm,
        height=3 * cm,
        preserveAspectRatio=True
    )

    # Título
    canvas.setFont("Helvetica-Bold", 14)
    canvas.drawCentredString(10.5 * cm, 28 * cm, "REPORTE DIARIO OPERATIVO")

    # Línea
    canvas.setStrokeColor(colors.HexColor("#1f3c88"))
    canvas.setLineWidth(1)
    canvas.line(2 * cm, 26.8 * cm, 19 * cm, 26.8 * cm)

    # Pie
    canvas.setFont("Helvetica", 9)
    canvas.drawRightString(19 * cm, 1.5 * cm, f"Página {doc.page}")

    canvas.restoreState()

#============================
def color_status(valor):
    if not valor:
        return colors.lightgrey

    v = valor.lower()
    if "critico" in v:
        return colors.HexColor("#f8d7da")
    if "proceso" in v:
        return colors.HexColor("#fff3cd")
    if "resuelto" in v or "cerrado" in v:
        return colors.HexColor("#d4edda")

    return colors.lightgrey
#=================USUARIOS===================
@app.route("/usuarios")
def lista_usuarios():
    if "id_usuario" not in session or session.get("rol") != "admin":
        return redirect(url_for("login"))

    buscar = request.args.get("buscar", "").strip()
    rol = request.args.get("rol", "")
    estado = request.args.get("estado", "")
    fecha_inicio = request.args.get("fecha_inicio")
    fecha_fin = request.args.get("fecha_fin")

    filtros = []
    valores = []

    if buscar:
        filtros.append("""
            (u.correo ILIKE %s OR
             u.nombre ILIKE %s OR
             u.appaterno ILIKE %s OR
             u.apmaterno ILIKE %s OR
             u.rfc ILIKE %s)
        """)
        valores.extend([f"%{buscar}%"] * 5)

    if rol:
        filtros.append("u.rol = %s")
        valores.append(rol)

    if estado == "activo":
        filtros.append("u.activo = TRUE")
    elif estado == "inactivo":
        filtros.append("u.activo = FALSE")

    if fecha_inicio:
        filtros.append("u.fecha_ingreso >= %s")
        valores.append(fecha_inicio)

    if fecha_fin:
        filtros.append("u.fecha_ingreso <= %s")
        valores.append(fecha_fin)

    where = "WHERE " + " AND ".join(filtros) if filtros else ""

    query = f"""
        SELECT
            u.id_usuario,
            u.correo,
            u.nombre,
            u.appaterno,
            u.apmaterno,
            u.rfc,
            u.rol,
            u.activo,
            u.fecha_ingreso,
            u.fecha_creacion,
            u.fecha_modificacion,
            creador.correo AS creado_por,
            modificador.correo AS modificado_por
        FROM usuarios u
        LEFT JOIN usuarios creador
            ON u.creado_por = creador.id_usuario
        LEFT JOIN usuarios modificador
            ON u.modificado_por = modificador.id_usuario
        {where}
        ORDER BY u.fecha_creacion DESC
    """

    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(query, valores)
    usuarios = cur.fetchall()
    cur.close()
    conn.close()

    return render_template(
        "usuarios/lista_usuarios.html",
        usuarios=usuarios,
        filtros=request.args
    )

#==============CREAR USUARIOS==========
@app.route("/usuarios/nuevo", methods=["GET", "POST"])
def crear_usuario():
    if "id_usuario" not in session or session.get("rol") != "admin":
        return redirect(url_for("login"))

    if request.method == "POST":
        correo = request.form.get("correo", "").strip().lower()
        password = request.form.get("password", "")
        nombre = request.form.get("nombre", "").strip()
        appaterno = request.form.get("appaterno", "").strip()
        apmaterno = request.form.get("apmaterno", "").strip()
        rfc = request.form.get("rfc", "").strip().upper()
        fecha_ingreso = request.form.get("fecha_ingreso")
        rol = request.form.get("rol")

        # VALIDACIÓN BÁSICA
        if not all([correo, password, nombre, appaterno, apmaterno, rfc, fecha_ingreso, rol]):
            flash("Todos los campos son obligatorios", "error")
            return redirect(url_for("crear_usuario"))

        # Validaciones extra
        if "@" not in correo:
            flash("Correo electrónico inválido", "error")
            return redirect(url_for("crear_usuario"))

        if not re.fullmatch(r"[A-Z0-9]{13}", rfc):
            flash("El RFC debe tener 13 caracteres alfanuméricos", "error")
            return redirect(url_for("crear_usuario"))

        if not re.search(r"[A-Z]", password) or \
           not re.search(r"[a-z]", password) or \
           not re.search(r"[0-9]", password) or \
           not re.search(r"[@$!%*?&]", password) or \
           len(password) < 8:
            flash(
                "La contraseña debe tener mínimo 8 caracteres, mayúscula, minúscula, número y símbolo",
                "error"
            )
            return redirect(url_for("crear_usuario"))

        password_hash = generate_password_hash(password)

        conn = get_db_connection()
        cur = conn.cursor()

        try:
            cur.execute("""
                INSERT INTO usuarios (
                    correo, password, nombre, appaterno, apmaterno, rfc,
                    fecha_ingreso, rol, activo,
                    fecha_creacion, creado_por
                )
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,TRUE,NOW(),%s)
            """, (
                correo,
                password_hash,
                nombre,
                appaterno,
                apmaterno,
                rfc,
                fecha_ingreso,
                rol,
                session["id_usuario"]
            ))

            conn.commit()
            flash("Usuario creado correctamente", "success")

        except errors.UniqueViolation as e:
            conn.rollback()

            if "correo" in str(e):
                flash("El correo ya está registrado", "error")
            elif "rfc" in str(e):
                flash("El RFC ya está registrado", "error")
            else:
                flash("Datos duplicados", "error")

        finally:
            cur.close()
            conn.close()

        return redirect(url_for("lista_usuarios"))

    return render_template("usuarios/crear_usuario.html")

#==================EDITAR USUARIOS=============
@app.route("/usuarios/editar/<int:id>", methods=["GET", "POST"])
def editar_usuario(id):
    if "id_usuario" not in session or session.get("rol") != "admin":
        return redirect(url_for("login"))

    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    # ===== OBTENER USUARIO =====
    cur.execute("""
    UPDATE usuarios SET
        correo=%s,
        nombre=%s,
        appaterno=%s,
        apmaterno=%s,
        rfc=%s,
        rol=%s,
        fecha_modificacion = NOW(),
        modificado_por = %s
    WHERE id_usuario = %s
""", (
    correo,
    nombre,
    appaterno,
    apmaterno,
    rfc,
    rol,
    session["id_usuario"],   # ← QUIÉN MODIFICÓ
    id_usuario
))

    if not usuario:
        cur.close()
        conn.close()
        flash("Usuario no encontrado", "error")
        return redirect(url_for("lista_usuarios"))

    # ===== ACTUALIZAR =====
    if request.method == "POST":
        correo = request.form.get("correo")
        nombre = request.form.get("nombre")
        appaterno = request.form.get("appaterno")
        apmaterno = request.form.get("apmaterno")
        rfc = request.form.get("rfc")
        fecha_ingreso = request.form.get("fecha_ingreso")
        rol = request.form.get("rol")
        password = request.form.get("password")

        if not all([correo, nombre, appaterno, apmaterno, rfc, fecha_ingreso, rol]):
            flash("Todos los campos son obligatorios", "error")
            return redirect(url_for("editar_usuario", id=id))

        # 🔐 Password opcional
        if password:
            password_hash = generate_password_hash(password)
            cur.execute("""
                UPDATE usuarios SET
                    correo=%s,
                    password=%s,
                    nombre=%s,
                    appaterno=%s,
                    apmaterno=%s,
                    rfc=%s,
                    fecha_ingreso=%s,
                    rol=%s,
                    modificado_por=%s,
                    fecha_modificacion=NOW()
                WHERE id_usuario=%s
            """, (
                correo, password_hash, nombre, appaterno, apmaterno,
                rfc, fecha_ingreso, rol,
                session["id_usuario"], id
            ))
        else:
            cur.execute("""
                UPDATE usuarios SET
                    correo=%s,
                    nombre=%s,
                    appaterno=%s,
                    apmaterno=%s,
                    rfc=%s,
                    fecha_ingreso=%s,
                    rol=%s,
                    modificado_por=%s,
                    fecha_modificacion=NOW()
                WHERE id_usuario=%s
            """, (
                correo, nombre, appaterno, apmaterno,
                rfc, fecha_ingreso, rol,
                session["id_usuario"], id
            ))

        conn.commit()
        cur.close()
        conn.close()

        flash("Usuario actualizado correctamente", "success")
        return redirect(url_for("lista_usuarios"))

    cur.close()
    conn.close()

    return render_template(
        "usuarios/editar_usuario.html",
        usuario=usuario
    )


#====================DESACTIVAR USUARIOS==================
@app.route("/usuarios/eliminar/<int:id>", methods=["POST"])
def eliminar_usuario(id):
    if "id_usuario" not in session or session.get("rol") != "admin":
        return redirect(url_for("login"))

    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
        UPDATE usuarios
        SET activo = FALSE
        WHERE id_usuario = %s
    """, (id,))

    conn.commit()
    cur.close()
    conn.close()

    flash("Usuario desactivado", "success")
    return redirect(url_for("lista_usuarios"))

#============ACTIVAR/DESACTIVAR=========
@app.route("/usuarios/<int:id>/toggle")
def toggle_usuario(id):
    if "id_usuario" not in session or session.get("rol") != "admin":
        return redirect(url_for("login"))

    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
        UPDATE usuarios
        SET activo = NOT activo
        WHERE id_usuario = %s
    """, (id,))

    conn.commit()
    cur.close()
    conn.close()

    flash("Estado del usuario actualizado", "success")
    return redirect(url_for("lista_usuarios"))
#=================BITACORA 
@app.route("/usuarios/auditoria")
def auditoria_usuarios():
    if "id_usuario" not in session or session.get("rol") != "admin":
        return redirect(url_for("login"))

    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    cur.execute("""
        SELECT
            u.id_usuario,
            u.correo,
            u.nombre,
            u.appaterno,
            u.apmaterno,
            u.rol,
            u.activo,
            u.fecha_creacion,
            u.fecha_modificacion,
            creador.correo AS creado_por,
            modificador.correo AS modificado_por
        FROM usuarios u
        LEFT JOIN usuarios creador
            ON u.creado_por = creador.id_usuario
        LEFT JOIN usuarios modificador
            ON u.modificado_por = modificador.id_usuario
        ORDER BY u.fecha_creacion DESC
    """)

    usuarios = cur.fetchall()
    cur.close()
    conn.close()

    return render_template(
        "usuarios/auditoria_usuarios.html",
        usuarios=usuarios
    )
#===========================
@app.route("/usuario/dashboard")
def dashboard_usuario():
    if "id_usuario" not in session or session["rol"] != "usuario":
        return redirect(url_for("login"))

    return render_template("usuario/dashboard_usuario.html")
#===========================
@app.route("/usuario/reportes/nuevo", methods=["GET", "POST"])
def nuevo_reporte_usuario():
    if "id_usuario" not in session or session["rol"] != "usuario":
        return redirect(url_for("login"))

    if request.method == "POST":
        contenido = request.form["contenido"]

        # 👉 aquí entra la IA
        texto_corregido = corregir_texto_ia(contenido)

        conn = get_db_connection()
        cur = conn.cursor()

        cur.execute("""
            INSERT INTO reportes (
                id_usuario,
                contenido_original,
                contenido_corregido,
                fecha_creacion
            ) VALUES (%s, %s, %s, NOW())
        """, (
            session["id_usuario"],
            contenido,
            texto_corregido
        ))

        conn.commit()
        cur.close()
        conn.close()

        flash("Reporte enviado correctamente", "success")
        return redirect(url_for("lista_reportes_usuario"))

    return render_template("usuario/nuevo_reporte.html")
#===================================
def corregir_texto_ia(texto):
    if not texto:
        return ""

    texto = texto.strip()

    # Correcciones básicas
    texto = texto[0].upper() + texto[1:] if len(texto) > 1 else texto

    return texto

#==============================
@app.route("/usuario/reportes")
def lista_reportes_usuario():
    if "id_usuario" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    cur.execute("""
        SELECT
            id_reporte,
            fecha_creacion,
            area,
            resultado
        FROM reportes
        WHERE id_usuario = %s
        ORDER BY fecha_creacion DESC
    """, (session["id_usuario"],))

    reportes = cur.fetchall()
    cur.close()
    conn.close()

    return render_template(
        "usuario/lista_reportes.html",
        reportes=reportes
    )

#===============================
@app.route("/usuario/perfil", methods=["GET", "POST"])
def perfil_usuario():
    if "id_usuario" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    # ===== GUARDAR CAMBIOS =====
    if request.method == "POST":
        nombre = request.form.get("nombre")
        appaterno = request.form.get("appaterno")
        apmaterno = request.form.get("apmaterno")

        try:
            cur.execute("""
                UPDATE usuarios
                SET nombre = %s,
                    appaterno = %s,
                    apmaterno = %s,
                    fecha_modificacion = NOW(),
                    modificado_por = %s
                WHERE id_usuario = %s
            """, (
                nombre,
                appaterno,
                apmaterno,
                session["id_usuario"],
                session["id_usuario"]
            ))
            conn.commit()
            flash("Perfil actualizado correctamente", "success")

        except Exception:
            conn.rollback()
            flash("Error al actualizar el perfil", "danger")

    # ===== CARGAR DATOS =====
    cur.execute("""
        SELECT
            nombre,
            appaterno,
            apmaterno,
            correo,
            fecha_ingreso
        FROM usuarios
        WHERE id_usuario = %s
    """, (session["id_usuario"],))

    usuario = cur.fetchone()
    cur.close()
    conn.close()

    return render_template(
        "usuario/perfil.html",
        usuario=usuario
    )

#===========================
@app.route("/usuario/reportes/guardar", methods=["POST"])
def guardar_reporte_usuario():
    if "id_usuario" not in session or session["rol"] != "usuario":
        return redirect(url_for("login"))

    # ===== 1. Recibir datos =====
    datos = {
        "area": request.form.get("area", ""),
        "ubicacion": request.form.get("ubicacion", ""),
        "actividad": request.form.get("actividad", ""),
        "acciones": request.form.get("acciones", ""),
        "equipo": request.form.get("equipo", ""),
        "personal": request.form.get("personal", ""),
        "materiales": request.form.get("materiales", ""),
        "condiciones": request.form.get("condiciones", ""),
        "tiempo": request.form.get("tiempo", ""),
        "riesgos": request.form.get("riesgos", ""),
        "seguridad": request.form.get("seguridad", ""),
        "incidencias": request.form.get("incidencias", ""),
        "correctivas": request.form.get("correctivas", ""),
        "resultado": request.form.get("resultado", ""),
        "observaciones": request.form.get("observaciones", ""),
    }

    # ===== 2. Corrección IA =====
    datos_corregidos = {}
    for campo, texto in datos.items():
        datos_corregidos[campo] = corregir_texto_ia(texto)

    # ===== 3. Guardar en BD =====
    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
        INSERT INTO reportes (
            id_usuario,
            area,
            ubicacion,
            actividad,
            acciones,
            equipo,
            personal,
            materiales,
            condiciones,
            tiempo,
            riesgos,
            seguridad,
            incidencias,
            correctivas,
            resultado,
            observaciones,
            fecha_creacion
        ) VALUES (
            %s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,NOW()
        )
    """, (
        session["id_usuario"],
        datos_corregidos["area"],
        datos_corregidos["ubicacion"],
        datos_corregidos["actividad"],
        datos_corregidos["acciones"],
        datos_corregidos["equipo"],
        datos_corregidos["personal"],
        datos_corregidos["materiales"],
        datos_corregidos["condiciones"],
        datos_corregidos["tiempo"],
        datos_corregidos["riesgos"],
        datos_corregidos["seguridad"],
        datos_corregidos["incidencias"],
        datos_corregidos["correctivas"],
        datos_corregidos["resultado"],
        datos_corregidos["observaciones"],
    ))

    conn.commit()
    cur.close()
    conn.close()

    flash("Reporte enviado correctamente", "success")
    return redirect(url_for("lista_reportes_usuario"))


# =========================
# LOGOUT
# =========================
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

# =========================
# RUN
# =========================
if __name__ == "__main__":
    app.run(debug=True)
