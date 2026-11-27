import json
from collections import Counter
from dotenv import load_dotenv
from google.genai import types

load_dotenv()

#Paso 1: Construcción del dataset de cláusulas etiquetadas
#(texto de la cláusula, salida esperada con el esquema del auditor)
#Es la base para evaluar el clasificador o, a futuro, un ajuste PEFT (ver docs/decision_tuning_vs_rag.md)
ejemplos_raw = [
    ("El Proveedor garantiza una disponibilidad mensual de 99,5%. Por cada hora adicional de indisponibilidad se aplicará una multa de 2 UF.",
     {"tipo_clausula": "SLA", "categoria_riesgo": "Financiero/SLA"}),
    ("El tiempo máximo de respuesta ante incidentes críticos será de 4 horas, con una multa de 1 UF por cada hora de retraso.",
     {"tipo_clausula": "SLA", "categoria_riesgo": "Financiero/SLA"}),
    ("La mesa de ayuda deberá resolver el 95% de los requerimientos dentro de 48 horas hábiles.",
     {"tipo_clausula": "SLA", "categoria_riesgo": "Financiero/SLA"}),
    ("Las facturas se pagarán dentro de 30 días corridos desde su recepción.",
     {"tipo_clausula": "Financiera", "categoria_riesgo": "Financiero/SLA"}),
    ("El retraso en la entrega dará lugar a una multa de 0,5 UF por día, hasta un máximo de 30 UF.",
     {"tipo_clausula": "Financiera", "categoria_riesgo": "Financiero/SLA"}),
    ("Cualquier controversia será resuelta por arbitraje ante el CAM Santiago.",
     {"tipo_clausula": "Legal", "categoria_riesgo": "Legal/Normativo"}),
    ("Las partes se obligan a mantener confidencialidad sobre la información intercambiada durante 5 años.",
     {"tipo_clausula": "Legal", "categoria_riesgo": "Legal/Normativo"}),
    ("El Proveedor deberá cumplir la Ley 19.628 sobre protección de datos personales.",
     {"tipo_clausula": "Normativa", "categoria_riesgo": "Legal/Normativo"}),
]

CLAVES_ESPERADAS = ("tipo_clausula", "categoria_riesgo")

#Lista de TuningExample usando la cláusula como input y el JSON esperado como output
examples = [
    types.TuningExample(text_input=texto, output=json.dumps(salida, ensure_ascii=False))
    for texto,salida in ejemplos_raw
]

def validar_dataset(examples, claves_esperadas=CLAVES_ESPERADAS):
    problemas = []
    vistos = set()
    for i, ej in enumerate(examples):
        if not ej.text_input or not ej.text_input.strip():
            problemas.append(f"ejemplo {i}: text_input vacio")
        if not ej.output or not ej.output.strip():
            problemas.append(f"ejemplo {i}: output vacio")
            continue
        if ej.text_input in vistos:
            problemas.append(f"ejemplo {i}: text_input duplicado")
        vistos.add(ej.text_input)
        try:
            salida = json.loads(ej.output)
        except json.JSONDecodeError:
            problemas.append(f"ejemplo {i}: output no es JSON valido")
            continue
        for clave in claves_esperadas:
            if clave not in salida:
                problemas.append(f'ejemplo {i}: output no tiene la clave "{clave}"')
    return problemas

# Cero problemas de formato no es lo mismo que un buen dataset.
# El validador anterior solo mira que cada ejemplo, individualmente, esté bien formado.
# No mira si el conjunto está balanceado entre categorías: un dataset desbalanceado
# sesga el modelo hacia la categoría más representada, aunque cada ejemplo esté perfecto.
def chequear_balance(ejemplos_raw, clave="tipo_clausula"):
    categorias = Counter(salida[clave] for _, salida in ejemplos_raw)
    return categorias


if __name__ == "__main__":
    problemas = validar_dataset(examples)
    print(f"{len(examples)} ejemplos, {len(problemas)} problemas encontrados")
    for p in problemas:
        print(" -", p)

    balance = chequear_balance(ejemplos_raw)
    for categoria, cuenta in balance.most_common():
        print(f"{categoria}: {cuenta}")

    maximo = max(balance.values())
    minimo = min(balance.values())
    print()
    print(f"categoria mas representada: {maximo} ejemplos")
    print(f"categoria menos representada: {minimo} ejemplos")
    print(f"razon max/min: {maximo / minimo:.1f}x")
