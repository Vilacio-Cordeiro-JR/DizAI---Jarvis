"""TEXTO — o que todo mundo usa para comparar e escrever português: sem acento, dias da semana e meses."""
import unicodedata

DIAS_SEMANA = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]


def semAcento(texto):
    """Minúsculo e sem acento, para comparar o que a pessoa disse."""
    return "".join(c for c in unicodedata.normalize("NFD", str(texto).lower()) if unicodedata.category(c) != "Mn")
