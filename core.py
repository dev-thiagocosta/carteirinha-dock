"""Nucleo local: OCR + extracao + mensagem. Sem interface."""
import base64
import hashlib
import io
import json
import os
import urllib.request
import re
import sys
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path

BASE = Path(__file__).resolve().parent
CONFIG_PATH = BASE / "config.json"

SEGURADORAS = {
    "ALLIANZ": "ALLIANZ",
    "HDI": "HDI",
    "PORTO SEGURO": "PORTO SEGURO",
    "AZUL SEGUROS": "AZUL",
    "AZUL": "AZUL",
    "YELUM": "YELUM",
    "TOKIO MARINE": "TOKIO MARINE",
    "BRADESCO": "BRADESCO",
    "SUHAI": "SUHAI",
    "MAPFRE": "MAPFRE",
    "ZURICH": "ZURICH",
    "SOMPO": "SOMPO",
    "ITAU": "ITAÚ",
    "PIER": "PIER",
    "ESSOR": "ESSOR",
    "ALFA SEGUROS": "ALFA",
    "JUSTOS": "JUSTOS",
}

MARCAS = [
    "RENAULT", "FIAT", "VOLKSWAGEN", "VW", "CHEVROLET", "GM", "FORD", "HYUNDAI",
    "TOYOTA", "HONDA", "NISSAN", "JEEP", "PEUGEOT", "CITROEN", "MITSUBISHI",
    "KIA", "BYD", "CHERY", "CAOA", "BMW", "MERCEDES", "AUDI", "VOLVO",
    "LAND ROVER", "PORSCHE", "YAMAHA", "KAWASAKI", "SUZUKI", "HARLEY",
]

PLACA_RE = re.compile(r"\b([A-Z]{3})[-\s]?([0-9])([A-Z0-9])([0-9]{2})\b")


def sem_acento(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def linhas(texto: str):
    return [re.sub(r"\s+", " ", l).strip() for l in texto.splitlines() if l.strip()]


def valor_apos_rotulo(ls, rotulos):
    for i, linha in enumerate(ls):
        norm = sem_acento(linha).upper()
        for rot in rotulos:
            if rot in norm:
                resto = re.split(r"[:\-]", linha, maxsplit=1)
                if len(resto) > 1 and len(resto[1].strip()) >= 3:
                    return resto[1].strip()
                if i + 1 < len(ls):
                    return ls[i + 1].strip()
    return ""


def extrair(texto_ocr: str) -> dict:
    ls = linhas(texto_ocr)
    texto_norm = sem_acento(texto_ocr).upper()

    seguradora = ""
    for chave, nome in SEGURADORAS.items():
        if chave in texto_norm:
            seguradora = nome
            break

    placa = ""
    m = PLACA_RE.search(texto_norm)
    if m:
        placa = "".join(m.groups())

    nome = valor_apos_rotulo(ls, ["SEGURADO", "CLIENTE", "NOME", "PROPONENTE"])
    if sem_acento(nome).upper().strip() in SEGURADORAS or \
            sem_acento(nome).upper().strip() == seguradora:
        nome = ""
    if not nome:
        for linha in ls:
            palavras = linha.split()
            norm_linha = sem_acento(linha).upper()
            if len(palavras) >= 2 and all(p.isalpha() for p in palavras) and \
                    not any(chave in norm_linha for chave in SEGURADORAS) and \
                    not any(marca in norm_linha for marca in MARCAS) and \
                    not any(r in norm_linha for r in
                            ("SEGURO", "APOLICE", "VIGENCIA", "ASSISTENCIA", "CARTAO")):
                nome = linha
                break
    nome = re.sub(r"[^A-Za-zÀ-ÿ' ]", "", nome).strip()
    if len(nome.split()) < 2:
        nome = ""
        for linha in ls:
            limpa = sem_acento(linha).upper()
            if (
                2 <= len(linha.split()) <= 6
                and re.fullmatch(r"[A-Z ]+", limpa)
                and not any(s in limpa for s in SEGURADORAS)
                and not any(marca in limpa for marca in MARCAS)
                and not any(p in limpa for p in ["SEGURO", "APOLICE", "VIGENCIA", "ASSISTENCIA", "CARTAO", "AUTO"])
            ):
                nome = linha.title()
                break

    veiculo = valor_apos_rotulo(ls, ["VEICULO", "MODELO", "AUTOMOVEL", "ITEM"])
    if not veiculo:
        for linha in ls:
            limpa = sem_acento(linha).upper()
            if any(marca in limpa for marca in MARCAS):
                veiculo = linha
                break
    if placa:
        veiculo = PLACA_RE.sub("", sem_acento(veiculo).upper()).strip(" -/")
    veiculo = re.sub(r"\s+", " ", veiculo).strip()

    # Vencimento da 1a parcela e forma de pagamento (quando aparecem no print;
    # na carteirinha geralmente nao aparecem, ai o usuario preenche no painel)
    vencimento_1a = ""
    for linha in ls:
        norm = sem_acento(linha).upper()
        if "VIGENCIA" in norm:
            continue
        if any(k in norm for k in ["1A PARCELA", "PRIMEIRA PARCELA", "VENCIMENTO", "VENC."]):
            m_data = re.search(r"(\d{2}/\d{2}/\d{4})", linha)
            if m_data:
                vencimento_1a = m_data.group(1)
                break
    forma_pagamento = ""
    for chave, rotulo in [
        ("CARTAO DE CREDITO", "Cartão de crédito"),
        ("DEBITO EM CONTA", "Débito em conta"),
        ("BOLETO", "Boleto"),
        ("PIX", "Pix"),
        ("A VISTA", "À vista"),
    ]:
        if chave in texto_norm:
            forma_pagamento = rotulo
            break

    primeiro_nome = nome.split()[0].title() if nome else ""
    return {
        "nome": primeiro_nome,
        "nome_completo": nome.title() if nome else "",
        "seguradora": seguradora,
        "veiculo": veiculo.title() if veiculo.isupper() else veiculo,
        "placa": placa,
        "vencimento_1a": vencimento_1a,
        "forma_pagamento": forma_pagamento,
    }


def saudacao(agora=None):
    h = (agora or datetime.now()).hour
    if h < 12:
        return "Bom dia"
    if h < 18:
        return "Boa tarde"
    return "Boa noite"


def montar_mensagem(dados: dict, template: str) -> str:
    return template.format(saudacao=saudacao(), **dados)


def carregar_config():
    padrao = {
        "template": (
            "{saudacao}, {nome}. Tudo bem? Me chamo Thiago, do *Grupo RCaldas*. "
            "O motivo do contato é para sinalizar que o seu *SEGURO AUTO - {seguradora}* "
            "vinculado ao veículo *{veiculo}* de placa *{placa}* está efetivado. "
            "Obrigado por confiar em nós! 🤝🏻\n"
            "Estarei enviando aqui a sua carteirinha para caso precise entrar em contato "
            "referente a suporte ou assistências.\n"
            "OBS: Basta clicar na imagem para ter acesso ou baixar a sua carteirinha"
        ),
        "update_url": "https://github.com/dev-thiagocosta/carteirinha-dock/releases/latest/download/manifest.json",
        "openai_api_key": "",
        "openai_model": "gpt-4o-mini",
        "usar_ia": True,
        "modelo_carteirinha": "Automático",
        "modelos_personalizados": [],
    }
    if CONFIG_PATH.exists():
        try:
            padrao.update({k: v for k, v in json.loads(CONFIG_PATH.read_text(encoding="utf-8")).items() if v not in ("", None)})
        except Exception:
            pass
    raiz = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else BASE
    config_raiz = raiz / "config.json"
    if config_raiz != CONFIG_PATH and config_raiz.exists():
        try:
            padrao.update({k: v for k, v in json.loads(config_raiz.read_text(encoding="utf-8")).items() if v not in ("", None)})
        except Exception:
            pass
    return padrao


def salvar_config(config):
    raiz = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else BASE
    (raiz / "config.json").write_text(
        json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")


def imagem_da_area_de_transferencia():
    from PIL import ImageGrab

    img = ImageGrab.grabclipboard()
    if img is None or isinstance(img, list):
        return None
    return img.copy()


def assinatura_imagem(img) -> str:
    thumb = img.convert("RGB")
    thumb.thumbnail((64, 64))
    return f"{img.size[0]}x{img.size[1]}:" + hashlib.sha1(thumb.tobytes()).hexdigest()


def ocr_da_imagem(img) -> str:
    from PIL import ImageOps
    import pytesseract

    # No .exe (PyInstaller), __file__ fica em _internal; os dados podem estar
    # em _internal ou na raiz da instalacao. Procura nos dois lugares.
    raizes = [BASE, BASE.parent]
    if getattr(sys, "frozen", False):
        raizes.insert(0, Path(sys.executable).resolve().parent)
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            raizes.insert(0, Path(meipass))
    candidatos = []
    for raiz in raizes:
        candidatos += [raiz / "tesseract" / "tesseract.exe", raiz / "tesseract.exe"]
    candidatos += [
        Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
        Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
    ]
    for candidato in candidatos:
        if candidato.exists():
            pytesseract.pytesseract.tesseract_cmd = str(candidato)
            break

    img = img.convert("L")
    if max(img.size) < 1600:
        img = img.resize((img.width * 2, img.height * 2))
    img = ImageOps.autocontrast(img)
    tessdata_local = next(
        (r / "tessdata" for r in raizes if (r / "tessdata" / "por.traineddata").exists()),
        None,
    )
    # Nao usar --tessdata-dir com aspas: o pytesseract quebra o caminho com
    # espacos (ex.: "Thiago Costa") e o Tesseract procura a pasta com aspas.
    # TESSDATA_PREFIX no ambiente resolve sem passar pelo parsing de argumentos.
    if tessdata_local:
        os.environ["TESSDATA_PREFIX"] = str(tessdata_local)
    try:
        return pytesseract.image_to_string(img, lang="por+eng")
    except Exception:
        return pytesseract.image_to_string(img, lang="eng")




MODELOS = {
    "Automático": {},
    "Yelum": {"seguradora": "YELUM"},
    "HDI": {"seguradora": "HDI"},
    "Porto Seguro": {"seguradora": "PORTO SEGURO"},
    "Azul": {"seguradora": "AZUL"},
    "Allianz": {"seguradora": "ALLIANZ"},
    "Tokio Marine": {"seguradora": "TOKIO MARINE"},
    "Suhai": {"seguradora": "SUHAI"},
    "Bradesco": {"seguradora": "BRADESCO"},
}


def pontuar(dados):
    return sum(2 if dados.get(k) else 0 for k in ("nome", "seguradora", "veiculo", "placa")) \
        + sum(1 if dados.get(k) else 0 for k in ("vencimento_1a", "forma_pagamento"))


def ler_carteirinha(img, config=None):
    """Tenta varias preparacoes de imagem e fica com a leitura mais completa.
    O modelo escolhido fixa a seguradora esperada e ajuda o parser."""
    config = config or {}
    modelo = config.get("modelo_carteirinha", "Automático")
    esperado = MODELOS.get(modelo, {}).get("seguradora", "")
    for personalizado in config.get("modelos_personalizados", []):
        if personalizado.get("nome") == modelo:
            esperado = personalizado.get("seguradora", "").upper()
    from PIL import ImageOps
    variantes = [img]
    cinza = img.convert("L")
    variantes.append(ImageOps.autocontrast(cinza).convert("RGB"))
    variantes.append(cinza.point(lambda p: 255 if p > 160 else 0).convert("RGB"))
    variantes.append(ImageOps.invert(cinza).convert("RGB"))
    melhor, melhor_pontos = {}, -1
    for variante in variantes:
        try:
            dados = extrair(ocr_da_imagem(variante))
        except Exception:
            continue
        if esperado and not dados.get("seguradora"):
            dados["seguradora"] = esperado
        pontos = pontuar(dados)
        if pontos > melhor_pontos:
            melhor, melhor_pontos = dados, pontos
        if melhor_pontos >= 10:
            break
    if not melhor:
        raise RuntimeError("OCR nao conseguiu ler o print.")
    return melhor


def extrair_ia(img, config):
    """Extrai os campos da carteirinha com a OpenAI (visao), usando a chave
    configurada no app. Retorna dict no mesmo formato de extrair()."""
    chave = (config.get("openai_api_key") or "").strip()
    if not chave:
        raise ValueError("Chave da OpenAI nao configurada.")
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode()
    prompt = (
        "Extraia os dados desta carteirinha de seguro auto e responda SOMENTE "
        "com JSON valido, sem markdown, com as chaves: nome (nome completo do "
        "segurado), seguradora, veiculo (modelo), placa, vencimento_1a "
        "(dd/mm/aaaa ou vazio), forma_pagamento (ou vazio). "
        "Nao invente: campo nao visivel fica vazio."
    )
    corpo = json.dumps({
        "model": config.get("openai_model") or "gpt-4o-mini",
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
        ]}],
        "response_format": {"type": "json_object"},
        "temperature": 0,
    }).encode()
    req = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions", data=corpo,
        headers={"Authorization": f"Bearer {chave}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        dados = json.loads(resp.read().decode("utf-8"))
    conteudo = dados["choices"][0]["message"]["content"]
    bruto = json.loads(conteudo)
    nome = str(bruto.get("nome", "")).strip()
    return {
        "nome": nome.split()[0].title() if nome else "",
        "nome_completo": nome.title(),
        "seguradora": str(bruto.get("seguradora", "")).strip().upper(),
        "veiculo": str(bruto.get("veiculo", "")).strip().title(),
        "placa": str(bruto.get("placa", "")).strip().upper().replace("-", ""),
        "vencimento_1a": str(bruto.get("vencimento_1a", "")).strip(),
        "forma_pagamento": str(bruto.get("forma_pagamento", "")).strip(),
    }


def montar_atlas(vencimento_1a: str, forma_pagamento: str, config=None) -> dict:
    """Titulo, comentario e data limite (vencimento + 3 dias) da tarefa ATLAS."""
    config = config or {}
    tpl_titulo = config.get("atlas_titulo", "ACOMP. 1ª PAGAMENTO - VENC. ({data})")
    tpl_comentario = config.get(
        "atlas_comentario", "{forma_pagamento}\nAPÓLICE/CARTEIRINHA ENVIADOS AO CLIENTE")
    data = (vencimento_1a or "").strip()
    forma = (forma_pagamento or "").strip()
    titulo = tpl_titulo.format(data=data) if data else "ACOMP. 1ª PAGAMENTO"
    comentario = tpl_comentario.format(forma_pagamento=forma.upper() if forma else "FORMA DE PAGAMENTO")
    limite = ""
    try:
        limite = (datetime.strptime(data, "%d/%m/%Y") + timedelta(days=3)).strftime("%d/%m/%Y")
    except ValueError:
        pass
    return {"titulo": titulo, "comentario": comentario, "limite": limite}


def diagnostico_ocr() -> str:
    """Caminhos e existencia dos arquivos do OCR, para o log/erro completo."""
    import os
    raizes = [BASE, BASE.parent]
    if getattr(sys, "frozen", False):
        raizes.insert(0, Path(sys.executable).resolve().parent)
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            raizes.insert(0, Path(meipass))
    linhas = [f"frozen={getattr(sys, 'frozen', False)}", f"executavel={sys.executable}",
              f"BASE={BASE}"]
    vistos = set()
    for raiz in raizes:
        for rel in ["tesseract/tesseract.exe", "tesseract.exe",
                    "tessdata/por.traineddata", "tessdata/eng.traineddata"]:
            caminho = raiz / rel
            if str(caminho) in vistos:
                continue
            vistos.add(str(caminho))
            existe = caminho.exists()
            tamanho = caminho.stat().st_size if existe else 0
            linhas.append(f"{'OK ' if existe else 'FALTA'} {caminho} ({tamanho} bytes)")
    for caminho in [Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
                    Path(r"C:\Program Files\Tesseract-OCR\tessdata\por.traineddata"),
                    Path(r"C:\Program Files\Tesseract-OCR\tessdata\eng.traineddata")]:
        existe = caminho.exists()
        linhas.append(f"{'OK ' if existe else 'FALTA'} {caminho}")
    linhas.append(f"TESSDATA_PREFIX={os.environ.get('TESSDATA_PREFIX', '(nao definido)')}")
    return "\n".join(linhas)
