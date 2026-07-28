import os
from fastapi import FastAPI, HTTPException
from playwright.sync_api import sync_playwright

app = FastAPI()

AP_EMAIL = os.environ["AP_EMAIL"]
AP_SENHA = os.environ["AP_SENHA"]
BASE_URL = "https://app.apcontrole.com.br"


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/login")
def login():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        try:
            page.goto(f"{BASE_URL}/", timeout=30000)
            page.fill("input[name='LoginForm[email]']", AP_EMAIL)
            page.fill("input[name='LoginForm[password]']", AP_SENHA)
            page.click("button[type='submit']")
            page.wait_for_load_state("networkidle", timeout=30000)

            url_final = page.url
            sucesso = "/login" not in url_final and "site/login" not in url_final

            return {
                "sucesso": sucesso,
                "url_final": url_final,
                "titulo": page.title(),
            }
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))
        finally:
            browser.close()
