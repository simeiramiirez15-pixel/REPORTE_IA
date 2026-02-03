document.getElementById("buscar").addEventListener("keyup", filtrar);
document.getElementById("estatus").addEventListener("change", filtrar);

function filtrar() {
    const texto = document.getElementById("buscar").value.toLowerCase();
    const estatus = document.getElementById("estatus").value.toLowerCase();
    const filas = document.querySelectorAll("#tablaReportes tbody tr");

    filas.forEach(fila => {
        const contenido = fila.innerText.toLowerCase();
        const estadoFila = fila.dataset.estatus?.toLowerCase() || "";

        const coincideTexto = contenido.includes(texto);
        const coincideEstatus = !estatus || estadoFila === estatus;

        fila.style.display = (coincideTexto && coincideEstatus)
            ? ""
            : "none";
    });
}
// ===============================
// CHECKBOX SELECCIONAR TODOS
// ===============================
const checkTodos = document.getElementById("checkTodos");
const checks = document.querySelectorAll(".check-reporte");

checkTodos?.addEventListener("change", () => {
    checks.forEach(c => c.checked = checkTodos.checked);
});

// ===============================
// EXPORTAR SELECCIONADOS
// ===============================
document.getElementById("btnExportar")?.addEventListener("click", () => {

    const seleccionados = Array.from(
        document.querySelectorAll(".check-reporte:checked")
    ).map(c => c.value);

    if (seleccionados.length === 0) {
        alert("Selecciona al menos un reporte.");
        return;
    }

    // 🔥 Enviamos IDs por POST
    const form = document.createElement("form");
    form.method = "POST";
    form.action = "/admin/reportes/exportar-pdf";

    seleccionados.forEach(id => {
        const input = document.createElement("input");
        input.type = "hidden";
        input.name = "ids";
        input.value = id;
        form.appendChild(input);
    });

    document.body.appendChild(form);
    form.submit();
});
