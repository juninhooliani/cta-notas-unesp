"""CTA simulado, com dados totalmente fictícios."""
import copy
import json
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

USUARIO = "professor.teste"
SENHA = "senha-ficticia"

DISCIPLINA = {
    "id": 1, "nome": "Disciplina Fictícia", "ano": 2026, "ensino": 3, "ensinoF": "Técnico",
    "serie": 3, "serieF": "3º", "turma": 8, "turmaF": "I", "periodoLetivo": 0,
}

ALUNO = {
    "id": 101, "ordem": 1, "nome": "Aluno <Fictício>", "nota": 7.5, "faltas": 2,
    "fichaAssunto": "ficha", "ficha": "0000000000010",
}


class _Falso(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        p = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query))
        acao = p.get("ACT10N")
        self.server.acoes.append(acao)
        if acao == "N0TAS":
            time.sleep(self.server.atraso)
        if self.server.corpo_fixo is not None:
            return self._enviar(self.server.corpo_fixo)
        logado = "sessao=ok" in self.headers.get("Cookie", "")
        cookie = None
        if acao == "1N" and p.get("u") == USUARIO and p.get("p") == SENHA:
            cookie = "sessao=ok"
            dados = {"status": 0, "nome": "Professor Teste", "usr": USUARIO,
                     "disciplinas": [DISCIPLINA]}
        elif acao == "N0TAS" and logado and p.get("bimestre") not in self.server.falhar:
            self.server.selecionada = True
            dados = dict(self.server.cabecalho, status=0, bimestre=int(p["bimestre"]),
                         disciplina=DISCIPLINA["nome"], ano=DISCIPLINA["ano"], ch=40,
                         alunos=self.server.alunos)
        elif acao == "S3ND" and logado and self.server.selecionada:
            modo = self.server.modo_envio
            self.server.gravacoes.append(p)
            if modo not in ("recusa", "ignora"):
                self._gravar(p)
            if modo == "corta":
                self.close_connection = True  # aplica e não responde
                return
            dados = {"status": -1 if modo == "recusa" else 0}
        elif acao == "0UT":
            dados = {"status": 0}
        else:
            dados = {"status": -1}
        self._enviar(json.dumps(dados).encode("utf-8"), cookie)

    def _gravar(self, p):
        self.server.cabecalho.update(
            encerrado=p["encerrado"], previstas=int(p["previstas"]), dadas=int(p["dadas"]))
        for aluno in self.server.alunos:
            i = str(aluno["id"])
            aluno["nota"] = float(p["nota" + i])
            aluno["faltas"] = int(p["falta" + i])
            aluno["ficha"] = "".join(
                "1" if p["f%02d%s" % (n, i)] == "true" else "0" for n in range(1, 14))

    def _enviar(self, corpo, cookie=None):
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(corpo)


def iniciar(servidor):
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    return servidor


def criar_falso():
    servidor = ThreadingHTTPServer(("127.0.0.1", 0), _Falso)
    servidor.acoes, servidor.falhar, servidor.corpo_fixo = [], set(), None
    servidor.alunos = [copy.deepcopy(ALUNO)]
    servidor.atraso = 0  # segundos por consulta, para simular o CTA lento
    servidor.cabecalho = {"encerrado": "2026-04-30", "previstas": 17, "dadas": 16}
    servidor.selecionada, servidor.gravacoes, servidor.modo_envio = False, [], None
    servidor.url = "http://127.0.0.1:%d/cta/DocenteController" % servidor.server_address[1]
    return iniciar(servidor)
