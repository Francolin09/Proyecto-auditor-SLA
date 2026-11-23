import os
from dotenv import load_dotenv
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_chroma import Chroma
from langchain_core.documents import Document

load_dotenv()

#Rutas y configuración del RAG sobre el manual de políticas de compra
DIRECTORIO_SRC = os.path.dirname(os.path.abspath(__file__))
RUTA_MANUAL = os.path.join(DIRECTORIO_SRC, "manual_politicas_compra.txt")
CARPETA_DB = os.path.join(os.path.dirname(DIRECTORIO_SRC), "vectorstore_politicas") #en la raíz del proyecto
MODELO_EMBEDDING = "models/gemini-embedding-001"
CHUNK_SIZE = 500 #cada sección del manual (< 500 caracteres) queda en un solo chunk -> una política por chunk
CHUNK_OVERLAP = 50
PREFIJO_ID = "politica" #ids estables: politica_0, politica_1, ... (los usa evaluador_rag.py)
FECHA_MANUAL = "2026-11-23"

def indexar_corpus(corpus, persist_directory, chunk_size=200, chunk_overlap=30, es_documento= False):
    #Creamos la herramienta para Dividir en fragmentos más pequeños corpus/texto
    splitter = RecursiveCharacterTextSplitter (
        chunk_size= chunk_size,
        chunk_overlap = chunk_overlap
    )
    #División
    if not es_documento:
        chunks = splitter.create_documents(corpus) #Create_documents permite agregar metadatos. pero ahora no pondremos ninguno 
    else: 
        chunks = splitter.split_documents(corpus)
    verificar_integridad(chunks=chunks,corpus_original=corpus)
    #Embedding
    embeddings = GoogleGenerativeAIEmbeddings(model= MODELO_EMBEDDING)
    #Guardarlo en el vector_store
    vector_store = Chroma.from_documents(
        documents=chunks,
        embedding=embeddings,
        persist_directory=persist_directory
    )
    return vector_store


# Recupera la base desde el disco
# Abre la base de datos ya guardada sin volver a procesar ni pagar por los embeddings de los textos ya indexados.
# Es obligatorio pasarle nuevamente embedding_function=embeddings porque, cuando hagas una pregunta en el futuro, 
# Chroma necesitará ese mismo modelo para convertir tu pregunta en un vector y compararlo con los guardados.
def cargar_vector_store(persist_directory):
    embeddings = GoogleGenerativeAIEmbeddings(model=MODELO_EMBEDDING)
    return Chroma(persist_directory=persist_directory, embedding_function=embeddings)

def eliminar_por_ids(vectore_store, ids_a_borrar):
    vectore_store.delete(ids=ids_a_borrar)

def agregar_documentos(vectorstore, nuevos_textos, prefijo_id,chunk_size=200, chunk_overlap=30, es_documento=False):
    splitter = RecursiveCharacterTextSplitter(chunk_size= chunk_size, chunk_overlap=chunk_overlap)
    if not es_documento:
        nuevo_chunks = splitter.create_documents(nuevos_textos)
    else:
        nuevo_chunks = splitter.split_documents(nuevos_textos)
    #Crear ids personalizados
    ids_nuevos = [f"{prefijo_id}_{i}" for i in range(len(nuevo_chunks))]  #for in simplificado

    verificar_integridad(chunks=nuevo_chunks,corpus_original=nuevos_textos)

    try:
        vectorstore.add_documents(ids=ids_nuevos,documents=nuevo_chunks)
        print(f"agregados {len(nuevo_chunks)} chunks con el prefijo {prefijo_id}")
    except Exception as error:
        print("Error al cargar documentos: ", error)
    return ids_nuevos

def verificar_integridad(chunks,corpus_original):
    #recorrer todos los chunks con su indice y quitamos espacios y saltos de linea
    vacios = [ i for i, c in enumerate(chunks) if not c.page_content.strip()]

    #Extraemos el texto plano de cada objeto
    textos = [c.page_content for c in chunks]

    #Se convierte la lista de texto en un set(para eliminar repetidos automaticamente) y si la longitus es distinta, entonces hay duplicados es True.
    hay_duplicados = len(textos) != len(set(textos))

    if vacios:
        raise ValueError(f"Se detectaron chunks vacios en los indices {vacios}")
    if hay_duplicados:
        print("ADVERTENCIA: se detectaron chunks duplicados en el corpus")

    total_chars_chunks = sum(len(c.page_content) for c in chunks)
    #El corpus puede venir como textos (str) o como Document (es_documento=True)
    total_char_corpus = sum(len(d) if isinstance(d, str) else len(d.page_content) for d in corpus_original)
    print(f"Integridad ok | chunks: {len(chunks)} | Caracteres (corpus/chunks): {total_char_corpus}/{total_chars_chunks}")

#Lee el manual y crea un Document por sección (## ...), con metadata para poder citar la fuente
def cargar_manual(ruta=RUTA_MANUAL, fecha=FECHA_MANUAL):
    with open(ruta, "r", encoding="utf-8") as f:
        contenido = f.read()
    fuente = os.path.basename(ruta)
    secciones = contenido.split("\n## ")[1:] #lo anterior al primer "## " es solo el título del manual
    documentos = []
    for seccion in secciones:
        titulo = seccion.splitlines()[0].strip()
        documentos.append(Document(
            page_content="## " + seccion.strip(),
            metadata={"fuente": fuente, "seccion": titulo, "fecha": fecha}
        ))
    return documentos

#Chunks del manual SIN embeddings (no gasta tokens). Mismo splitter que usa indexar_manual
def obtener_chunks_manual(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP):
    splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    return splitter.split_documents(cargar_manual())

def indexar_manual(vector_store, chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP):
    #Indexa el manual con ids estables (politica_0, politica_1, ...)
    return agregar_documentos(
        vectorstore=vector_store,
        nuevos_textos=cargar_manual(),
        prefijo_id=PREFIJO_ID,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        es_documento=True
    )

#El siguiente metodo realiza la busqueda semantica(por significado, no por palabra exacta y devuelve una lista con resultados semejantes)
#Chroma se encarga de regresar la lista con los chunks más parecidos.
# #También mide la distancia euclidiana, entre más bajo sea el numero, más cercano es el significado entre palabras
def buscar_similares(vector_store, pregunta, k=3):
    resultados = vector_store.similarity_search_with_score(
        query = pregunta, #Gastamos tokens solo en traducir la pregunta a vectores numéricos
        k = k #k es la cantidad de chunk que quiero que regrese
    )

    for i, (doc, score) in enumerate (resultados, start=1):
        print(f"[resultado {i}] Distancia (Score): {score:.4f}") #Distancia entre el chunk y la pregunta
        print(f"Contenido: {doc.page_content}")
        if doc.metadata:
            print(f"Metadata: {doc.metadata}")
    return resultados

def formatear_contexto(chunks_recuperados):
    lineas = []
    citas = {}
    for i,doc in enumerate(chunks_recuperados, start=1):
    #Si el chunk no se indexó con metadata["fuente"] devolverá desconocida
        fuente = doc.metadata.get("fuente","desconocida")
        seccion = doc.metadata.get("seccion")
        lineas.append(f"[{i}] {doc.page_content}")
        citas[i] = f"{fuente} - {seccion}" if seccion else fuente #ej: manual_politicas_compra.txt - 3. Multas exigibles...
    contexto = "\n\n".join(lineas)
    return contexto, citas

def inspeccionar_chunks(vector_store):
    datos = vector_store.get()
    total = len(datos['ids'])
    print(f"---INVENTARIO DE CHUNKS EN CHROMA (Total: {total})---")

    for i, (chunk_id,texto,meta) in enumerate(zip(datos['ids'], datos['documents'], datos['metadatas']),start=1):
        #zip toma listas separadas y hace una tupla con sus valores reunidos por ejemplo [1,2,3] [a,b,c] => [{1:a},{2:b},{3:c}]
        print(f"[{i}] ID: {chunk_id}")
        print(f"Fuente/Meta: {meta}")
        resumen= texto.replace("\n"," ")[:100] #Quita los saltos de linea y obten solo los 100 primeros caracteres
        print(f"contenido: {resumen}")

if __name__ == "__main__":
    vs = cargar_vector_store(CARPETA_DB)

    #Solo indexamos (y pagamos embeddings) si la base está vacía
    if not vs.get()["ids"]:
        indexar_manual(vs)

    inspeccionar_chunks(vs)

    retriever = vs.as_retriever(search_kwargs={"k":2}) #Adapta lo que tenía en chroma para utilizarlo en LangChain
    chunks_recuperados = retriever.invoke("¿Qué tope mínimo de multas debe tener un contrato con SLA?")

    contexto,citas = formatear_contexto(chunks_recuperados)
    print("----CONTEXTO FORMATEADO-----")
    print(contexto)
    print("--------DICCIONARIO DE CITAS---------")
    print(citas)
