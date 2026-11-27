"""Página local (somente 127.0.0.1). Sessão e dados ficam apenas em memória."""
import email.parser
import email.policy
import secrets
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import config, telas_envio, telas_importacao
from .base_html import cartao, e, formulario, nome_periodo, passos
from .cliente import ClienteCTA, ErroCTA, periodos_da_disciplina
from .estilo import ESTILO
from .inventario import Inventario
from .xlsx import ErroPlanilha

LIMITE_FORMULARIO = 100 * 1024
LIMITE_ARQUIVO = 10 * 1024 * 1024

def ler_multipart(tipo, corpo):
    """Devolve (campos de texto, (nome do arquivo, bytes) ou None)."""
    mensagem = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(
        b"Content-Type: " + tipo.encode("latin-1", "replace") + b"\r\n\r\n" + corpo)
    campos, arquivo = {}, None
    for parte in mensagem.iter_parts():
        nome = parte.get_param("name", header="content-disposition")
        conteudo = parte.get_payload(decode=True) or b""
        if nome == "arquivo":
            # o navegador envia o nome em UTF-8
            original = (parte.get_filename() or "").encode("utf-8", "surrogateescape")
            arquivo = (original.decode("utf-8", "replace"), conteudo)
        elif nome:
            campos[nome] = conteudo.decode("utf-8", "replace")
    return campos, arquivo


class Estado:
    def __init__(self, url_cta, arquivo_config=None):
        self.url_cta = url_cta
        self.arquivo_config = arquivo_config
        self.token = secrets.token_urlsafe(32)
        # Uma operação por vez: o CTA guarda a turma selecionada na sessão.
        self.trava = threading.Lock()
        self.limpar()

    def limpar(self):
        self.cliente = None
        self.conta = None
        self.importacao = None  # planilha aberta, só em memória
        self.pendente = None  # envio aguardando confirmação
        self.ultimo = None  # (código, resultado) do último envio
        self.liberadas = set()  # (disciplina, período) com um aluno confirmado


class Pagina(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # nada de requisições no terminal

    def _host_valido(self):
        porta = self.server.server_address[1]
        return self.headers.get("Host") in ("127.0.0.1:%d" % porta, "localhost:%d" % porta)

    def _responder(self, corpo, codigo=200):
        conta = self.server.estado.conta
        quem = ""
        if conta is not None and codigo == 200:
            quem = "<span>%s</span>%s" % (
                e(conta.get("nome")), self._formulario("/sair", "Sair"))
        pagina = (
            "<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>Notas CTA</title><style>%s</style></head><body>"
            "<header><div><h1><a href='/' style='color:inherit;text-decoration:none'>"
            "Notas CTA</a></h1>%s</div></header><main>%s</main>"
            "<footer>Nada é gravado no CTA sem a sua confirmação na tela de envio.</footer>"
            "</body></html>" % (ESTILO, quem, corpo)
        ).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(pagina)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'",
        )
        self.end_headers()
        self.wfile.write(pagina)

    # ---- trechos de página ----

    def _formulario(self, acao, rotulo, extras=None, conteudo="", classe="linha"):
        return formulario(self.server.estado.token, acao, rotulo, extras, conteudo, classe)

    def _tela_endereco(self, erro=""):
        campos = (
            "<label>Endereço do CTA<input name='endereco' required autocomplete='off' "
            "autofocus value='%s'></label>" % e(self.server.estado.url_cta))
        return passos(1) + cartao(
            "<h3>Informe o endereço do CTA</h3>"
            + (("<p class='erro'>%s</p>" % e(erro)) if erro else "")
            + "<p>Abra o CTA no navegador, como de costume, copie o endereço da barra "
            "e cole aqui. Só é preciso fazer isso uma vez.</p>"
            + self._formulario("/endereco", "Salvar endereço", conteudo=campos,
                               classe="principal")
            + "<p class='suave'>Sua senha será enviada para este endereço. Use somente "
            "o endereço oficial.</p>",
            "estreito")

    def _tela_login(self, erro=""):
        if not self.server.estado.url_cta:
            return self._tela_endereco(erro)
        campos = (
            "<label>Usuário<input name='usuario' required autocomplete='off' autofocus>"
            "</label><label>Senha<input name='senha' type='password' required "
            "autocomplete='off'></label>"
        )
        return passos(1) + cartao(
            "<h3>Entre com seu usuário do CTA</h3>"
            + (("<p class='erro'>%s</p>" % e(erro)) if erro else "")
            + self._formulario("/entrar", "Entrar", conteudo=campos, classe="principal")
            + self._aviso_de_endereco()
            + "<p>%s</p>" % self._formulario("/trocar-endereco", "Trocar endereço"),
            "estreito")

    def _aviso_de_endereco(self):
        partes = urllib.parse.urlsplit(self.server.estado.url_cta)
        texto = "A senha será enviada para <b>%s</b>." % e(partes.netloc)
        if partes.scheme != "https":
            texto += (" Esse endereço usa HTTP sem criptografia: a senha pode ser "
                      "interceptada na rede. Evite Wi-Fi público ou compartilhado.")
        return "<p class='suave'>%s</p>" % texto

    def _tela_disciplinas(self, erro=""):
        conta = self.server.estado.conta
        aviso = ("<p class='erro'>%s</p>" % e(erro)) if erro else ""
        if not conta["disciplinas"]:
            return aviso + cartao("<p>O login não retornou nenhuma disciplina.</p>")
        linhas = []
        for indice, d in enumerate(conta["disciplinas"]):
            botoes = " ".join(
                self._formulario(
                    "/consultar", nome_periodo(p), {"disciplina": indice, "bimestre": p}
                )
                for p in periodos_da_disciplina(d)
            )
            linhas.append(
                "<tr><td>%s</td><td>%s %s</td><td>%s</td><td>%s</td></tr>"
                % (e(d.get("nome")), e(d.get("serieF")), e(d.get("turmaF")),
                   e(d.get("ano")), botoes)
            )
        consulta = (
            "<details><summary>Só consultar o CTA, sem planilha</summary>"
            "<div class='rolagem'><table><tr><th>Disciplina</th><th>Série/turma</th>"
            "<th>Ano</th><th>Consultar</th></tr>%s</table></div>"
            "<p class='suave'>%s Consulta todas as disciplinas e períodos, um por vez, e "
            "mostra só os nomes e tipos dos campos.</p></details>"
            % ("".join(linhas), self._formulario("/inventario", "Gerar inventário")))
        return (
            passos(2) + aviso
            + telas_importacao.painel_de_envio(self.server.estado.token, conta["disciplinas"])
            + cartao(consulta)
        )

    def _tela_turma(self, disciplina, bimestre, dados):
        cabecalho = "".join(
            "<tr><th>%s</th><td>%s</td></tr>" % (e(k), e(v))
            for k, v in dados.items() if k not in ("alunos", "status")
        )
        colunas = []
        for aluno in dados["alunos"]:
            colunas += [c for c in aluno if c not in colunas]
        linhas = "".join(
            "<tr>%s</tr>" % "".join("<td>%s</td>" % e(a.get(c)) for c in colunas)
            for a in dados["alunos"]
        )
        return (
            "<p><a href='/'>Voltar</a></p><h2>%s — %s %s — %s</h2>"
            "<p>Confira abaixo se o cabeçalho devolvido pelo CTA é o da turma pedida.</p>"
            "<table>%s</table><p>%d aluno(s).</p><table><tr>%s</tr>%s</table>"
            % (e(disciplina.get("nome")), e(disciplina.get("serieF")),
               e(disciplina.get("turmaF")), e(nome_periodo(bimestre)), cabecalho,
               len(dados["alunos"]), "".join("<th>%s</th>" % e(c) for c in colunas), linhas)
        )

    def _tela_inventario(self):
        estado = self.server.estado
        inventario = Inventario()
        inventario.registrar("Conta (login)", estado.conta)
        resultados, falhas, total = [], 0, 0
        for disciplina in estado.conta["disciplinas"]:
            inventario.registrar("Disciplina", disciplina)
            for bimestre in periodos_da_disciplina(disciplina):
                total += 1
                try:
                    dados = estado.cliente.consultar(disciplina, bimestre)
                except ErroCTA as erro:
                    falhas += 1
                    situacao = "Falhou: %s" % erro
                else:
                    inventario.registrar("Turma (consulta)", dados)
                    for aluno in dados["alunos"]:
                        inventario.registrar("Aluno", aluno)
                    situacao = "OK, %d aluno(s)" % len(dados["alunos"])
                resultados.append(
                    "<tr><td>%s</td><td>%s</td><td>%s</td></tr>"
                    % (e(disciplina.get("nome")), e(nome_periodo(bimestre)), e(situacao))
                )
        if not total:
            resumo = "<p class='aviso'>Não havia disciplinas para consultar.</p>"
        elif falhas:
            resumo = (
                "<p class='erro'>Inventário PARCIAL: %d de %d consultas falharam.</p>"
                % (falhas, total)
            )
        else:
            resumo = "<p>Todas as %d consultas responderam.</p>" % total
        niveis = "".join(
            "<h3>%s (%d objeto(s))</h3><table><tr><th>Campo</th><th>Tipos</th>"
            "<th>Observação</th></tr>%s</table>"
            % (e(nivel), quantidade, "".join(
                "<tr><td>%s</td><td>%s</td><td>%s</td></tr>" % (e(c), e(t), e(a))
                for c, t, a in linhas))
            for nivel, quantidade, linhas in inventario.resumo()
        )
        return (
            "<p><a href='/'>Voltar</a></p><h2>Inventário</h2>%s<table><tr><th>Disciplina</th>"
            "<th>Período</th><th>Resultado</th></tr>%s</table>%s"
            % (resumo, "".join(resultados), niveis)
        )

    # ---- rotas ----

    def do_GET(self):
        if not self._host_valido():
            return self._responder("<p>Endereço não permitido.</p>", 403)
        if self.path != "/":
            return self._responder("<p>Página não encontrada.</p>", 404)
        with self.server.estado.trava:
            if self.server.estado.conta is None:
                corpo = self._tela_login()
            else:
                corpo = self._tela_disciplinas()
        self._responder(corpo)

    def do_POST(self):
        estado = self.server.estado
        envio = self.path == "/planilha"
        limite = LIMITE_ARQUIVO if envio else LIMITE_FORMULARIO
        try:
            tamanho = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            tamanho = -1
        if not self._host_valido() or tamanho < 0:
            return self._responder("<p>Requisição não permitida.</p>", 403)
        if tamanho > limite:
            return self._responder(
                "<p>Arquivo grande demais (máximo 10 MB). <a href='/'>Voltar</a></p>", 413)
        corpo_recebido = self.rfile.read(tamanho)
        arquivo = None
        if envio:
            campos, arquivo = ler_multipart(
                self.headers.get("Content-Type", ""), corpo_recebido)
        else:
            campos = dict(urllib.parse.parse_qsl(corpo_recebido.decode("utf-8", "replace")))
        recebido = campos.get("token", "").encode("utf-8")
        if not secrets.compare_digest(recebido, estado.token.encode("utf-8")):
            return self._responder(
                "<p>Página antiga. <a href='/'>Recarregue</a> e tente de novo.</p>", 403
            )
        with estado.trava:
            corpo = self._executar(campos, arquivo)
        self._responder(corpo)

    def _salvar_endereco(self, texto):
        estado = self.server.estado
        try:
            endereco = config.normalizar(texto)
        except ValueError:
            return self._tela_endereco("Endereço inválido. Copie da barra do navegador.")
        aviso = ""
        if estado.arquivo_config:
            try:
                config.salvar(estado.arquivo_config, endereco)
            except OSError:
                aviso = "Não foi possível salvar o endereço; ele vale até fechar o programa."
        estado.url_cta = endereco
        return self._tela_login(aviso)

    def _executar(self, campos, arquivo=None):
        estado = self.server.estado
        # o endereço só muda com a sessão encerrada
        if estado.conta is None:
            if self.path == "/endereco":
                return self._salvar_endereco(campos.get("endereco", ""))
            if self.path == "/trocar-endereco":
                return self._tela_endereco()
            if not estado.url_cta:
                return self._tela_endereco()
        if self.path == "/entrar":
            estado.limpar()
            cliente = ClienteCTA(estado.url_cta)
            try:
                conta = cliente.entrar(campos.get("usuario", ""), campos.get("senha", ""))
            except ErroCTA as erro:
                return self._tela_login(str(erro))
            estado.cliente, estado.conta = cliente, conta
            return self._tela_disciplinas()
        if estado.conta is None:
            return self._tela_login("Entre novamente.")
        if self.path == "/sair":
            aviso = ""
            try:
                estado.cliente.sair()
            except ErroCTA as erro:
                aviso = "Sessão local encerrada, mas o logout no CTA falhou: %s" % erro
            estado.limpar()
            return self._tela_login(aviso)
        if self.path == "/consultar":
            try:
                indice = int(campos["disciplina"])
                bimestre = int(campos["bimestre"])
                if indice < 0:
                    raise IndexError
                disciplina = estado.conta["disciplinas"][indice]
            except (KeyError, ValueError, IndexError):
                return self._tela_disciplinas("Escolha inválida.")
            try:
                dados = estado.cliente.consultar(disciplina, bimestre)
            except ErroCTA as erro:
                return self._tela_disciplinas(str(erro))
            return self._tela_turma(disciplina, bimestre, dados)
        if self.path == "/inventario":
            return self._tela_inventario()
        if self.path == "/gravar":
            return telas_envio.gravar(estado.token, estado, campos)
        # qualquer outra ação descarta a confirmação que estava aberta
        estado.pendente = None
        if self.path == "/planilha":
            estado.importacao = None
            try:
                telas_importacao.abrir(estado, campos, arquivo)
            except ErroPlanilha as erro:
                return self._tela_disciplinas(str(erro))
            return telas_importacao.tela_colunas(estado.token, estado)
        if self.path in ("/aba", "/colunas", "/previa", "/preparar"):
            if estado.importacao is None:
                return self._tela_disciplinas("Abra a planilha novamente.")
            if self.path == "/previa":
                return telas_importacao.tela_previa(estado.token, estado, campos)
            if self.path == "/preparar":
                return telas_envio.preparar(estado.token, estado, campos)
            if self.path == "/aba":
                telas_importacao.escolher_aba(estado, campos)
            return telas_importacao.tela_colunas(estado.token, estado)
        return self._tela_disciplinas("Ação desconhecida.")


def criar_servidor(url_cta=None, porta=0, arquivo_config=None):
    if url_cta is None and arquivo_config:
        url_cta = config.ler(arquivo_config)
    servidor = ThreadingHTTPServer(("127.0.0.1", porta), Pagina)
    servidor.estado = Estado(url_cta, arquivo_config)
    return servidor
