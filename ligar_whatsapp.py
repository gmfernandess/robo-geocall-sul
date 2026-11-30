"""Liga o WhatsApp de um controlador (escaneia o QR uma vez).
Uso:  python ligar_whatsapp.py ana
"""
import sys

from playwright.sync_api import sync_playwright

from whatsapp import abrir_whatsapp

nome = sys.argv[1] if len(sys.argv) > 1 else None
with sync_playwright() as p:
    ctx, wpp = abrir_whatsapp(p, nome)
    input("WhatsApp conectado. Pressione Enter para fechar...")
    ctx.close()