document.addEventListener("DOMContentLoaded", () => {

    const sugerencias = {
        actividad: "Se realizaron actividades operativas relacionadas con ",
        acciones: "Las acciones ejecutadas durante la jornada incluyeron ",
        incidencias: "Durante la jornada se presentó la siguiente incidencia: "
    };

    document.querySelectorAll("textarea[data-sugerencia]").forEach(campo => {
        campo.addEventListener("focus", () => {
            if (campo.value.trim() === "") {
                const tipo = campo.dataset.sugerencia;
                campo.value = sugerencias[tipo] || "";
            }
        });
    });

});
