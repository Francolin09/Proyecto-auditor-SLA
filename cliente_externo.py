import httpx

if __name__ == "__main__":
    with httpx.Client(base_url="http://127.0.0.1:8000", timeout=30.0) as cliente:
        r_health = cliente.get("/health")
        print("GET /health ->", r_health.status_code, r_health.json())

        r_contrato = cliente.get("/contratos/CTR-2026-014", params={"incluir_historial": True})
        print("GET /contratos/CTR-2026-014 ->", r_contrato.status_code, r_contrato.json())

        r_multa = cliente.post(
            "/multas/calcular",
            json={
                "horas_indisponibilidad": 8,
                "multa_uf_por_hora": 2,
                "valor_mensual_contrato_uf": 100,
                "tope_porcentaje": 10,
                "convertir_clp": False,
            },
        )
        print("POST /multas/calcular ->", r_multa.status_code, r_multa.json())

        r_politica = cliente.post(
            "/politicas/consultar",
            json={"pregunta": "¿Qué tope mínimo de multas exige la política en un contrato con SLA?"},
        )
        print("POST /politicas/consultar ->", r_politica.status_code, r_politica.json())
