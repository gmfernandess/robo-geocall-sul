import json
import os
import re
import sys
import time
import random
from datetime import datetime, timedelta

import openpyxl
from playwright.sync_api import sync_playwright

import config
from config import URL, ARQUIVO_PLANILHA, TELEFONE_TESTE, MAX_ENVIOS_TESTE, COR_LILAS
from geocall import fazer_login, abrir_plano_diario, fechar_popup
from whatsapp import abrir_whatsapp, _abrir_conversa, _numero_invalido, _fechar_aviso
from utils import normalizar

PASTA = "espelhos"
LOG = "espelho.log"
ARQ_ENVIADOS = "espelho_enviados.json"
DIAS_ATIVOS = getattr(config, "DIAS_ATIVOS", [0, 1, 2, 3, 4, 5])
# WhatsApp usado só pelo espelho (pasta sessao_whatsapp_<nome>). A cobrança usa a sessão padrão.
SESSAO_ESPELHO = getattr(config, "SESSAO_ESPELHO", "espelho")
# 0 = espelho do dia (Oeste). 1 = espelho do dia seguinte (Sul, enviado à noite).
DIAS_A_FRENTE = getattr(config, "DIAS_A_FRENTE", 0)
# No plano de amanhã nada foi validado ainda, então a trava do lilás fica desligada.
IGNORAR_LILAS = getattr(config, "ESPELHO_IGNORAR_LILAS", DIAS_A_FRENTE > 0)


def data_alvo():
    """Dia a que o espelho se refere (hoje + DIAS_A_FRENTE)."""
    return datetime.now() + timedelta(days=DIAS_A_FRENTE)

# Nome (como aparece na grade) de uma equipe que sempre exista, só para abrir o menu.
# Qualquer barra verde serve: o relatório vem da unidade inteira.
JS_QUALQUER_BARRA = """() => {
    for (const tr of document.querySelectorAll('tr.tvRow')) {
        for (const d of tr.querySelectorAll('div')) {
            if (getComputedStyle(d).backgroundColor === 'rgb(0, 204, 51)') {
                tr.scrollIntoView({block: 'center'});
                return d;
            }
        }
    }
    return null;
}"""


def log(msg):
    linha = f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(linha)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(linha + "\n")


# ---------- planilha de telefones ----------
def carregar_oficiais():
    ws = openpyxl.load_workbook(ARQUIVO_PLANILHA, data_only=True).active
    linhas = list(ws.iter_rows(values_only=True))
    cab = [normalizar(str(c or "")) for c in linhas[0]]
    col = {n: i for i, n in enumerate(cab)}
    ofs = []
    for r in linhas[1:]:
        nome = str(r[col["NOME"]] or "").strip()
        tel = re.sub(r"\D", "", str(r[col["TELEFONE"]] or ""))
        if not nome or len(tel) < 10 or not str(r[col["MATRICULA"]] or "").strip():
            continue
        if not tel.startswith("55"):
            tel = "55" + tel
        matricula = str(r[col["MATRICULA"]] or "").strip()
        ofs.append({"nome": nome, "tel": tel, "matricula": matricula})
    return ofs


# ---------- quem já recebeu hoje ----------
def chave_envio(o):
    return f"{normalizar(o['nome'])}|{normalizar(o['matricula'])}"


def carregar_enviados():
    """Chaves de quem já recebeu o espelho HOJE (some sozinho no dia seguinte)."""
    try:
        with open(ARQ_ENVIADOS, encoding="utf-8") as f:
            d = json.load(f)
        if d.get("data") == f"{data_alvo():%Y-%m-%d}":
            return set(d.get("chaves", []))
    except Exception:
        pass
    return set()


def salvar_enviados(chaves):
    with open(ARQ_ENVIADOS, "w", encoding="utf-8") as f:
        json.dump({"data": f"{data_alvo():%Y-%m-%d}", "chaves": sorted(chaves)}, f)


# ---------- relatório ----------
def ler_relatorio(caminho):
    """Devolve (cabecalho_linhas, titulos, linhas_dados). Aceita .xls e .xlsx."""
    if caminho.lower().endswith(".xls"):
        import xlrd
        sh = xlrd.open_workbook(caminho).sheet_by_index(0)
        todas = [sh.row_values(i) for i in range(sh.nrows)]
    else:
        ws = openpyxl.load_workbook(caminho, read_only=True).worksheets[0]
        todas = [["" if c is None else c for c in r] for r in ws.iter_rows(values_only=True)]
    ini = next(i for i, r in enumerate(todas) if str(r[0]).strip() == "Equipe")
    return todas[:ini], todas[ini], todas[ini + 1:]


def agrupar_por_equipe(dados):
    """Equipe e Líder só vêm preenchidos na 1ª linha do bloco: preenche para baixo."""
    grupos, eq, lider = {}, "", ""
    for r in dados:
        if str(r[0]).strip():
            eq = str(r[0]).strip()
        if str(r[1]).strip():
            lider = str(r[1]).strip()
        if not any(str(c).strip() for c in r[2:]):
            continue
        g = grupos.setdefault(eq, {"lider": lider, "linhas": []})
        g["linhas"].append(r)
    return grupos


def casar(oficial, grupos):
    """Equipes do relatório cujo nome é a MATRÍCULA do oficial (a mesma que aparece na grade)."""
    alvo = normalizar(oficial["matricula"])
    if not alvo:
        return []
    return [e for e in grupos if normalizar(e) == alvo]


def gerar_arquivo(oficial, equipes, grupos, cab, titulos):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Espelho"
    for r in cab:
        ws.append([c for c in r if str(c).strip() != ""])
    ws.append(titulos)
    for eq in equipes:
        for r in grupos[eq]["linhas"]:
            ws.append([eq if i == 0 else c for i, c in enumerate(r)])
    for i, w in enumerate([22, 24, 8, 14, 26, 22, 18, 16, 28, 14, 14, 36, 20, 16, 22, 14, 40]):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i + 1)].width = w
    seguro = "".join(c if c.isalnum() else "_" for c in oficial["nome"])[:40]
    caminho = os.path.join(PASTA, f"ESPELHO_{seguro}_{data_alvo():%Y-%m-%d}.xlsx")
    wb.save(caminho)
    return caminho


# ---------- Geocall ----------
def ler_lilas(page):
    """Rola a grade e devolve {equipe_normalizada: n_blocos_lilas} (não validados)."""
    total = {}
    for f in page.frames:
        if f.locator("tr.tvRow").count() == 0:
            continue
        sem_novidade = 0
        for _ in range(60):
            antes = len(total)
            total.update(f.evaluate("""(cor) => {
                const out = {};
                document.querySelectorAll('tr.tvRow').forEach(tr => {
                    const r = tr.querySelector('.ciat-CellTitleLabel');
                    if (!r || !r.innerText.trim()) return;
                    let n = 0;
                    tr.querySelectorAll('div').forEach(d => {
                        if (getComputedStyle(d).backgroundColor === cor) n++;
                    });
                    out[r.innerText.trim()] = n;
                });
                return out;
            }""", COR_LILAS))
            sem_novidade = sem_novidade + 1 if len(total) == antes else 0
            if sem_novidade >= 3:
                break
            f.evaluate("""() => {
                const l = document.querySelectorAll('tr.tvRow');
                if (l.length) l[l.length - 1].scrollIntoView();
            }""")
            page.wait_for_timeout(800)
        break
    return {normalizar(k): v for k, v in total.items()}


def baixar_relatorio(page):
    page.goto(URL, timeout=90000, wait_until="domcontentloaded")
    fazer_login(page)
    abrir_plano_diario(page, DIAS_A_FRENTE)
    page.wait_for_timeout(3000)
    if IGNORAR_LILAS:
        pend = []
    else:
        lilas = ler_lilas(page)
        pend = sorted(k for k, v in lilas.items() if v > 0)
        log(f"{len(pend)} equipes ainda com lilás (não validadas)")
    page.wait_for_timeout(1000)
    f = next(fr for fr in page.frames if fr.locator("tr.tvRow").count() > 0)
    barra = None
    for _ in range(20):
        barra = f.evaluate_handle(JS_QUALQUER_BARRA).as_element()
        if barra:
            break
        page.wait_for_timeout(1000)
    if barra is None:
        raise RuntimeError("nenhuma barra verde na grade")
    fechar_popup(page)
    barra.click(button="right", timeout=5000)
    page.wait_for_timeout(800)
    item = f.get_by_text("Relatório Resumo do Dia", exact=True)
    with page.expect_download(timeout=120000) as info:
        item.first.click()
    dl = info.value
    caminho = os.path.join(PASTA, f"GERAL_{data_alvo():%Y-%m-%d}_{datetime.now():%H%M}_{dl.suggested_filename}")
    dl.save_as(caminho)
    return caminho, set(pend)


# ---------- WhatsApp ----------
CAIXAS = "div[contenteditable='true']"


def _titulo_conversa(wpp):
    try:
        return wpp.evaluate("""() => {
            const h = document.querySelector('#main header');
            return h ? (h.innerText || '').split('\\n')[0].trim() : '';
        }""")
    except Exception:
        return ""


def _esperar_caixas(wpp, maior_que, segundos):
    """Espera o número de caixas de texto ficar > maior_que (janela do documento abriu)."""
    limite = time.time() + segundos
    while time.time() < limite:
        if wpp.locator(CAIXAS).count() > maior_que:
            return True
        wpp.wait_for_timeout(300)
    return False


def _esperar_fechar(wpp, base, segundos):
    """Espera a janela do documento fechar (volta ao número base de caixas)."""
    limite = time.time() + segundos
    while time.time() < limite:
        if wpp.locator(CAIXAS).count() <= base:
            return True
        wpp.wait_for_timeout(400)
    return False


def enviar_arquivo(wpp, telefone, caminho, legenda):
    # limpa qualquer janela ou menu que tenha sobrado do envio anterior
    wpp.keyboard.press("Escape")
    wpp.wait_for_timeout(300)
    wpp.keyboard.press("Escape")
    wpp.wait_for_timeout(500)

    antes = _titulo_conversa(wpp)
    url = f"https://web.whatsapp.com/send?phone={telefone}"
    resultado = _abrir_conversa(wpp, url, "") if "web.whatsapp.com" in wpp.url else "falhou"

    if resultado == "invalido":
        _fechar_aviso(wpp)
        return False, "número não tem WhatsApp"

    if resultado == "falhou":
        wpp.goto(url)
        limite = time.time() + 30
        achou = False
        while time.time() < limite:
            if wpp.locator("footer div[contenteditable='true']").count() > 0:
                achou = True
                break
            if _numero_invalido(wpp):
                _fechar_aviso(wpp)
                return False, "número não tem WhatsApp"
            wpp.wait_for_timeout(500)
        if not achou:
            return False, "conversa não abriu"
    else:
        # espera a conversa NOVA aparecer (o título do topo muda)
        limite = time.time() + 8
        while time.time() < limite:
            t = _titulo_conversa(wpp)
            if t and t != antes:
                break
            wpp.wait_for_timeout(300)

    wpp.wait_for_timeout(1500)
    base = wpp.locator(CAIXAS).count()   # caixas de texto com a conversa normal

    wpp.locator("footer button[aria-label='Anexar'], footer button[aria-label='Attach'], "
                "footer span[data-icon='plus'], footer span[data-icon='plus-rounded'], "
                "footer span[data-icon='clip']").first.click()
    wpp.wait_for_timeout(800)
    with wpp.expect_file_chooser(timeout=10000) as fc:
        wpp.get_by_text("Documento", exact=True).first.click()
    fc.value.set_files(caminho)

    # a janela do documento tem uma caixa de legenda a mais
    if not _esperar_caixas(wpp, base, 12):
        wpp.keyboard.press("Escape")
        return False, "a janela do documento não abriu"

    wpp.wait_for_timeout(1000)
    wpp.keyboard.type(legenda)
    wpp.wait_for_timeout(800)
    wpp.keyboard.press("Enter")

    if not _esperar_fechar(wpp, base, 10):
        wpp.keyboard.press("Escape")
        return False, "não consegui enviar (janela do documento não fechou)"

    wpp.wait_for_timeout(2000)
    return True, "ok"


def main():
    hoje = data_alvo()  # dia a que o espelho se refere
    if hoje.weekday() not in DIAS_ATIVOS and "--forcar" not in sys.argv:
        log("dia inativo, nada a fazer")
        return
    os.makedirs(PASTA, exist_ok=True)
    ofs = carregar_oficiais()
    log(f"{len(ofs)} oficiais na planilha")

    with sync_playwright() as p:
        # 1) baixa o relatório da unidade (até 3 tentativas)
        geral, pendentes = None, set()
        if "--arquivo" in sys.argv:
            geral = sys.argv[sys.argv.index("--arquivo") + 1]
        else:
            browser = p.chromium.launch(headless=False)
            for t in range(3):
                page = browser.new_page()
                page.set_default_timeout(15000)
                try:
                    geral, pendentes = baixar_relatorio(page)
                    break
                except Exception as e:
                    log(f"tentativa {t + 1} falhou: {str(e)[:150]}")
                finally:
                    page.close()
            browser.close()
        if not geral:
            log("não consegui baixar o relatório")
            return
        log(f"relatório geral: {geral}")

        # 2) divide por oficial
        cab, titulos, dados = ler_relatorio(geral)
        grupos = agrupar_por_equipe(dados)
        log(f"{len(grupos)} equipes no relatório")
        enviados_hoje = set() if "--reenviar" in sys.argv else carregar_enviados()
        envios, problemas, ja_tinham = [], [], 0
        for o in ofs:
            if chave_envio(o) in enviados_hoje:
                ja_tinham += 1
                continue
            eqs = casar(o, grupos)
            if normalizar(o["matricula"]) in pendentes:
                problemas.append((o["nome"], "ainda tem ordem não validada (lilás), não enviado"))
                continue
            if not eqs:
                problemas.append((o["nome"], f'matrícula "{o["matricula"]}" não está no relatório de {hoje:%d/%m}'))
                continue
            envios.append((o, gerar_arquivo(o, eqs, grupos, cab, titulos)))
        log(f"{ja_tinham} já receberam hoje; {len(envios)} arquivos gerados; {len(problemas)} oficiais sem espelho")

        # 3) envia
        if TELEFONE_TESTE:
            envios = envios[:MAX_ENVIOS_TESTE]
            log(f"MODO TESTE: só {len(envios)} envios, todos para {TELEFONE_TESTE}")
        ctx, wpp = abrir_whatsapp(p, SESSAO_ESPELHO)

        def enviar_lista(lista):
            """Envia e devolve [(oficial, arquivo, motivo)] dos que falharam."""
            falhas = []
            for o, arq in lista:
                tel = TELEFONE_TESTE or o["tel"]
                saudacao = "Bom dia" if DIAS_A_FRENTE == 0 else "Boa noite"
                legenda = f"{saudacao}, {o['nome'].split()[0].title()}! Segue o seu espelho de {hoje:%d/%m/%Y}."
                try:
                    ok, msg = enviar_arquivo(wpp, tel, arq, legenda)
                except Exception as e:
                    ok, msg = False, str(e)[:120]
                log(f"{'ENVIADO' if ok else 'FALHA'} {o['nome']} -> {tel} ({msg})")
                if ok and not TELEFONE_TESTE:
                    enviados_hoje.add(chave_envio(o))
                    salvar_enviados(enviados_hoje)
                if not ok:
                    falhas.append((o, arq, msg))
                time.sleep(random.uniform(4, 8))
            return falhas

        falhas = enviar_lista(envios)
        definitivas = [(o, m) for o, a_, m in falhas if "não tem WhatsApp" in m]
        de_novo = [(o, a_) for o, a_, m in falhas if "não tem WhatsApp" not in m]
        if de_novo:
            log(f"tentando de novo {len(de_novo)} que falharam")
            definitivas += [(o, m) for o, a_, m in enviar_lista(de_novo)]
        ctx.close()

        problemas += [(o["nome"], f"falha no envio: {m}") for o, m in definitivas]
        enviados = len(envios) - len(definitivas)
        log(f"RESUMO: {enviados} enviados, {len(problemas)} sem espelho (veja espelho_nao_enviados.txt)")
        with open("espelho_nao_enviados.txt", "w", encoding="utf-8") as f:
            f.write("\n".join(f"{n} | {m}" for n, m in problemas))


if __name__ == "__main__":
    main()