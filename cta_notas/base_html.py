"""Pequenas funções de HTML usadas pelas telas."""
import html

from . import busca


def e(valor):
    return html.escape("" if valor is None else str(valor), quote=True)


def nome_periodo(numero):
    return "Exame" if numero == 5 else "%dº bimestre" % numero


PASSOS = ("Entrar", "Planilha", "Colunas", "Conferir", "Gravar")
PASSOS_CONSULTA = ("Entrar", "Turma", "Alunos", "Relatório")


def passos(atual, nomes=PASSOS):
    """Indicador de etapas; `atual` começa em 1."""
    return "<ol class='passos'>%s</ol>" % "".join(
        "<li%s>%s%d. %s</li>"
        % (" class='atual' aria-current='step'" if i == atual
           else " class='feito'" if i < atual else "",
           "✓ " if i < atual else "", i, nome)
        for i, nome in enumerate(nomes, 1))


def cartao(conteudo, classe=""):
    return "<section class='cartao %s'>%s</section>" % (classe, conteudo)


def turmas_por_ano(disciplinas):
    """[(ano, [(índice, disciplina)])], do ano mais recente para o mais antigo."""
    anos = {}
    for indice, d in enumerate(disciplinas):
        anos.setdefault(str(d.get("ano")), []).append((indice, d))
    for turmas in anos.values():
        turmas.sort(key=lambda t: tuple(
            str(t[1].get(c)).casefold() for c in ("nome", "serieF", "turmaF")))
    return sorted(anos.items(), reverse=True)


def escolha_de_turma(disciplinas, legenda):
    """Caixa de busca com a lista das turmas embaixo, que se filtra ao digitar."""
    marcada = " checked" if len(disciplinas) == 1 else ""
    opcoes = []
    for ano, turmas in turmas_por_ano(disciplinas):
        for indice, d in turmas:
            texto = "%s — %s %s · %s" % (d.get("nome"), d.get("serieF"), d.get("turmaF"), ano)
            opcoes.append(
                "<label data-busca='%s' data-fixa><input type='radio' name='disciplina' "
                "value='%d' required%s><span>%s</span></label>"
                % (e(texto), indice, marcada, e(texto)))
    return (
        "<fieldset><legend>%s</legend>%s<div class='lista-turmas' id='lista-turmas'>%s"
        "<p class='suave' data-vazio hidden>Nenhuma turma encontrada.</p></div></fieldset>"
        % (e(legenda), busca.campo("lista-turmas", "Buscar turma",
                                   "Digite para filtrar as turmas…"), "".join(opcoes)))


def escolha_de_periodo(legenda):
    opcoes = "".join(
        "<label><input type='radio' name='bimestre' value='%d' required>%s</label>"
        % (p, nome_periodo(p)) for p in range(1, 6)
    )
    return "<fieldset><legend>%s</legend><div class='opcoes'>%s</div></fieldset>" % (
        e(legenda), opcoes)


def formulario(token, acao, rotulo, extras=None, conteudo="", classe="linha"):
    campos = {"token": token}
    campos.update(extras or {})
    ocultos = "".join(
        "<input type='hidden' name='%s' value='%s'>" % (e(k), e(v))
        for k, v in campos.items()
    )
    return "<form class='%s' method='post' action='%s'>%s%s<button>%s</button></form>" % (
        e(classe), e(acao), ocultos, conteudo, e(rotulo))
