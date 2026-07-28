import os
from urllib.parse import urlencode

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from playwright.sync_api import sync_playwright

app = FastAPI()

AP_EMAIL = os.environ["AP_EMAIL"]
AP_SENHA = os.environ["AP_SENHA"]
BASE_URL = "https://app.apcontrole.com.br"


def _login(page):
    page.goto(f"{BASE_URL}/", timeout=30000)
    page.fill("input[name='LoginForm[email]']", AP_EMAIL)
    page.fill("input[name='LoginForm[password]']", AP_SENHA)
    page.click("button[type='submit']")
    page.wait_for_load_state("networkidle", timeout=30000)
    if "login" in page.url:
        raise RuntimeError(f"Login falhou, parou em {page.url}")


class FiltroBoletos(BaseModel):
    id_condominio: int
    data_inicio: str                  # emissão, "2026-06-01"
    data_final: str                   # emissão, "2026-06-30"
    unidade_id: int | None = None     # id interno, ex.: 281776
    apenas_em_aberto: bool = False


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/unidades/{id_condominio}")
def unidades(id_condominio: int):
    url = (f"{BASE_URL}/financeiro/boleto/listagem"
           f"?BoletoSearch[idCondominio][]={id_condominio}")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        try:
            _login(page)
            page.goto(url, timeout=60000)
            page.wait_for_load_state("networkidle", timeout=60000)

            itens = []
            for opt in page.query_selector_all(
                    "select#boletosearch-unidadesearch option"):
                valor = opt.get_attribute("value")
                if valor:
                    itens.append({"id": int(valor),
                                  "nome": opt.inner_text().strip()})

            return {"total": len(itens), "unidades": itens}
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))
        finally:
            browser.close()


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
    if filtro.unidade_id:
        params.append(("BoletoSearch[unidadeSearch][]", str(filtro.unidade_id)))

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

                c = [x.inner_text().strip()
                     for x in linha.query_selector_all("td")]

                # nome e e-mail vêm no title do span da unidade
                morador, email = None, None
                span_unid = linha.query_selector(
                    "td[data-col-seq='5'] span[title]")
                if span_unid:
                    t = span_unid.get_attribute("title") or ""
                    if "| E-mail:" in t:
                        morador, email = [x.strip()
                                          for x in t.split("| E-mail:")]
                    else:
                        morador = t.strip()

                boletos.append({
                    "id": linha.get_attribute("data-key"),
                    "hash": hash_link,
                    "url_pdf": (f"{BASE_URL}/site/print-boleto?i={hash_link}"
                                "&view=0&download=1") if hash_link else None,
                    "sequencial": c[2] if len(c) > 2 else None,
                    "origem": c[3] if len(c) > 3 else None,
                    "unidade": c[4] if len(c) > 4 else None,
                    "bloco": c[5] if len(c) > 5 else None,
                    "morador": morador,
                    "email": email,
                    "emissao": c[6] if len(c) > 6 else None,
                    "competencia": c[7] if len(c) > 7 else None,
                    "vencimento": c[8] if len(c) > 8 else None,
                    "valor": c[9] if len(c) > 9 else None,
                    "valor_pago": c[10] if len(c) > 10 else None,
                    "situacao": c[11] if len(c) > 11 else None,
                    "registro": c[13] if len(c) > 13 else None,
                })

            if filtro.apenas_em_aberto:
                boletos = [b for b in boletos if b["situacao"] != "Pago"]

            return {"total": len(boletos), "boletos": boletos}
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))
        finally:
            browser.close()
