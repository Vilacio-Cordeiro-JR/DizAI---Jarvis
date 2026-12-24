"""Os feriados nacionais do Brasil, calculados aqui (sem internet). Usados pela skill datas e pelo calendário do relógio."""
from datetime import date, timedelta


def pascoa(ano):
    """Algoritmo de Meeus/Jones/Butcher (calendário gregoriano)."""
    a, b, c = ano % 19, ano // 100, ano % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mes = (h + l - 7 * m + 114) // 31
    dia = ((h + l - 7 * m + 114) % 31) + 1
    return date(ano, mes, dia)


def feriados(ano):
    """[(data, nome, tipo)] do ano, em ordem."""
    p = pascoa(ano)
    lista = [
        (date(ano, 1, 1), "Confraternização Universal", "nacional"),
        (p - timedelta(days=48), "Carnaval (segunda)", "ponto facultativo"),
        (p - timedelta(days=47), "Carnaval (terça)", "ponto facultativo"),
        (p - timedelta(days=2), "Sexta-feira Santa", "nacional"),
        (p, "Páscoa", "domingo"),
        (date(ano, 4, 21), "Tiradentes", "nacional"),
        (date(ano, 5, 1), "Dia do Trabalho", "nacional"),
        (p + timedelta(days=60), "Corpus Christi", "ponto facultativo"),
        (date(ano, 9, 7), "Independência do Brasil", "nacional"),
        (date(ano, 10, 12), "Nossa Senhora Aparecida", "nacional"),
        (date(ano, 11, 2), "Finados", "nacional"),
        (date(ano, 11, 15), "Proclamação da República", "nacional"),
        (date(ano, 12, 25), "Natal", "nacional"),
    ]
    if ano >= 2024:
        lista.append((date(ano, 11, 20), "Dia Nacional de Zumbi e da Consciência Negra", "nacional"))
    return sorted(lista)
