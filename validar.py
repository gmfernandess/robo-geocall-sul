from datetime import datetime

from openpyxl import load_workbook
from playwright.sync_api import sync_playwright

from config import URL, DIAS_ATIVOS, VALIDAR_DE_VERDADE
from geocall import fazer_login, abrir_plano_diario, validar_dia
from utils import normalizar


def carregar_matriculas(caminho="telefones.xlsx"):
    """Lê só a coluna MATRICULA da planilha (não exige telefone)."""
    ws = load_workbook(caminho, data_only=True).active
    linhas = ws.iter_rows(values_only=True)
    cab = [normalizar(c) for c in next(linhas)]
    i = cab.index("MATRICULA")
    return {normalizar(l[i]) for l in linhas if len(normalizar(l[i])) >= 3}


def main():
    agora = datetime.now()
    print(f"=== Validação {agora:%d/%m/%Y %H:%M} ===")
    if agora.weekday() not in DIAS_ATIVOS:
        print("Dia sem validação. Encerrando.")
        return

    permitidos = carregar_matriculas()
    print(f"Matrículas na planilha: {len(permitidos)}")
    print("Modo:", "VALIDAÇÃO REAL" if VALIDAR_DE_VERDADE else "SIMULAÇÃO (nada é validado)")

    resultados = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        page = browser.new_page()
        page.set_default_timeout(15000)
        try:
            for tentativa in range(1, 4):
                try:
                    page.goto(URL)
                    fazer_login(page)
                    abrir_plano_diario(page)
                    page.wait_for_timeout(3000)
                    resultados = validar_dia(page, permitidos, VALIDAR_DE_VERDADE)
                    break
                except Exception as e:
                    print(f"ERRO (tentativa {tentativa}/3): {str(e)[:200]}")
                    try:
                        page.screenshot(path="erro_validar.png")
                    except Exception:
                        pass
                    page.wait_for_timeout(5000)
        finally:
            browser.close()

    with open("validacoes.log", "a", encoding="utf-8") as f:
        if not resultados:
            f.write(f"{datetime.now():%d/%m/%Y %H:%M} | rodou, sem oficiais para validar (ou falhou)\n")
        for nome, blocos, res in resultados:
            linha = f"{datetime.now():%d/%m/%Y %H:%M} | {nome} | {blocos} blocos | {res}"
            print(linha)
            f.write(linha + "\n")
    print(f"Total: {len(resultados)}")


if __name__ == "__main__":
    main()