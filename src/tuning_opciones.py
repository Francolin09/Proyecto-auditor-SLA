from dotenv import load_dotenv
from google.genai import types

load_dotenv()

#Exploración de opciones de fine-tuning en el SDK google-genai para evaluar
#cuándo usar RAG vs. PEFT en el Auditor Inteligente de Contratos (ver docs/decision_tuning_vs_rag.md).

def listar_opciones_tuning() -> dict:
    try:
        modos = [str(modo) for modo in types.TuningMode]
        tamanios = [str(t) for t in types.AdapterSize]
    except AttributeError as e:
        raise SystemExit(f"Tu versión del SDK no expone este tipo: {e}. Actualiza con pip install -U google-genai")

    campos = {}
    for campo in ["epoch_count", "learning_rate_multiplier", "batch_size"]:
        try:
            campos[campo] = types.CreateTuningJobConfig.model_fields[campo].description
        except KeyError:
            campos[campo] = "este campo no existe en tu version del SDK"

    return {"modos": modos, "tamanios_adapter": tamanios, "hiperparametros": campos}


if __name__ == "__main__":
    opciones = listar_opciones_tuning()

    print("Modos de tuning disponibles")
    for modo in opciones["modos"]:
        print(" ", modo)
        #TuningMode.TUNING_MODE_FULL (Fine-tuning completo): reentrena todos los parámetros del modelo base.
        #TuningMode.TUNING_MODE_PEFT_ADAPTER (PEFT con Adapters): congela el modelo base y entrena solo un adaptador ligero.

    print("Tamaños de adapter disponibles (Solo aplica a PEFT)")
    for tamanio in opciones["tamanios_adapter"]:
        print(" ", tamanio)

    for campo, descripcion in opciones["hiperparametros"].items():
        print(campo, "-->", descripcion)
