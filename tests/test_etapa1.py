import os
import sys
import unittest
import urllib.error
import urllib.parse
import urllib.request

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [AQUI, os.path.dirname(AQUI)]

import cta_falso  # noqa: E402
from cta_notas.cliente import ClienteCTA, ErroCTA, periodos_da_disciplina  # noqa: E402
from cta_notas.inventario import Inventario  # noqa: E402
from cta_notas.web import criar_servidor  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.falso = cta_falso.criar_falso()
        self.addCleanup(self.falso.server_close)
        self.addCleanup(self.falso.shutdown)


class TestCliente(Base):
    def entrar(self, senha=cta_falso.SENHA):
        cliente = ClienteCTA(self.falso.url, tempo_limite=5)
        return cliente, cliente.entrar(cta_falso.USUARIO, senha)

    def test_login_consulta_e_logout_mantendo_sessao(self):
        cliente, conta = self.entrar()
        dados = cliente.consultar(conta["disciplinas"][0], 4)
        cliente.sair()
        self.assertEqual(dados["alunos"][0]["ficha"], "0000000000010")
        self.assertEqual(self.falso.acoes, ["1N", "N0TAS", "0UT"])

    def test_http_200_com_status_de_erro_nao_e_sucesso_nem_expoe_senha(self):
        with self.assertRaises(ErroCTA) as contexto:
            self.entrar(senha="segredo-errado")
        self.assertNotIn("segredo-errado", str(contexto.exception))

    def test_gravacao_e_bloqueada_sem_requisicao(self):
        with self.assertRaises(ErroCTA):
            ClienteCTA(self.falso.url)._chamar("S3ND")
        self.assertEqual(self.falso.acoes, [])

    def test_resposta_nao_json(self):
        self.falso.corpo_fixo = b"<html>erro</html>"
        with self.assertRaisesRegex(ErroCTA, "JSON"):
            self.entrar()

    def test_rede_indisponivel_nao_expoe_url(self):
        cliente = ClienteCTA("http://127.0.0.1:1/x", tempo_limite=2)
        with self.assertRaises(ErroCTA) as contexto:
            cliente.entrar("u", "segredo")
        self.assertNotIn("segredo", str(contexto.exception))
        self.assertIsNone(contexto.exception.__cause__)

    def test_periodos(self):
        self.assertEqual(periodos_da_disciplina({"periodoLetivo": 0}), [1, 2, 3, 4, 5])
        self.assertEqual(periodos_da_disciplina({"periodoLetivo": 1}), [1, 2, 5])


class TestInventario(unittest.TestCase):
    def test_informa_ausente_novo_e_tipo_diferente_sem_valores(self):
        inventario = Inventario()
        inventario.registrar("Aluno", {"id": 1, "nome": "Nome Secreto", "extra": 1})
        inventario.registrar("Aluno", {"id": "2"})
        linhas = {c: (t, a) for c, t, a in inventario.resumo()[3][2]}
        self.assertIn("tipos diferentes", linhas["id"][1])
        self.assertIn("ausente em 1", linhas["nome"][1])
        self.assertIn("campo novo", linhas["extra"][1])
        self.assertNotIn("Nome Secreto", repr(inventario.resumo()))


class TestPagina(Base):
    def setUp(self):
        super().setUp()
        self.app = cta_falso.iniciar(criar_servidor(self.falso.url))
        self.addCleanup(self.app.server_close)
        self.addCleanup(self.app.shutdown)
        self.url = "http://127.0.0.1:%d" % self.app.server_address[1]

    def abrir(self, caminho, campos=None, token=None, cabecalhos=None):
        corpo = None
        if campos is not None:
            campos = dict(campos, token=token or self.app.estado.token)
            corpo = urllib.parse.urlencode(campos).encode()
        pedido = urllib.request.Request(self.url + caminho, corpo, cabecalhos or {})
        abridor = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with abridor.open(pedido, timeout=5) as resposta:
            return resposta.read().decode("utf-8")

    def entrar(self):
        return self.abrir("/entrar", {"usuario": cta_falso.USUARIO, "senha": cta_falso.SENHA})

    def test_fluxo_escapa_nomes_e_nao_devolve_senha(self):
        pagina = self.entrar()
        self.assertIn("O que você quer fazer?", pagina)
        self.assertNotIn(cta_falso.SENHA, pagina)
        turma = self.abrir("/consultar", {"disciplina": 0, "bimestre": 4})
        self.assertIn("Aluno &lt;Fictício&gt;", turma)

    def test_inventario_parcial_e_declarado(self):
        self.entrar()
        self.falso.falhar = {"3"}
        pagina = self.abrir("/inventario", {})
        self.assertIn("PARCIAL: 1 de 5", pagina)
        self.assertNotIn("Aluno &lt;", pagina)
        self.assertNotIn("S3ND", self.falso.acoes)

    def test_recusa_token_e_host_invalidos(self):
        for argumentos in ({"campos": {}, "token": "x"}, {"cabecalhos": {"Host": "mau.exemplo"}}):
            with self.assertRaises(urllib.error.HTTPError) as contexto:
                self.abrir("/entrar" if "campos" in argumentos else "/", **argumentos)
            self.assertEqual(contexto.exception.code, 403)
        self.assertEqual(self.falso.acoes, [])


if __name__ == "__main__":
    unittest.main()
