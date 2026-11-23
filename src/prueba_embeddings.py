import math
import os
from dotenv import load_dotenv
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_chroma import Chroma

load_dotenv()

#Por qué embeddings en el auditor: la métrica por tokens de pipeline.py puntúa bajo los sinónimos
#("multa" vs "penalidad", ver docs/limites_metrica.md). Los embeddings comparan por significado.

CARPETA_EJEMPLO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "chroma_db")

def similitud_coseno(vector_a: list[float], vector_b: list[float]) -> float:
    #1.0 = mismo significado, cerca de 0 = no relacionados
    producto = sum(a * b for a, b in zip(vector_a, vector_b))
    norma_a = math.sqrt(sum(a * a for a in vector_a))
    norma_b = math.sqrt(sum(b * b for b in vector_b))
    if norma_a == 0 or norma_b == 0:
        return 0.0
    return producto / (norma_a * norma_b)

if __name__ == "__main__":
    embedding = GoogleGenerativeAIEmbeddings(model="models/gemini-embedding-001")

    frase_1 = "El proveedor pagará una multa por atraso en la entrega."
    frase_2 = "Se aplicará una penalidad si el despacho llega tarde."
    frase_3 = "Las controversias se resolverán por arbitraje en Santiago."

    try:
        vector = embedding.embed_query(frase_1)
        vector2 = embedding.embed_query(frase_2)
        vector3 = embedding.embed_query(frase_3)
        print("Dimension: ", len(vector))
        print("Primeros valores: ", vector[:5])
        print(f"Similitud multa/penalidad (sinónimos): {similitud_coseno(vector, vector2):.3f}")
        print(f"Similitud multa/arbitraje (otro tema): {similitud_coseno(vector, vector3):.3f}")
    except Exception as error:
        mensaje = str(error)
        if"429" in mensaje or "RESOURCE_EXHAUSTED" in mensaje:
            print("limite de peticiones alcanzado")
        else:
            print("No se pudo generar el embedding: ",mensaje)

    #Esto crea una especie de base de datos local para almacenar nuestros embedding
    vector_store = Chroma(
        collection_name="ejemplo_clausulas",
        embedding_function=embedding,
        persist_directory=CARPETA_EJEMPLO
    )
    if not vector_store.get()["ids"]: #solo la primera vez, para no pagar embeddings de nuevo
        vector_store.add_texts([
            "Por cada hora de indisponibilidad se aplicará una multa de 2 UF.",
            "El proveedor deberá entregar los equipos en 15 días hábiles.",
            "Cualquier controversia será resuelta por arbitraje en Santiago.",
            "El proveedor deberá cumplir la Ley 19.628 de protección de datos personales.",
        ])

    #consulta/busqueda semántica: no comparte palabras exactas con la cláusula de la multa
    consulta = "¿Qué pasa si el servicio se cae?"
    documentos_recuperados = vector_store.similarity_search(consulta,k=2)

    for doc in documentos_recuperados:
        print("Contenido encontrado: ", doc.page_content)
