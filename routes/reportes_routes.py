from flask import Blueprint, render_template, request, redirect, url_for, session, jsonify
from services.reportes_service import crear_reporte, obtener_reportes
from services.ia_service import pipeline_ia

# ✅ AQUÍ SE DEFINE EL BLUEPRINT
reportes_bp = Blueprint("reportes", __name__)

# ================= LISTA DE REPORTES =================
@reportes_bp.route("/reportes")
def lista_reportes():
    if "usuario_id" not in session:
        return redirect(url_for("auth.login"))

    filtros = {
        "fecha": request.args.get("fecha"),
        "mes": request.args.get("mes"),
        "anio": request.args.get("anio"),
        "texto": request.args.get("texto")
    }

    reportes = obtener_reportes(filtros)
    return render_template("reportes/lista_reportes.html", reportes=reportes)


# ================= NUEVO REPORTE =================
@reportes_bp.route("/reportes/nuevo")
def nuevo_reporte():
    if "usuario_id" not in session:
        return redirect(url_for("auth.login"))

    return render_template("reportes/nuevo_reporte.html")


# ================= GUARDAR REPORTE =================
@reportes_bp.route("/reportes/guardar", methods=["POST"])
def guardar_reporte():
    data = dict(request.form)
    data["usuario_id"] = session.get("usuario_id")

    crear_reporte(data)
    return redirect(url_for("reportes.lista_reportes"))


# ================= IA POR CAMPO =================
@reportes_bp.route("/ia/corregir_campo", methods=["POST"])
def corregir_campo():
    if "usuario_id" not in session:
        return jsonify({"error": "No autorizado"}), 401

    data = request.get_json()
    texto = data.get("texto", "").strip()
    campo = data.get("campo", "Texto")

    if not texto:
        return jsonify({"resultado": ""})

    resultado = pipeline_ia(texto, campo)
    return jsonify({"resultado": resultado})
