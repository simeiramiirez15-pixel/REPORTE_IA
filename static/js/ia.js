let textareaActual = null;

function sugerir(id) {
    const textarea = document.getElementById(id);
    const texto = textarea.value.trim();

    fetch("/api/ia-generativa", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ texto })
    })
    .then(r => r.json())
    .then(data => {
        textarea.value = data.corregido;
        textarea.style.border = "2px solid #2e7d32";
    })
    .catch(() => alert("Error al usar la IA"));
}

function corregirCampo(idTextarea, nombreCampo) {
    const textarea = document.getElementById(idTextarea);
    const texto = textarea.value;

    if (!texto.trim()) {
        alert("No hay texto para corregir");
        return;
    }

    fetch("/ia/corregir_campo", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
            texto: texto,
            campo: nombreCampo
        })
    })
    .then(res => res.json())
    .then(data => {
        mostrarPreview(textarea, data.resultado);
    });
}

function mostrarPreview(textarea, textoCorregido) {
    if (confirm("¿Deseas reemplazar el texto con la versión corregida?")) {
        textarea.value = textoCorregido;
    }
}
