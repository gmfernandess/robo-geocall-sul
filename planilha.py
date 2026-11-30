from openpyxl import load_workbook

from config import ARQUIVO_PLANILHA
from utils import normalizar

# Quem tiver uma dessas palavras na célula TELEFONE não recebe cobrança.
PALAVRAS_NAO_COBRAR = ["IRREGULARIDADE"]


def _nome_sessao(valor):
    """'Ana Paula' -> 'anapaula' (vira parte do nome da pasta da sessão do WhatsApp)."""
    return "".join(c for c in str(valor or "").strip().lower() if c.isalnum())


def carregar_telefones(caminho=ARQUIVO_PLANILHA):
    """Lê a planilha -> {MATRICULA: {"nome": ..., "telefone": ..., "controlador": ...}}"""
    ws = load_workbook(caminho, data_only=True).active
    linhas = ws.iter_rows(values_only=True)
    cab = [normalizar(c) for c in next(linhas)]
    i_nome = cab.index("NOME")
    i_mat = cab.index("MATRICULA")
    i_tel = cab.index("TELEFONE")
    i_ctrl = cab.index("CONTROLADOR") if "CONTROLADOR" in cab else None

    telefones = {}
    for linha in linhas:
        nome = str(linha[i_nome] or "").strip()
        matricula = normalizar(linha[i_mat])
        valor = linha[i_tel]
        if isinstance(valor, float):
            valor = int(valor)

        # marcados para não cobrar (ex.: "IRREGULARIDADE - 11999999999")
        texto_tel = normalizar(str(valor or ""))
        if any(p in texto_tel for p in PALAVRAS_NAO_COBRAR):
            continue

        digitos = "".join(c for c in str(valor or "") if c.isdigit())

        if len(matricula) < 3:            # vazio ou "-"
            continue
        if len(digitos) in (10, 11):      # DDD + número -> acrescenta 55
            digitos = "55" + digitos
        if len(digitos) not in (12, 13):  # #N/D ou número inválido
            continue
        controlador = _nome_sessao(linha[i_ctrl]) if i_ctrl is not None else ""
        telefones[matricula] = {"nome": nome or matricula, "telefone": digitos,
                                "controlador": controlador}
    return telefones