# CONFERE O QUE O CLAUDE ESCREVEU — antes de desenhar. Aqui não há Qt: só texto e contas.
#
# O arquivo vem de um modelo e pode vir errado ou grande demais: nada nele pode apontar para fora (endereço, arquivo, script) nem pedir
# um desenho que não acaba. ErroMidia diz o que está errado em uma frase que serve para a pessoa e para o Claude corrigir.

import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path


class ErroMidia(ValueError):
    pass


# ---------- SVG ----------
# o que o QtSvg desenha de verdade. clipPath, symbol e filter ele ignora calado, e o desenho sairia errado
ELEMENTOS = {"svg", "g", "defs", "title", "desc", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text", "tspan",
             "linearGradient", "radialGradient", "stop", "use", "mask", "pattern"}
EM_TROCA = {"clipPath": "use mask", "filter": "use degradês com transparência", "symbol": "use g dentro de defs", "image": "desenhe com formas",
            "style": "ponha as cores nos atributos", "script": "não pode haver scripts", "foreignObject": "use text"}
MAX_ELEMENTOS, MAX_DESENHADOS, MAX_FUNDO = 1500, 6000, 40
_REF = re.compile(r"url\(\s*['\"]?\s*([^'\")]*)", re.I)
_FORA = re.compile(r"(?:https?|ftp|file|data|javascript|qrc|blob)\s*:|\\\\|@import|expression\s*\(", re.I)


def _nome(marca):
    return str(marca).rpartition("}")[2]


def svg(texto, maximoKb=40, onde="o SVG"):
    """Confere e devolve o texto. onde: como chamar este desenho na mensagem de erro."""
    if len(texto.encode("utf-8")) > maximoKb * 1024:
        raise ErroMidia(f"{onde} passou de {maximoKb} KB")
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)|<\?(?!xml\s)", texto, re.I):
        raise ErroMidia(f"{onde} não pode ter DOCTYPE, ENTITY nem instruções de processamento")
    try:
        arvore = ET.fromstring(texto)
    except ET.ParseError as erro:
        raise ErroMidia(f"{onde} não é um XML válido (linha {erro.position[0]}, coluna {erro.position[1]}: {erro.msg})") from erro
    if _nome(arvore.tag) != "svg":
        raise ErroMidia(f"{onde} tem de começar com <svg>")
    ids, total, fila = {}, 0, [(arvore, 1)]
    while fila:
        e, fundo = fila.pop()
        nome, total = _nome(e.tag), total + 1
        if nome not in ELEMENTOS:
            raise ErroMidia(f"{onde} usa <{nome}>, que não é aceito" + (f": {EM_TROCA[nome]}" if nome in EM_TROCA else ""))
        if total > MAX_ELEMENTOS:
            raise ErroMidia(f"{onde} tem mais de {MAX_ELEMENTOS} elementos")
        if fundo > MAX_FUNDO:
            raise ErroMidia(f"{onde} tem grupos demais um dentro do outro")
        for atributo, valor in e.attrib.items():
            a = _nome(atributo).lower()
            if a.startswith("on"):
                raise ErroMidia(f"{onde} não pode ter scripts ({a})")
            if a in ("href", "src") and not re.fullmatch(r"#[\w.-]+", valor.strip()) or _FORA.search(valor) \
                    or any(not r.strip().startswith("#") for r in _REF.findall(valor)):
                raise ErroMidia(f"{onde} aponta para fora dele ({a}): só pode usar #ids do próprio desenho")
            if a == "id":
                ids[valor] = e
            if len(valor) < 400 and any(abs(float(n)) > 1e6 for n in re.findall(r"(?<![#\w.])-?\d+(?:\.\d+)?(?:e[+-]?\d{1,3})?", valor, re.I)) and a != "id":
                raise ErroMidia(f"{onde} tem um número grande demais em {a}")
        fila += [(f, fundo + 1) for f in e]
    _contarUsos(arvore, ids, onde)
    return texto


def _contarUsos(arvore, ids, onde):
    """<use> dentro de <use> multiplica: conta o que seria desenhado de verdade, e recusa um que se usa a si mesmo."""
    custo, abertos = {}, set()

    def contar(e):
        if id(e) in custo:
            return custo[id(e)]
        if id(e) in abertos:
            raise ErroMidia(f"{onde} tem um <use> que se usa a si mesmo")
        abertos.add(id(e))
        n = 1 + sum(contar(f) for f in e)
        for a, v in e.attrib.items():
            refs = [v.strip()[1:]] if _nome(a) == "href" else [r.strip()[1:] for r in _REF.findall(v)]
            for r in refs:
                if r not in ids:
                    raise ErroMidia(f"{onde} usa #{r}, que não existe nele")
                n += contar(ids[r])
        abertos.discard(id(e))
        custo[id(e)] = n
        if n > MAX_DESENHADOS:
            raise ErroMidia(f"{onde} repete formas demais")
        return n
    try:
        contar(arvore)
    except RecursionError:
        raise ErroMidia(f"{onde} tem <use> demais um dentro do outro") from None


def pedaco(texto, onde):
    """Um pedaço de SVG, sem a marca <svg>: a peça de um vídeo."""
    if not isinstance(texto, str) or not texto.strip():
        raise ErroMidia(f"{onde} está vazia")
    inteiro = texto if texto.lstrip().startswith("<svg") else f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink">{texto}</svg>'
    return svg(inteiro, 40, onde)


# ---------- o que é comum ao roteiro e ao modelo ----------
def _json(texto, onde, maximoKb):
    if len(texto.encode("utf-8")) > maximoKb * 1024:
        raise ErroMidia(f"{onde} passou de {maximoKb} KB")
    try:
        dados = json.loads(texto)
    except ValueError as erro:
        raise ErroMidia(f"{onde} não é um JSON válido ({erro})") from erro
    except RecursionError:
        raise ErroMidia(f"{onde} tem listas demais uma dentro da outra") from None
    if not isinstance(dados, dict):
        raise ErroMidia(f"{onde} tem de ser um objeto JSON")
    return dados


def _so(d, aceitas, onde):
    if not isinstance(d, dict):
        raise ErroMidia(f"{onde} tem de ser um objeto")
    if sobra := set(d) - set(aceitas):
        raise ErroMidia(f"{onde} tem o que eu não conheço: {', '.join(sorted(map(str, sobra))[:4])}. Aceito: {', '.join(aceitas)}")


def _num(v, onde, minimo=-1e5, maximo=1e5):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not minimo <= v <= maximo:
        raise ErroMidia(f"{onde} tem de ser um número entre {minimo:g} e {maximo:g}")
    return float(v)


def _cor(v, onde):
    if not isinstance(v, str) or not re.fullmatch(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})", v):
        raise ErroMidia(f"{onde} tem de ser uma cor como #1a2b3c")
    return v if len(v) == 7 else "#" + "".join(c * 2 for c in v[1:])


def _lista(v, onde, minimo, maximo):
    if not isinstance(v, list) or not minimo <= len(v) <= maximo:
        raise ErroMidia(f"{onde} tem de ser uma lista com {minimo} a {maximo} itens")
    return v


# ---------- o roteiro de um vídeo ----------
MAX_CENAS, MAX_CAMADAS, MAX_PECAS, MAX_TODAS = 12, 14, 40, 80
MOVEIS = {"x": (0, -1e4, 1e4), "y": (0, -1e4, 1e4), "escala": (1, 0, 50), "giro": (0, -1e4, 1e4), "opacidade": (1, 0, 1)}
CURVAS = ("suave", "linear", "salto")


def _movimento(v, onde, minimo, maximo, de, ate):
    """7 -> parado; [0, 1] -> de 0 a 1, entre de e ate; [[0, 0], [2, 1]] -> marcas de [segundo, valor]. Sai sempre como marcas."""
    if not isinstance(v, list):
        return [[0.0, _num(v, onde, minimo, maximo)]]
    _lista(v, onde, 2, 20)
    if not any(isinstance(p, list) for p in v):
        if len(v) != 2:
            raise ErroMidia(f"{onde} tem de ser um número, [começo, fim] ou marcas [[segundo, valor], ...]")
        return [[de, _num(v[0], onde, minimo, maximo)], [ate, _num(v[1], onde, minimo, maximo)]]
    marcas = [[_num(_lista(p, onde, 2, 2)[0], onde, 0, 600), _num(p[1], onde, minimo, maximo)] for p in v]
    if any(a[0] > b[0] for a, b in zip(marcas, marcas[1:])):
        raise ErroMidia(f"{onde}: os segundos têm de estar em ordem")
    return marcas


def _camada(c, pecas, seg, onde):
    _so(c, ("peca", "svg", "texto", "tam", "cor", "negrito", "alinha", "larg", *MOVEIS, "de", "ate", "curva"), onde)
    if sum(k in c for k in ("peca", "svg", "texto")) != 1:
        raise ErroMidia(f"{onde} precisa de um só entre peca, svg e texto")
    de, ate = _num(c.get("de", 0), f"{onde}, de", 0, 600), _num(c.get("ate", seg), f"{onde}, ate", 0, 600)
    if ate < de:
        raise ErroMidia(f"{onde}: ate vem antes de de")
    curva = c.get("curva", "suave")
    if curva not in CURVAS:
        raise ErroMidia(f"{onde}: curva tem de ser {', '.join(CURVAS)}")
    saida = {"curva": curva, **{k: _movimento(c.get(k, padrao), f"{onde}, {k}", a, b, de, ate) for k, (padrao, a, b) in MOVEIS.items()}}
    if "texto" in c:
        t = c["texto"]
        if not isinstance(t, str) or not t.strip() or len(t) > 300:
            raise ErroMidia(f"{onde}: o texto tem de ter de 1 a 300 letras")
        alinha = c.get("alinha", "centro")
        if alinha not in ("centro", "esquerda", "direita"):
            raise ErroMidia(f"{onde}: alinha tem de ser centro, esquerda ou direita")
        return saida | {"texto": t, "tam": _num(c.get("tam", 48), f"{onde}, tam", 6, 600), "cor": _cor(c.get("cor", "#ffffff"), f"{onde}, cor"),
                        "negrito": bool(c.get("negrito")), "alinha": alinha, "larg": _num(c.get("larg", 0), f"{onde}, larg", 0, 1e4)}
    if "svg" in c:
        return saida | {"svg": pedaco(c["svg"], f"{onde}, svg")}
    if not isinstance(c["peca"], str) or c["peca"] not in pecas:
        raise ErroMidia(f"{onde} usa a peça {c['peca']!r}, que não existe")
    return saida | {"peca": c["peca"]}


def roteiro(texto, duracao, maximo=30, maximoKb=48):
    """Confere o roteiro.json e devolve pronto para desenhar. O tempo é ajustado ao que a pessoa pediu, sem voltar ao Claude por isso."""
    d = _json(texto, "o roteiro", maximoKb)
    _so(d, ("fundo", "pecas", "cenas", "narracao"), "o roteiro")
    pecas = d.get("pecas") or {}
    if not isinstance(pecas, dict) or len(pecas) > MAX_PECAS:
        raise ErroMidia(f"pecas tem de ser um objeto com até {MAX_PECAS} desenhos")
    pecas = {str(k): pedaco(v, f"a peça {k}") for k, v in pecas.items()}
    fundo = _cor(d.get("fundo", "#101418"), "o fundo do roteiro")
    cenas, todas = [], 0
    for i, c in enumerate(_lista(d.get("cenas"), "cenas", 1, MAX_CENAS), 1):
        onde = f"a cena {i}"
        _so(c, ("seg", "fundo", "entra", "camadas"), onde)
        seg = _num(c.get("seg"), f"{onde}, seg", 0.2, 120)
        camadas = _lista(c.get("camadas"), f"{onde}, camadas", 0, MAX_CAMADAS)
        todas += len(camadas)
        entra = c.get("entra", "corte")
        if entra not in ("corte", "fade", "desliza"):
            raise ErroMidia(f"{onde}: entra tem de ser corte, fade ou desliza")
        cenas.append({"seg": seg, "fundo": _cor(c.get("fundo", fundo), f"{onde}, fundo"), "entra": entra,
                      "camadas": [_camada(x, pecas, seg, f"a camada {n} da cena {i}") for n, x in enumerate(camadas, 1)]})
    if todas > MAX_TODAS:
        raise ErroMidia(f"o roteiro tem {todas} camadas, e o máximo é {MAX_TODAS}")
    falas = []
    for f in _lista(d.get("narracao") or [], "narracao", 0, 20):
        _so(f, ("em", "fala"), "uma fala da narração")
        if not isinstance(f.get("fala"), str) or not 0 < len(f["fala"].strip()) <= 400:
            raise ErroMidia("cada fala da narração tem de ter de 1 a 400 letras")
        falas.append({"em": _num(f.get("em", 0), "o segundo de uma fala", 0, 600), "fala": f["fala"].strip()})
    total = sum(c["seg"] for c in cenas)
    alvo = min(maximo, duracao or total)
    fator = alvo / total if abs(total - alvo) > 0.1 * alvo else 1
    for c in cenas:
        c["seg"] *= fator
        for x in c["camadas"]:
            for k in MOVEIS:
                x[k] = [[s * fator, v] for s, v in x[k]]
    for f in falas:
        f["em"] *= fator
    return {"pecas": pecas, "cenas": cenas, "narracao": sorted(falas, key=lambda f: f["em"]), "segundos": total * fator}


# ---------- o modelo 3D ----------
MAX_PECAS_3D, MAX_COPIAS, MAX_FACES = 120, 60, 12_000
FORMAS = {"caixa": ("tam",), "esfera": ("raio",), "cilindro": ("raio", "raio2", "altura"), "toro": ("raio", "tubo"), "torno": ("perfil",),
          "extrusao": ("pontos", "altura"), "malha": ("v", "f")}


def _tres(v, onde, minimo=-1e4, maximo=1e4):
    return [_num(n, onde, minimo, maximo) for n in _lista(v, onde, 3, 3)]


def modelo(texto, maximoKb=48):
    """Confere o modelo.json: formas prontas (o nosso código faz as faces) ou malhas com vértices e faces."""
    d = _json(texto, "o modelo", maximoKb)
    _so(d, ("fundo", "cores", "pecas"), "o modelo")
    cores = d.get("cores") or {}
    if not isinstance(cores, dict) or len(cores) > 60:
        raise ErroMidia("cores tem de ser um objeto com até 60 cores")
    cores = {str(k): _cor(v, f"a cor {k}") for k, v in cores.items()}
    pecas = []
    for i, p in enumerate(_lista(d.get("pecas"), "pecas", 1, MAX_PECAS_3D), 1):
        onde = f"a peça {i}"
        forma = p.get("forma") if isinstance(p, dict) else None
        if not isinstance(forma, str) or forma not in FORMAS:
            raise ErroMidia(f"{onde}: forma tem de ser {', '.join(FORMAS)}")
        _so(p, ("forma", *FORMAS[forma], "cor", "pos", "giro", "escala", "repete"), onde)
        cor = p.get("cor", "#b8bcc6")
        n = {"forma": forma, "cor": cores[cor] if isinstance(cor, str) and cor in cores else _cor(cor, f"{onde}, cor (ou um nome de cores)"),
             "pos": _tres(p.get("pos", [0, 0, 0]), f"{onde}, pos"), "giro": _tres(p.get("giro", [0, 0, 0]), f"{onde}, giro"),
             "escala": _tres(p.get("escala", [1, 1, 1]) if isinstance(p.get("escala", [1, 1, 1]), list) else [p["escala"]] * 3, f"{onde}, escala", 0.001, 1000)}
        if forma == "caixa":
            n["tam"] = _tres(p.get("tam", [1, 1, 1]), f"{onde}, tam", 0.001)
        elif forma == "torno":
            n["perfil"] = [[_num(_lista(q, f"{onde}, perfil", 2, 2)[0], f"{onde}, raio do perfil", 0, 1e4), _num(q[1], f"{onde}, altura do perfil")]
                           for q in _lista(p.get("perfil"), f"{onde}, perfil", 2, 40)]
        elif forma == "extrusao":
            n["pontos"] = [[_num(v, f"{onde}, pontos") for v in _lista(q, f"{onde}, pontos", 2, 2)] for q in _lista(p.get("pontos"), f"{onde}, pontos", 3, 80)]
            n["altura"] = _num(p.get("altura", 0.2), f"{onde}, altura", 0.001)
        elif forma == "malha":
            n["v"] = [_tres(v, f"{onde}, v") for v in _lista(p.get("v"), f"{onde}, v", 3, 5000)]
            n["f"] = [[_indice(k, len(n["v"]), onde) for k in _lista(f, f"{onde}, f", 3, 12)] for f in _lista(p.get("f"), f"{onde}, f", 1, 5000)]
        else:
            for k in FORMAS[forma]:
                if k in p or k != "raio2":
                    n[k] = _num(p.get(k, 0.25 if k == "tubo" else 1), f"{onde}, {k}", 0 if k == "raio2" else 0.001)
        if (r := p.get("repete")) is not None:
            _so(r, ("n", "passo", "giro"), f"{onde}, repete")
            vezes = _num(r.get("n"), f"{onde}, repete n", 1, MAX_COPIAS)
            n["repete"] = {"n": int(vezes), "passo": _tres(r.get("passo", [0, 0, 0]), f"{onde}, passo"), "giro": _tres(r.get("giro", [0, 0, 0]), f"{onde}, giro")}
        pecas.append(n)
    return {"fundo": _cor(d.get("fundo", "#1a1f2b"), "o fundo do modelo"), "pecas": pecas}


def _indice(k, total, onde):
    if isinstance(k, bool) or not isinstance(k, int) or not 0 <= k < total:
        raise ErroMidia(f"{onde}: uma face usa o vértice {k}, e eles vão de 0 a {total - 1}")
    return k


def obj(texto, mtl="", maximoKb=600):
    """Um OBJ em texto (e as cores do MTL) -> o mesmo formato de modelo(), com uma malha por cor. O mtllib é ignorado: o MTL vem à parte."""
    if len(texto) + len(mtl) > maximoKb * 1024:
        raise ErroMidia(f"o OBJ passou de {maximoKb} KB")
    cores, nome = {}, None
    for linha in mtl.splitlines():
        p = linha.split()
        if len(p) > 1 and p[0] == "newmtl":
            nome = " ".join(p[1:])
        elif len(p) >= 4 and p[0] == "Kd" and nome:
            cores[nome] = "#" + "".join(f"{round(255 * min(1, max(0, _real(v, 'uma cor do MTL')))):02x}" for v in p[1:4])
    v, faces, cor = [], {}, "#b8bcc6"
    for n, linha in enumerate(texto.splitlines(), 1):
        p = linha.split()
        if not p or p[0].startswith("#"):
            continue
        if p[0] == "v":
            if len(p) < 4:
                raise ErroMidia(f"linha {n} do OBJ: um vértice precisa de x, y e z")
            v.append([_num(_real(c, f"linha {n} do OBJ"), f"linha {n} do OBJ") for c in p[1:4]])
        elif p[0] == "usemtl":
            cor = cores.get(" ".join(p[1:]), "#b8bcc6")
        elif p[0] == "f":
            face = []
            for c in p[1:]:
                try:
                    k = int(c.split("/")[0])
                except ValueError:
                    raise ErroMidia(f"linha {n} do OBJ: não entendi a face") from None
                k = k - 1 if k > 0 else len(v) + k
                if not 0 <= k < len(v):
                    raise ErroMidia(f"linha {n} do OBJ: a face usa um vértice que não existe")
                face.append(k)
            if not 3 <= len(face) <= 64:
                raise ErroMidia(f"linha {n} do OBJ: uma face tem de 3 a 64 vértices")
            faces.setdefault(cor, []).append(face)
    total = sum(len(f) - 2 for fs in faces.values() for f in fs)
    if not total:
        raise ErroMidia("o OBJ não tem nenhuma face")
    if total > MAX_FACES or len(v) > 3 * MAX_FACES:
        raise ErroMidia(f"o OBJ tem {total} triângulos, e o máximo é {MAX_FACES}")
    neutro = {"pos": [0, 0, 0], "giro": [0, 0, 0], "escala": [1, 1, 1]}
    return {"fundo": "#1a1f2b", "pecas": [{"forma": "malha", "cor": c, "v": v, "f": f, **neutro} for c, f in faces.items()]}


def _real(texto, onde):
    try:
        return float(texto)
    except ValueError:
        raise ErroMidia(f"{onde}: {texto[:20]!r} não é um número") from None


# ---------- o arquivo ----------
def ler(pasta, tipo, maximoKb, duracao=0, maximo=30):
    """Acha e confere o arquivo do Claude na pasta de trabalho. Devolve (caminho, dados conferidos)."""
    pasta = Path(pasta).resolve()
    nomes = {"imagem": ["arte.svg"], "video": ["roteiro.json"], "3d": ["modelo.json", "modelo.obj"]}[tipo]
    for nome in nomes:
        caminho = pasta / nome
        if caminho.is_symlink() or caminho.exists() and caminho.resolve().parent != pasta:
            raise ErroMidia(f"{nome} não é um arquivo desta pasta")
        if not caminho.is_file():
            continue
        if caminho.stat().st_size > 1024 * 1024:
            raise ErroMidia(f"{nome} é grande demais")
        try:
            texto = caminho.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            raise ErroMidia(f"{nome} não está em UTF-8") from None
        if tipo == "imagem":
            return caminho, svg(texto, maximoKb)
        if tipo == "video":
            return caminho, roteiro(texto, duracao, maximo, maximoKb)
        if nome.endswith(".obj"):
            mtl = caminho.with_suffix(".mtl")
            certo = mtl.is_file() and not mtl.is_symlink() and mtl.stat().st_size < 200_000
            return caminho, obj(texto, mtl.read_text(encoding="utf-8", errors="replace") if certo else "")
        return caminho, modelo(texto, maximoKb)
    raise ErroMidia(f"o Claude não escreveu {nomes[0]}")
