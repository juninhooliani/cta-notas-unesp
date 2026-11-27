import os
import sys
import tempfile
import unittest
import urllib.parse
import urllib.request

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [AQUI, os.path.dirname(AQUI)]

import cta_falso  # noqa: E402
from cta_notas import config  # noqa: E402
from cta_notas.web import criar_servidor  # noqa: E402


class TestNormalizar(unittest.TestCase):
    def test_aceita_pagina_ou_controlador(self):
        esperado = "http://cta.exemplo:8080/cta/DocenteController"
        for texto in ("http://cta.exemplo:8080/cta/", "cta.exemplo:8080/cta",
                      " http://cta.exemplo:8080/cta/index.jsp?x=1#a ", esperado):
            self.assertEqual(config.normalizar(texto), esperado, texto)

    def test_recusa_o_que_nao_e_endereco_web(self):
        for texto in ("", "ftp://cta.exemplo/", "http://", "http://a b/",
                      "http://u:p@cta.exemplo/", "http://cta.exemplo:abc/"):
            with self.assertRaises(ValueError, msg=texto):
                config.normalizar(texto)


class TestTela(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.arquivo = os.path.join(pasta.name, "NotasCTA", "config.json")
        self.falso = cta_falso.criar_falso()
        self.addCleanup(self.falso.server_close)
        self.addCleanup(self.falso.shutdown)
        self.abrir()

    def abrir(self):
        self.app = cta_falso.iniciar(criar_servidor(arquivo_config=self.arquivo))
        self.addCleanup(self.app.server_close)
        self.addCleanup(self.app.shutdown)
        self.base = "http://127.0.0.1:%d" % self.app.server_address[1]

    def pedir(self, caminho="/", **campos):
        dados = None
        if campos:
            campos["token"] = self.app.estado.token
            dados = urllib.parse.urlencode(campos).encode()
        with urllib.request.urlopen(self.base + caminho, dados, timeout=5) as r:
            return r.read().decode("utf-8")

    def test_primeiro_uso_pede_endereco_e_nao_envia_senha(self):
        self.assertIn("Informe o endereço do CTA", self.pedir())
        pagina = self.pedir("/entrar", usuario=cta_falso.USUARIO, senha=cta_falso.SENHA)
        self.assertIn("Informe o endereço do CTA", pagina)
        self.assertEqual(self.falso.acoes, [])

    def test_endereco_e_salvo_sem_credenciais_e_reaproveitado(self):
        pagina = self.pedir("/endereco", endereco=self.falso.url)
        self.assertIn("A senha será enviada para <b>127.0.0.1:", pagina)
        pagina = self.pedir("/entrar", usuario=cta_falso.USUARIO, senha=cta_falso.SENHA)
        self.assertIn("O que você quer fazer?", pagina)
        with open(self.arquivo, encoding="utf-8") as salvo:
            conteudo = salvo.read()
        self.assertNotIn(cta_falso.SENHA, conteudo)
        self.assertNotIn(cta_falso.USUARIO, conteudo)
        self.abrir()  # como se o programa fosse aberto de novo
        self.assertIn("Entre com seu usuário do CTA", self.pedir())

    def test_endereco_nao_muda_durante_a_sessao(self):
        self.pedir("/endereco", endereco=self.falso.url)
        self.pedir("/entrar", usuario=cta_falso.USUARIO, senha=cta_falso.SENHA)
        self.pedir("/endereco", endereco="http://outro.exemplo/cta/")
        self.assertEqual(self.app.estado.url_cta, self.falso.url)


if __name__ == "__main__":
    unittest.main()
