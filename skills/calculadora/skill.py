# SKILL — calculadora: contas exatas, porcentagens e raízes.
# Mesmo molde do minicurso: funções Python + descrição das ferramentas.

import ast
import math
import operator

# 3. FUNÇÕES PYTHON
OPERACOES = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Pow: operator.pow,
    ast.Mod: operator.mod, ast.USub: operator.neg, ast.UAdd: operator.pos,
}
FUNCOES = {
    "raiz": math.sqrt, "sqrt": math.sqrt, "abs": abs, "round": round, "arredondar": round,
    "log": math.log, "ln": math.log, "log10": math.log10, "exp": math.exp,
    "sin": math.sin, "sen": math.sin, "cos": math.cos, "tan": math.tan, "tg": math.tan,
    "graus": math.degrees, "radianos": math.radians, "fatorial": math.factorial,
    "min": min, "max": max, "piso": math.floor, "teto": math.ceil,
}
CONSTANTES = {"pi": math.pi, "e": math.e}


def _avaliar(no):
    if isinstance(no, ast.Constant) and isinstance(no.value, (int, float)) and not isinstance(no.value, bool):
        return no.value
    if isinstance(no, ast.Name) and no.id in CONSTANTES:
        return CONSTANTES[no.id]
    if isinstance(no, ast.BinOp) and type(no.op) in OPERACOES:
        esquerda, direita = _avaliar(no.left), _avaliar(no.right)
        if isinstance(no.op, ast.Pow) and (abs(direita) > 1000 or abs(esquerda) > 1e100):
            raise ValueError("potência grande demais")
        return OPERACOES[type(no.op)](esquerda, direita)
    if isinstance(no, ast.UnaryOp) and type(no.op) in OPERACOES:
        return OPERACOES[type(no.op)](_avaliar(no.operand))
    if isinstance(no, ast.Call) and isinstance(no.func, ast.Name) and no.func.id in FUNCOES and not no.keywords:
        argumentos = [_avaliar(a) for a in no.args]
        if no.func.id == "fatorial" and (argumentos[0] > 500 or argumentos[0] != int(argumentos[0])):
            raise ValueError("fatorial só de inteiros até 500")
        if no.func.id == "fatorial":
            argumentos[0] = int(argumentos[0])
        return FUNCOES[no.func.id](*argumentos)
    raise ValueError("use números, + - * / // % **, pi, e e as funções " + ", ".join(sorted(FUNCOES)))


def _formatar(valor):
    if isinstance(valor, float):
        if valor.is_integer() and abs(valor) < 1e15:
            return str(int(valor))
        return f"{valor:.10g}"
    return str(valor)


def calcular(expressao):
    texto = str(expressao).replace("×", "*").replace("÷", "/").replace("^", "**")
    # vírgula decimal (3,5) vira ponto; vírgula entre argumentos de função continua valendo com espaço: max(1, 2)
    texto = "".join("." if c == "," and 0 < i < len(texto) - 1 and texto[i - 1].isdigit() and texto[i + 1].isdigit()
                    else c for i, c in enumerate(texto))
    try:
        return _formatar(_avaliar(ast.parse(texto, mode="eval").body))
    except ZeroDivisionError:
        return "Erro: divisão por zero."
    except (ValueError, SyntaxError, TypeError, OverflowError, IndexError) as erro:
        return f"Erro: expressão inválida ({erro})."


def porcentagem(valor, percentual, operacao="de"):
    """operacao: 'de' (x% de valor), 'aumentar', 'diminuir' ou 'quanto_e' (valor é quantos % de percentual)."""
    valor, percentual = float(valor), float(percentual)
    if operacao == "de":
        return _formatar(valor * percentual / 100)
    if operacao == "aumentar":
        return _formatar(valor * (1 + percentual / 100))
    if operacao == "diminuir":
        return _formatar(valor * (1 - percentual / 100))
    if operacao == "quanto_e":
        if percentual == 0:
            return "Erro: divisão por zero."
        return _formatar(valor / percentual * 100) + "%"
    return "Erro: operação deve ser de, aumentar, diminuir ou quanto_e."


# 4. DESCRIÇÃO DAS FERRAMENTAS
# "conta" liga só como substantivo ("faz a conta"), e não como verbo ("me conta uma curiosidade", "conta como foi")
QUANDO = (r"calcul|(?<!\bme )contas?\b(?!-me\b| (?:uma?s?|mais|sobre|como|outr[ao]s?|[ao]s?|algu\w+|que|quem|tudo|de novo)\b)"
          r"|quanto|porcent|por cento|raiz|som[ae]|vezes|divid|multiplic|\d+ *[-+*/x%^]")   # palavras que ligam esta skill (ver skills.py)

FERRAMENTAS = [{
    "type": "function",
    "function": {
        "name": "calcular",
        "description": "Calcula uma expressão matemática. Aceita + - * / // % ** (ou ^), parênteses, pi, e "
                       "e funções: raiz, abs, arredondar, log, log10, exp, sen, cos, tg, graus, radianos, "
                       "fatorial, min, max, piso, teto. Ex.: 'raiz(16) + 2^3'. Separe dois valores com vírgula e espaço: "
                       "max(3, 7), log(8, 2). Sem o espaço, a vírgula é decimal: 3,7.",
        "parameters": {
            "type": "object",
            "properties": {"expressao": {"type": "string", "description": "A expressão a calcular"}},
            "required": ["expressao"],
            "additionalProperties": False
        }
    }
}, {
    "type": "function",
    "function": {
        "name": "porcentagem",
        "description": "Cálculos de porcentagem: x% de um valor, aumentar ou diminuir um valor em x%, "
                       "ou quantos % um valor é de outro (operacao='quanto_e': valor é a parte, percentual é o total).",
        "parameters": {
            "type": "object",
            "properties": {
                "valor": {"type": "number"},
                "percentual": {"type": "number"},
                "operacao": {"type": "string", "enum": ["de", "aumentar", "diminuir", "quanto_e"]}
            },
            "required": ["valor", "percentual", "operacao"],
            "additionalProperties": False
        }
    }
}]
