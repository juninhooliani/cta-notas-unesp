"""Consulta da turma, relatório do aluno e ficha legível, com CTA fictício."""
import base64
import hashlib
import os
import socket
import sys
import time
import unittest
import urllib.parse
import urllib.request

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [AQUI, os.path.dirname(AQUI)]

import test_etapa1  # noqa: E402
from cta_notas import ficha  # noqa: E402


class Ficha(unittest.TestCase):
    def test_posicoes_viram_frases(self):
        self.assertEqual(ficha.marcados("0000000000010"), ["Não faz tarefas"])
        self.assertEqual(ficha.marcados("1000000000001"),
                         [ficha.ITENS[0], ficha.ITENS[12]])
        self.assertEqual(ficha.marcados("0" * 13), [])

    def test_formato_inesperado_nao_e_interpretado(self):
        for valor in (None, "", "10", "0" * 14, "000000000002x", 10):
            self.assertIsNone(ficha.marcados(valor), valor)
        self.assertIn("não reconhecida", ficha.texto("10"))


class Telas(test_etapa1.TestPagina):
    # herda os auxiliares; os testes da classe base rodam só no módulo dela
    test_fluxo_escapa_nomes_e_nao_devolve_senha = None
    test_inventario_parcial_e_declarado = None
    test_recusa_token_e_host_invalidos = None

    def test_inicio_leva_aos_dois_caminhos(self):
        pagina = self.entrar()
        self.assertIn("O que você quer fazer?", pagina)
        envio = self.abrir("/enviar-notas", {})
        self.assertIn("data-filtra='lista-turmas'", envio)
        self.assertIn("data-busca='Disciplina Fictícia — 3º I · 2026'", envio)
        escolha = self.abrir("/consultar-turmas", {})
        self.assertIn("Disciplina Fictícia", escolha)
        self.assertIn("<button name='bimestre' value='5'>Exame</button>", escolha)
        self.assertEqual(self.falso.acoes, ["1N"])

    def test_turma_mostra_a_ficha_por_extenso(self):
        self.entrar()
        pagina = self.abrir("/consultar", {"disciplina": 0, "bimestre": 1})
        self.assertIn("<li>Não faz tarefas</li>", pagina)
        self.assertNotIn("0000000000010", pagina)
        self.assertIn("30/04/2026", pagina)

    def test_relatorio_consulta_todos_os_periodos_sem_gravar(self):
        self.entrar()
        self.falso.falhar = {"3"}
        pagina = self.abrir("/aluno", {"disciplina": 0, "bimestre": 1, "aluno": 101})
        self.assertIn("Aluno &lt;Fictício&gt;", pagina)
        self.assertIn("Relatório incompleto", pagina)
        self.assertIn("1º bimestre, 2º bimestre, 4º bimestre, Exame", pagina)
        self.assertIn("<span>Faltas somadas</span><b>6</b>", pagina)  # sem 3º e Exame
        self.assertNotIn("0000000000010", pagina)
        self.assertEqual(self.falso.acoes, ["1N"] + ["N0TAS"] * 5)

    def test_leitura_guardada_so_vale_dentro_da_consulta(self):
        self.entrar()
        self.abrir("/consultar", {"disciplina": 0, "bimestre": 1, "atualizar": 1})
        aluno = {"disciplina": 0, "bimestre": 1, "aluno": 101}
        self.abrir("/aluno", aluno)
        self.assertEqual(self.falso.acoes.count("N0TAS"), 5)  # o 1º já estava lido
        self.abrir("/aluno", aluno)
        self.abrir("/consultar", {"disciplina": 0, "bimestre": 2})
        self.assertEqual(self.falso.acoes.count("N0TAS"), 5)
        self.abrir("/aluno", dict(aluno, atualizar=1))
        self.assertEqual(self.falso.acoes.count("N0TAS"), 10)
        self.abrir("/enviar-notas", {})  # o envio descarta a leitura
        self.assertEqual(self.app.estado.consultas, {})

    def test_navegador_que_desiste_nao_derruba_o_programa(self):
        self.entrar()
        erros = []
        self.app.handle_error = lambda *args: erros.append(sys.exc_info()[1])
        self.falso.atraso = 0.2
        corpo = urllib.parse.urlencode({
            "token": self.app.estado.token, "disciplina": 0, "bimestre": 1,
            "aluno": 101}).encode()
        porta = self.app.server_address[1]
        with socket.create_connection(("127.0.0.1", porta), timeout=5) as conexao:
            conexao.sendall(
                b"POST /aluno HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nContent-Length: %d\r\n\r\n"
                % (porta, len(corpo)) + corpo)
            conexao.recv(100)  # a página começa antes de todas as consultas
            self.assertLess(self.falso.acoes.count("N0TAS"), 5)
        time.sleep(0.3)
        self.falso.atraso = 0
        self.assertIn("Resumo da ficha", self.abrir(
            "/aluno", {"disciplina": 0, "bimestre": 1, "aluno": 101}))
        self.assertEqual(erros, [])

    def digitar(self, **valores):
        campos = {"disciplina": 0, "bimestre": 1, "sel_101": 1,
                  "orig_nota_101": "7,5", "orig_faltas_101": "2",
                  "nota_101": "7,5", "faltas_101": "2"}
        campos.update(valores)
        return self.abrir("/preparar-manual", campos)

    def test_alterar_na_mao_confirma_grava_e_rele(self):
        self.entrar()
        turma = self.abrir("/consultar", {"disciplina": 0, "bimestre": 1})
        self.assertIn("name='sel_101'", turma)
        tela = self.abrir("/alterar", {"disciplina": 0, "bimestre": 1, "sel_101": 1})
        self.assertIn("name='nota_101' value='7,5'", tela)
        confirmacao = self.digitar(nota_101="8,255")
        self.assertIn("Nada foi enviado ainda", confirmacao)
        self.assertIn("arredondada de 8,255", confirmacao)
        self.assertEqual(self.falso.gravacoes, [])
        codigo = self.app.estado.pendente["codigo"]
        resultado = self.abrir("/gravar", {"codigo": codigo, "autorizo": "sim"})
        self.assertIn("Gravado e confirmado", resultado)
        self.assertIn("action='/consultar'", resultado)
        aluno = self.falso.alunos[0]
        self.assertEqual((aluno["nota"], aluno["faltas"], aluno["ficha"]),
                         (8.26, 2, "0000000000010"))

    def test_alterar_na_mao_recusa_valor_invalido_ou_sem_mudanca(self):
        self.entrar()
        for valores, aviso in (
                ({"nota_101": "11"}, "fora da escala"),
                ({"nota_101": "abc"}, "texto no lugar"),
                ({"faltas_101": "1,5"}, "número inteiro"),
                ({"faltas_101": "999"}, "passam do limite"),
                ({"nota_101": ""}, "Nenhum valor diferente")):
            pagina = self.digitar(**valores)
            self.assertIn(aviso, pagina, valores)
            self.assertNotIn("Gravar no CTA</button>", pagina)
            self.assertIsNone(self.app.estado.pendente)
        sem_ninguem = self.abrir("/alterar", {"disciplina": 0, "bimestre": 1})
        self.assertIn("Marque ao menos um aluno", sem_ninguem)
        self.assertNotIn("S3ND", self.falso.acoes)

    def test_busca_filtra_turmas_e_alunos_com_o_unico_script_liberado(self):
        self.entrar()
        escolha = self.abrir("/consultar-turmas", {})
        self.assertIn("data-filtra='turmas'", escolha)
        self.assertIn("data-busca='Disciplina Fictícia 3º I 2026'", escolha)
        turma = self.abrir("/consultar", {"disciplina": 0, "bimestre": 1})
        self.assertIn("data-filtra='alunos'", turma)
        self.assertIn("data-busca='Aluno &lt;Fictício&gt;'", turma)
        self.assertEqual(turma.count("<script>"), 1)
        script = turma.split("<script>")[1].split("</script>")[0]
        resumo = base64.b64encode(hashlib.sha256(script.encode("utf-8")).digest()).decode()
        endereco = "http://127.0.0.1:%d/" % self.app.server_address[1]
        with urllib.request.urlopen(endereco, timeout=5) as resposta:
            politica = resposta.headers["Content-Security-Policy"]
        self.assertIn("script-src 'sha256-%s'" % resumo, politica)
        self.assertIn("default-src 'none'", politica)

    def test_item_da_ficha_so_para_os_alunos_marcados(self):
        self.entrar()
        for numero, nome, marcas in ((102, "Outra Pessoa", "1000000000000"),
                                     (103, "Terceira Pessoa", "0" * 13)):
            self.falso.alunos.append(dict(self.falso.alunos[0], id=numero, ordem=numero - 100,
                                          nome=nome, ficha=marcas))
        turma_toda = self.abrir("/alterar", {"disciplina": 0, "bimestre": 1, "todos": 1})
        self.assertIn("name='alvo_101' value='1' aria-label", turma_toda)  # nenhum marcado
        base = {"disciplina": 0, "bimestre": 1, "sel_101": 1, "sel_102": 1, "sel_103": 1}
        tela = self.abrir("/alterar", base)
        self.assertIn("name='alvo_103' value='1' checked", tela)  # escolhidos na turma
        self.assertIn("Atribuir item da ficha aos alunos marcados", tela)
        self.assertIn("name='f_12_101' value='1' checked", tela)

        sem_alvo = self.abrir("/preparar-manual", dict(base, add_12=1))
        self.assertIn("Marque na coluna da esquerda", sem_alvo)
        self.assertIsNone(self.app.estado.pendente)

        confirmacao = self.abrir("/preparar-manual", dict(base, add_12=1, alvo_101=1,
                                                          alvo_102=1))
        self.assertIn("marca “Não faz tarefas”", confirmacao)
        self.assertNotIn("foi conferida contra o site", confirmacao)
        # o 101 já tinha o item e o 103 não foi marcado
        self.assertEqual(list(self.app.estado.pendente["mudancas"]), ["102"])
        resultado = self.abrir("/gravar", {
            "codigo": self.app.estado.pendente["codigo"], "autorizo": "sim"})
        self.assertIn("Gravado e confirmado", resultado)
        self.assertEqual([a["ficha"] for a in self.falso.alunos],
                         ["0000000000010", "1000000000010", "0" * 13])

    def test_desmarcar_item_de_um_aluno(self):
        self.entrar()
        confirmacao = self.abrir("/preparar-manual", {
            "disciplina": 0, "bimestre": 1, "sel_101": 1,
            "orig_ficha_101": "0000000000010", "f_1_101": 1})
        self.assertIn("marca “Falta de atenção”; desmarca “Não faz tarefas”", confirmacao)
        self.assertIn("foi conferida contra o site", confirmacao)
        self.abrir("/gravar", {
            "codigo": self.app.estado.pendente["codigo"], "autorizo": "sim"})
        aluno = self.falso.alunos[0]
        self.assertEqual((aluno["ficha"], aluno["nota"], aluno["faltas"]),
                         ("1000000000000", 7.5, 2))

    def test_relatorio_de_registro_inexistente_e_escolha_invalida(self):
        self.entrar()
        pagina = self.abrir("/aluno", {"disciplina": 0, "bimestre": 1, "aluno": 999})
        self.assertIn("Não foi possível montar o relatório", pagina)
        pagina = self.abrir("/consultar", {"disciplina": 7, "bimestre": 1})
        self.assertIn("Escolha a turma", pagina)
        self.assertNotIn("S3ND", self.falso.acoes)


if __name__ == "__main__":
    unittest.main()
