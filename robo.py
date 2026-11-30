import random
import time
from datetime import datetime

from playwright.sync_api import sync_playwright

import config

from config import (TELEFONE_TESTE, MAX_ENVIOS_TESTE, FORCAR_ENVIO_TESTE,
                    MODO_AUTOMATICO, DIAS_ATIVOS, TIPO_FORCADO,
                    HORARIOS_VERDE_AGUA, HORARIOS_AMARELO)
from utils import normalizar
from geocall import ler_oficiais
from planilha import carregar_telefones
from registro import ja_cobrado, registrar
from whatsapp import abrir_whatsapp, enviar_whatsapp, montar_mensagem

# Aviso final do dia (ex.: 17h30): vai para quem ainda tem ordem sem sincronizar.
HORA_AVISO_FINAL = getattr(config, "HORA_AVISO_FINAL", None)
MINUTO_AVISO_FINAL = getattr(config, "MINUTO_AVISO_FINAL", 30)

NOMES = {"verde_agua": "VERDE ÁGUA (não sincronizou)",
         "amarelo": "AMARELO (dar baixa e sincronizar)",
         "final": "AVISO FINAL (ainda sem sincronizar)"}


def pausar(msg="Pressione Enter para fechar..."):
    if not MODO_AUTOMATICO:
        input(msg)


def tipo_da_hora(hora, minuto=0):
    if TIPO_FORCADO:
        return TIPO_FORCADO
    # aviso final: roda na hora marcada, perto do minuto marcado (ex.: 17h30)
    if (HORA_AVISO_FINAL is not None and hora == HORA_AVISO_FINAL
            and minuto >= MINUTO_AVISO_FINAL - 15):
        return "final"
    if hora in HORARIOS_VERDE_AGUA:
        return "verde_agua"
    if hora in HORARIOS_AMARELO:
        return "amarelo"
    return None


def _pendencia(d, tipo):
    """Quantas ordens contam para este tipo de cobrança."""
    if tipo == "final":
        return d["amarelo"] + d["verde_agua"]
    return d[tipo]


def eh_primeira(tipo, hora):
    """True na primeira cobrança do dia daquele tipo (mensagem de bom dia)."""
    if tipo == "final":
        return False
    horarios = HORARIOS_VERDE_AGUA if tipo == "verde_agua" else HORARIOS_AMARELO
    return hora == min(horarios)


def decidir_quem_cobrar(dados, telefones, tipo, agora):
    dados_norm = {normalizar(n): (n, d) for n, d in dados.items()}
    a_cobrar, nao_achou, sem_pendencia, repetidos = [], [], [], []

    for chave, info in telefones.items():
        if chave not in dados_norm:
            nao_achou.append(f'{info["nome"]} ({chave})')
            continue
        _, d = dados_norm[chave]
        if _pendencia(d, tipo) > 0 or (FORCAR_ENVIO_TESTE and TELEFONE_TESTE):
            slot = f"{tipo}|{chave}|{agora:%Y-%m-%d %H}"
            if TELEFONE_TESTE or not ja_cobrado(slot):
                a_cobrar.append((slot, info["nome"], info["telefone"], d, info.get("controlador", "")))
            else:
                repetidos.append(info["nome"])
        else:
            sem_pendencia.append(info["nome"])

    sem_planilha = [n for n in dados if normalizar(n) not in telefones]

    print(f"\nNA PLANILHA, MAS NÃO ACHEI NA TELA ({len(nao_achou)}):")
    for x in nao_achou:
        print("   -", x)
    print(f"\nNA TELA, MAS SEM TELEFONE NA PLANILHA ({len(sem_planilha)}):")
    for x in sem_planilha:
        print("   -", x)
    print(f"\nSEM {NOMES[tipo]} ({len(sem_pendencia)})")
    print(f"\nJÁ COBRADOS NESTE HORÁRIO ({len(repetidos)}):")
    for x in repetidos:
        print("   -", x)
    print(f"\nA COBRAR ({len(a_cobrar)}):")
    for _, nome, _, d, ctrl in a_cobrar:
        print("   -", nome, d, f"[{ctrl}]" if ctrl else "")
    print()
    return a_cobrar


def _fazer_texto(tipo, nome, d, primeira, teste):
    """Monta o texto só depois de abrir a conversa (para saber se já conversaram hoje)."""
    def montar(conversou):
        texto = montar_mensagem(tipo, nome, d, primeira, conversou)
        if teste:
            texto = f"[TESTE - seria enviado para {nome}]\n" + texto
        return texto
    return montar


def enviar_cobrancas(p, a_cobrar, tipo, primeira):
    # agrupa por controlador: cada um tem a sua sessão de WhatsApp ("" = sessão padrão)
    grupos = {}
    for item in a_cobrar:
        ctrl = "" if TELEFONE_TESTE else item[4]
        grupos.setdefault(ctrl, []).append(item)

    for ctrl, itens in grupos.items():
        print(f"5. Abrindo o WhatsApp Web ({ctrl or 'sessão padrão'})...")
        try:
            ctx, wpp = abrir_whatsapp(p, ctrl or None)
        except Exception as e:
            print(f"   não consegui abrir o WhatsApp de {ctrl or 'padrão'}: {str(e)[:100]}")
            print("   (esses oficiais não foram cobrados e serão tentados na próxima rodada)")
            continue
        for slot, nome, tel, d, _ in itens:
            texto = _fazer_texto(tipo, nome, d, primeira, bool(TELEFONE_TESTE))
            destino = TELEFONE_TESTE or tel
            try:
                ok = enviar_whatsapp(wpp, destino, texto)
            except Exception as e:
                ok = False
                print(f"   erro: {e}")
            print(f"   {'OK enviado' if ok else 'FALHOU'}: {nome} -> {destino}")
            if not ok:
                with open("numeros_com_falha.txt", "a", encoding="utf-8") as f:
                    f.write(f"{datetime.now():%d/%m/%Y %H:%M} | {nome} | {destino}\n")
            if ok and not TELEFONE_TESTE:
                registrar(slot)
            time.sleep(random.randint(4, 8))
        ctx.close()
    pausar()


def main():
    agora = datetime.now()
    print(f"=== Execução {agora:%d/%m/%Y %H:%M} ===")

    if MODO_AUTOMATICO and not TIPO_FORCADO and agora.weekday() not in DIAS_ATIVOS:
        print("Dia sem cobrança. Encerrando.")
        return

    tipo = tipo_da_hora(agora.hour, agora.minute)
    if tipo is None:
        print(f"Às {agora.hour}h não há cobrança programada. Encerrando.")
        return
    print(f"Cobrança deste horário: {NOMES[tipo]}")

    telefones = carregar_telefones()
    print(f"Oficiais com telefone válido na planilha: {len(telefones)}")
    if TELEFONE_TESTE:
        print(f"MODO TESTE: tudo será enviado para {TELEFONE_TESTE}")

    with sync_playwright() as p:
        try:
            dados = ler_oficiais(p)
        except Exception as e:
            print(f"ERRO ao ler o Geocall: {e}")
            pausar()
            return
        print(f"Oficiais lidos na tela: {len(dados)}")

        a_cobrar = decidir_quem_cobrar(dados, telefones, tipo, agora)
        if not a_cobrar:
            print("Ninguém para cobrar agora.")
            return
        if TELEFONE_TESTE:
            a_cobrar = a_cobrar[:MAX_ENVIOS_TESTE]

        enviar_cobrancas(p, a_cobrar, tipo, eh_primeira(tipo, agora.hour))


if __name__ == "__main__":
    main()