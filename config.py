import os
from dotenv import load_dotenv

load_dotenv("credenciais.env")

# --- Geocall ---
URL = "http://geoprd.sabesp.com.br/sabespwfm/"
USUARIO = os.getenv("GEOCALL_USER")
SENHA = os.getenv("GEOCALL_PASS")

# --- Cores dos blocos ---
COR_LILAS = "rgb(186, 170, 255)"       # não validado pelo controlador
COR_VERDE_AGUA = "rgb(51, 255, 204)"   # validado, oficial não sincronizou
COR_AMARELO = "rgb(255, 221, 0)"       # sincronizado, pendente de execução

# --- Validação do dia (lilás) ---
VALIDAR_DE_VERDADE = True   # False = só simula (abre o menu e registra). Vire True depois de acompanhar.
MAX_VALIDACOES = 150          # limite por rodada

# --- Arquivos ---
ARQUIVO_PLANILHA = "telefones.xlsx"
PASTA_SESSAO_WHATSAPP = "sessao_whatsapp"

# --- Modo teste ---
# Com um número aqui (55 + DDD + número), TODAS as mensagens vão só para ele.
# Deixe "" para enviar aos oficiais de verdade.
TELEFONE_TESTE = ""
MAX_ENVIOS_TESTE = 3

# True = manda mesmo sem verde água (só funciona junto com TELEFONE_TESTE)
FORCAR_ENVIO_TESTE = False

# --- Execução automática ---
MODO_AUTOMATICO = True          # True = nunca pede Enter
ARQUIVO_REGISTRO = "cobrancas.json"
DIAS_ATIVOS = [0, 1, 2, 3, 4, 5]   # segunda a sabado (0 = segunda ... 6 = domingo)

# --- Espelho ---
# 1 = o espelho enviado à noite é o do dia seguinte (Sul). 0 = espelho do próprio dia.
# DIAS_ATIVOS vale para o dia do espelho: domingo 19h envia a segunda; sábado 19h (domingo) não envia.
DIAS_A_FRENTE = 1

# --- Quando cobrar cada tipo (hora cheia) ---
HORARIOS_VERDE_AGUA = [8, 9]               # validado, não sincronizou
HORARIOS_AMARELO = [11, 13, 15, 17]    # dar baixa e sincronizar de novo

# Horários do amarelo em que a mensagem é um lembrete leve ("Opa, lembre de sincronizar"),
# sem alerta e sem bom dia.
HORARIOS_LEMBRETE = [13, 15]

# Aviso final do dia (vai para quem ainda tem ordem sem sincronizar)
HORA_AVISO_FINAL = 17
MINUTO_AVISO_FINAL = 30

# True = o app do Geocall sincroniza sozinho depois da execução (em teste).
# As mensagens do amarelo deixam de pedir "dar baixa e sincronizar".
SINCRONIZACAO_AUTOMATICA = True

# Para testar fora do horário: "verde_agua" ou "amarelo". Deixe "" no uso normal.
TIPO_FORCADO = ""