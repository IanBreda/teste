from urllib.parse import urlencode
from pydantic import BaseModel


class FiltroBoletos(BaseModel):
    id_condominio: int
    data_inicio: str   # "2026-06-01"
    data_final: str    # "2026-06-30"


@app.post("/listar")
def listar(filtro: FiltroBoletos):
    params = [
        ("BoletoSearch[idCondominio][]", str(filtro.id_condominio)),
        ("BoletoSearch[dataInicio]", filtro.data_inicio),
        ("BoletoSearch[dataFinal]", filtro.data_final),
        ("BoletoSearch[statusBoleto][]", "aguardando"),
        ("BoletoSearch[statusBoleto][]", "pago"),
        ("BoletoSearch[statusBoleto][]", "aguardandoSincronizacao"),
        ("BoletoSearch[tipoBoleto]", "3"),
    ]
    url = f"{BASE_URL}/financeiro/boleto/listagem?{urlencode(params)}"

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        try:
            _login(page)
            page.goto(url, timeout=60000)
            page.wait_for_load_state("networkidle", timeout=60000)

            boletos = []
            for linha in page.query_selector_all("tr[data-key]"):
                link_wpp = linha.query_selector("a[data-text]")
                hash_link = None
                if link_wpp:
                    texto = link_wpp.get_attribute("data-text") or ""
                    if "i=" in texto:
                        hash_link = texto.split("i=")[-1]

                celulas = [c.inner_text().strip()
                           for c in linha.query_selector_all("td")]

                boletos.append({
                    "id": linha.get_attribute("data-key"),
                    "hash": hash_link,
                    "celulas": celulas,
                })

            return {"url_usada": url, "total": len(boletos), "boletos": boletos}
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))
        finally:
            browser.close()
