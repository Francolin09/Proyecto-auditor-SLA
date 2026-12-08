import sys
import httpx
from casos import CASOS

URL_BASE = "http://127.0.0.1:8000"


def ejecutar_tabla(url_base: str = URL_BASE) -> int:
    fallos = 0
    with httpx.Client(base_url=url_base, timeout=30.0) as cliente:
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
            estado = "PASS" if ok else "FAIL"
            if not ok:
                fallos += 1
            print(
                f"[{estado}] {caso['id']} {caso['metodo']:6} {caso['ruta']:26} "
                f"esperado={caso['esperado']} obtenido={r.status_code}"
            )
    print(f"\nResultado: {len(CASOS) - fallos}/{len(CASOS)} casos aprobados")
    return fallos


if __name__ == "__main__":
    sys.exit(1 if ejecutar_tabla() else 0)
