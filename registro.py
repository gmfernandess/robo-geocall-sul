import json
import os
from datetime import datetime

from config import ARQUIVO_REGISTRO


def _carregar():
    if not os.path.exists(ARQUIVO_REGISTRO):
        return {}
    try:
        with open(ARQUIVO_REGISTRO, encoding="utf-8") as arq:
            return json.load(arq)
    except Exception:
        return {}


def ja_cobrado(slot):
    """slot = tipo|matricula|data hora. True se já foi enviado nesse horário."""
    return slot in _carregar()


def registrar(slot):
    hoje = datetime.now().strftime("%Y-%m-%d")
    # guarda só os registros de hoje, para o arquivo não crescer
    dados = {k: v for k, v in _carregar().items() if k.split("|")[-1].startswith(hoje)}
    dados[slot] = datetime.now().isoformat(timespec="seconds")
    with open(ARQUIVO_REGISTRO, "w", encoding="utf-8") as arq:
        json.dump(dados, arq, ensure_ascii=False, indent=2)