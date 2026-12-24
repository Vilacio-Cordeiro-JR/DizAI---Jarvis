# FILTRO DO ULTRON — a mesma voz do agente, mais grave e metálica, enquanto o relógio está no estilo Ultron (model/lembrancas/ultron.py).
#
# Só contas com numpy em cima do som pronto: serve para a Faber e para as vozes do Edge, sem baixar nem trocar de voz.
#   1. grave: o som é esticado na leitura (o tom e o "tamanho da garganta" descem juntos) e encurtado de volta, para não ficar arrastado;
#   2. metal: ecos de poucos milésimos de segundo, como dentro de uma lata, e uma vibração rápida por cima (modulação em anel);
#   3. corpo: uma distorção leve, e o volume volta ao que era.

from model.lembrancas import ultron

TOM = 0.76            # quanto o tom desce: quase 5 semitons. Abaixo de 0,7 as palavras começam a se perder
RITMO = 1.06          # quanto a fala fica mais lenta
ANEL, QUANTO_ANEL = 52, 0.3          # a vibração, em Hz, e quanto dela entra
ECOS = ((0.0047, 0.42), (0.0083, -0.3), (0.0131, 0.22))      # (segundos, força)


def _esticar(som, taxa, fator):
    """O som com outra duração e o mesmo tom (WSOLA): pedaços sobrepostos, cada um no ponto que melhor continua o anterior."""
    import numpy as np
    janela = int(taxa * 0.04) // 2 * 2
    passo, folga = janela // 2, int(taxa * 0.01)
    if len(som) < 2 * janela + 2 * folga:
        return np.interp(np.arange(int(len(som) * fator)) / fator, np.arange(len(som)), som).astype("float32")
    peso = np.hanning(janela + 1)[:-1].astype("float32")
    som = np.concatenate([np.zeros(folga, "float32"), som, np.zeros(janela + 2 * folga, "float32")])
    quantos = int((len(som) - janela - 2 * folga) * fator / passo)
    saida = np.zeros((quantos + 1) * passo + janela, "float32")
    esperado = None
    for n in range(quantos):
        onde = min(int(n * passo / fator), len(som) - janela - 2 * folga)
        if esperado is not None:
            area = som[onde:onde + janela + 2 * folga]
            onde += int(np.argmax(np.correlate(area, esperado, "valid")))
        saida[n * passo:n * passo + janela] += som[onde:onde + janela] * peso
        esperado = som[onde + passo:onde + passo + janela]
        if len(esperado) < janela:
            break
    return saida[:quantos * passo]


def metalizar(amostras, taxa):
    """Devolve o som no jeito do Ultron, com a mesma taxa e quase a mesma duração."""
    import numpy as np
    som = np.asarray(amostras, dtype="float32")
    if not len(som) or not np.any(som):
        return som
    antes = float(np.sqrt(np.mean(som ** 2)))
    curto = _esticar(som, taxa, TOM * RITMO)
    grave = np.interp(np.arange(int(len(curto) / TOM)) * TOM, np.arange(len(curto)), curto).astype("float32")
    tempo = np.arange(len(grave), dtype="float32") / taxa
    voz = grave * (1 - QUANTO_ANEL + QUANTO_ANEL * np.sin(2 * np.pi * ANEL * tempo))
    metal = voz.copy()
    for atraso, forca in ECOS:
        n = int(atraso * taxa)
        metal[n:] += forca * voz[:-n] if n < len(voz) else 0
    pico = float(np.max(np.abs(metal))) or 1.0
    metal = np.tanh(1.8 * metal / pico)
    metal *= antes / (float(np.sqrt(np.mean(metal ** 2))) or 1.0)
    return (metal * min(1.0, 0.97 / (float(np.max(np.abs(metal))) or 1.0))).astype("float32")


def comUltron(sintetizar):
    """Envolve a voz: cada frase passa pelo filtro só se o modo Ultron está ligado na hora em que é gerada."""
    def falada(frase, **k):
        amostras, taxa = sintetizar(frase, **k)
        return (metalizar(amostras, taxa) if ultron.ligado() else amostras), taxa
    if hasattr(sintetizar, "paralelo"):
        falada.paralelo = sintetizar.paralelo
    return falada
