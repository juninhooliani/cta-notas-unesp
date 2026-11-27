"""Importação com planilha e CTA fictícios. Uso: python tests/test_importacao.py"""
import io
import os
import re
import sys
import threading
import unittest
import urllib.parse
import urllib.request
import zipfile
from xml.sax.saxutils import escape

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(AQUI), AQUI]

import cta_falso  # noqa: E402
from cta_notas import importacao, xlsx  # noqa: E402
from cta_notas.web import criar_servidor  # noqa: E402

PRINCIPAL = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
RELACOES = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def planilha(abas):
    """abas = {nome: {"A1": valor}}; valor str, número ou ("f", valor_ou_None)."""
    saida = io.BytesIO()
    with zipfile.ZipFile(saida, "w") as z:
        folhas, relacoes = "", ""
        for i, (nome, celulas) in enumerate(abas.items(), 1):
            folhas += "<sheet name='%s' sheetId='%d' r:id='r%d'/>" % (escape(nome), i, i)
            relacoes += "<Relationship Id='r%d' Target='worksheets/s%d.xml'/>" % (i, i)
            linhas = {}
            for ref, valor in celulas.items():
                formula = isinstance(valor, tuple)
                valor = valor[1] if formula else valor
                f = "<f>1</f>" if formula else ""
                if valor is None:
                    xml = "<c r='%s'>%s</c>" % (ref, f)
                elif isinstance(valor, str):
                    xml = "<c r='%s' t='inlineStr'><is><t>%s</t></is></c>" % (ref, escape(valor))
                else:
                    xml = "<c r='%s'>%s<v>%s</v></c>" % (ref, f, valor)
                linhas.setdefault(int(re.sub("[A-Z]", "", ref)), []).append(xml)
            z.writestr("xl/worksheets/s%d.xml" % i, "<worksheet xmlns='%s'><sheetData>%s"
                       "</sheetData></worksheet>" % (PRINCIPAL, "".join(
                           "<row r='%d'>%s</row>" % (n, "".join(c))
                           for n, c in sorted(linhas.items()))))
        z.writestr("xl/workbook.xml", "<workbook xmlns='%s' xmlns:r='%s'><sheets>%s</sheets>"
                   "</workbook>" % (PRINCIPAL, RELACOES, folhas))
        z.writestr("xl/_rels/workbook.xml.rels", "<Relationships>%s</Relationships>" % relacoes)
    return saida.getvalue()


MODELO = {
    "A3": "Disciplina:", "D3": "Série:", "H3": "Ano:", "L3": "Bimestre:",
    "A4": "Disciplina Fictícia", "D4": "3ºI", "H4": 2026, "L4": "1º",
    "A6": "Nº", "B6": "Aluno", "AX7": "Faltas", "AY7": "Nota 1", "BA7": "Média Final",
    "A8": 1, "B8": "  aluno <ficticio> ", "AX8": ("f", 4), "BA8": "8,5",
    "A9": 2, "B9": "Outra Pessoa", "C9": "TRANSFERIDA EM 01/01", "BA9": 0,
    "A10": 3,
}


class Regras(unittest.TestCase):
    def aba(self, celulas=MODELO):
        return xlsx.ler(planilha({"1ºBim-Frequência": celulas}))[0]

    def test_colunas_e_alunos(self):
        aba = self.aba()
        opcoes, sugestoes = importacao.colunas_da_aba(aba)
        self.assertEqual(sugestoes, {"nome": 2, "nota": 53, "faltas": 50})
        self.assertEqual(opcoes[53], "BA — Média Final")
        alunos = importacao.ler_alunos(aba, 2, 53, 50)
        self.assertEqual([a["linha"] for a in alunos], [8, 9])
        self.assertEqual((alunos[0]["nota"], alunos[0]["faltas"]), (8.5, 4))
        self.assertEqual((alunos[1]["nota"], alunos[1]["faltas"]), (0, None))
        self.assertTrue(alunos[1]["aviso"].startswith("TRANSFERIDA"))

    def test_valores_invalidos(self):
        for celula, inteiro in (
            (xlsx.Celula("-"), False), (xlsx.Celula(11.0), False),
            (xlsx.Celula(1.5), True), (xlsx.Celula(None, True), False),
            (xlsx.Celula("#DIV/0!", True, True), False),
        ):
            valor, problema = importacao.ler_valor(celula, inteiro)
            self.assertIsNone(valor)
            self.assertTrue(problema)
        self.assertEqual(importacao.ler_valor(None, True), (None, None))

    def test_arredondamento(self):
        for entrada, saida in ((7.255, 7.26), (7.2549999999999999, 7.26), (7.254, 7.25),
                               (7.333333333, 7.33), (9.995, 10.0), (0.0, 0.0), (None, None)):
            self.assertEqual(importacao.arredondar_nota(entrada), saida, entrada)

    def test_correspondencia(self):
        da_planilha = [{"linha": n, "nome": nome} for n, nome in
                       enumerate(["José  Sá", "Ana", "Ana", "Bia Souza"], 8)]
        do_cta = [{"id": 1, "nome": "Ana"}, {"id": 2, "nome": "JOSE SA"},
                  {"id": 3, "nome": "Bia de Souza"}]
        pares, sem_par, avisos = importacao.corresponder(da_planilha, do_cta)
        self.assertEqual(pares, {8: (1, "nome")})  # sem aproximação nem homônimo
        self.assertEqual(sem_par, [0, 2])
        self.assertTrue(avisos)
        pares, _, _ = importacao.corresponder(da_planilha, do_cta, {11: "3", 9: "2"})
        self.assertEqual(pares[11], (2, "manual"))
        self.assertNotIn(9, pares)  # aluno já usado
        pares, _, avisos = importacao.corresponder(da_planilha, do_cta, {9: "1", 10: "1"})
        self.assertEqual(list(pares), [8])

    def test_cabecalho_de_outra_turma(self):
        cabecalho = importacao.cabecalho_da_planilha(self.aba())
        d = cta_falso.DISCIPLINA
        self.assertEqual(importacao.conferir_cabecalho(cabecalho, d, 1, {}), [])
        alertas = importacao.conferir_cabecalho(cabecalho, dict(d, serieF="2º"), 2, {})
        self.assertEqual(len(alertas), 2)

    def test_arquivo_invalido(self):
        with self.assertRaises(xlsx.ErroPlanilha):
            xlsx.ler(b"nada")


class Pagina(unittest.TestCase):
    def setUp(self):
        self.falso = cta_falso.criar_falso()
        self.app = cta_falso.iniciar(criar_servidor(self.falso.url))
        self.base = "http://127.0.0.1:%d" % self.app.server_address[1]
        self.abridor = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def tearDown(self):
        for servidor in (self.app, self.falso):
            servidor.shutdown()
            servidor.server_close()

    def post(self, caminho, campos, dados=None, tipo=None):
        campos = dict(campos, token=self.app.estado.token)
        pedido = urllib.request.Request(
            self.base + caminho,
            dados or urllib.parse.urlencode(campos).encode("utf-8"),
            {"Content-Type": tipo} if tipo else {})
        return self.abridor.open(pedido).read().decode("utf-8")

    def enviar_arquivo(self, conteudo, bimestre="1"):
        partes = b""
        campos = {"token": self.app.estado.token, "disciplina": "0", "bimestre": bimestre}
        for nome, valor in campos.items():
            partes += ('--x\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n'
                       % (nome, valor)).encode("utf-8")
        partes += ('--x\r\nContent-Disposition: form-data; name="arquivo"; '
                   'filename="Fictícia.xlsx"\r\n\r\n').encode("utf-8")
        partes += conteudo + b"\r\n--x--\r\n"
        return self.post("/planilha", {}, partes, "multipart/form-data; boundary=x")

    def test_fluxo_completo_sem_gravacao(self):
        self.post("/entrar", {"usuario": cta_falso.USUARIO, "senha": cta_falso.SENHA})
        tela = self.enviar_arquivo(planilha({"Capa": {"A1": "x"}, "1ºBim-Frequência": MODELO}))
        self.assertIn("Fictícia.xlsx", tela)
        self.assertIn("<option value='53' selected>BA — Média Final", tela)
        previa = self.post("/previa", {"nome": "2", "nota": "53", "faltas": "50"})
        self.assertIn("nada foi enviado", previa)
        self.assertIn("1 aluno(s) associado(s), 1 linha(s)", previa)
        self.assertIn("2 mudariam", previa)
        self.assertIn("8,5", previa)
        self.assertIn("Aluno &lt;Fictício&gt;", previa)
        self.assertNotIn("<Fictício>", previa)
        self.assertEqual(self.falso.acoes, ["1N", "N0TAS"])
        repetida = self.post("/previa", {"nome": "2", "nota": "2"})
        self.assertIn("sem repetir colunas", repetida)
        self.post("/sair", {})
        self.assertIsNone(self.app.estado.importacao)

    def test_arquivo_ruim_e_periodo(self):
        self.post("/entrar", {"usuario": cta_falso.USUARIO, "senha": cta_falso.SENHA})
        self.assertIn(".xlsx válido", self.enviar_arquivo(b"nada"))
        self.assertIn("período não existe", self.enviar_arquivo(b"nada", "9"))


if __name__ == "__main__":
    unittest.main()
