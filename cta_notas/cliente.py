"""Cliente HTTP do CTA: login, consulta, logout e uma operação de gravação.

A senha vai na URL (contrato do CTA). Por isso nenhuma mensagem de erro daqui
inclui URL, parâmetros ou a exceção original.
"""
import http.client
import http.cookiejar
import json
import urllib.error
import urllib.parse
import urllib.request

# Lista fechada. A gravação fica de fora: só o método gravar() a executa.
ACOES_PERMITIDAS = frozenset({"1N", "N0TAS", "0UT"})

PARAMETROS_DA_DISCIPLINA = ("ano", "ensino", "serie", "turma")


class ErroCTA(Exception):
    """Erro com mensagem segura para exibir."""


class _SemRedirecionamento(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def periodos_da_disciplina(disciplina):
    """Regra observada no site: periodoLetivo 0 tem 1 a 5; os demais, 1, 2 e 5."""
    if str(disciplina.get("periodoLetivo")) == "0":
        return [1, 2, 3, 4, 5]
    return [1, 2, 5]


class ClienteCTA:
    """Uma instância corresponde a uma sessão (cookies próprios, só em memória)."""

    def __init__(self, url, tempo_limite=20):
        self._url = url
        self._tempo_limite = tempo_limite
        self._abridor = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),  # não enviar a senha a um proxy
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
            _SemRedirecionamento(),
        )

    def _chamar(self, acao, parametros=None, esperar_json=True):
        if acao not in ACOES_PERMITIDAS:
            raise ErroCTA("Operação não permitida por este caminho.")
        consulta = {"ACT10N": acao}
        consulta.update(parametros or {})
        return self._requisitar(consulta, self._tempo_limite, esperar_json)

    def gravar(self, parametros):
        """GRAVA na turma selecionada pela última consulta desta sessão.

        parametros vem de envio.montar(). Uma única requisição, sem repetição:
        se levantar ErroCTA, o resultado é desconhecido até reconsultar.
        """
        dados = self._requisitar(
            [("ACT10N", "S3ND")] + list(parametros), max(self._tempo_limite, 60))
        self._exigir_sucesso(dados, "O CTA respondeu que o envio falhou.")

    def _requisitar(self, consulta, tempo_limite, esperar_json=True):
        endereco = self._url + "?" + urllib.parse.urlencode(consulta)
        try:
            with self._abridor.open(endereco, timeout=tempo_limite) as resposta:
                corpo = resposta.read()
                codificacao = resposta.headers.get_content_charset()
        except urllib.error.HTTPError as erro:
            raise ErroCTA("O CTA respondeu com erro HTTP %d." % erro.code) from None
        except (OSError, ValueError, http.client.HTTPException):
            raise ErroCTA(
                "Não foi possível falar com o CTA (rede indisponível ou tempo esgotado)."
            ) from None
        if not esperar_json:
            return None
        try:
            try:
                texto = corpo.decode(codificacao or "utf-8")
            except (UnicodeDecodeError, LookupError):
                texto = corpo.decode("latin-1")
            dados = json.loads(texto)
        except ValueError:
            raise ErroCTA("O CTA não devolveu uma resposta JSON.") from None
        if not isinstance(dados, dict):
            raise ErroCTA("O CTA devolveu um JSON em formato inesperado.")
        return dados

    @staticmethod
    def _exigir_sucesso(dados, mensagem):
        if str(dados.get("status")) != "0":
            raise ErroCTA(mensagem)

    def entrar(self, usuario, senha):
        dados = self._chamar("1N", {"u": usuario, "p": senha})
        self._exigir_sucesso(dados, "Login recusado pelo CTA. Confira usuário e senha.")
        disciplinas = dados.get("disciplinas")
        if not isinstance(disciplinas, list) or not all(
            isinstance(item, dict) for item in disciplinas
        ):
            raise ErroCTA("O login não devolveu a lista de disciplinas esperada.")
        return dados

    def consultar(self, disciplina, bimestre):
        """Consulta uma turma usando somente os códigos retornados no login."""
        if bimestre not in periodos_da_disciplina(disciplina):
            raise ErroCTA("Período não disponível para esta disciplina.")
        faltando = [
            nome for nome in PARAMETROS_DA_DISCIPLINA + ("id",) if nome not in disciplina
        ]
        if faltando:
            raise ErroCTA("A disciplina veio sem os campos: %s." % ", ".join(faltando))
        parametros = {nome: disciplina[nome] for nome in PARAMETROS_DA_DISCIPLINA}
        parametros["disciplina"] = disciplina["id"]
        parametros["bimestre"] = bimestre
        dados = self._chamar("N0TAS", parametros)
        self._exigir_sucesso(
            dados, "Consulta recusada pelo CTA. A sessão pode ter expirado; entre novamente."
        )
        alunos = dados.get("alunos")
        if not isinstance(alunos, list) or not all(isinstance(a, dict) for a in alunos):
            raise ErroCTA("A consulta não devolveu a lista de alunos esperada.")
        return dados

    def sair(self):
        self._chamar("0UT", esperar_json=False)
