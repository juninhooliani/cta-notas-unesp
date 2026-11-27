"""Leitor mínimo de .xlsx (somente leitura), com a biblioteca padrão.

Lê os valores já calculados gravados no arquivo; nenhuma fórmula é recalculada
e o arquivo original nunca é alterado.
"""
import io
import posixpath
import re
import zipfile
from xml.etree import ElementTree

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
NS_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
LIMITE_DESCOMPACTADO = 60 * 1024 * 1024


class ErroPlanilha(Exception):
    """Erro com mensagem segura para exibir."""


class Celula:
    def __init__(self, valor, formula=False, erro=False):
        self.valor = valor  # str, float ou None (fórmula sem valor calculado)
        self.formula = formula
        self.erro = erro


class Aba:
    def __init__(self, nome, oculta, linhas, mesclagens):
        self.nome = nome
        self.oculta = oculta
        self.linhas = linhas  # {número da linha: {número da coluna: Celula}}
        self.mesclagens = mesclagens  # [(linha1, coluna1, linha2, coluna2)]


def letra_da_coluna(numero):
    letras = ""
    while numero:
        numero, resto = divmod(numero - 1, 26)
        letras = chr(65 + resto) + letras
    return letras


def _posicao(referencia):
    partes = re.match(r"([A-Z]+)([0-9]+)$", referencia)
    if not partes:
        raise ErroPlanilha("Referência de célula inválida na planilha.")
    coluna = 0
    for letra in partes.group(1):
        coluna = coluna * 26 + ord(letra) - 64
    return int(partes.group(2)), coluna


def _xml(pacote, caminho):
    conteudo = pacote.read(caminho)
    if b"<!DOCTYPE" in conteudo:
        raise ErroPlanilha("A planilha contém XML não permitido.")
    return ElementTree.fromstring(conteudo)


def _texto(elemento):
    """Texto simples ou formatado (ignora a guia fonética)."""
    partes = []
    for filho in elemento:
        if filho.tag == NS + "t":
            partes.append(filho.text or "")
        elif filho.tag == NS + "r":
            partes.append(filho.findtext(NS + "t") or "")
    return "".join(partes)


def _celula(c, textos):
    tipo = c.get("t", "n")
    formula = c.find(NS + "f") is not None
    if tipo == "inlineStr":
        interno = c.find(NS + "is")
        return Celula(_texto(interno) if interno is not None else "", formula)
    bruto = c.findtext(NS + "v")
    if bruto is None:
        return Celula(None, True) if formula else None
    if tipo == "s":
        return Celula(textos[int(bruto)], formula)
    if tipo == "e":
        return Celula(bruto, formula, erro=True)
    if tipo in ("str", "d"):
        return Celula(bruto, formula)
    return Celula(float(bruto), formula)


def _ler_aba(raiz, textos):
    linhas = {}
    for c in raiz.iter(NS + "c"):
        celula = _celula(c, textos)
        if celula is None or celula.valor == "":
            continue
        linha, coluna = _posicao(c.get("r", ""))
        linhas.setdefault(linha, {})[coluna] = celula
    mesclagens = []
    for faixa in raiz.iter(NS + "mergeCell"):
        inicio, _, fim = faixa.get("ref", "").partition(":")
        mesclagens.append(_posicao(inicio) + _posicao(fim or inicio))
    return linhas, mesclagens


def ler(conteudo):
    """Recebe os bytes do arquivo e devolve a lista de abas."""
    try:
        with zipfile.ZipFile(io.BytesIO(conteudo)) as pacote:
            if sum(i.file_size for i in pacote.infolist()) > LIMITE_DESCOMPACTADO:
                raise ErroPlanilha("A planilha é grande demais.")
            textos = []
            if "xl/sharedStrings.xml" in pacote.namelist():
                raiz = _xml(pacote, "xl/sharedStrings.xml")
                textos = [_texto(item) for item in raiz.findall(NS + "si")]
            alvos = {
                r.get("Id"): r.get("Target")
                for r in _xml(pacote, "xl/_rels/workbook.xml.rels")
            }
            abas = []
            for folha in _xml(pacote, "xl/workbook.xml").iter(NS + "sheet"):
                alvo = alvos[folha.get(NS_REL + "id")]
                caminho = (
                    alvo.lstrip("/") if alvo.startswith("/")
                    else posixpath.normpath("xl/" + alvo)
                )
                linhas, mesclagens = _ler_aba(_xml(pacote, caminho), textos)
                abas.append(Aba(folha.get("name", ""),
                                folha.get("state", "visible") != "visible",
                                linhas, mesclagens))
    except ErroPlanilha:
        raise
    except (zipfile.BadZipFile, KeyError, ValueError, IndexError,
            ElementTree.ParseError, NotImplementedError, RuntimeError):
        raise ErroPlanilha("Não foi possível ler o arquivo. Use um .xlsx válido.") from None
    if not abas:
        raise ErroPlanilha("A planilha não tem abas.")
    return abas
