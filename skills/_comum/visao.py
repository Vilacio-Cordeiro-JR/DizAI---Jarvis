# AJUDA PARA VISÃO — prepara imagens e pergunta ao modelo de visão configurado no painel.
# Usa o mesmo endereço/chave do LLM (Groq, Ollama...) com o "Modelo de visão".

import base64
import io
import json
import re

from model.segredos import limpar

from .controle import Bloqueado

LADO_MAXIMO = 1280        # px: reduz a imagem antes de enviar (menos tokens, mais rápido)
QUALIDADE_JPEG = 80


def _pil():
    try:
        from PIL import Image, ImageDraw
        return Image, ImageDraw
    except ImportError as erro:
        raise Bloqueado("Pillow não está instalado. Rode: python -m pip install Pillow") from erro


def reduzir(imagem, lado=LADO_MAXIMO):
    """Devolve (imagem reduzida, escala) onde escala = original / reduzida."""
    largura, altura = imagem.size
    escala = max(largura, altura) / lado if max(largura, altura) > lado else 1.0
    if escala > 1:
        imagem = imagem.resize((round(largura / escala), round(altura / escala)))
    return imagem, escala


def paraDataUri(imagem):
    if imagem.mode not in ("RGB", "L"):
        imagem = imagem.convert("RGB")
    buffer = io.BytesIO()
    imagem.save(buffer, format="JPEG", quality=QUALIDADE_JPEG)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()


def mosaico(quadros, colunas=3, largura=480):
    """Junta vários quadros (imagem, rótulo) numa imagem só, com o rótulo em cada um.
    Assim um vídeo cabe em 1 imagem (o Groq aceita até 3 por pedido; alguns modelos locais, 1)."""
    Image, ImageDraw = _pil()
    if not quadros:
        raise Bloqueado("nenhum quadro para montar")
    reduzidos = []
    for img, rotulo in quadros:
        img = img.convert("RGB")
        altura = round(img.height * largura / img.width)
        reduzidos.append((img.resize((largura, altura)), rotulo))
    alturaQuadro = max(i.height for i, _ in reduzidos)
    colunas = min(colunas, len(reduzidos))
    linhas = (len(reduzidos) + colunas - 1) // colunas
    folha = Image.new("RGB", (colunas * largura, linhas * alturaQuadro), "black")
    desenho = ImageDraw.Draw(folha)
    for n, (img, rotulo) in enumerate(reduzidos):
        x, y = (n % colunas) * largura, (n // colunas) * alturaQuadro
        folha.paste(img, (x, y))
        desenho.rectangle([x, y, x + 8 * len(rotulo) + 10, y + 18], fill="black")
        desenho.text((x + 5, y + 3), rotulo, fill="yellow")
    return folha


def perguntar(imagens, pergunta, maxTokens=800):
    """Manda imagens (PIL) + pergunta ao modelo de visão e devolve o texto da resposta."""
    import contexto_agente
    v = contexto_agente.visao
    if not v.get("cliente") or not v.get("modelo"):
        raise Bloqueado("não há modelo de visão configurado. No painel do agente, em Modelos, preencha 'Modelo que enxerga' "
                        "(ex.: qwen/qwen3.8-27b no Groq ou qwen2.5vl no Ollama) e clique em Aplicar.")
    conteudo = [{"type": "text", "text": pergunta if v.get("modo") == "local" else limpar(pergunta)}]
    for imagem in imagens[:3]:
        reduzida, _ = reduzir(imagem)
        conteudo.append({"type": "image_url", "image_url": {"url": paraDataUri(reduzida)}})
    try:
        resposta = v["cliente"].chat.completions.create(
            model=v["modelo"], messages=[{"role": "user", "content": conteudo}], max_tokens=maxTokens,
            **contexto_agente.semPensar(v["modelo"]))
    except Exception as erro:
        raise Bloqueado(f"o modelo de visão '{v['modelo']}' deu erro: {erro}") from erro
    return (resposta.choices[0].message.content or "").strip() or "(o modelo de visão não respondeu)"


def extrairJson(texto):
    """Pega o primeiro objeto JSON de uma resposta (os modelos às vezes cercam com ``` ou texto)."""
    m = re.search(r"\{.*\}", texto or "", re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except ValueError:
        return None
