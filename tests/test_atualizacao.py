"""Atualização com GitHub simulado. Nenhum instalador é executado."""
import hashlib
import json
import os
import sys
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cta_notas import atualizacao, config  # noqa: E402
from cta_notas.web import criar_servidor  # noqa: E402
from cta_falso import SENHA, USUARIO, criar_falso  # noqa: E402

INSTALADOR = b"instalador de mentira" * 5000
SOMA = hashlib.sha256(INSTALADOR).hexdigest()
NOVA = {"versao": "0.6.0", "sha256": SOMA}


def servir(servidor):
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    return "http://127.0.0.1:%d" % servidor.server_address[1]


class Publicacoes(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        corpo = self.server.arquivos.get(self.path)
        self.send_response(404 if corpo is None else 200)
        self.send_header("Content-Length", str(len(corpo or b"")))
        self.end_headers()
        self.wfile.write(corpo or b"")


class TestPublicacoes(unittest.TestCase):
    def setUp(self):
        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Publicacoes)
        self.servidor.arquivos = {"/download/v0.6.0/NotasCTA-Setup.exe": INSTALADOR}
        self.base = servir(self.servidor)
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)

    def publicar(self, dados):
        corpo = dados if isinstance(dados, bytes) else json.dumps(dados).encode()
        self.servidor.arquivos["/latest/download/versao.json"] = corpo

    def procurar(self, atual="0.5.0"):
        return atualizacao.procurar(atual, self.base, 5)

    def test_versao_mais_nova(self):
        self.publicar(NOVA)
        self.assertEqual(self.procurar(), NOVA)
        self.assertEqual(self.procurar("0.5.9"), NOVA)

    def test_nao_oferece_igual_nem_antiga(self):
        self.publicar(NOVA)
        self.assertIsNone(self.procurar("0.6.0"))
        self.assertIsNone(self.procurar("0.10.0"))  # compara números, não texto

    def test_codigo_fonte_nao_procura(self):
        self.publicar(NOVA)
        self.assertIsNone(self.procurar("0.0.0"))

    def test_sem_arquivo_sem_rede_ou_resposta_estranha(self):
        self.assertIsNone(self.procurar())  # 404
        self.assertIsNone(atualizacao.procurar("0.5.0", "http://127.0.0.1:1", 2))
        for dados in (b"<html>", [], {"versao": "0.6.0"},
                      {"versao": "0.6.0/../x", "sha256": SOMA},
                      {"versao": 6, "sha256": SOMA},
                      {"versao": "0.6.0", "sha256": "abc"},
                      {"versao": "0.6.0", "sha256": None}):
            self.publicar(dados)
            self.assertIsNone(self.procurar(), dados)

    def test_baixa_e_confere(self):
        arquivo = atualizacao.baixar(NOVA, self.base)
        self.addCleanup(atualizacao.limpar_downloads)
        with open(arquivo, "rb") as f:
            self.assertEqual(f.read(), INSTALADOR)
        atualizacao.limpar_downloads()
        self.assertFalse(os.path.exists(arquivo))

    def test_recusa_download_diferente_ou_ausente(self):
        criadas = []
        original = atualizacao.tempfile.mkdtemp

        def mkdtemp(**opcoes):
            criadas.append(original(**opcoes))
            return criadas[-1]

        with mock.patch.object(atualizacao.tempfile, "mkdtemp", mkdtemp):
            for nova in ({"versao": "0.6.0", "sha256": "0" * 64},
                         {"versao": "0.7.0", "sha256": SOMA}):
                with self.assertRaises(atualizacao.ErroAtualizacao):
                    atualizacao.baixar(nova, self.base)
        self.assertEqual(len(criadas), 2)
        self.assertFalse(any(os.path.exists(p) for p in criadas))

    def test_instalador_recebe_o_processo_a_esperar(self):
        with mock.patch.object(atualizacao.subprocess, "Popen") as abrir:
            atualizacao.instalar("C:/x/NotasCTA-Setup.exe")
        comando = abrir.call_args[0][0]
        self.assertIn("/ATUALIZAR=1", comando)
        self.assertIn("/PID=%d" % os.getpid(), comando)
        self.assertIn("/SILENT", comando)


class TestAmbiente(unittest.TestCase):
    def test_portatil_e_outros_sistemas_nao_instalam(self):
        with mock.patch.object(atualizacao.sys, "platform", "win32"):
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("NOTASCTA_PORTATIL", None)
                self.assertTrue(atualizacao.pode_instalar())
            with mock.patch.dict(os.environ, {"NOTASCTA_PORTATIL": "1"}):
                self.assertFalse(atualizacao.pode_instalar())
        for sistema in ("linux", "darwin"):
            with mock.patch.object(atualizacao.sys, "platform", sistema):
                self.assertFalse(atualizacao.pode_instalar())

    def test_pasta_de_configuracao_de_cada_sistema(self):
        casa = os.path.join(os.sep, "casa", "prof")
        with mock.patch("os.path.expanduser", return_value=casa):
            with mock.patch.object(config.sys, "platform", "darwin"):
                self.assertEqual(config.arquivo_padrao(), os.path.join(
                    casa, "Library", "Application Support", "NotasCTA", "config.json"))
            with mock.patch.object(config.sys, "platform", "linux"),                     mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": ""}):
                self.assertEqual(config.arquivo_padrao(), os.path.join(
                    casa, ".config", "NotasCTA", "config.json"))
            with mock.patch.object(config.sys, "platform", "linux"),                     mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": "/x/cfg"}):
                self.assertEqual(config.arquivo_padrao(),
                                 os.path.join("/x/cfg", "NotasCTA", "config.json"))


class TestTela(unittest.TestCase):
    def setUp(self):
        self.falso = criar_falso()
        self.addCleanup(self.falso.server_close)
        self.addCleanup(self.falso.shutdown)
        self.servidor = criar_servidor(self.falso.url)
        self.url = servir(self.servidor)
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)
        self.abridor = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        # o clique só instala no Windows com instalador; o resto é testado abaixo
        instala = mock.patch.object(atualizacao, "pode_instalar", return_value=True)
        instala.start()
        self.addCleanup(instala.stop)

    def pedir(self, caminho="/", campos=None, token=None):
        dados = None
        if campos is not None:
            campos = dict(campos, token=token or self.servidor.estado.token)
            dados = urllib.parse.urlencode(campos).encode()
        with self.abridor.open(self.url + caminho, dados, timeout=10) as resposta:
            return resposta.read().decode("utf-8")

    def entrar(self):
        return self.pedir("/entrar", {"usuario": USUARIO, "senha": SENHA})

    def test_sem_versao_nova_nao_ha_aviso(self):
        self.assertNotIn("versão nova", self.pedir())
        self.assertNotIn("/atualizar", self.entrar())

    def test_aviso_na_entrada_e_no_inicio_mas_nao_no_meio(self):
        self.servidor.estado.nova = NOVA
        self.assertIn("Há uma versão nova (0.6.0)", self.pedir())
        self.assertIn("Atualizar agora", self.entrar())
        self.assertNotIn("Atualizar agora", self.pedir("/enviar-notas", {}))
        self.assertNotIn("Atualizar agora", self.pedir("/consultar-turmas", {}))

    def test_versao_portatil_so_leva_a_pagina_do_projeto(self):
        self.servidor.estado.nova = NOVA
        with mock.patch.object(atualizacao, "pode_instalar", return_value=False),                 mock.patch.object(atualizacao, "baixar") as baixar:
            inicio = self.pedir()
            self.assertIn("Há uma versão nova (0.6.0)", inicio)
            self.assertNotIn("Atualizar agora", inicio)
            self.assertIn("releases/latest", inicio)
            self.pedir("/atualizar", {})
        baixar.assert_not_called()

    def test_exige_o_token_da_pagina(self):
        self.servidor.estado.nova = NOVA
        with mock.patch.object(atualizacao, "baixar") as baixar:
            with self.assertRaises(urllib.error.HTTPError) as erro:
                self.pedir("/atualizar", {}, token="outro")
        self.assertEqual(erro.exception.code, 403)
        baixar.assert_not_called()

    def test_falha_mantem_o_programa_e_a_sessao(self):
        self.servidor.estado.nova = NOVA
        self.entrar()
        falha = atualizacao.ErroAtualizacao("O arquivo baixado não confere com o publicado.")
        with mock.patch.object(atualizacao, "baixar", side_effect=falha), \
                mock.patch.object(atualizacao, "instalar") as instalar:
            pagina = self.pedir("/atualizar", {})
        instalar.assert_not_called()
        self.assertIn("não confere", pagina)
        self.assertIn("continua como estava", pagina)
        self.assertIsNotNone(self.servidor.estado.conta)
        self.assertFalse(self.servidor.estado.atualizando)

    def test_atualiza_sai_do_cta_e_fecha(self):
        self.servidor.estado.nova = NOVA
        self.entrar()
        fechou = threading.Event()
        fechar = self.servidor.shutdown

        def shutdown():
            fechar()
            fechou.set()

        self.servidor.shutdown = shutdown
        with mock.patch.object(atualizacao, "baixar", return_value="x.exe") as baixar, \
                mock.patch.object(atualizacao, "instalar") as instalar:
            self.assertIn("Atualizando", self.pedir("/atualizar", {}))
        baixar.assert_called_once_with(NOVA)
        instalar.assert_called_once_with("x.exe")
        self.assertIsNone(self.servidor.estado.conta)
        self.assertTrue(fechou.wait(10), "o programa não fechou")
        self.servidor.shutdown = lambda: None  # já fechado


if __name__ == "__main__":
    unittest.main()
