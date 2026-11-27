"""Envio contra o CTA simulado, com dados fictícios. Uso: python tests/test_envio.py

Nenhum teste fala com o CTA real.
"""
import os
import re
import sys
import unittest
import urllib.parse
import urllib.request

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [AQUI, os.path.dirname(AQUI)]

import cta_falso  # noqa: E402
from cta_notas import envio  # noqa: E402
from cta_notas.web import criar_servidor  # noqa: E402
from test_importacao import MODELO, planilha  # noqa: E402

OUTRO = {"id": 202, "ordem": 2, "nome": "Segundo Aluno", "nota": 0.0, "faltas": 5,
         "fichaAssunto": "ficha", "ficha": "1000000000001"}
PLANILHA = dict(MODELO, BA8=7.255, B9="Segundo Aluno", C9="", AX9=1, BA9=6)
COLUNAS = {"nome": "2", "nota": "53", "faltas": "50"}


class Regras(unittest.TestCase):
    def dados(self, **troca):
        return dict({"previstas": 17, "dadas": 16, "alunos": [dict(cta_falso.ALUNO), dict(OUTRO)]},
                    **troca)

    def test_turma_inteira_preservando_o_resto(self):
        parametros = envio.montar(self.dados(), {"101": {"nota": 7.26}}, "2026-04-30")
        p = dict(parametros)
        self.assertEqual([n for n, _ in parametros[:5]],
                         ["encerrado", "previstas", "dadas", "nota101", "falta101"])
        self.assertEqual(len(parametros), 3 + 2 * 15)
        self.assertEqual((p["nota101"], p["falta101"], p["nota202"], p["falta202"]),
                         ("7.26", "2", "0", "5"))
        self.assertEqual((p["f12101"], p["f01101"], p["f01202"], p["f13202"]),
                         ("true", "false", "true", "true"))

    def test_dado_estranho_impede_o_envio(self):
        for troca in ({"nota": None}, {"faltas": "2"}, {"ficha": "010"}, {"id": 101}):
            alunos = [dict(cta_falso.ALUNO), dict(OUTRO, **troca)]
            with self.assertRaises(envio.ErroEnvio, msg=troca):
                envio.montar(self.dados(alunos=alunos), {}, "2026-04-30")
        for dados, mudancas, data in (
            (self.dados(), {}, ""), (self.dados(), {}, "2026-02-30"),
            (self.dados(dadas=None), {}, "2026-04-30"),
            (self.dados(), {"999": {"nota": 1}}, "2026-04-30"),
        ):
            with self.assertRaises(envio.ErroEnvio):
                envio.montar(dados, mudancas, data)

    def test_outra_turma(self):
        d = cta_falso.DISCIPLINA
        resposta = {"disciplina": d["nome"], "ano": d["ano"], "bimestre": 1}
        envio.conferir_turma(resposta, d, 1)
        for troca in ({"disciplina": "Outra"}, {"disciplina": ""}, {"ano": 2025},
                      {"bimestre": 2}):
            with self.assertRaises(envio.ErroEnvio):
                envio.conferir_turma(dict(resposta, **troca), d, 1)


class Pagina(unittest.TestCase):
    def setUp(self):
        self.falso = cta_falso.criar_falso()
        self.falso.alunos.append(dict(OUTRO))
        self.app = cta_falso.iniciar(criar_servidor(self.falso.url))
        for servidor in (self.falso, self.app):
            self.addCleanup(servidor.server_close)
            self.addCleanup(servidor.shutdown)
        self.abridor = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.post("/entrar", {"usuario": cta_falso.USUARIO, "senha": cta_falso.SENHA})
        self.abrir_planilha()

    def post(self, caminho, campos, corpo=None, tipo=None):
        if corpo is None:
            corpo = urllib.parse.urlencode(
                dict(campos, token=self.app.estado.token)).encode("utf-8")
        pedido = urllib.request.Request(
            "http://127.0.0.1:%d%s" % (self.app.server_address[1], caminho), corpo,
            {"Content-Type": tipo} if tipo else {})
        return self.abridor.open(pedido, timeout=10).read().decode("utf-8")

    def abrir_planilha(self):
        partes = b""
        for nome, valor in (("token", self.app.estado.token), ("disciplina", "0"),
                            ("bimestre", "1")):
            partes += ('--x\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n'
                       % (nome, valor)).encode("utf-8")
        partes += (b'--x\r\nContent-Disposition: form-data; name="arquivo"; '
                   b'filename="f.xlsx"\r\n\r\n'
                   + planilha({"1\xbaBim-Frequ\xeancia": PLANILHA}) + b"\r\n--x--\r\n")
        return self.post("/planilha", {}, partes, "multipart/form-data; boundary=x")

    def preparar(self, **extra):
        return self.post("/preparar", dict(COLUNAS, **dict({"alvo": "marcados", "so_8": "sim"}, **extra)))

    def codigo(self, tela):
        return re.search(r"name='codigo' value='([^']+)'", tela).group(1)

    def gravar(self, tela, **extra):
        return self.post("/gravar", dict({"codigo": self.codigo(tela), "autorizo": "sim"},
                                         **extra))

    def aluno(self, i):
        a = self.falso.alunos[i]
        return a["nota"], a["faltas"], a["ficha"]

    def test_previa_e_confirmacao_nao_gravam(self):
        previa = self.post("/previa", COLUNAS)
        self.assertIn("<b>7,26</b> <small>(arredondada de 7,255)", previa)
        self.assertIn("Preparar envio dos marcados", previa)
        self.assertIn("type='checkbox' name='so_8'", previa)
        self.assertIn("Atualizar tudo (2)", previa)
        tela = self.preparar()
        self.assertIn("Nada foi enviado ainda", tela)
        self.assertNotIn("S3ND", self.falso.acoes)
        self.assertIn("nada foi enviado",
                      self.post("/gravar", {"codigo": self.codigo(tela)}))
        self.assertIn("não vale mais", self.gravar(tela))
        self.assertNotIn("S3ND", self.falso.acoes)

    def test_sem_marcar_ninguem(self):
        self.assertIn("Marque", self.preparar(so_8=""))
        self.assertEqual(self.falso.gravacoes, [])

    def test_atualizar_tudo_de_primeira(self):
        tela = self.preparar(alvo="todos", so_8="")
        self.assertIn("2 aluno(s) terão alteração", tela)
        self.assertEqual(self.falso.gravacoes, [])
        self.assertIn("Gravado e confirmado", self.gravar(tela))
        self.assertEqual((self.aluno(0)[:2], self.aluno(1)[:2]), ((7.26, 4), (6.0, 1)))
        self.assertEqual(len(self.falso.gravacoes), 1)

    def test_um_aluno_depois_a_turma(self):
        resultado = self.gravar(self.preparar())
        self.assertIn("Gravado e confirmado", resultado)
        self.assertEqual(self.aluno(0), (7.26, 4, cta_falso.ALUNO["ficha"]))
        self.assertEqual(self.aluno(1), (0.0, 5, OUTRO["ficha"]))  # intacto
        self.assertEqual(self.falso.cabecalho,
                         {"encerrado": "2026-04-30", "previstas": 17, "dadas": 16})
        # consulta imediatamente antes e releitura imediatamente depois
        i = self.falso.acoes.index("S3ND")
        self.assertEqual(self.falso.acoes[i - 1:i + 2], ["N0TAS", "S3ND", "N0TAS"])
        tela = self.preparar(alvo="todos")
        self.assertIn("1 aluno(s) terão alteração", tela)
        self.assertIn("Gravado e confirmado", self.gravar(tela))
        self.assertEqual(self.aluno(1), (6.0, 1, OUTRO["ficha"]))
        self.assertEqual(len(self.falso.gravacoes), 2)

    def test_varios_marcados_de_primeira(self):
        tela = self.preparar(so_9="sim")
        self.assertIn("2 aluno(s) terão alteração", tela)
        self.assertIn("name='so_9' value='sim'", tela)  # a volta mantém a marcação
        self.assertIn("Gravado e confirmado", self.gravar(tela))
        self.assertEqual((self.aluno(0)[:2], self.aluno(1)[:2]), ((7.26, 4), (6.0, 1)))
        self.assertEqual(len(self.falso.gravacoes), 1)  # uma gravação para os dois

    def test_so_os_marcados_mudam(self):
        self.assertIn("Gravado e confirmado",
                      self.gravar(self.preparar(so_8="", so_9="sim")))
        self.assertEqual(self.aluno(0)[:2], (cta_falso.ALUNO["nota"], cta_falso.ALUNO["faltas"]))
        self.assertEqual(self.aluno(1)[:2], (6.0, 1))

    def test_repetir_a_confirmacao_nao_reenvia(self):
        tela = self.preparar()
        primeiro = self.gravar(tela)
        self.assertEqual(self.gravar(tela), primeiro)
        self.assertEqual(len(self.falso.gravacoes), 1)

    def test_valor_mudou_no_cta(self):
        tela = self.preparar()
        self.falso.alunos[1]["faltas"] = 9
        self.assertIn("mudaram desde a conferência", self.gravar(tela))
        self.assertEqual(self.falso.gravacoes, [])

    def test_outra_acao_cancela_a_confirmacao(self):
        tela = self.preparar()
        self.post("/colunas", {})
        self.assertIn("não vale mais", self.gravar(tela))
        self.assertEqual(self.falso.gravacoes, [])

    def test_data_vazia_e_pedida(self):
        self.falso.cabecalho["encerrado"] = ""
        tela = self.preparar()
        self.assertIn("type='date' name='encerrado'", tela)
        self.assertIn("Informe a data", self.gravar(tela))
        self.assertEqual(self.falso.gravacoes, [])
        resultado = self.gravar(self.preparar(), encerrado="2026-05-02")
        self.assertIn("Gravado e confirmado", resultado)
        self.assertEqual(self.falso.cabecalho["encerrado"], "2026-05-02")

    def falha(self, modo):
        self.falso.modo_envio = modo
        resultado = self.gravar(self.preparar())
        self.assertNotIn("Gravado e confirmado", resultado)
        self.assertEqual(len(self.falso.gravacoes), 1)  # nunca repete
        return resultado

    def test_recusado(self):
        self.assertIn("NADA mudou", self.falha("recusa"))

    def test_status_ok_mas_nao_gravou(self):
        self.assertIn("NADA mudou", self.falha("ignora"))

    def test_conexao_cai_depois_de_gravar(self):
        self.assertIn("releitura mostra os valores esperados", self.falha("corta"))


if __name__ == "__main__":
    unittest.main()
