"""Procura uma versão nova no GitHub e, se o professor pedir, baixa e instala.

A consulta não envia nada do professor nem do CTA. Falha de rede não atrapalha
o programa: apenas não aparece o aviso.

O SHA-256 publicado junto da versão garante que o download chegou inteiro. Ele
não protege contra a conta do GitHub invadida (o instalador não é assinado), por
isso nada é instalado sem o clique do professor.
"""
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.request

from .versao import VERSAO

VERSOES = "https://github.com/juninhooliani/cta-notas-unesp/releases"
INSTALADOR = "NotasCTA-Setup.exe"
PASTA = "notascta-atualizacao-"
LIMITE = 100 * 1024 * 1024


class ErroAtualizacao(Exception):
    pass


def pode_instalar():
    """Só o instalador do Windows se atualiza sozinho. Na versão portátil
    (os arquivos de abrir definem NOTASCTA_PORTATIL) o aviso leva à página."""
    return sys.platform == "win32" and not os.environ.get("NOTASCTA_PORTATIL")


def _numeros(versao):
    """(1, 2, 3) para "1.2.3"; None para qualquer outra coisa."""
    if not isinstance(versao, str) or not re.fullmatch(r"\d{1,4}\.\d{1,4}\.\d{1,4}", versao):
        return None
    return tuple(int(n) for n in versao.split("."))


def _abrir(url, tempo_limite):
    resposta = urllib.request.urlopen(url, timeout=tempo_limite)
    # um redirecionamento não pode tirar o download do HTTPS
    if url.startswith("https:") and not resposta.geturl().startswith("https:"):
        resposta.close()
        raise OSError("redirecionamento inseguro")
    return resposta


def procurar(atual=VERSAO, base=VERSOES, tempo_limite=8):
    """{"versao", "sha256"} se houver versão mais nova; senão None."""
    if _numeros(atual) in (None, (0, 0, 0)):
        return None
    try:
        with _abrir(base + "/latest/download/versao.json", tempo_limite) as resposta:
            dados = json.loads(resposta.read(4096).decode("utf-8"))
        versao, soma = dados["versao"], dados["sha256"]
        if _numeros(versao) is None or not re.fullmatch(r"[0-9a-f]{64}", soma):
            return None
    except Exception:  # sem rede, versão sem o arquivo, resposta estranha...
        return None
    if _numeros(versao) <= _numeros(atual):
        return None
    return {"versao": versao, "sha256": soma}


def procurar_em_segundo_plano(estado):
    """Preenche estado.nova sem atrasar a abertura do programa."""
    estado.verificacao = pronto = threading.Event()

    def trabalho():
        limpar_downloads()
        estado.nova = procurar()
        pronto.set()

    threading.Thread(target=trabalho, daemon=True).start()


def limpar_downloads():
    """Apaga os instaladores baixados em atualizações anteriores."""
    for pasta in glob.glob(os.path.join(glob.escape(tempfile.gettempdir()), PASTA + "*")):
        shutil.rmtree(pasta, ignore_errors=True)


def baixar(nova, base=VERSOES, tempo_limite=60):
    """Baixa o instalador da versão e confere o SHA-256. Devolve o caminho."""
    # o endereço é montado aqui: da resposta do GitHub só vêm o número e a soma
    url = "%s/download/v%s/%s" % (base, nova["versao"], INSTALADOR)
    pasta = tempfile.mkdtemp(prefix=PASTA)
    arquivo = os.path.join(pasta, INSTALADOR)
    soma, total = hashlib.sha256(), 0
    try:
        with _abrir(url, tempo_limite) as resposta, open(arquivo, "wb") as destino:
            while True:
                parte = resposta.read(64 * 1024)
                if not parte:
                    break
                total += len(parte)
                if total > LIMITE:
                    raise ErroAtualizacao("O arquivo baixado é grande demais.")
                soma.update(parte)
                destino.write(parte)
        if soma.hexdigest() != nova["sha256"]:
            raise ErroAtualizacao("O arquivo baixado não confere com o publicado.")
    except ErroAtualizacao:
        shutil.rmtree(pasta, ignore_errors=True)
        raise
    except Exception:
        shutil.rmtree(pasta, ignore_errors=True)
        raise ErroAtualizacao("Não foi possível baixar a atualização.")
    return arquivo


def instalar(arquivo):
    """Abre o instalador, que espera este programa fechar e o abre de novo."""
    opcoes = (getattr(subprocess, "DETACHED_PROCESS", 0)
              | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
    try:
        subprocess.Popen(
            [arquivo, "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/ATUALIZAR=1",
             "/PID=%d" % os.getpid()], creationflags=opcoes, close_fds=True)
    except OSError:
        raise ErroAtualizacao("O Windows não deixou abrir o instalador.")
