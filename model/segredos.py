"""SEGREDOS — tira senhas, chaves de API, tokens, cartões e códigos de verificação do que vai para a nuvem.

Vale para todo pedido a um modelo que não é o deste PC. O histórico daqui não muda: só a cópia que sai. Na dúvida deixa passar,
porque tirar um telefone, uma data, um valor, um CEP ou um número de pedido estraga a resposta.
shortcut: uma senha que é uma palavra comum ("a senha é cachorro") só sai depois de ":" ou entre aspas; se incomodar, perguntar ao modelo local.
"""
import json
import re

TROCA = "[segredo que ficou neste PC]"
_V = r"(?!\[segredo)(?!https?:)([^\s\"'<>\\]{%s,}[^\s\"'<>\\.,;:!?)\]}])"         # um valor, sem a pontuação do fim
_E = r"[\"']?\s*(?::|=|->|\bé|\beh\b|\be\b(?=\s+\S*\d))\s*[\"'`]?"                # "é", ":" ou "=", com ou sem aspas
_QUAL = r"(?:\s+(?!(?:e|mas|que|porque|quando|se|ou|telefone|cep|cpf)\b)[^\s:=,.;?!\"']+){0,5}?"       # "do wifi de casa"
_SENHA = r"\b(?:contra-?)?(?:senhas?|password|passwd|pwd|passphrase)\b"

# de formato próprio: o texto inteiro sai
CHAVES = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)"
    r"|\b(?:gsk_|sk-|rk_live_|sk_live_|gh[pousr]_|github_pat_|glpat-|hf_|xox[abeprs]-|AIza|ya29\.|npg_|pplx-)[\w.-]{12,}"
    r"|\bAKIA[0-9A-Z]{16}\b|\beyJ[\w-]{8,}\.[\w-]{8,}(?:\.[\w-]+)?|\bG-\d{6}\b", re.S)
# um rótulo e o valor: só o valor sai (grupo 1). O segundo campo diz se o valor precisa ter cara de segredo
ROTULADOS = [(re.compile(p, re.I), conferir) for p, conferir in (
    (_SENHA + _QUAL + r"\s*[\"']?\s*(?:é|eh|e|:|=|->)?\s*[\"'`]([^\"'`\n]{3,64})[\"'`]", False),
    (_SENHA + _QUAL + _E + _V % 2, True),
    (_SENHA + r"[\"']?\s*[:=]\s*(?!obrigat|inv[áa]lid|incorret|errad|esquec|m[íi]nim|expirad|alterad|fraca|forte|nenhuma|vazi|nova|atual)"
              r"(?!\[segredo)([^\W\d_]{4,})\s*(?:$|[\n.,;])", False),
    (_SENHA + r"(?:\s+(?:d[aeo]|para?|pr[ao]|por|nova|wi-?fi|\w+)){0,3}?\s+" + _V % 5, "forte"),
    (_V % 3 + r"\s+(?:é|eh)\s+(?:a\s+)?(?:minha\s+|nova\s+|sua\s+)?senha\b", True),
    (r"\b(?:api[ _-]?key|chave\s+(?:(?:da|de|do)\s+)?(?:api|acesso|secreta|privada|groq|gemini|openai)|secret(?:[ _-]?key)?|client[ _-]?secret"
     r"|(?:access|refresh|auth)[ _-]?token|token|bearer)" + _QUAL + r"(?:" + _E + r"|\s+)" + _V % 11, "forte"),
    (r"\bc[óo]digo\s+(?:(?:de|do|da)\s+)?(?:verifica|confirma|segur|acesso|autentic|login|sms|whats|ativa|recupera)\w*[^\d\n]{0,30}?\b(\d[\d -]{1,8}\d)\b", False),
    (r"\bseu c[óo]digo(?:\s+(?:é|eh)|:)\s*(\d[\d -]{2,8}\d)\b", False),
    (r"\b(\d{4,8}) (?:é|eh) (?:o )?seu c[óo]digo\b", False),
    (r"\b(?:cvv|cvc|otp|2fa|pin)\b\s*(?:é|eh|:|=)?\s*(?<!\d)(\d{3,8})\b(?!\s*(?:%|reais|px))", False),
    (r"://[^\s/:@]+:([^\s/@]{3,})@", False),
)]
CARTAO = re.compile(r"(?<![\d.,-])(?:\d{4}([ -]?)\d{4}\1\d{4}\1\d{4}|3[47]\d{2}([ -]?)\d{6}\2\d{5}|3[068]\d{2}([ -]?)\d{6}\3\d{4})(?![\d-]|[.,]\d)")
NOME_DE_SEGREDO = re.compile(r"senha|password|passwd|\bpwd\b|api_?key|secret|^token$|access_?token", re.I)


def _pareceSegredo(valor, forte=False):
    """Tem número ou sinal no meio. forte: e também letra, para valores sem "é" nem ":" antes."""
    letra, numero = re.search(r"[^\W\d_]", valor), re.search(r"\d", valor)
    sinal = re.search(r"[@#$%&*!+=?_]", valor)
    if forte:
        return bool(letra and (numero or sinal))
    return bool(numero or sinal or re.search(r"[a-zà-ú][A-Z]", valor))


def _cartao(m):
    numeros = [int(c) for c in m[0] if c.isdigit()]
    soma = sum(n if i % 2 == 0 else (n * 2 - 9 if n > 4 else n * 2) for i, n in enumerate(reversed(numeros)))
    return TROCA if numeros[0] in (2, 3, 4, 5, 6) and soma % 10 == 0 else m[0]          # Luhn


def limpar(texto):
    """O texto sem os segredos. Repetir não muda nada."""
    texto = CARTAO.sub(_cartao, CHAVES.sub(TROCA, str(texto)))
    for padrao, conferir in ROTULADOS:
        def trocar(m):
            if "[segredo" in m[0] or conferir and not _pareceSegredo(m[1], conferir == "forte"):
                return m[0]
            inicio, fim = m.start(1) - m.start(), m.end(1) - m.start()
            return m[0][:inicio] + TROCA + m[0][fim:]
        texto = padrao.sub(trocar, texto)
    return texto


def _dentro(valor, nome=""):
    if isinstance(valor, str):
        return TROCA if valor and NOME_DE_SEGREDO.search(nome) else limpar(valor)
    if isinstance(valor, list):
        return [_dentro(v, nome) for v in valor]
    return {k: _dentro(v, k) for k, v in valor.items()} if isinstance(valor, dict) else valor


def _argumentos(texto):
    """Os dados de uma chamada de ferramenta são um JSON em texto, e precisam continuar sendo."""
    try:
        dados = json.loads(texto)
        limpos = _dentro(dados)
        return texto if limpos == dados else json.dumps(limpos, ensure_ascii=False)
    except (TypeError, ValueError):
        return limpar(texto or "")


def limparMensagens(mensagens):
    """Cópias das mensagens (formato da OpenAI) sem os segredos: textos, partes de texto e dados das ferramentas."""
    novas = []
    for m in mensagens:
        m, conteudo = dict(m), m.get("content")
        if isinstance(conteudo, str):
            m["content"] = limpar(conteudo)
        elif isinstance(conteudo, list):
            m["content"] = [{**p, "text": limpar(p["text"])} if isinstance(p, dict) and isinstance(p.get("text"), str) else p for p in conteudo]
        if m.get("tool_calls"):
            m["tool_calls"] = [{**c, "function": {**c["function"], "arguments": _argumentos(c["function"].get("arguments"))}} for c in m["tool_calls"]]
        novas.append(m)
    return novas
