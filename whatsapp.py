import time
from datetime import datetime

import config
from config import PASTA_SESSAO_WHATSAPP

# Horários em que o amarelo sai como lembrete leve ("Opa, lembre de sincronizar").
# Se não existir no config.py, fica vazio e nada muda.
HORARIOS_LEMBRETE = getattr(config, "HORARIOS_LEMBRETE", [])

# True = o app do Geocall sincroniza sozinho depois da execução. Nesse caso as mensagens
# do amarelo não pedem mais "dar baixa e sincronizar", só avisam das ordens pendentes.
SINCRONIZACAO_AUTOMATICA = getattr(config, "SINCRONIZACAO_AUTOMATICA", False)

# Aviso final do dia (ex.: 17h30). Só serve para escrever o horário na mensagem.
HORA_AVISO_FINAL = getattr(config, "HORA_AVISO_FINAL", 17)
MINUTO_AVISO_FINAL = getattr(config, "MINUTO_AVISO_FINAL", 30)


def _ordem(n, adj=""):
    """1 -> '1 ordem pendente' / 2 -> '2 ordens pendentes'. Sem adj: '1 ordem' / '2 ordens'."""
    if n == 1:
        return f"1 ordem {adj}".strip()
    return f"{n} ordens {adj}s".strip() if adj else f"{n} ordens"


def _v(n, singular, plural):
    """Escolhe a forma do verbo: 1 -> singular, mais de 1 -> plural."""
    return singular if n == 1 else plural


def montar_mensagem(tipo, nome, d, primeira, conversou=False):
    """
    primeira=True : 1ª cobrança do tipo no dia (bom dia).
    conversou=True: já houve conversa com o oficial hoje (não dá bom dia de novo).
    Nos horários de HORARIOS_LEMBRETE, o amarelo sai como lembrete leve.
    """
    primeiro = nome.split()[0].title()
    lembrete = datetime.now().hour in HORARIOS_LEMBRETE
    v = d["verde_agua"]

    if tipo == "final":
        total = d["amarelo"] + d["verde_agua"]
        hora = f"{HORA_AVISO_FINAL}h{MINUTO_AVISO_FINAL:02d}"
        return (
            f"⚠️ AVISO FINAL, {primeiro}!\n"
            f"Passando para informar que, até as {hora}, ainda {_v(total, 'consta', 'constam')} "
            f"{_ordem(total, 'pendente')} sem sincronizar no seu app.\n"
            "As ordens que não forem sincronizadas serão encerradas e, caso não tenha sido "
            "realizada nenhuma sincronização, será registrada falta.\n"
            "Por favor, sincronize o aplicativo agora e não deixe nenhuma ordem presa na matrícula. Obrigado!"
        )

    if tipo == "verde_agua":
        n = v
        if primeira and conversou:
            return (
                f"Oi, {primeiro}! Passando só para avisar: você tem {_ordem(n, 'validada')} "
                "esperando para chegar no seu app. Sincroniza o aplicativo quando puder, por favor."
            )
        if primeira:
            return (
                f"Bom dia, {primeiro}! Aqui é o acompanhamento do Plano Diário.\n"
                f"Você tem {_ordem(n, 'validada')} esperando para chegar no seu app.\n"
                "Por favor, sincronize o aplicativo para começar o dia. Obrigado!"
            )
        return (
            f"⚠️ ALERTA, {primeiro}!\n"
            f"Você ainda tem {_ordem(n, 'validada')} que NÃO {_v(n, 'chegou', 'chegaram')} no seu app.\n"
            "Sincronize o aplicativo agora."
        )

    n = d["amarelo"]
    if SINCRONIZACAO_AUTOMATICA:
        if primeira and conversou:
            msg = f"Oi, {primeiro}! Passando só para avisar: você tem {_ordem(n, 'pendente')} de execução."
        elif primeira:
            msg = (
                f"Bom dia, {primeiro}! Aqui é o acompanhamento do Plano Diário.\n"
                f"Você tem {_ordem(n, 'pendente')} de execução no seu app. Bom trabalho!"
            )
        elif lembrete:
            msg = (
                f"Opa, {primeiro}! Só passando para lembrar: "
                f"{_v(n, 'falta', 'faltam')} {_ordem(n)} para executar."
            )
            if v:
                msg += (f"\nTem também {_ordem(v, 'validada')} que ainda não "
                        f"{_v(v, 'chegou', 'chegaram')} no seu app.")
            return msg
        else:
            msg = (
                f"⚠️ ALERTA, {primeiro}!\n"
                f"Ainda {_v(n, 'falta', 'faltam')} {_ordem(n)} para executar."
            )
    elif primeira and conversou:
        msg = (
            f"Oi, {primeiro}! Passando só para avisar: você tem {_ordem(n, 'pendente')} de execução. "
            "Conforme for executando, lembre de dar baixa e sincronizar o aplicativo."
        )
    elif primeira:
        msg = (
            f"Bom dia, {primeiro}! Aqui é o acompanhamento do Plano Diário.\n"
            f"Você tem {_ordem(n, 'pendente')} de execução no seu app.\n"
            "Conforme for executando, lembre de dar baixa e sincronizar o aplicativo. Bom trabalho!"
        )
    elif lembrete:
        msg = (
            f"Opa, {primeiro}! Só lembrando de dar baixa nos serviços que já fez "
            f"e sincronizar o aplicativo. {_v(n, 'Falta', 'Faltam')} {_ordem(n)} para executar."
        )
        if v:
            msg += (f"\nTem também {_ordem(v, 'validada')} que ainda não "
                    f"{_v(v, 'chegou', 'chegaram')} no seu app.")
        return msg
    else:
        msg = (
            f"⚠️ ALERTA, {primeiro}!\n"
            f"Ainda {_v(n, 'falta', 'faltam')} {_ordem(n)} para executar.\n"
            "Dê baixa nos serviços feitos e sincronize o aplicativo agora."
        )
    if v:
        msg += (f"\nAtenção: há também {_ordem(v, 'validada')} que ainda não "
                f"{_v(v, 'chegou', 'chegaram')} ao seu app.")
    return msg


def abrir_whatsapp(p, sessao=None):
    """
    Abre o WhatsApp Web com sessão salva (QR code só na primeira vez).
    sessao=None usa a pasta padrão. sessao="ana" usa uma pasta própria (um número por controlador).
    """
    pasta = PASTA_SESSAO_WHATSAPP if not sessao else f"{PASTA_SESSAO_WHATSAPP}_{sessao}"
    ctx = p.chromium.launch_persistent_context(pasta, headless=False, locale="pt-BR")
    wpp = ctx.pages[0] if ctx.pages else ctx.new_page()
    wpp.goto("https://web.whatsapp.com/")
    print("   Se aparecer o QR code, escaneie com o celular (2 minutos)...")
    wpp.locator("#pane-side").wait_for(state="visible", timeout=120000)
    return ctx, wpp


def _numero_invalido(wpp):
    """True se o WhatsApp mostrou o aviso de número sem conta."""
    try:
        return wpp.evaluate("""() => {
            const txt = (document.body.innerText || '').toLowerCase();
            return txt.includes('inválido') || txt.includes('invalido')
                || txt.includes('não está no whatsapp')
                || txt.includes('not on whatsapp')
                || txt.includes('invalid');
        }""")
    except Exception:
        return False


def _fechar_aviso(wpp):
    """Fecha o pop-up de erro (botão OK) sem recarregar a página."""
    try:
        wpp.keyboard.press("Escape")
        botao = wpp.get_by_role("button", name="OK")
        if botao.count() > 0:
            botao.first.click(timeout=2000)
    except Exception:
        pass


def _abrir_conversa(wpp, url, trecho):
    """Devolve 'ok', 'invalido' ou 'falhou'."""
    try:
        wpp.evaluate("""(u) => {
            const a = document.createElement('a');
            a.href = u;
            document.body.appendChild(a);
            a.click();
            a.remove();
        }""", url)
    except Exception:
        return "falhou"

    limite = time.time() + 15
    while time.time() < limite:
        try:
            if wpp.evaluate(
                """(t) => {
                    const c = document.querySelector("footer div[contenteditable='true']");
                    return !!c && c.innerText.includes(t);
                }""", trecho):
                return "ok"
        except Exception:
            pass
        if _numero_invalido(wpp):
            return "invalido"
        wpp.wait_for_timeout(400)
    return "falhou"


def conversou_hoje(wpp):
    """True se a conversa aberta já tem alguma mensagem de hoje (de qualquer pessoa)."""
    hoje = datetime.now().strftime("%d/%m/%Y")
    try:
        return bool(wpp.evaluate("""(d) => {
            const porData = [...document.querySelectorAll('[data-pre-plain-text]')]
                .some(e => (e.getAttribute('data-pre-plain-text') || '').includes(d));
            if (porData) return true;
            const main = document.querySelector('#main');
            return !!main && /(^|\\n)\\s*hoje\\s*(\\n|$)/i.test(main.innerText || '');
        }""", hoje))
    except Exception:
        return False


def enviar_whatsapp(wpp, telefone, texto):
    """
    Devolve True se enviou. Se o número não tem WhatsApp, devolve False rápido.
    texto: uma string, ou uma função(conversou_hoje) -> string.
    """
    url = f"https://web.whatsapp.com/send?phone={telefone}"

    resultado = _abrir_conversa(wpp, url, "") if "web.whatsapp.com" in wpp.url else "falhou"

    if resultado == "invalido":
        print("   número não está cadastrado no WhatsApp")
        _fechar_aviso(wpp)
        return False

    if resultado == "falhou":
        # fallback: recarrega a página uma vez
        wpp.goto(url)
        limite = time.time() + 30
        achou = False
        while time.time() < limite:
            if wpp.locator("footer div[contenteditable='true']").count() > 0:
                achou = True
                break
            if _numero_invalido(wpp):
                print("   número não está cadastrado no WhatsApp")
                _fechar_aviso(wpp)
                return False
            wpp.wait_for_timeout(500)
        if not achou:
            return False

    wpp.wait_for_timeout(1500)  # deixa o histórico da conversa carregar
    conversou = conversou_hoje(wpp)
    if conversou:
        print("   (já conversaram hoje)")
    if callable(texto):
        texto = texto(conversou)

    caixa = wpp.locator("footer div[contenteditable='true']").first
    caixa.click()
    linhas = texto.split("\n")
    for i, linha in enumerate(linhas):
        wpp.keyboard.insert_text(linha)
        if i < len(linhas) - 1:
            wpp.keyboard.press("Shift+Enter")
    wpp.wait_for_timeout(500)
    caixa.press("Enter")
    wpp.wait_for_timeout(1500)
    return True