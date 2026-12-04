"""Página local (somente 127.0.0.1). Sessão e dados ficam apenas em memória."""
import email.parser
import email.policy
import secrets
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import (atualizacao, busca, config, telas_consulta, telas_edicao, telas_envio,
               telas_importacao)
from .base_html import cartao, e, formulario, nome_periodo, passos
from .cliente import ClienteCTA, ErroCTA, periodos_da_disciplina
from .estilo import ESTILO
from .inventario import Inventario
from .versao import VERSAO
from .xlsx import ErroPlanilha

LIMITE_FORMULARIO = 100 * 1024
LIMITE_ARQUIVO = 10 * 1024 * 1024
# Fora destes caminhos a leitura guardada é descartada (envio, entrada, saída).
CAMINHOS_DE_CONSULTA = ("/inicio", "/consultar-turmas", "/consultar", "/aluno")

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
        self.nova = None  # versão mais nova publicada, se houver
        self.verificacao = None  # sinal de que a procura por ela terminou
        self.atualizando = False
        self.limpar()

    def limpar(self):
        self.cliente = None
        self.conta = None
        self.importacao = None  # planilha aberta, só em memória
        self.pendente = None  # envio aguardando confirmação
        self.ultimo = None  # (código, resultado) do último envio
        self.consultas = {}  # (turma, período): leitura guardada para as telas de consulta


class Pagina(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # nada de requisições no terminal

    def _host_valido(self):
        porta = self.server.server_address[1]
        return self.headers.get("Host") in ("127.0.0.1:%d" % porta, "localhost:%d" % porta)

    def _responder(self, corpo, codigo=200):
        """`corpo` é o HTML pronto ou um gerador, enviado à medida que fica pronto."""
        conta = self.server.estado.conta
        quem = ""
        if conta is not None and codigo == 200:
            quem = "<span>%s</span>%s" % (
                e(conta.get("nome")), self._formulario("/sair", "Sair"))
        inicio = (
            "<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>Notas CTA</title><style>%s</style></head><body>"
            "<header><div><h1><a href='/' style='color:inherit;text-decoration:none'>"
            "Notas CTA</a></h1>%s</div></header><main>" % (ESTILO, quem)
        )
        fim = (
            "</main><footer>Nada é gravado no CTA sem a sua confirmação na tela de envio.%s"
            "</footer><script>%s</script></body></html>"
            % ("" if VERSAO == "0.0.0" else " Versão %s." % e(VERSAO), busca.SCRIPT)
        )
        pagina = (inicio + corpo + fim).encode("utf-8") if isinstance(corpo, str) else None
        try:
            self._cabecalhos(codigo, None if pagina is None else len(pagina))
            if pagina is not None:
                self.wfile.write(pagina)
                return
            # sem Content-Length: o fim da página é o fechamento da conexão
            self.wfile.write(inicio.encode("utf-8"))
            for parte in corpo:
                self.wfile.write(parte.encode("utf-8"))
            self.wfile.write(fim.encode("utf-8"))
        except ConnectionError:
            pass  # o navegador desistiu desta página (outro clique, aba fechada)

    def _cabecalhos(self, codigo, tamanho):
        self.send_response(codigo)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        if tamanho is not None:
            self.send_header("Content-Length", str(tamanho))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; "
            "script-src '%s'" % busca.RESUMO,
        )
        self.end_headers()

    # ---- trechos de página ----

    def _formulario(self, acao, rotulo, extras=None, conteudo="", classe="linha"):
        return formulario(self.server.estado.token, acao, rotulo, extras, conteudo, classe)

    def _tela_endereco(self, erro=""):
        campos = (
            "<label>Endereço do CTA<input name='endereco' required autocomplete='off' "
            "autofocus value='%s'></label>" % e(self.server.estado.url_cta))
        return self._aviso_de_versao() + passos(1) + cartao(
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
        return self._aviso_de_versao() + passos(1) + cartao(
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

    def _tela_inicio(self, erro=""):
        estado = self.server.estado
        if not estado.conta["disciplinas"]:
            return (("<p class='erro'>%s</p>" % e(erro)) if erro else "") + cartao(
                "<p>O login não retornou nenhuma disciplina.</p>")
        return self._aviso_de_versao() + telas_consulta.tela_inicio(estado.token, erro)

    def _aviso_de_versao(self):
        """Só nas telas de entrada e início, nunca no meio de um lançamento."""
        nova = self.server.estado.nova
        if nova is None:
            return ""
        if not atualizacao.pode_instalar():
            return (
                "<div class='aviso'><p><b>Há uma versão nova (%s).</b> Baixe o pacote novo "
                "na <a href='%s/latest' target='_blank' rel='noreferrer'>página do projeto</a>, "
                "extraia em outra pasta e abra por lá.</p></div>"
                % (e(nova["versao"]), e(atualizacao.VERSOES)))
        return (
            "<div class='aviso'><p><b>Há uma versão nova (%s).</b> O programa baixa, "
            "instala, fecha e abre de novo; depois é preciso entrar outra vez.</p>%s</div>"
            % (e(nova["versao"]),
               self._formulario("/atualizar", "Atualizar agora", classe="principal")))

    def _atualizar(self):
        estado = self.server.estado
        if estado.atualizando:
            return "<p>A atualização já está em andamento.</p>"
        if estado.nova is not None and atualizacao.pode_instalar():
            try:
                atualizacao.instalar(atualizacao.baixar(estado.nova))
            except atualizacao.ErroAtualizacao as erro:
                return (
                    "<p class='erro'>%s O programa continua como estava. Se repetir, "
                    "<a href='%s/latest' target='_blank' rel='noreferrer'>baixe a versão "
                    "nova</a> e instale.</p>" % (e(erro), e(atualizacao.VERSOES))
                    + (self._tela_login() if estado.conta is None else self._tela_inicio()))
        else:
            return self._tela_login() if estado.conta is None else self._tela_inicio()
        estado.atualizando = True
        if estado.cliente:
            try:
                estado.cliente.sair()
            except ErroCTA:
                pass  # a sessão do CTA expira sozinha
        estado.limpar()
        # dá tempo de esta página chegar ao navegador antes de o programa fechar
        threading.Timer(1.5, self.server.shutdown).start()
        return cartao(
            "<h3>Atualizando…</h3><p>O programa vai fechar e abrir de novo, em uma nova "
            "aba. Pode fechar esta.</p><p class='suave'>Se não abrir em um minuto, use o "
            "atalho <b>Notas CTA</b>.</p>", "estreito")

    def _tela_envio(self, erro=""):
        """Primeiro passo do envio: turma, período e planilha."""
        estado = self.server.estado
        if not estado.conta["disciplinas"]:
            return self._tela_inicio(erro)
        aviso = ("<p class='erro'>%s</p>" % e(erro)) if erro else ""
        return (
            passos(2) + aviso + "<p>%s</p>" % self._formulario("/inicio", "← Início")
            + telas_importacao.painel_de_envio(estado.token, estado.conta["disciplinas"]))

    def _tela_escolha(self, erro=""):
        estado = self.server.estado
        if not estado.conta["disciplinas"]:
            return self._tela_inicio(erro)
        return telas_consulta.tela_escolha(estado.token, estado.conta["disciplinas"], erro)

    def _turma_escolhida(self, campos):
        """(índice, disciplina, período) válidos, ou None."""
        try:
            indice = int(campos["disciplina"])
            bimestre = int(campos["bimestre"])
            if indice < 0:
                raise IndexError
            disciplina = self.server.estado.conta["disciplinas"][indice]
            if bimestre not in periodos_da_disciplina(disciplina):
                raise ValueError
        except (KeyError, ValueError, IndexError):
            return None
        return indice, disciplina, bimestre

    def _edicao(self, campos):
        """Alteração na mão: tela de digitação ou confirmação. Só consulta."""
        escolha = self._turma_escolhida(campos)
        if escolha is None:
            return self._tela_escolha("Escolha a turma e um período válido para ela.")
        acao = telas_edicao.editar if self.path == "/alterar" else telas_edicao.preparar
        return acao(self.server.estado, *escolha, campos)

    def _consulta(self, campos):
        """Turma ou relatório de um aluno. Só leitura."""
        estado = self.server.estado
        escolha = self._turma_escolhida(campos)
        if escolha is None:
            return self._tela_escolha("Escolha a turma e um período válido para ela.")
        indice, disciplina, bimestre = escolha
        if campos.get("atualizar"):
            telas_consulta.esquecer(estado, indice)
        try:
            if self.path == "/aluno":
                return telas_consulta.tela_relatorio(
                    estado, indice, disciplina, bimestre, campos.get("aluno", ""))
            return telas_consulta.tela_turma(estado, indice, disciplina, bimestre)
        except ErroCTA as erro:
            return self._tela_escolha(str(erro))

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
            "<p><a href='/'>Voltar ao início</a></p><h2>Inventário</h2>%s<table><tr><th>Disciplina</th>"
            "<th>Período</th><th>Resultado</th></tr>%s</table>%s"
            % (resumo, "".join(resultados), niveis)
        )

    # ---- rotas ----

    def do_GET(self):
        if not self._host_valido():
            return self._responder("<p>Endereço não permitido.</p>", 403)
        if self.path != "/":
            return self._responder("<p>Página não encontrada.</p>", 404)
        if self.server.estado.verificacao:
            self.server.estado.verificacao.wait(3)  # para o aviso já sair na primeira tela
        with self.server.estado.trava:
            if self.server.estado.conta is None:
                corpo = self._tela_login()
            else:
                corpo = self._tela_inicio()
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
            if not isinstance(corpo, str):
                return self._responder(corpo)  # ainda consulta enquanto envia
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
        if self.path == "/atualizar":
            return self._atualizar()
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
            return self._tela_inicio()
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
        if self.path == "/inventario":
            return self._tela_inventario()
        if self.path == "/gravar":
            return telas_envio.gravar(estado.token, estado, campos)
        # qualquer outra ação descarta a confirmação que estava aberta
        estado.pendente = None
        if self.path not in CAMINHOS_DE_CONSULTA:
            estado.consultas.clear()
        if self.path == "/inicio":
            return self._tela_inicio()
        if self.path == "/enviar-notas":
            return self._tela_envio()
        if self.path == "/consultar-turmas":
            return self._tela_escolha()
        if self.path in ("/consultar", "/aluno"):
            return self._consulta(campos)
        if self.path in ("/alterar", "/preparar-manual"):
            return self._edicao(campos)
        if self.path == "/planilha":
            estado.importacao = None
            try:
                telas_importacao.abrir(estado, campos, arquivo)
            except ErroPlanilha as erro:
                return self._tela_envio(str(erro))
            return telas_importacao.tela_colunas(estado.token, estado)
        if self.path in ("/aba", "/colunas", "/previa", "/preparar"):
            if estado.importacao is None:
                return self._tela_envio("Abra a planilha novamente.")
            if self.path == "/previa":
                return telas_importacao.tela_previa(estado.token, estado, campos)
            if self.path == "/preparar":
                return telas_envio.preparar(estado.token, estado, campos)
            if self.path == "/aba":
                telas_importacao.escolher_aba(estado, campos)
            return telas_importacao.tela_colunas(estado.token, estado)
        return self._tela_inicio("Ação desconhecida.")


def criar_servidor(url_cta=None, porta=0, arquivo_config=None):
    if url_cta is None and arquivo_config:
        url_cta = config.ler(arquivo_config)
    servidor = ThreadingHTTPServer(("127.0.0.1", porta), Pagina)
    servidor.estado = Estado(url_cta, arquivo_config)
    return servidor
