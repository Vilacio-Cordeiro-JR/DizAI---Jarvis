"""Faz um PDF A4 de um texto em Markdown, com o Qt. Roda num processo à parte (o agente não tem loop Qt), chamado por skill.py:
python pdf.py <arquivo de saída>, com {"titulo", "texto"} em JSON na entrada padrão."""
import json
import sys

from PySide6.QtCore import QMarginsF
from PySide6.QtGui import (QBrush, QColor, QFont, QGuiApplication, QPageLayout, QPageSize, QPalette, QPdfWriter, QTextBlockFormat,
                           QTextCharFormat, QTextCursor, QTextDocument, QTextFormat, QTextFrameFormat, QTextLength, QTextTable)

AZUL, LINHA, FUNDO = "#1f3a5f", "#c8ced6", "#eef2f7"


class Documento(QTextDocument):
    def loadResource(self, tipo, nome):
        """O texto não puxa nada do PC nem da rede."""
        return None


def tirarImagens(doc):
    """O Qt abriria o arquivo da imagem ao desenhar, mesmo sem loadResource: no lugar dela fica a descrição."""
    lugares = []
    bloco = doc.begin()
    while bloco.isValid():
        it = bloco.begin()
        while not it.atEnd():
            parte = it.fragment()
            if parte.charFormat().isImageFormat():
                lugares.append((parte.position(), parte.length(), parte.charFormat().property(QTextFormat.ImageAltText) or ""))
            it += 1
        bloco = bloco.next()
    for posicao, tamanho, descricao in reversed(lugares):
        c = QTextCursor(doc)
        c.setPosition(posicao)
        c.setPosition(posicao + tamanho, QTextCursor.KeepAnchor)
        c.insertText(descricao, QTextCharFormat())


def enfeitar(doc):
    bloco = doc.begin()
    while bloco.isValid():
        c, nivel = QTextCursor(bloco), bloco.blockFormat().headingLevel()
        formato = QTextBlockFormat()
        formato.setLineHeight(125, QTextBlockFormat.ProportionalHeight.value)
        if nivel:
            formato.setTopMargin(0 if bloco.position() == 0 else 16)
            formato.setBottomMargin(6)
            c.setPosition(bloco.position() + bloco.length() - 1, QTextCursor.KeepAnchor)
            letra = QTextCharFormat()
            letra.setFontWeight(QFont.DemiBold)
            letra.setForeground(QBrush(QColor(AZUL)))
            c.mergeCharFormat(letra)
        elif c.currentTable():
            formato.setTopMargin(0)
            formato.setBottomMargin(0)
        else:
            formato.setTopMargin(0)
            formato.setBottomMargin(3 if bloco.textList() else 8)
        c.mergeBlockFormat(formato)
        bloco = bloco.next()


def enfeitarTabelas(quadro):
    for t in quadro.childFrames():
        if isinstance(t, QTextTable):
            f = t.format()
            f.setBorder(1)
            f.setBorderStyle(QTextFrameFormat.BorderStyle_Solid)
            f.setBorderBrush(QBrush(QColor(LINHA)))
            f.setBorderCollapse(True)
            f.setCellSpacing(0)
            f.setCellPadding(5)
            f.setTopMargin(6)
            f.setBottomMargin(12)
            f.setWidth(QTextLength(QTextLength.PercentageLength, 100))
            f.setHeaderRowCount(1)          # repete o cabeçalho na página seguinte
            t.setFormat(f)
            for coluna in range(t.columns()):
                celula = t.cellAt(0, coluna)
                cabecalho = celula.format()
                cabecalho.setBackground(QBrush(QColor(FUNDO)))
                celula.setFormat(cabecalho)
                if t.rows() > 1:            # o Qt alinha as colunas, mas não os nomes delas
                    alinhar = QTextBlockFormat()
                    alinhar.setAlignment(t.cellAt(1, coluna).firstCursorPosition().blockFormat().alignment())
                    celula.firstCursorPosition().mergeBlockFormat(alinhar)
        enfeitarTabelas(t)


def main(saida):
    pedido = json.loads(sys.stdin.buffer.read())
    app = QGuiApplication(sys.argv[:1])         # sem janela: só para o Qt achar as fontes do Windows
    cores = app.palette()
    cores.setColor(QPalette.Link, QColor(AZUL))         # o Qt usaria a cor de destaque do Windows
    app.setPalette(cores)
    doc = Documento()
    letra = QFont("Segoe UI")
    letra.setPointSizeF(11)
    doc.setDefaultFont(letra)
    doc.setMarkdown(pedido["texto"], QTextDocument.MarkdownDialectGitHub | QTextDocument.MarkdownNoHTML)
    tirarImagens(doc)
    enfeitar(doc)
    enfeitarTabelas(doc.rootFrame())
    pdf = QPdfWriter(saida)
    pdf.setTitle(pedido["titulo"])
    pdf.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Portrait, QMarginsF(0, 0, 0, 0)))
    doc.print_(pdf)             # o Qt põe 2 cm de margem e o número da página
    del pdf, app


if __name__ == "__main__":
    main(sys.argv[1])
