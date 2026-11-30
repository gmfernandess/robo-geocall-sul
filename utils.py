import unicodedata


def normalizar(texto):
    """Maiúsculo, sem acento e sem espaços duplos (para comparar nomes)."""
    texto = unicodedata.normalize("NFKD", str(texto or ""))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return " ".join(texto.upper().split())