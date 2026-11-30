import time
from datetime import datetime, timedelta

from config import URL, USUARIO, SENHA, COR_VERDE_AGUA, COR_AMARELO


def esperar_texto_em_qualquer_frame(page, texto, timeout=30000):
    limite = time.time() + timeout / 1000
    while time.time() < limite:
        for f in page.frames:
            try:
                if f.get_by_text(texto).count() > 0:
                    return f
            except Exception:
                pass
        page.wait_for_timeout(500)
    raise TimeoutError(f"Texto '{texto}' não apareceu em nenhum frame")


def fazer_login(page):
    frame = page.frame_locator("iframe[name='mainFrame']")
    campo_user = frame.locator("input[type='text']")
    campo_user.wait_for(state="visible", timeout=10000)
    campo_user.fill(USUARIO)
    campo_senha = frame.locator("input[type='password']")
    campo_senha.fill(SENHA)
    campo_senha.press("Enter")
    frame.get_by_text("Planejamento", exact=True).first.wait_for(state="visible", timeout=30000)


def abrir_plano_diario(page, dias_a_frente=0):
    """Abre o Plano Diário do dia (hoje + dias_a_frente) e clica em Busca."""
    frame = page.frame_locator("iframe[name='mainFrame']")
    frame.get_by_text("Planejamento", exact=True).first.click()
    frame.get_by_text("Plano Diário", exact=True).click(force=True)

    hoje = datetime.now()
    data_alvo = (hoje + timedelta(days=dias_a_frente)).strftime("%d/%m/%Y")
    campo_data = frame.locator(f"input[value*='/{hoje.year}'], input[name*='data']").first
    campo_data.wait_for(state="visible", timeout=15000)
    if data_alvo not in campo_data.input_value():
        if dias_a_frente == 0:
            campo_data.fill(data_alvo)
        else:
            def _data_ok():
                return data_alvo in campo_data.input_value()

            # 1) preenche o texto inteiro e sai do campo, para a tela registrar a mudança
            campo_data.click()
            campo_data.press("Control+A")
            campo_data.fill(data_alvo)
            campo_data.press("Tab")
            page.wait_for_timeout(800)
            if not _data_ok():
                # 2) campo com máscara: apaga e digita só os números (a máscara põe as barras)
                campo_data.click()
                campo_data.press("Control+A")
                campo_data.press("Backspace")
                campo_data.type(data_alvo.replace("/", ""), delay=80)
                campo_data.press("Tab")
                page.wait_for_timeout(800)
            if not _data_ok():
                raise RuntimeError(f"não consegui colocar a data {data_alvo} no Plano Diário "
                                   f"(campo ficou com '{campo_data.input_value()}')")
    print(f"   Data do Plano Diário: {campo_data.input_value()}")

    botao_busca = frame.get_by_text("Busca", exact=True).last
    for tentativa in range(1, 4):
        print(f"   Clicando em Busca (tentativa {tentativa})...")
        try:
            botao_busca.wait_for(state="visible", timeout=15000)
            page.wait_for_timeout(1000)
            botao_busca.click(force=True, timeout=5000)
        except Exception:
            print("   Botão Busca não está mais na tela; só aguardando a grade...")
        try:
            esperar_texto_em_qualquer_frame(page, "Status progresso", timeout=60000)
            return
        except TimeoutError:
            print("   A grade não apareceu, tentando de novo...")
    raise TimeoutError("A busca não carregou a grade depois de 3 tentativas")


def ler_cores_por_oficial(frame):
    """Devolve {nome: {"verde_agua": n, "amarelo": n}} das linhas visíveis."""
    return frame.evaluate("""([corAgua, corAmarelo]) => {
        const out = {};
        document.querySelectorAll('tr.tvRow').forEach(tr => {
            const rotulo = tr.querySelector('.ciat-CellTitleLabel');
            if (!rotulo) return;
            const nome = rotulo.innerText.trim();
            if (!nome) return;
            let agua = 0, amarelo = 0;
            tr.querySelectorAll('div').forEach(d => {
                const c = getComputedStyle(d).backgroundColor;
                if (c === corAgua) agua++;
                else if (c === corAmarelo) amarelo++;
            });
            out[nome] = {verde_agua: agua, amarelo: amarelo};
        });
        return out;
    }""", [COR_VERDE_AGUA, COR_AMARELO])


def ler_com_rolagem(page):
    """Rola a grade e lê TODOS os oficiais (o filtro é feito depois)."""
    total = {}
    for f in page.frames:
        if f.locator("tr.tvRow").count() == 0:
            continue
        sem_novidade = 0
        for _ in range(60):
            antes = len(total)
            total.update(ler_cores_por_oficial(f))
            sem_novidade = sem_novidade + 1 if len(total) == antes else 0
            if sem_novidade >= 3:
                break
            f.evaluate("""() => {
                const linhas = document.querySelectorAll('tr.tvRow');
                if (linhas.length) linhas[linhas.length - 1].scrollIntoView();
            }""")
            page.wait_for_timeout(800)
        break
    return total


def ler_oficiais(p):
    """Abre o navegador, entra no Geocall, lê tudo e fecha. Devolve o dicionário."""
    browser = p.chromium.launch(headless=False)
    page = browser.new_page()
    try:
        print("1. Acessando o portal...")
        page.goto(URL)
        print("2. Fazendo login...")
        fazer_login(page)
        print("3. Abrindo o Plano Diário...")
        abrir_plano_diario(page)
        print("4. Lendo as cores dos oficiais...")
        page.wait_for_timeout(3000)
        return ler_com_rolagem(page)
    except Exception:
        page.screenshot(path="erro.png")
        raise
    finally:
        browser.close()


def fechar_popup(page):
    """Fecha o pop-up 'Operação executada' se estiver aberto."""
    for fr in page.frames:
        try:
            t = fr.get_by_text("Operação executada", exact=True)
            if t.count() == 0 or not t.first.is_visible():
                continue
            page.keyboard.press("Escape")
            page.wait_for_timeout(400)
            if not t.first.is_visible():
                return True
            barra = t.first.evaluate_handle("""el => {
                let n = el;
                while (n && n.getBoundingClientRect().width < 300) n = n.parentElement;
                return n;
            }""").as_element()
            if barra:
                box = barra.bounding_box()
                barra.click(position={"x": box["width"] - 16, "y": box["height"] / 2}, timeout=3000)
                page.wait_for_timeout(400)
            return True
        except Exception:
            continue
    return False


def validar_dia(page, permitidos, de_verdade):
    """Valida os oficiais com lilás que estão em 'permitidos'. Tenta de novo os que falharam.
    Devolve lista de (nome, blocos_lilas, resultado)."""
    from config import COR_LILAS, MAX_VALIDACOES
    from utils import normalizar

    JS_LER = """(cor) => {
        const out = {};
        document.querySelectorAll('tr.tvRow').forEach(tr => {
            const r = tr.querySelector('.ciat-CellTitleLabel');
            if (!r) return;
            let n = 0;
            tr.querySelectorAll('div').forEach(d => {
                if (getComputedStyle(d).backgroundColor === cor) n++;
            });
            out[r.innerText.trim()] = n;
        });
        return out;
    }"""

    JS_BARRA = """(nome) => {
        for (const tr of document.querySelectorAll('tr.tvRow')) {
            const r = tr.querySelector('.ciat-CellTitleLabel');
            if (!r || r.innerText.trim() !== nome) continue;
            tr.scrollIntoView({block: 'center'});
            for (const d of tr.querySelectorAll('div')) {
                if (getComputedStyle(d).backgroundColor === 'rgb(0, 204, 51)') return d;
            }
        }
        return null;
    }"""

    resultados = []
    for f in page.frames:
        if f.locator("tr.tvRow").count() == 0:
            continue

        def tentar(alvo):
            """Devolve (status, motivo): status = ok, falha ou outro."""
            try:
                fechar_popup(page)
                page.keyboard.press("Escape")
                page.wait_for_timeout(300)
                item = None
                for _ in range(2):
                    el = f.evaluate_handle(JS_BARRA, alvo).as_element()
                    if el is None:
                        return "falha", "barra verde não achada"
                    page.wait_for_timeout(300)
                    el.click(button="right", timeout=5000)
                    page.wait_for_timeout(700)
                    cand = f.get_by_text("Validar Dia", exact=True)
                    if cand.count() >= 1:
                        item = cand
                        break
                    page.keyboard.press("Escape")
                    page.wait_for_timeout(300)
                if item is None:
                    return "falha", "menu sem 'Validar Dia'"

                antes = f.evaluate(JS_LER, COR_LILAS)
                item.first.click(timeout=5000)
                ok = False
                for _ in range(90):                  # até ~45 s
                    page.wait_for_timeout(500)
                    fechar_popup(page)
                    if f.evaluate(JS_LER, COR_LILAS).get(alvo, -1) == 0:
                        ok = True
                        break
                fechar_popup(page)
                depois = f.evaluate(JS_LER, COR_LILAS)
                outros = [n for n, c in antes.items()
                          if n != alvo and c > 0 and depois.get(n, -1) == 0]
                if outros:
                    return "outro", str(outros)
                return ("ok", "") if ok else ("falha", "sem confirmação")
            except Exception as e:
                try:
                    page.keyboard.press("Escape")
                    fechar_popup(page)
                except Exception:
                    pass
                return "falha", f"ERRO: {str(e)[:100]}"

        feitos, vistos, pendentes = set(), set(), []
        sem_novidade, falhas_seguidas = 0, 0

        # 1ª passada: valida conforme os oficiais aparecem na grade
        while len(feitos) < MAX_VALIDACOES:
            achados = f.evaluate(JS_LER, COR_LILAS)
            alvo = next((n for n, c in achados.items()
                         if c > 0 and n not in feitos
                         and not n.upper().startswith("TH ")
                         and normalizar(n) in permitidos), None)

            if alvo is None:
                novos = set(achados) - vistos
                vistos |= set(achados)
                sem_novidade = 0 if novos else sem_novidade + 1
                if sem_novidade >= 3:
                    break
                f.evaluate("""() => {
                    const l = document.querySelectorAll('tr.tvRow');
                    if (l.length) l[l.length - 1].scrollIntoView();
                }""")
                page.wait_for_timeout(800)
                continue

            feitos.add(alvo)
            blocos = achados[alvo]
            if not de_verdade:
                resultados.append((alvo, blocos, "SIMULADO"))
                continue

            status, motivo = tentar(alvo)
            if status == "outro":
                resultados.append((alvo, blocos, f"VALIDOU OUTRO: {motivo}"))
                resultados.append(("-", 0, "PARADO: validação na linha errada"))
                return resultados
            if status == "ok":
                resultados.append((alvo, blocos, "VALIDADO"))
                falhas_seguidas = 0
            else:
                pendentes.append((alvo, blocos, motivo))
                falhas_seguidas += 1
                if falhas_seguidas >= 5:
                    resultados.append(("-", 0, "PARADO: 5 falhas seguidas"))
                    break

        # 2ª passada: tenta de novo quem falhou
        if de_verdade and pendentes and falhas_seguidas < 5:
            fechar_popup(page)
            page.wait_for_timeout(3000)
            for alvo, blocos, motivo in pendentes:
                status, motivo2 = tentar(alvo)
                if status == "outro":
                    resultados.append((alvo, blocos, f"VALIDOU OUTRO: {motivo2}"))
                    resultados.append(("-", 0, "PARADO: validação na linha errada"))
                    return resultados
                if status == "ok":
                    resultados.append((alvo, blocos, "VALIDADO (2ª tentativa)"))
                else:
                    resultados.append((alvo, blocos, f"FALHOU: {motivo} / {motivo2}"))
        else:
            for alvo, blocos, motivo in pendentes:
                resultados.append((alvo, blocos, f"FALHOU: {motivo}"))

        print(f"Oficiais processados: {len(feitos)}")
        return resultados
    return resultados