from datetime import date
from pathlib import Path
from fastapi.testclient import TestClient

from casos import CASOS
from servicio.main import app

RUTA_REGISTRO = Path(__file__).parent / "docs" / "registro_pruebas.md"
ESTADOS_OBLIGATORIOS = {404, 405, 422}


def validar_cobertura(casos: list[dict]) -> None:
    validos = [c for c in casos if c["tipo"] == "valido"]
    invalidos = [c for c in casos if c["tipo"] == "invalido"]
    estados = {c["esperado"] for c in casos}

    if len(validos) < 3:
        raise ValueError(f"Se requieren al menos 3 casos válidos (hay {len(validos)})")
    if len(invalidos) < 5:
        raise ValueError(f"Se requieren al menos 5 casos inválidos (hay {len(invalidos)})")
    faltantes = ESTADOS_OBLIGATORIOS - estados
    if faltantes:
        raise ValueError(f"Faltan estados obligatorios en la tabla: {sorted(faltantes)}")


def ejecutar_y_registrar(ruta_salida: Path = RUTA_REGISTRO) -> bool:
    validar_cobertura(CASOS)
    cliente = TestClient(app, raise_server_exceptions=False)

    filas = []
    aprobados = 0
    for caso in CASOS:
        r = cliente.request(
            caso["metodo"],
            caso["ruta"],
            params=caso.get("params"),
            json=caso.get("json"),
        )
        ok = r.status_code == caso["esperado"]
        if ok and "codigo_error" in caso:
            ok = r.json().get("codigo") == caso["codigo_error"]
        if ok:
            aprobados += 1
        filas.append({
            "id": caso["id"],
            "tipo": caso["tipo"],
            "descripcion": caso["descripcion"],
            "peticion": f"{caso['metodo']} {caso['ruta']}",
            "esperado": caso["esperado"],
            "obtenido": r.status_code,
            "resultado": "PASS" if ok else "FAIL",
        })

    todo_ok = aprobados == len(CASOS)
    lineas = [
        "# Registro de pruebas de la API",
        "",
        f"- **Fecha:** {date.today().isoformat()}",
        f"- **Servicio probado:** {app.title} (`v{app.version}`)",
        f"- **Resultado:** {'APROBADO' if todo_ok else 'FALLIDO'} ({aprobados}/{len(CASOS)} casos)",
        "",
        "| ID | Tipo | Caso | Petición | Esperado | Obtenido | Resultado |",
        "|---|---|---|---|---|---|---|",
    ]
    for f in filas:
        lineas.append(
            f"| {f['id']} | {f['tipo']} | {f['descripcion']} | `{f['peticion']}` | "
            f"{f['esperado']} | {f['obtenido']} | {f['resultado']} |"
        )

    ruta_salida.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    print(f"Registro generado en {ruta_salida} ({aprobados}/{len(CASOS)} PASS)")
    return todo_ok


if __name__ == "__main__":
    raise SystemExit(0 if ejecutar_y_registrar() else 1)
