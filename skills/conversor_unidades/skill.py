# SKILL — conversor_unidades: comprimento, massa, volume, área, velocidade, tempo, dados e temperatura.

import unicodedata

# unidade -> (grandeza, fator para a unidade base)
UNIDADES = {}


def _registrar(grandeza, tabela):
    for nomes, fator in tabela:
        for n in nomes:
            UNIDADES[n] = (grandeza, fator)


_registrar("comprimento", [(("mm", "milimetro", "milimetros"), 0.001), (("cm", "centimetro", "centimetros"), 0.01),
                           (("m", "metro", "metros"), 1), (("km", "quilometro", "quilometros"), 1000),
                           (("in", "pol", "polegada", "polegadas"), 0.0254), (("ft", "pe", "pes"), 0.3048),
                           (("yd", "jarda", "jardas"), 0.9144), (("mi", "milha", "milhas"), 1609.344),
                           (("nmi", "milha nautica", "milhas nauticas"), 1852)])
_registrar("massa", [(("mg", "miligrama", "miligramas"), 0.001), (("g", "grama", "gramas"), 1),
                     (("kg", "quilo", "quilos", "quilograma", "quilogramas"), 1000), (("t", "tonelada", "toneladas"), 1e6),
                     (("oz", "onca", "oncas"), 28.349523125), (("lb", "libra", "libras"), 453.59237)])
_registrar("volume", [(("ml", "mililitro", "mililitros"), 0.001), (("l", "litro", "litros"), 1),
                      (("m3", "metro cubico", "metros cubicos"), 1000), (("xicara", "xicaras"), 0.24),
                      (("colher de sopa", "colheres de sopa"), 0.015), (("colher de cha", "colheres de cha"), 0.005),
                      (("gal", "galao", "galoes"), 3.785411784), (("fl oz",), 0.0295735295625)])
_registrar("area", [(("cm2",), 1e-4), (("m2", "metro quadrado", "metros quadrados"), 1),
                    (("km2", "quilometro quadrado", "quilometros quadrados"), 1e6), (("ha", "hectare", "hectares"), 1e4),
                    (("alqueire paulista", "alqueires paulistas"), 24200), (("acre", "acres"), 4046.8564224),
                    (("ft2", "pe quadrado", "pes quadrados"), 0.09290304)])
_registrar("velocidade", [(("m/s",), 1), (("km/h", "kmh"), 1 / 3.6), (("mph",), 0.44704), (("no", "nos", "kn"), 1852 / 3600)])
_registrar("tempo", [(("s", "seg", "segundo", "segundos"), 1), (("min", "minuto", "minutos"), 60),
                     (("h", "hora", "horas"), 3600), (("dia", "dias"), 86400), (("semana", "semanas"), 604800),
                     (("ano", "anos"), 31557600)])
_registrar("dados", [(("b", "byte", "bytes"), 1), (("kb", "kilobyte", "kilobytes"), 1000), (("mb", "megabyte", "megabytes"), 1e6),
                     (("gb", "gigabyte", "gigabytes"), 1e9), (("tb", "terabyte", "terabytes"), 1e12),
                     (("kib",), 1024), (("mib",), 1024 ** 2), (("gib",), 1024 ** 3), (("tib",), 1024 ** 4)])
TEMPERATURAS = {"c": "c", "celsius": "c", "°c": "c", "f": "f", "fahrenheit": "f", "°f": "f", "k": "k", "kelvin": "k"}


def _norm(u):
    u = unicodedata.normalize("NFKD", str(u)).encode("ascii", "ignore").decode().lower().strip()
    return u.replace("²", "2").replace("³", "3")


def _fmt(v):
    return f"{v:.6g}".replace(".", ",") if abs(v) < 1e15 else f"{v:.4e}"


def converterUnidade(valor, de, para):
    try:
        valor = float(str(valor).replace(",", "."))
    except ValueError:
        return "Erro: valor deve ser um número."
    a, b = _norm(de), _norm(para)
    if a in TEMPERATURAS and b in TEMPERATURAS:
        x, y = TEMPERATURAS[a], TEMPERATURAS[b]
        celsius = {"c": valor, "f": (valor - 32) * 5 / 9, "k": valor - 273.15}[x]
        if celsius < -273.15:
            return "Erro: abaixo do zero absoluto."
        resultado = {"c": celsius, "f": celsius * 9 / 5 + 32, "k": celsius + 273.15}[y]
        return f"{_fmt(valor)} {de} = {_fmt(resultado)} {para}"
    if a not in UNIDADES or b not in UNIDADES:
        desconhecida = de if a not in UNIDADES else para
        return f"Erro: não conheço a unidade '{desconhecida}'. Use, por exemplo: {', '.join(listarUnidades().split(', ')[:15])}..."
    (ga, fa), (gb, fb) = UNIDADES[a], UNIDADES[b]
    if ga != gb:
        return f"Erro: não dá para converter {ga} em {gb}."
    return f"{_fmt(valor)} {de} = {_fmt(valor * fa / fb)} {para}"


def listarUnidades():
    return ", ".join(sorted(set(UNIDADES) | set(TEMPERATURAS)))


QUANDO = r"convert|km|milha|quilo|grama|litro|metro|polegad|celsius|fahrenheit|graus|libra|[gmkt]b\b|xicara"   # palavras que ligam esta skill (ver skills.py)

FERRAMENTAS = [
    {"type": "function", "function": {
        "name": "converterUnidade",
        "description": "Converte entre unidades: comprimento, massa, volume (inclui xícara e colheres), área, "
                       "velocidade, tempo, dados (KB, MB, GiB...) e temperatura (C, F, K).",
        "parameters": {"type": "object", "properties": {
            "valor": {"type": "number"}, "de": {"type": "string", "description": "ex.: km, lb, °F, xicara"},
            "para": {"type": "string"}}, "required": ["valor", "de", "para"], "additionalProperties": False}}},
]
