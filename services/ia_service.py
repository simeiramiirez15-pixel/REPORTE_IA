import language_tool_python
from openai import OpenAI  # o el cliente que uses

tool = language_tool_python.LanguageTool('es')
client = OpenAI(api_key="TU_API_KEY")

def corregir_con_languagetool(texto):
    matches = tool.check(texto)
    return language_tool_python.utils.correct(texto, matches)


def reescribir_con_ia(texto, campo):
    prompt = f"""
Eres un asistente especializado en redacción de reportes operativos industriales.

Reescribe el siguiente texto correspondiente al campo: "{campo}"

Reglas:
- Usa lenguaje profesional y claro
- Mantén el significado original
- No agregues información nueva
- No inventes datos
- No uses listas
- Redacta en tercera persona

Texto original:
\"\"\"{texto}\"\"\"
"""

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3
    )

    return response.choices[0].message.content.strip()


def pipeline_ia(texto, campo):
    texto_corregido = corregir_con_languagetool(texto)
    texto_final = reescribir_con_ia(texto_corregido, campo)
    return texto_final
