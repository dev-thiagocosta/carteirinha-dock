"""
Carteirinha Dock v3 — dock translucido (Qt), deteccao de print por evento
da area de transferencia, notificacao, painel de conferencia e API local.

API local (somente 127.0.0.1, porta 8765):
  GET  /health                 -> {"ok": true, "versao": ...}
  GET  /status                 -> estado atual + ultimo evento + campos
  GET  /eventos                -> historico de deteccoes desta sessao
  POST /comando {acao}         -> expandir | recolher | ler | copiar  (X-API-Key)
  PUT  /config {template}      -> altera o texto da mensagem          (X-API-Key)
  POST /atualizacao/verificar  -> consulta o manifesto de atualizacao (X-API-Key)

A chave fica em api-token.txt, ao lado deste arquivo. Nada e exposto para a
rede: a API escuta apenas no proprio computador.
"""
import hashlib
import json
import os
import secrets
import subprocess
import traceback
import zipfile
import sys
import threading
import urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QPropertyAnimation, QEasingCurve, Signal, QObject, QSize, QByteArray, QRect, QPoint
from PySide6.QtGui import QGuiApplication, QImage, QIcon, QPixmap, QPainter, QColor, QAction, QPen, QFont, QCursor
from PySide6.QtWidgets import (
    QApplication, QWidget, QFrame, QLabel, QPushButton, QLineEdit,
    QTextEdit, QHBoxLayout, QVBoxLayout, QSizeGrip, QComboBox, QDialog,
    QProgressBar, QCheckBox, QSystemTrayIcon, QMenu, QScrollArea,
)

import core

BASE = Path(__file__).resolve().parent
RAIZ = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else BASE
LOG_DIR = RAIZ / "logs"
LOG_ARQUIVO = LOG_DIR / "carteirinha-dock.log"
VERSAO = "3.5.0"


def registrar_log(nivel, mensagem):
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        with LOG_ARQUIVO.open("a", encoding="utf-8") as fh:
            fh.write(f"{datetime.now().isoformat(timespec='seconds')} [{nivel}] {mensagem}\n")
    except Exception:
        pass
API_PORTA = 8765

ESTILO = """
QFrame#container {
    background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 rgba(248,251,255,244), stop:1 rgba(226,240,250,240));
    border: 1px solid rgba(255, 255, 255, 160);
    border-radius: 20px;
}
QLabel { color: #16202b; font-family: "Segoe UI"; background: transparent; }
QLabel#status { color: #68707c; font-size: 12px; }
QLabel#titulo { font-size: 14px; font-weight: 700; }
QLabel#rotulo { color: #7a8494; font-size: 11px; font-weight: 600; letter-spacing: 0.4px; }
QPushButton {
    color: #26313f; background: rgba(255,255,255,120);
    border: 1px solid rgba(120,150,180,45); border-radius: 11px;
    padding: 6px 12px; font-family: "Segoe UI"; font-size: 12px;
}
QPushButton:hover { background: rgba(255,255,255,190); }
QPushButton:disabled { color: #9aa5b1; }
QPushButton#primario { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #1499d6, stop:1 #22b8e6); color: #ffffff; font-weight: 700; border: none; }
QPushButton#primario:hover { background: #0f8ac4; }
QPushButton#fechar { background: transparent; border: none; color: #68707c; padding: 4px 8px; }
QPushButton#fechar:hover { color: #16202b; background: rgba(255,255,255,150); border-radius: 8px; }
QLineEdit, QTextEdit {
    color: #16202b; background: rgba(255,255,255,165);
    border: 1px solid rgba(120,150,180,40); border-radius: 11px;
    padding: 6px 10px; font-family: "Segoe UI"; font-size: 13px;
    selection-background-color: #1499d6;
}
QLineEdit:focus, QTextEdit:focus { border: 1px solid rgba(20,153,214,170); background: rgba(255,255,255,220); }
QComboBox {
    color: #16202b; background: rgba(255,255,255,165);
    border: 1px solid rgba(120,150,180,40); border-radius: 11px;
    padding: 6px 10px; font-family: "Segoe UI"; font-size: 13px;
}
QComboBox QAbstractItemView {
    color: #16202b; background: #f4f9fd; border: 1px solid rgba(120,150,180,60);
    selection-background-color: rgba(20,153,214,45);
}
QLabel#atlas { color: #26313f; font-size: 12px; }
QCheckBox { color: #26313f; font-family: "Segoe UI"; font-size: 12px; background: transparent; }
QProgressBar {
    background: rgba(20,60,90,18); border: none; border-radius: 3px;
    height: 6px; text-align: center; color: transparent;
}
QProgressBar::chunk { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #1499d6, stop:1 #22b8e6); border-radius: 3px; }
"""


def icone(nome, cor="#334155", tamanho=16):
    """Icone de linha (estilo Iconly) desenhado de SVG embutido, sem emoji."""
    tracos = {
        "scan": '<path d="M4 8V5a1 1 0 0 1 1-1h3M16 4h3a1 1 0 0 1 1 1v3M20 16v3a1 1 0 0 1-1 1h-3M8 20H5a1 1 0 0 1-1-1v-3M4 12h16"/>',
        "chevron-up": '<path d="m6 15 6-6 6 6"/>',
        "chevron-down": '<path d="m6 9 6 6 6-6"/>',
        "settings": '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2.2"/><circle cx="9" cy="17" r="2.2"/>',
        "x": '<path d="M6 6l12 12M18 6 6 18"/>',
        "copy": '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5a1 1 0 0 1 1-1h9"/>',
        "refresh": '<path d="M20 12a8 8 0 1 1-2.34-5.66M20 4v5h-5"/>',
        "file": '<path d="M6 2h8l4 4v16H6z"/><path d="M14 2v4h4M9 13h6M9 17h6"/>',
        "check": '<path d="m5 13 4 4L19 7"/>',
        "alert": '<circle cx="12" cy="12" r="9"/><path d="M12 8v5M12 16.5v.5"/>',
        "card": '<rect x="3" y="6" width="18" height="13" rx="2"/><path d="M3 10h18M7 15h4"/>',
    }
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
           f'fill="none" stroke="{cor}" stroke-width="1.8" '
           f'stroke-linecap="round" stroke-linejoin="round">{tracos[nome]}</svg>')
    try:
        from PySide6.QtSvg import QSvgRenderer
        render = QSvgRenderer(QByteArray(svg.encode()))
        pix = QPixmap(tamanho * 2, tamanho * 2)
        pix.fill(Qt.transparent)
        pintor = QPainter(pix)
        render.render(pintor)
        pintor.end()
        return QIcon(pix)
    except Exception:
        return QIcon()


def botao_icone(texto, nome_icone, primario=False):
    btn = QPushButton(texto)
    btn.setIcon(icone(nome_icone, "#ffffff" if primario else "#334155"))
    btn.setIconSize(QSize(15, 15))
    btn.setCursor(Qt.PointingHandCursor)
    if primario:
        btn.setObjectName("primario")
    return btn


class Ponte(QObject):
    """Sinais vindos de outras threads (OCR, API, atalho) para a interface."""
    ocr_pronto = Signal(dict, bool)
    ocr_erro = Signal(str)
    comando = Signal(str)
    config_alterada = Signal()
    atualizacao = Signal(str, int)
    recorte = Signal()


class Toast(QWidget):
    def __init__(self, titulo, detalhe, ao_clicar):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self._ao_clicar = ao_clicar
        frame = QFrame(self)
        frame.setObjectName("container")
        frame.setStyleSheet(ESTILO)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(18, 14, 18, 14)
        t = QLabel(titulo)
        t.setObjectName("titulo")
        d = QLabel(detalhe)
        d.setObjectName("status")
        d.setWordWrap(True)
        layout.addWidget(t)
        layout.addWidget(d)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(frame)
        self.resize(380, 96)
        area = QGuiApplication.primaryScreen().availableGeometry()
        self.move(area.right() - self.width() - 18, area.bottom() - self.height() - 18)
        QTimer.singleShot(7000, self.close)

    def mousePressEvent(self, _evento):
        self.close()
        self._ao_clicar()


class RecorteInteligente(QWidget):
    """Tela cheia: arraste para recortar a carteirinha. Esc cancela."""
    def __init__(self, dock):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.dock = dock
        tela = QGuiApplication.primaryScreen()
        self.setGeometry(tela.geometry())
        self.fundo = tela.grabWindow(0)
        self.inicio = None
        self.atual = None
        self.setCursor(Qt.CrossCursor)
        self.setMouseTracking(True)

    def paintEvent(self, _evento):
        pintor = QPainter(self)
        pintor.drawPixmap(0, 0, self.fundo)
        pintor.fillRect(self.rect(), QColor(8, 20, 35, 130))
        if self.inicio and self.atual:
            ret = QRect(self.inicio, self.atual).normalized()
            pintor.drawPixmap(ret, self.fundo, ret)
            pintor.setPen(QPen(QColor("#38bdf8"), 2))
            pintor.drawRect(ret)
            pintor.setPen(QColor("white"))
            pintor.setFont(QFont("Segoe UI", 11, QFont.Bold))
            pintor.drawText(ret.x(), max(18, ret.y() - 8),
                            f"{ret.width()} x {ret.height()}  —  solte para ler")
        else:
            pintor.setPen(QColor("white"))
            pintor.setFont(QFont("Segoe UI", 14, QFont.Bold))
            pintor.drawText(self.rect(), Qt.AlignTop | Qt.AlignHCenter,
                            "\nArraste sobre a carteirinha para recortar e ler   ·   Esc cancela")

    def mousePressEvent(self, evento):
        if evento.button() == Qt.LeftButton:
            self.inicio = evento.position().toPoint()
            self.atual = self.inicio

    def mouseMoveEvent(self, evento):
        if self.inicio:
            self.atual = evento.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, evento):
        if evento.button() != Qt.LeftButton or not self.inicio:
            return
        ret = QRect(self.inicio, evento.position().toPoint()).normalized()
        self.close()
        if ret.width() < 30 or ret.height() < 20:
            return
        # converte o recorte para imagem PIL e le
        recorte = self.fundo.copy(ret).toImage().convertToFormat(QImage.Format_RGBA8888)
        from PIL import Image
        img = Image.frombytes("RGBA", (recorte.width(), recorte.height()),
                              bytes(recorte.bits())).convert("RGB")
        self.dock._recorte_pronto(img, QCursor.pos())

    def keyPressEvent(self, evento):
        if evento.key() == Qt.Key_Escape:
            self.close()


class MenuRadial(QWidget):
    """Roda de opcoes estilo print: clique no setor para copiar."""
    def __init__(self, dock, centro, opcoes, titulo):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.dock = dock
        self.opcoes = opcoes  # [(rotulo, sub, acao)]
        self.titulo = titulo
        self.raio = 190
        self.centro_raio = 74
        lado = self.raio * 2 + 24
        self.setFixedSize(lado, lado)
        tela = QGuiApplication.primaryScreen().availableGeometry()
        x = min(max(tela.left(), centro.x() - lado // 2), tela.right() - lado)
        y = min(max(tela.top(), centro.y() - lado // 2), tela.bottom() - lado)
        self.move(x, y)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.hover = -1

    def _setor(self, pos):
        import math
        dx = pos.x() - self.width() / 2
        dy = pos.y() - self.height() / 2
        dist = math.hypot(dx, dy)
        if dist < self.centro_raio or dist > self.raio:
            return -1
        ang = (math.degrees(math.atan2(-dy, dx)) + 360) % 360
        passo = 360 / len(self.opcoes)
        return int(((90 - ang) % 360) // passo)

    def paintEvent(self, _evento):
        import math
        pintor = QPainter(self)
        pintor.setRenderHint(QPainter.Antialiasing)
        c = self.width() / 2
        passo = 360 / len(self.opcoes)
        for i, (rotulo, sub, _acao) in enumerate(self.opcoes):
            inicio = 90 - i * passo
            cor = QColor("#0ea5e9") if i == self.hover else QColor(38, 42, 48, 245)
            pintor.setBrush(cor)
            pintor.setPen(QPen(QColor(12, 14, 18), 3))
            ret = QRect(int(c - self.raio), int(c - self.raio),
                        self.raio * 2, self.raio * 2)
            pintor.drawPie(ret, int((inicio - passo) * 16), int(passo * 16))
            meio = math.radians(inicio - passo / 2)
            tx = c + (self.raio + self.centro_raio) / 2 * math.cos(meio)
            ty = c - (self.raio + self.centro_raio) / 2 * math.sin(meio)
            pintor.setPen(QColor("white"))
            pintor.setFont(QFont("Segoe UI", 11, QFont.Bold))
            pintor.drawText(QRect(int(tx - 62), int(ty - 22), 124, 24),
                            Qt.AlignCenter, rotulo)
            pintor.setFont(QFont("Segoe UI", 8))
            pintor.setPen(QColor(255, 255, 255, 170))
            pintor.drawText(QRect(int(tx - 62), int(ty + 2), 124, 18),
                            Qt.AlignCenter, sub)
        pintor.setBrush(QColor(30, 33, 39, 250))
        pintor.setPen(QPen(QColor(12, 14, 18), 3))
        pintor.drawEllipse(QRect(int(c - self.centro_raio), int(c - self.centro_raio),
                                 self.centro_raio * 2, self.centro_raio * 2))
        pintor.setPen(QColor("white"))
        pintor.setFont(QFont("Segoe UI", 10, QFont.Bold))
        pintor.drawText(QRect(int(c - 70), int(c - 30), 140, 44),
                        Qt.AlignCenter | Qt.TextWordWrap, self.titulo)
        pintor.setFont(QFont("Segoe UI", 8))
        pintor.setPen(QColor(255, 255, 255, 160))
        pintor.drawText(QRect(int(c - 70), int(c + 16), 140, 18),
                        Qt.AlignCenter, "Esc fecha")

    def mouseMoveEvent(self, evento):
        setor = self._setor(evento.position().toPoint())
        if setor != self.hover:
            self.hover = setor
            self.update()

    def mousePressEvent(self, evento):
        setor = self._setor(evento.position().toPoint())
        self.close()
        if 0 <= setor < len(self.opcoes):
            self.opcoes[setor][2]()

    def keyPressEvent(self, evento):
        if evento.key() == Qt.Key_Escape:
            self.close()


class Dock(QWidget):
    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.config = core.carregar_config()
        self.expandido = False
        self.processando = False
        self.ultima_assinatura = None
        self.ignorar_clipboard = False
        self.eventos = []
        self.campos_valores = {}
        self._arrasto = None
        self.toast = None
        self.ultimo_erro = ""
        self.dialogo_erro = None

        self.ponte = Ponte()
        self.ponte.ocr_pronto.connect(self._concluir)
        self.ponte.ocr_erro.connect(self._falhar)
        self.ponte.comando.connect(self._executar_comando)
        self.ponte.config_alterada.connect(self._recarregar_config)
        self.ponte.atualizacao.connect(self._progresso_atualizacao)
        self.ponte.recorte.connect(self.abrir_recorte)

        self._montar()
        self._iniciar_bandeja()
        self._posicionar_inicial()
        self.atualizar_mensagem()
        self.atualizar_atlas()

        # Deteccao por EVENTO: o Windows avisa quando a area de transferencia
        # muda. Sem ficar sondando. A imagem que ja estiver la ao abrir nao
        # dispara; so print novo.
        clipboard = QGuiApplication.clipboard()
        img = self._imagem_clipboard()
        if img is not None:
            self.ultima_assinatura = core.assinatura_imagem(img)
        clipboard.dataChanged.connect(self._clipboard_mudou)
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(350)
        self._debounce.timeout.connect(self._verificar_print)

        self._iniciar_api()
        self._iniciar_atalho()
        self.registrar_evento("iniciado", f"Dock v{VERSAO} aberto. API local na porta {API_PORTA}.")

    # ---------- interface ----------
    def _montar(self):
        self.container = QFrame(self)
        self.container.setObjectName("container")
        self.container.setStyleSheet(ESTILO)
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.addWidget(self.container)
        layout = QVBoxLayout(self.container)
        layout.setContentsMargins(20, 14, 20, 14)
        layout.setSpacing(12)

        topo = QHBoxLayout()
        self.ponto = QLabel()
        self.ponto.setFixedSize(9, 9)
        self._cor_ponto("#4ade80")
        textos = QVBoxLayout()
        textos.setSpacing(0)
        titulo = QLabel("Carteirinha → Mensagem")
        titulo.setObjectName("titulo")
        self.status = QLabel("Segure C + botão direito para recortar e ler")
        self.status.setObjectName("status")
        textos.addWidget(titulo)
        textos.addWidget(self.status)
        btn_ler = botao_icone("Ler print", "scan")
        btn_ler.clicked.connect(lambda: self.processar_manual())
        self.btn_toggle = botao_icone("Abrir", "chevron-up")
        self.btn_toggle.clicked.connect(self.alternar)
        btn_config = QPushButton()
        btn_config.setIcon(icone("settings"))
        btn_config.setIconSize(QSize(16, 16))
        btn_config.setCursor(Qt.PointingHandCursor)
        btn_config.setObjectName("fechar")
        btn_config.setToolTip("Configurações")
        btn_config.clicked.connect(self.abrir_configuracoes)
        btn_fechar = QPushButton()
        btn_fechar.setIcon(icone("x"))
        btn_fechar.setIconSize(QSize(15, 15))
        btn_fechar.setCursor(Qt.PointingHandCursor)
        btn_fechar.setObjectName("fechar")
        btn_fechar.setToolTip("Minimizar para a bandeja")
        btn_fechar.clicked.connect(self.minimizar_bandeja)
        topo.addWidget(self.ponto)
        topo.addLayout(textos, 1)
        topo.addWidget(btn_ler)
        topo.addWidget(self.btn_toggle)
        topo.addWidget(btn_config)
        topo.addWidget(btn_fechar)
        layout.addLayout(topo)

        self.painel = QWidget()
        painel_layout = QVBoxLayout(self.painel)
        painel_layout.setContentsMargins(0, 4, 0, 0)
        painel_layout.setSpacing(9)
        linha_modelo = QHBoxLayout()
        label_modelo = QLabel("Modelo")
        label_modelo.setObjectName("rotulo")
        label_modelo.setFixedWidth(86)
        self.campo_modelo = QComboBox()
        self._recarregar_modelos()
        self.campo_modelo.currentTextChanged.connect(self._modelo_mudou)
        linha_modelo.addWidget(label_modelo)
        linha_modelo.addWidget(self.campo_modelo, 1)
        painel_layout.addLayout(linha_modelo)
        self.campos = {}
        for chave, rotulo in [("nome", "Nome"), ("seguradora", "Seguradora"),
                              ("veiculo", "Veículo"), ("placa", "Placa")]:
            linha = QHBoxLayout()
            label = QLabel(rotulo)
            label.setObjectName("rotulo")
            label.setFixedWidth(86)
            campo = QLineEdit()
            campo.textChanged.connect(lambda _t: self.atualizar_mensagem())
            self.campos[chave] = campo
            linha.addWidget(label)
            linha.addWidget(campo, 1)
            painel_layout.addLayout(linha)
        linha_venc = QHBoxLayout()
        label_venc = QLabel("Venc. 1ª parcela")
        label_venc.setObjectName("rotulo")
        label_venc.setFixedWidth(86)
        self.campo_vencimento = QLineEdit()
        self.campo_vencimento.setPlaceholderText("dd/mm/aaaa")
        self.campo_vencimento.setInputMask("00/00/0000;_")
        self.campo_vencimento.textChanged.connect(lambda _t: self.atualizar_atlas())
        linha_venc.addWidget(label_venc)
        linha_venc.addWidget(self.campo_vencimento, 1)
        painel_layout.addLayout(linha_venc)

        linha_forma = QHBoxLayout()
        label_forma = QLabel("Forma pgto.")
        label_forma.setObjectName("rotulo")
        label_forma.setFixedWidth(86)
        self.campo_forma = QComboBox()
        self.campo_forma.setEditable(True)
        self.campo_forma.addItems(["", "Boleto", "Cartão de crédito",
                                   "Débito em conta", "Pix", "À vista"])
        self.campo_forma.currentTextChanged.connect(lambda _t: self.atualizar_atlas())
        linha_forma.addWidget(label_forma)
        linha_forma.addWidget(self.campo_forma, 1)
        painel_layout.addLayout(linha_forma)

        label_msg = QLabel("Mensagem pronta")
        label_msg.setObjectName("rotulo")
        painel_layout.addWidget(label_msg)
        self.texto = QTextEdit()
        self.texto.setMinimumHeight(110)
        painel_layout.addWidget(self.texto, 1)
        botoes = QHBoxLayout()
        btn_copiar = botao_icone("Copiar mensagem", "copy", primario=True)
        btn_copiar.clicked.connect(lambda: self.copiar())
        btn_recolher = botao_icone("Recolher", "chevron-down")
        btn_recolher.clicked.connect(self.recolher)
        aviso = QLabel("Confira antes de colar no WhatsApp.")
        aviso.setObjectName("status")
        botoes.addWidget(btn_copiar)
        botoes.addWidget(btn_recolher)
        botoes.addStretch(1)
        botoes.addWidget(aviso)
        painel_layout.addLayout(botoes)

        label_atlas = QLabel("Tarefa ATLAS")
        label_atlas.setObjectName("rotulo")
        painel_layout.addWidget(label_atlas)
        self.atlas_titulo = QLabel("")
        self.atlas_titulo.setObjectName("atlas")
        self.atlas_titulo.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.atlas_titulo.setWordWrap(True)
        painel_layout.addWidget(self.atlas_titulo)
        self.atlas_comentario = QLabel("")
        self.atlas_comentario.setObjectName("atlas")
        self.atlas_comentario.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.atlas_comentario.setWordWrap(True)
        painel_layout.addWidget(self.atlas_comentario)
        self.atlas_limite = QLabel("")
        self.atlas_limite.setObjectName("status")
        painel_layout.addWidget(self.atlas_limite)
        botoes_atlas = QHBoxLayout()
        btn_titulo = botao_icone("Título ATLAS", "copy")
        btn_titulo.clicked.connect(lambda: self.copiar_texto(self.atlas_titulo.text(), "Título ATLAS copiado."))
        btn_comentario = botao_icone("Comentário ATLAS", "copy")
        btn_comentario.clicked.connect(lambda: self.copiar_texto(self.atlas_comentario.text(), "Comentário ATLAS copiado."))
        botoes_atlas.addWidget(btn_titulo)
        botoes_atlas.addWidget(btn_comentario)
        botoes_atlas.addStretch(1)
        painel_layout.addLayout(botoes_atlas)
        rodape = QHBoxLayout()
        self.btn_erro = botao_icone("Ver erro completo", "alert")
        self.btn_erro.clicked.connect(self.mostrar_erro_completo)
        self.btn_erro.hide()
        btn_log = botao_icone("", "file")
        btn_log.setToolTip("Copiar log")
        btn_log.clicked.connect(self.copiar_log)
        self.btn_atualizar = botao_icone("Atualizar", "refresh")
        self.btn_atualizar.setToolTip("Buscar atualização")
        self.btn_atualizar.clicked.connect(self.buscar_atualizacao)
        versao_lbl = QLabel(f"v{VERSAO}")
        versao_lbl.setObjectName("status")
        rodape.addWidget(self.btn_erro)
        rodape.addWidget(btn_log)
        rodape.addWidget(self.btn_atualizar)
        rodape.addStretch(1)
        rodape.addWidget(versao_lbl)
        painel_layout.addLayout(rodape)
        self.barra_atualizacao = QProgressBar()
        self.barra_atualizacao.setRange(0, 100)
        self.barra_atualizacao.setValue(0)
        self.barra_atualizacao.setTextVisible(False)
        self.barra_atualizacao.hide()
        painel_layout.addWidget(self.barra_atualizacao)
        self.rolagem = QScrollArea()
        self.rolagem.setWidgetResizable(True)
        self.rolagem.setFrameShape(QFrame.NoFrame)
        self.rolagem.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.rolagem.setStyleSheet(
            "QScrollArea{background:transparent;border:none;}"
            "QScrollBar:vertical{background:transparent;width:8px;}"
            "QScrollBar::handle:vertical{background:#bae6fd;border-radius:4px;}"
            "QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0;}")
        self.painel.setStyleSheet("background:transparent;")
        self.rolagem.setWidget(self.painel)
        layout.addWidget(self.rolagem, 1)
        self.rolagem.hide()

        grip = QSizeGrip(self.container)
        grip.setFixedSize(16, 16)
        layout.addWidget(grip, 0, Qt.AlignRight | Qt.AlignBottom)

    def _recarregar_modelos(self):
        atual = self.config.get("modelo_carteirinha", "Automático")
        nomes = list(core.MODELOS.keys()) + [
            m.get("nome", "") for m in self.config.get("modelos_personalizados", [])
            if m.get("nome")]
        self.campo_modelo.blockSignals(True)
        self.campo_modelo.clear()
        self.campo_modelo.addItems(nomes)
        self.campo_modelo.setCurrentText(atual if atual in nomes else "Automático")
        self.campo_modelo.blockSignals(False)

    def _modelo_mudou(self, nome):
        self.config["modelo_carteirinha"] = nome
        try:
            core.salvar_config(self.config)
        except Exception:
            pass
        self.status.setText(f"Modelo de carteirinha: {nome}")

    def _cor_ponto(self, cor):
        self.ponto.setStyleSheet(
            f"background:{cor}; border-radius:4px;")

    def _posicionar_inicial(self):
        area = QGuiApplication.primaryScreen().availableGeometry()
        largura, altura = 560, 72
        self.resize(largura, altura)
        self.move(area.center().x() - largura // 2, area.bottom() - altura - 14)

    def _animar_para(self, largura, altura):
        area = QGuiApplication.primaryScreen().availableGeometry()
        largura = min(largura, area.width() - 16)
        altura = min(altura, area.height() - 16)
        base = self.geometry().bottom()
        x = self.geometry().center().x() - largura // 2
        y = base - altura + 1
        x = min(max(area.left() + 8, x), area.right() - largura - 8)
        y = min(max(area.top() + 8, y), area.bottom() - altura - 8)
        anim = QPropertyAnimation(self, b"geometry")
        anim.setDuration(240)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.setStartValue(self.geometry())
        from PySide6.QtCore import QRect
        anim.setEndValue(QRect(x, y, largura, altura))
        anim.start()
        self._anim = anim

    def alternar(self):
        self.recolher() if self.expandido else self.expandir()

    def expandir(self):
        if self.expandido:
            return
        self.expandido = True
        self.rolagem.show()
        self.btn_toggle.setText("Recolher")
        self.btn_toggle.setIcon(icone("chevron-down"))
        area = QGuiApplication.primaryScreen().availableGeometry()
        self._animar_para(min(620, area.width() - 16),
                          min(780, area.height() - 24))
        self.raise_()
        self.activateWindow()

    def recolher(self):
        if not self.expandido:
            return
        self.expandido = False
        self.rolagem.hide()
        self.btn_toggle.setText("Abrir")
        self.btn_toggle.setIcon(icone("chevron-up"))
        self._animar_para(560, 72)

    def mousePressEvent(self, evento):
        if evento.button() == Qt.LeftButton and evento.position().y() < 72:
            self._arrasto = evento.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, evento):
        if self._arrasto is not None and evento.buttons() & Qt.LeftButton:
            self.move(evento.globalPosition().toPoint() - self._arrasto)

    def mouseReleaseEvent(self, _evento):
        self._arrasto = None

    def notificar(self, titulo, detalhe):
        if self.toast is not None:
            self.toast.close()
        self.toast = Toast(titulo, detalhe, self.expandir)
        self.toast.show()

    # ---------- deteccao + OCR ----------
    def _imagem_clipboard(self):
        qimg = QGuiApplication.clipboard().image()
        if qimg.isNull():
            return None
        from PIL import Image
        qimg = qimg.convertToFormat(QImage.Format_RGBA8888)
        return Image.frombytes("RGBA", (qimg.width(), qimg.height()),
                               bytes(qimg.bits()), "raw", "RGBA").copy()

    def _clipboard_mudou(self):
        if not self.ignorar_clipboard:
            self._debounce.start()

    def _verificar_print(self):
        if self.processando:
            return
        img = self._imagem_clipboard()
        if img is None:
            self.ultima_assinatura = None
            return
        assinatura = core.assinatura_imagem(img)
        if assinatura == self.ultima_assinatura:
            return
        self.ultima_assinatura = assinatura
        if img.width >= 280 and img.height >= 120:
            self.registrar_evento("print_detectado", f"Imagem nova {img.width}x{img.height}.")
            self._processar(img, automatico=True)

    def abrir_recorte(self):
        self._recorte = RecorteInteligente(self)
        self._recorte.show()
        self._recorte.raise_()
        self._recorte.activateWindow()

    def _recorte_pronto(self, img, centro):
        self.status.setText("Recorte feito. Lendo a carteirinha…")
        self.notificar("Lendo o recorte", "Um instante…")
        def trabalho():
            try:
                try:
                    dados = core.ler_carteirinha(img, self.config)
                except Exception:
                    dados = {}
                faltando = [c for c in ("nome", "seguradora", "veiculo", "placa")
                            if not dados.get(c)]
                if faltando and self.config.get("usar_ia", True) and \
                        (self.config.get("openai_api_key") or "").strip():
                    ia = core.extrair_ia(img, self.config)
                    for chave, valor in ia.items():
                        if valor and not dados.get(chave):
                            dados[chave] = valor
                self.ponte.ocr_pronto.emit({**dados, "_radial": True,
                                            "_x": centro.x(), "_y": centro.y()}, False)
            except Exception:
                self.ponte.ocr_erro.emit(traceback.format_exc())
        threading.Thread(target=trabalho, daemon=True).start()

    def _mostrar_radial(self, dados):
        centro = QPoint(dados.get("_x", 400), dados.get("_y", 400))
        resumo = " · ".join(x for x in [dados.get("nome"), dados.get("seguradora"),
                                         dados.get("placa")] if x) or "Carteirinha"
        opcoes = [
            ("Mensagem", "WhatsApp", lambda: self.copiar()),
            ("Título ATLAS", "copiar", lambda: self.copiar_texto(
                self.atlas_titulo.text(), "Título ATLAS copiado.")),
            ("Comentário", "ATLAS", lambda: self.copiar_texto(
                self.atlas_comentario.text(), "Comentário ATLAS copiado.")),
            ("Abrir painel", "conferir", lambda: self.expandir()),
            ("Mensagem + ATLAS", "título depois", lambda: (
                self.copiar(), self.status.setText(
                    "Mensagem copiada. Título ATLAS: " + self.atlas_titulo.text()))),
            ("Cancelar", "Esc", lambda: None),
        ]
        self._radial = MenuRadial(self, centro, opcoes, resumo)
        self._radial.show()
        self._radial.raise_()
        self._radial.activateWindow()

    def processar_manual(self):
        img = self._imagem_clipboard()
        if img is None:
            self.status.setText("Nenhum print na área de transferência.")
            self.notificar("Nenhum print encontrado",
                           "Recorte a carteirinha com Win+Shift+S e tente de novo.")
            return
        self.ultima_assinatura = core.assinatura_imagem(img)
        self._processar(img, automatico=False)

    def _processar(self, img, automatico):
        if self.processando:
            return
        self.processando = True
        self._cor_ponto("#38bdf8")
        self.status.setText("Print detectado. Lendo a carteirinha…" if automatico
                            else "Lendo a carteirinha…")

        def trabalho():
            try:
                try:
                    dados = core.ler_carteirinha(img, self.config)
                except Exception:
                    dados = {}
                faltando = [c for c in ("nome", "seguradora", "veiculo", "placa")
                            if not dados.get(c)]
                if faltando and self.config.get("usar_ia", True) \
                        and (self.config.get("openai_api_key") or "").strip():
                    ia = core.extrair_ia(img, self.config)
                    for chave, valor in ia.items():
                        if valor and not dados.get(chave):
                            dados[chave] = valor
                if not dados:
                    raise RuntimeError("OCR nao leu o print e a IA nao esta configurada.")
                self.ponte.ocr_pronto.emit(dados, automatico)
            except Exception as exc:
                self.ponte.ocr_erro.emit(traceback.format_exc())

        threading.Thread(target=trabalho, daemon=True).start()

    def _concluir(self, dados, automatico):
        self.processando = False
        self._cor_ponto("#4ade80")
        self.campos_valores = dados
        for chave, campo in self.campos.items():
            campo.setText(dados.get(chave, ""))
        if dados.get("vencimento_1a"):
            self.campo_vencimento.setText(dados["vencimento_1a"])
        if dados.get("forma_pagamento"):
            self.campo_forma.setCurrentText(dados["forma_pagamento"])
        self.atualizar_mensagem()
        self.atualizar_atlas()
        faltando = [c for c, campo in self.campos.items() if not campo.text().strip()]
        parece = bool(dados.get("seguradora") or dados.get("placa"))
        resumo = " · ".join(x for x in [dados.get("nome"), dados.get("seguradora"),
                                         dados.get("placa")] if x)
        if automatico and not parece:
            self.status.setText("Print detectado, mas não parece carteirinha.")
            self.registrar_evento("print_ignorado", "Sem seguradora nem placa.")
            self.notificar("Print detectado",
                           "Não identifiquei seguradora nem placa. Se era carteirinha, clique para conferir.")
            return
        if dados.get("_radial"):
            self._mostrar_radial(dados)
            self.status.setText("Escolha na roda o que copiar.")
            return
        self.expandir()
        if faltando:
            self.status.setText(f"Confira/preencha: {', '.join(faltando)}")
            self.registrar_evento("carteirinha_parcial", resumo or "Campos faltando.")
            self.notificar("Carteirinha detectada",
                           (resumo + " — " if resumo else "") +
                           f"faltou: {', '.join(faltando)}. Confira no painel.")
        else:
            self.copiar(avisar=False)
            self.status.setText("Mensagem copiada. Confira antes de colar.")
            self.registrar_evento("carteirinha_pronta", resumo)
            self.notificar("Carteirinha detectada",
                           (resumo + " — " if resumo else "") +
                           "mensagem já copiada. Confira e cole no WhatsApp.")

    def _falhar(self, erro):
        self.processando = False
        self._cor_ponto("#f87171")
        self.status.setText("Não consegui ler o print. Veja o erro completo abaixo.")
        self.ultimo_erro = erro
        registrar_log("ERRO", "Falha no OCR:\n" + erro + "\nDiagnóstico:\n" + core.diagnostico_ocr())
        self.registrar_evento("erro_ocr", erro.strip().splitlines()[-1][:200] if erro.strip() else "erro")
        self.expandir()
        self.btn_erro.show()
        self.notificar("Erro ao ler o print",
                       "Clique para abrir o painel e usar 'Ver erro completo'.")

    def mostrar_erro_completo(self):
        texto = self.ultimo_erro or "Nenhum erro registrado nesta sessão."
        texto += "\n\n--- Diagnóstico OCR ---\n" + core.diagnostico_ocr()
        texto += f"\n\nLog completo: {LOG_ARQUIVO}"
        dlg = QDialog(self, Qt.Dialog | Qt.WindowStaysOnTopHint)
        dlg.setWindowTitle("Erro completo — Carteirinha Dock")
        dlg.resize(760, 560)
        dlg.setStyleSheet(ESTILO + "QDialog{background:#eef5fb;}")
        lay = QVBoxLayout(dlg)
        caixa = QTextEdit()
        caixa.setReadOnly(True)
        caixa.setPlainText(texto)
        lay.addWidget(caixa, 1)
        botoes = QHBoxLayout()
        btn_copiar = QPushButton("Copiar erro completo")
        btn_copiar.setObjectName("primario")
        btn_copiar.clicked.connect(lambda: self.copiar_texto(texto, "Erro completo copiado."))
        btn_pasta = QPushButton("Abrir pasta de logs")
        btn_pasta.clicked.connect(lambda: os.startfile(LOG_DIR) if hasattr(os, "startfile") else None)
        btn_fechar = QPushButton("Fechar")
        btn_fechar.clicked.connect(dlg.close)
        botoes.addWidget(btn_copiar)
        botoes.addWidget(btn_pasta)
        botoes.addStretch(1)
        botoes.addWidget(btn_fechar)
        lay.addLayout(botoes)
        self.dialogo_erro = dlg
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def copiar_log(self):
        try:
            linhas = LOG_ARQUIVO.read_text(encoding="utf-8", errors="replace").splitlines()[-300:]
            texto = "\n".join(linhas)
        except Exception:
            texto = f"Log ainda não criado em {LOG_ARQUIVO}"
        self.copiar_texto(texto, "Log copiado (últimas 300 linhas).")

    def buscar_atualizacao(self):
        self.expandir()
        self.btn_atualizar.setEnabled(False)
        self.barra_atualizacao.setRange(0, 0)  # animacao indeterminada
        self.barra_atualizacao.show()
        self.status.setText("Buscando atualização…")
        def trabalho():
            resultado = self.verificar_atualizacao(
                progresso=lambda texto, pct: self.ponte.atualizacao.emit(texto, pct))
            registrar_log("INFO", f"Verificação de atualização: {resultado}")
            if resultado.get("atualizado"):
                self.ponte.atualizacao.emit(
                    f"Você já está na versão mais recente (v{VERSAO}).", 100)
            elif resultado.get("ok"):
                self.ponte.atualizacao.emit(
                    f"Atualização v{resultado.get('nova_versao')} baixada. "
                    "O dock vai fechar, aplicar e reabrir sozinho.", 100)
            else:
                self.ponte.atualizacao.emit(
                    "Não consegui atualizar: " + str(resultado.get("motivo", "erro")), 100)
        threading.Thread(target=trabalho, daemon=True).start()

    def _progresso_atualizacao(self, texto, pct):
        self.status.setText(texto)
        if pct >= 100:
            self.barra_atualizacao.setRange(0, 100)
            self.barra_atualizacao.setValue(100)
            self.btn_atualizar.setEnabled(True)
            QTimer.singleShot(2500, self.barra_atualizacao.hide)
        elif pct > 0:
            self.barra_atualizacao.setRange(0, 100)
            self.barra_atualizacao.setValue(pct)

    # ---------- bandeja / minimizar ----------
    def _icone_bandeja(self):
        pix = QPixmap(64, 64)
        pix.fill(Qt.transparent)
        pintor = QPainter(pix)
        pintor.setRenderHint(QPainter.Antialiasing)
        pintor.setBrush(QColor("#0ea5e9"))
        pintor.setPen(Qt.NoPen)
        pintor.drawRoundedRect(4, 18, 56, 28, 14, 14)
        pintor.setBrush(QColor("#4ade80"))
        pintor.drawEllipse(14, 27, 10, 10)
        pintor.end()
        return QIcon(pix)

    def _iniciar_bandeja(self):
        self.bandeja = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.bandeja = QSystemTrayIcon(self._icone_bandeja(), self)
        self.bandeja.setToolTip("Carteirinha Dock")
        menu = QMenu()
        for rotulo, acao in [("Abrir", self.mostrar_da_bandeja),
                             ("Ler print", lambda: (self.mostrar_da_bandeja(),
                                                    self.processar_manual())),
                             ("Configurações", self.abrir_configuracoes),
                             ("Buscar atualização", self.buscar_atualizacao),
                             ("Sair", QApplication.quit)]:
            item = QAction(rotulo, self)
            item.triggered.connect(acao)
            menu.addAction(item)
        self.bandeja.setContextMenu(menu)
        self.bandeja.activated.connect(
            lambda motivo: self.mostrar_da_bandeja()
            if motivo in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) else None)
        self.bandeja.show()

    def minimizar_bandeja(self):
        self.hide()
        if self.bandeja is not None:
            self.bandeja.showMessage(
                "Carteirinha Dock",
                "Minimizado para a bandeja. Continuo detectando prints; "
                "clique no ícone para abrir.",
                QSystemTrayIcon.Information, 3000)

    def mostrar_da_bandeja(self):
        self.show()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, evento):
        evento.ignore()
        self.minimizar_bandeja()

    # ---------- configuracoes ----------
    def abrir_configuracoes(self):
        dlg = QDialog(self, Qt.Dialog | Qt.WindowStaysOnTopHint)
        dlg.setWindowTitle("Configurações — Carteirinha Dock")
        dlg.resize(520, 340)
        dlg.setStyleSheet(ESTILO + "QDialog{background:#eef5fb;}")
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(10)
        titulo = QLabel("Inteligência artificial (OpenAI)")
        titulo.setObjectName("titulo")
        lay.addWidget(titulo)
        ajuda = QLabel("Com a chave, quando o OCR local não ler algum campo, "
                       "a imagem é enviada para a OpenAI completar nome, "
                       "seguradora, veículo e placa. A chave fica salva só "
                       "neste computador, no config.json.")
        ajuda.setObjectName("status")
        ajuda.setWordWrap(True)
        lay.addWidget(ajuda)
        rotulo_chave = QLabel("Chave da OpenAI")
        rotulo_chave.setObjectName("rotulo")
        lay.addWidget(rotulo_chave)
        campo_chave = QLineEdit(self.config.get("openai_api_key", ""))
        campo_chave.setEchoMode(QLineEdit.Password)
        campo_chave.setPlaceholderText("sk-...")
        lay.addWidget(campo_chave)
        rotulo_modelo = QLabel("Modelo")
        rotulo_modelo.setObjectName("rotulo")
        lay.addWidget(rotulo_modelo)
        campo_modelo = QComboBox()
        campo_modelo.setEditable(True)
        campo_modelo.addItems(["gpt-4o-mini", "gpt-4o", "gpt-4.1-mini", "gpt-4.1"])
        campo_modelo.setCurrentText(self.config.get("openai_model", "gpt-4o-mini"))
        lay.addWidget(campo_modelo)
        rotulo_novo = QLabel("Novo modelo de carteirinha")
        rotulo_novo.setObjectName("rotulo")
        lay.addWidget(rotulo_novo)
        linha_novo = QHBoxLayout()
        campo_novo_nome = QLineEdit()
        campo_novo_nome.setPlaceholderText("Nome do modelo")
        campo_novo_seg = QLineEdit()
        campo_novo_seg.setPlaceholderText("Seguradora")
        linha_novo.addWidget(campo_novo_nome, 1)
        linha_novo.addWidget(campo_novo_seg, 1)
        lay.addLayout(linha_novo)
        ajuda_modelo = QLabel("Modelos prontos no painel: Automático, Yelum, HDI, Porto, "
                              "Azul, Allianz, Tokio, Suhai e Bradesco. O modelo fixa a "
                              "seguradora esperada e o OCR testa várias preparações da "
                              "imagem, ficando com a leitura mais completa.")
        ajuda_modelo.setObjectName("status")
        ajuda_modelo.setWordWrap(True)
        lay.addWidget(ajuda_modelo)
        chk_ia = QCheckBox("Usar IA quando o OCR não ler todos os campos")
        chk_ia.setChecked(bool(self.config.get("usar_ia", True)))
        lay.addWidget(chk_ia)
        botoes = QHBoxLayout()
        btn_salvar = QPushButton("Salvar")
        btn_salvar.setObjectName("primario")
        btn_cancelar = QPushButton("Cancelar")
        btn_cancelar.clicked.connect(dlg.close)
        def salvar():
            self.config["openai_api_key"] = campo_chave.text().strip()
            self.config["openai_model"] = campo_modelo.currentText().strip() or "gpt-4o-mini"
            self.config["usar_ia"] = chk_ia.isChecked()
            if campo_novo_nome.text().strip():
                modelos = self.config.get("modelos_personalizados", [])
                modelos = [m for m in modelos
                           if m.get("nome") != campo_novo_nome.text().strip()]
                modelos.append({"nome": campo_novo_nome.text().strip(),
                                "seguradora": campo_novo_seg.text().strip().upper()})
                self.config["modelos_personalizados"] = modelos
                self.config["modelo_carteirinha"] = campo_novo_nome.text().strip()
            try:
                core.salvar_config(self.config)
                self._recarregar_modelos()
                self.status.setText("Configurações salvas.")
                registrar_log("INFO", "Configuracoes salvas (chave OpenAI "
                              + ("definida" if self.config["openai_api_key"] else "vazia") + ").")
            except Exception:
                registrar_log("ERRO", "Falha ao salvar config:\n" + traceback.format_exc())
                self.status.setText("Não consegui salvar as configurações. Veja o log.")
            dlg.close()
        btn_salvar.clicked.connect(salvar)
        botoes.addWidget(btn_salvar)
        botoes.addWidget(btn_cancelar)
        botoes.addStretch(1)
        lay.addLayout(botoes)
        self.dialogo_config = dlg
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    # ---------- mensagem ----------
    def atualizar_mensagem(self):
        dados = {c: campo.text().strip() for c, campo in self.campos.items()}
        dados["nome_completo"] = dados["nome"]
        try:
            msg = core.montar_mensagem(dados, self.config["template"])
        except Exception as exc:
            msg = f"(erro no template: {exc})"
        self.texto.setPlainText(msg)

    def atualizar_atlas(self):
        atlas = core.montar_atlas(self.campo_vencimento.text().strip(" _/"),
                                  self.campo_forma.currentText(), self.config)
        self.atlas = atlas
        self.atlas_titulo.setText(atlas["titulo"])
        self.atlas_comentario.setText(atlas["comentario"])
        self.atlas_limite.setText(
            f"Data limite sugerida: {atlas['limite']} (vencimento + 3 dias)"
            if atlas["limite"] else "Preencha o vencimento para calcular a data limite (+3 dias).")

    def copiar_texto(self, texto, aviso):
        self.ignorar_clipboard = True
        QGuiApplication.clipboard().setText(texto)
        QTimer.singleShot(400, lambda: setattr(self, "ignorar_clipboard", False))
        self.ultima_assinatura = None
        self.status.setText(aviso)

    def copiar(self, avisar=True):
        self.ignorar_clipboard = True
        QGuiApplication.clipboard().setText(self.texto.toPlainText().strip())
        QTimer.singleShot(400, lambda: setattr(self, "ignorar_clipboard", False))
        self.ultima_assinatura = None
        if avisar:
            self.status.setText("Copiado! Cole no WhatsApp com Ctrl+V.")

    def _recarregar_config(self):
        self.config = core.carregar_config()
        self.atualizar_mensagem()
        self.registrar_evento("config_alterada", "Template atualizado via API.")
        self.notificar("Configuração atualizada", "O texto da mensagem foi alterado via API.")

    def _executar_comando(self, acao):
        if acao == "expandir":
            self.expandir()
        elif acao == "recolher":
            self.recolher()
        elif acao == "ler":
            self.processar_manual()
        elif acao == "copiar":
            self.copiar()
        elif acao == "sair_atualizar":
            QTimer.singleShot(400, QApplication.quit)

    def registrar_evento(self, tipo, detalhe):
        self.eventos.append({
            "quando": datetime.now().isoformat(timespec="seconds"),
            "tipo": tipo,
            "detalhe": detalhe,
        })
        self.eventos = self.eventos[-100:]
        registrar_log("INFO", f"{tipo}: {detalhe}")

    # ---------- atalho global ----------
    def _iniciar_atalho(self):
        try:
            from pynput import keyboard
            listener = keyboard.GlobalHotKeys(
                {"<ctrl>+<shift>+m": lambda: self.ponte.comando.emit("ler")})
            listener.daemon = True
            listener.start()
            # segurar C + clique direito = recorte inteligente
            estado = {"c": False}
            def ao_teclar(tecla):
                try:
                    if tecla.char and tecla.char.lower() == "c":
                        estado["c"] = True
                except Exception:
                    pass
            def ao_soltar(tecla):
                try:
                    if tecla.char and tecla.char.lower() == "c":
                        estado["c"] = False
                except Exception:
                    pass
            from pynput import mouse as pynput_mouse
            def ao_clicar(_x, _y, botao, pressionado):
                if pressionado and estado["c"] and botao == pynput_mouse.Button.right:
                    self.ponte.recorte.emit()
            kb = keyboard.Listener(on_press=ao_teclar, on_release=ao_soltar)
            kb.daemon = True
            kb.start()
            ms = pynput_mouse.Listener(on_click=ao_clicar)
            ms.daemon = True
            ms.start()
            self._listeners = (kb, ms)
        except Exception:
            pass

    # ---------- API local ----------
    def _token(self):
        arquivo = BASE / "api-token.txt"
        if arquivo.exists():
            return arquivo.read_text(encoding="utf-8").strip()
        token = secrets.token_urlsafe(24)
        arquivo.write_text(token, encoding="utf-8")
        return token

    def _iniciar_api(self):
        dock = self
        token = self._token()

        class Manipulador(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def _json(self, codigo, obj):
                corpo = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(codigo)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(corpo)))
                self.end_headers()
                self.wfile.write(corpo)

            def _autorizado(self):
                return self.headers.get("X-API-Key") == token

            def _corpo(self):
                tamanho = int(self.headers.get("Content-Length") or 0)
                if not tamanho:
                    return {}
                try:
                    return json.loads(self.rfile.read(tamanho).decode("utf-8"))
                except Exception:
                    return {}

            def do_GET(self):
                if self.path == "/health":
                    self._json(200, {"ok": True, "versao": VERSAO})
                elif self.path == "/status":
                    self._json(200, {
                        "versao": VERSAO,
                        "expandido": dock.expandido,
                        "processando": dock.processando,
                        "status": dock.status.text(),
                        "campos": dock.campos_valores,
                        "atlas": getattr(dock, "atlas", {}),
                        "ultimo_evento": dock.eventos[-1] if dock.eventos else None,
                    })
                elif self.path == "/eventos":
                    self._json(200, {"eventos": dock.eventos})
                else:
                    self._json(404, {"erro": "rota nao encontrada"})

            def do_POST(self):
                if not self._autorizado():
                    return self._json(401, {"erro": "X-API-Key invalida"})
                if self.path == "/comando":
                    acao = self._corpo().get("acao", "")
                    if acao not in ("expandir", "recolher", "ler", "copiar"):
                        return self._json(400, {"erro": "acao invalida"})
                    dock.ponte.comando.emit(acao)
                    self._json(200, {"ok": True, "acao": acao})
                elif self.path == "/atualizacao/verificar":
                    self._json(200, dock.verificar_atualizacao())
                else:
                    self._json(404, {"erro": "rota nao encontrada"})

            def do_PUT(self):
                if not self._autorizado():
                    return self._json(401, {"erro": "X-API-Key invalida"})
                if self.path == "/config":
                    template = self._corpo().get("template", "").strip()
                    if not template:
                        return self._json(400, {"erro": "template vazio"})
                    config = core.carregar_config()
                    config["template"] = template
                    (BASE / "config.json").write_text(
                        json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
                    dock.ponte.config_alterada.emit()
                    self._json(200, {"ok": True})
                else:
                    self._json(404, {"erro": "rota nao encontrada"})

        try:
            servidor = ThreadingHTTPServer(("127.0.0.1", API_PORTA), Manipulador)
            threading.Thread(target=servidor.serve_forever, daemon=True).start()
        except OSError:
            self.registrar_evento("api_indisponivel", f"Porta {API_PORTA} ocupada.")

    def verificar_atualizacao(self, progresso=None):
        """Atualização sem instalador: consulta o manifesto (update_url),
        baixa o zip da nova versão, confere o SHA-256, extrai em staging e
        dispara um atualizador oculto que espera este processo fechar,
        copia os arquivos por cima (preservando config/token/logs/tessdata)
        e reabre o dock. O usuário não baixa nem instala nada na mão."""
        url = self.config.get("update_url", "").strip()
        if not url:
            return {"ok": False, "motivo": "update_url nao configurada no config.json"}
        if progresso:
            progresso("Consultando a versão mais recente…", 25)
        try:
            with urllib.request.urlopen(url, timeout=15) as resp:
                manifesto = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            return {"ok": False, "motivo": f"falha ao consultar manifesto: {exc}"}
        nova = str(manifesto.get("versao", ""))
        def chave(v):
            return tuple(int(x) if x.isdigit() else 0 for x in v.replace("-", ".").split("."))
        if not nova or chave(nova) <= chave(VERSAO):
            return {"ok": True, "atualizado": True, "versao": VERSAO}
        destino = RAIZ / "atualizacoes"
        destino.mkdir(exist_ok=True)
        arquivo = destino / f"carteirinha-dock-{nova}.zip"
        if progresso:
            progresso(f"Baixando a v{nova}…", 55)
        try:
            urllib.request.urlretrieve(manifesto["zip_url"], arquivo)
            esperado = str(manifesto.get("sha256", "")).lower()
            if esperado:
                obtido = hashlib.sha256(arquivo.read_bytes()).hexdigest()
                if obtido != esperado:
                    return {"ok": False, "motivo": "sha256 do pacote nao confere; atualizacao abortada"}
            staging = destino / f"staging-{nova}"
            if staging.exists():
                import shutil; shutil.rmtree(staging)
            staging.mkdir(parents=True)
            with zipfile.ZipFile(arquivo) as zf:
                for nome in zf.namelist():
                    alvo = (staging / nome).resolve()
                    if not str(alvo).startswith(str(staging.resolve())):
                        return {"ok": False, "motivo": "pacote com caminho invalido; abortado"}
                zf.extractall(staging)
            # Se o zip tiver uma pasta raiz unica, usa ela como origem.
            filhos = [f for f in staging.iterdir()]
            origem = filhos[0] if len(filhos) == 1 and filhos[0].is_dir() else staging
        except Exception as exc:
            registrar_log("ERRO", "Falha ao baixar/extrair atualização:\n" + traceback.format_exc())
            return {"ok": False, "motivo": f"falha ao baixar pacote: {exc}"}
        if progresso:
            progresso("Aplicando a atualização…", 90)
        atualizador = destino / "atualizar.ps1"
        atualizador.write_text(
            "param([int]$PidAntigo,[string]$Origem,[string]$Destino)\n"
            "try { Wait-Process -Id $PidAntigo -Timeout 30 -ErrorAction SilentlyContinue } catch {}\n"
            "Start-Sleep -Milliseconds 800\n"
            "$preservar = @('config.json','api-token.txt','logs','tessdata','atualizacoes')\n"
            "Get-ChildItem -LiteralPath $Origem -Force | ForEach-Object {\n"
            "  if ($preservar -notcontains $_.Name) {\n"
            "    Copy-Item -LiteralPath $_.FullName -Destination $Destino -Recurse -Force\n"
            "  }\n"
            "}\n"
            "$exe = Join-Path $Destino 'CarteirinhaDock.exe'\n"
            "if (Test-Path $exe) { Start-Process $exe }\n",
            encoding="utf-8")
        self.registrar_evento("atualizacao_baixada", f"v{nova} baixada; aplicando e reiniciando.")
        subprocess.Popen(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-WindowStyle", "Hidden", "-File", str(atualizador),
             "-PidAntigo", str(os.getpid()), "-Origem", str(origem),
             "-Destino", str(RAIZ)],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        # Fechar pela thread da interface: QTimer em thread de trabalho nao dispara.
        self.ponte.comando.emit("sair_atualizar")
        return {"ok": True, "atualizado": False, "nova_versao": nova,
                "proximo_passo": "Atualizacao baixada; o dock vai fechar, aplicar e reabrir sozinho."}


if __name__ == "__main__":
    if "--teste-parser" in sys.argv:
        exemplo = ("ALLIANZ SEGUROS\nSegurado: MARIA EXEMPLO DA SILVA\n"
                   "Veiculo: RENAULT KWID ZEN 1.0\nPlaca: ABC1D23")
        print(core.extrair(exemplo))
        sys.exit(0)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    dock = Dock()
    dock.show()
    sys.exit(app.exec())
