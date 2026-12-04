"""Endereço do CTA informado pelo professor. É a única coisa gravada em disco.

O endereço não vem no programa: a senha é enviada para ele, então a tela de
login sempre mostra qual está em uso.
"""
import json
import os
import sys
import urllib.parse

CONTROLADOR = "DocenteController"


def arquivo_padrao():
    """Pasta de configuração do usuário em cada sistema."""
    casa = os.path.expanduser("~")
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or casa
    elif sys.platform == "darwin":
        base = os.path.join(casa, "Library", "Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(casa, ".config")
    return os.path.join(base, "NotasCTA", "config.json")


def normalizar(texto):
    """Aceita o endereço da página ou do controlador; devolve o do controlador.

    Levanta ValueError se não parecer um endereço web.
    """
    texto = (texto or "").strip()
    if "://" not in texto:
        texto = "http://" + texto
    partes = urllib.parse.urlsplit(texto)
    partes.port  # levanta ValueError se a porta for inválida
    if (partes.scheme not in ("http", "https") or not partes.hostname
            or partes.username is not None or any(c.isspace() for c in texto)):
        raise ValueError("endereço inválido")
    caminho = partes.path
    pasta, _, ultimo = caminho.rpartition("/")
    if ultimo != CONTROLADOR:
        # "…/cta", "…/cta/" ou "…/cta/index.jsp"
        if "." in ultimo:
            caminho = pasta
        caminho = caminho.rstrip("/") + "/" + CONTROLADOR
    return urllib.parse.urlunsplit((partes.scheme, partes.netloc, caminho, "", ""))


def ler(arquivo):
    """Devolve o endereço salvo ou None."""
    try:
        with open(arquivo, encoding="utf-8") as origem:
            return normalizar(json.load(origem)["endereco_cta"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def salvar(arquivo, endereco):
    os.makedirs(os.path.dirname(arquivo), exist_ok=True)
    with open(arquivo, "w", encoding="utf-8") as destino:
        json.dump({"endereco_cta": endereco}, destino)
