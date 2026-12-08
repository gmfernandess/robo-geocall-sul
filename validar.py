import re
from datetime import datetime

from openpyxl import load_workbook
from playwright.sync_api import sync_playwright

from config import URL, DIAS_ATIVOS, VALIDAR_DE_VERDADE
from geocall import fazer_login, abrir_plano_diario, validar_dia
from utils import normalizar


DIAS_SEMANA = {"SEG": 0, "TER": 1, "QUA": 2, "QUI": 3, "SEX": 4, "SAB": 5, "DOM": 6}
NOMES_DIAS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]


def dias_do_dds(valor):
    """Converte o conteúdo da coluna DDS em um conjunto de dias (0=segunda ... 6=domingo).
    Aceita 'Quarta', 'quarta-feira', 'QUA', 'seg e qui', 'terça, sexta'...
    Devolve (dias, nao_entendidos)."""
    texto = normalizar(valor).replace("-FEIRA", " ").replace("FEIRA", " ")
    dias, ruins = set(), []
    for t in re.split(r"[,;/+&\s]+", texto):
        if not t or t == "E":
            continue
        d = DIAS_SEMANA.get(t[:3])
        if d is None:
            ruins.append(t)
        else:
            dias.add(d)
    return dias, ruins


def carregar_matriculas(caminho="telefones.xlsx", dia_semana=None):
    """Lê a planilha e devolve (permitidos, em_dds, nao_entendidos).

    permitidos: matrículas que podem ser validadas hoje.
    em_dds: [(nome, matricula)] de quem tem DDS no dia_semana informado (não são validados).
    nao_entendidos: [(matricula, valor)] com valor da coluna DDS que não deu para ler."""
    ws = load_workbook(caminho, data_only=True).active
    linhas = ws.iter_rows(values_only=True)
    cab = [normalizar(c) for c in next(linhas)]
    i = cab.index("MATRICULA")
    i_nome = cab.index("NOME") if "NOME" in cab else None
    i_dds = cab.index("DDS") if "DDS" in cab else None

    permitidos, em_dds, nao_entendidos = set(), [], []
    for l in linhas:
        mat = normalizar(l[i])
        if len(mat) < 3:
            continue
        if i_dds is not None and dia_semana is not None and l[i_dds] not in (None, ""):
            dias, ruins = dias_do_dds(l[i_dds])
            if ruins:
                nao_entendidos.append((mat, str(l[i_dds])))
            if dia_semana in dias:
                nome = str(l[i_nome]).strip() if i_nome is not None and l[i_nome] else mat
                em_dds.append((nome, mat))
                continue
        permitidos.add(mat)
    return permitidos, em_dds, nao_entendidos


def main():
    agora = datetime.now()
    print(f"=== Validação {agora:%d/%m/%Y %H:%M} ===")
    if agora.weekday() not in DIAS_ATIVOS:
        print("Dia sem validação. Encerrando.")
        return

    permitidos, em_dds, nao_entendidos = carregar_matriculas(dia_semana=agora.weekday())
    print(f"Matrículas para validar: {len(permitidos)}")
    if em_dds:
        print(f"Com DDS hoje ({NOMES_DIAS[agora.weekday()]}), não serão validados: {len(em_dds)}")
        for nome, mat in em_dds:
            print(f"   DDS: {nome} ({mat})")
    for mat, valor in nao_entendidos:
        print(f"   ATENÇÃO: não entendi o DDS de {mat}: '{valor}'")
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
        for nome, mat in em_dds:
            f.write(f"{datetime.now():%d/%m/%Y %H:%M} | {nome} ({mat}) | DDS hoje, não validado\n")
        for nome, blocos, res in resultados:
            linha = f"{datetime.now():%d/%m/%Y %H:%M} | {nome} | {blocos} blocos | {res}"
            print(linha)
            f.write(linha + "\n")
    print(f"Total: {len(resultados)}")


if __name__ == "__main__":
    main()