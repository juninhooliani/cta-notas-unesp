"""Pequenas funções de HTML usadas pelas telas."""
import html


def e(valor):
    return html.escape("" if valor is None else str(valor), quote=True)


def nome_periodo(numero):
    return "Exame" if numero == 5 else "%dº bimestre" % numero


PASSOS = ("Entrar", "Planilha", "Colunas", "Conferir", "Gravar")


def passos(atual):
    """Indicador de etapas; `atual` começa em 1."""
    return "<ol class='passos'>%s</ol>" % "".join(
        "<li%s>%s%d. %s</li>"
        % (" class='atual' aria-current='step'" if i == atual
           else " class='feito'" if i < atual else "",
           "✓ " if i < atual else "", i, nome)
        for i, nome in enumerate(PASSOS, 1))


def cartao(conteudo, classe=""):
    return "<section class='cartao %s'>%s</section>" % (classe, conteudo)


def formulario(token, acao, rotulo, extras=None, conteudo="", classe="linha"):
    campos = {"token": token}
    campos.update(extras or {})
    ocultos = "".join(
        "<input type='hidden' name='%s' value='%s'>" % (e(k), e(v))
        for k, v in campos.items()
    )
    return "<form class='%s' method='post' action='%s'>%s%s<button>%s</button></form>" % (
        e(classe), e(acao), ocultos, conteudo, e(rotulo))
