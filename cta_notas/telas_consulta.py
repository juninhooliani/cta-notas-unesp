"""Telas de leitura: início, consulta da turma e relatório do aluno.

Nada aqui altera o CTA: só usa a consulta (N0TAS), uma de cada vez. O que foi
lido fica em `estado.consultas` (só em memória) para as telas abrirem na hora;
o envio não usa essa leitura guardada.
"""
import datetime

from . import busca, envio, ficha, importacao
from .base_html import (PASSOS_CONSULTA, cartao, e, formulario, nome_periodo, passos,
                        turmas_por_ano)
from .cliente import ErroCTA, periodos_da_disciplina


def _aviso(erro):
    return ("<p class='erro'>%s</p>" % e(erro)) if erro else ""


def _turma(disciplina):
    return "%s — %s %s · %s" % (
        disciplina.get("nome"), disciplina.get("serieF"), disciplina.get("turmaF"),
        disciplina.get("ano"))


def _numero(valor):
    return importacao.formatar(valor) if valor not in (None, "") else "—"


def _data(valor):
    if envio.data_valida(valor):
        return "/".join(reversed(valor.split("-")))
    return _numero(valor)


def tela_inicio(token, erro=""):
    """Primeira tela depois do login: escolher o que fazer."""
    def caminho(titulo, texto, etapas, acao, rotulo, classe):
        return cartao(
            "<h3>%s</h3><p class='suave'>%s</p><ol class='roteiro'>%s</ol>%s" % (
                titulo, texto, "".join("<li>%s</li>" % e(i) for i in etapas),
                formulario(token, acao, rotulo, classe=classe)),
            "caminho")

    return (
        _aviso(erro) + "<h2>O que você quer fazer?</h2><div class='caminhos'>"
        + caminho(
            "Enviar notas e faltas",
            "Tenha à mão a planilha da turma, em .xlsx.",
            ("Escolher turma, período e planilha", "Conferir as colunas",
             "Ver o que vai mudar", "Confirmar e gravar"),
            "/enviar-notas", "Começar o envio →", "principal")
        + caminho(
            "Consultar turma e alunos",
            "Veja e, se precisar, altere na mão. Nada é gravado sem confirmação.",
            ("Escolher turma e período", "Ver notas, faltas e fichas",
             "Clicar no nome para ver tudo do aluno", "Marcar alunos e alterar, se precisar"),
            "/consultar-turmas", "Consultar →", "linha")
        + "</div>")


def _linhas_de_turmas(token, turmas):
    """Uma linha por turma; cada botão já abre a turma no período."""
    grupos = {}
    for indice, d in turmas:
        botoes = "".join(
            "<button name='bimestre' value='%d'>%s</button>"
            % (p, "Exame" if p == 5 else "%dº bim." % p)
            for p in periodos_da_disciplina(d))
        grupos.setdefault(d.get("nome"), []).append(
            "<form class='turma-linha' method='post' action='/consultar' data-busca='%s'>"
            "<input type='hidden' name='token' value='%s'>"
            "<input type='hidden' name='disciplina' value='%d'>"
            "<input type='hidden' name='atualizar' value='1'>"
            "<span>%s %s</span>%s</form>"
            % (e("%s %s %s %s" % (d.get("nome"), d.get("serieF"), d.get("turmaF"),
                                  d.get("ano"))),
               e(token), indice, e(d.get("serieF")), e(d.get("turmaF")), botoes))
    return "".join("<div data-grupo><h4>%s</h4>%s</div>" % (e(nome), "".join(linhas))
                   for nome, linhas in grupos.items())


def tela_escolha(token, disciplinas, erro=""):
    """Turma e período para consultar, em um clique."""
    corpo = passos(2, PASSOS_CONSULTA) + _aviso(erro)
    corpo += "<p>%s</p>" % formulario(token, "/inicio", "← Início")
    blocos = []
    for posicao, (ano, turmas) in enumerate(turmas_por_ano(disciplinas)):
        linhas = _linhas_de_turmas(token, turmas)
        titulo = "%s · %d turma%s" % (e(ano), len(turmas), "" if len(turmas) == 1 else "s")
        # só o ano mais recente vem aberto
        blocos.append("<details data-grupo%s><summary>%s</summary>%s</details>"
                      % (" open" if posicao == 0 else "", titulo, linhas))
    corpo += cartao(
        "<h3>Qual turma?</h3>%s<p class='suave'>Digite para filtrar e clique no período "
        "da turma.</p><div id='turmas'>%s<p class='suave' data-vazio hidden>Nenhuma turma "
        "encontrada.</p></div>"
        % (busca.campo("turmas", "Buscar turma", "Digite parte do nome da turma…"),
           "".join(blocos)))
    suporte = (
        "<details><summary>Ferramentas de suporte</summary><p class='suave'>Consulta todas "
        "as disciplinas e períodos, um por vez, e mostra só os nomes e tipos dos campos. "
        "Use apenas se pedirem para investigar um problema.</p>%s</details>"
        % formulario(token, "/inventario", "Gerar inventário"))
    return corpo + cartao(suporte)


def _indicador(rotulo, valor):
    return "<div><span>%s</span><b>%s</b></div>" % (e(rotulo), e(valor))


def esquecer(estado, indice):
    """Descarta a leitura guardada de uma turma, para buscar de novo."""
    for chave in [c for c in estado.consultas if c[0] == indice]:
        del estado.consultas[chave]


def _ler(estado, indice, disciplina, periodo):
    """Leitura guardada do período ou consulta nova. Falhas também ficam guardadas."""
    item = estado.consultas.get((indice, periodo))
    if item is not None:
        return item
    item = {"dados": None, "erro": "", "alerta": "", "hora": datetime.datetime.now()}
    try:
        item["dados"] = estado.cliente.consultar(disciplina, periodo)
        envio.conferir_turma(item["dados"], disciplina, periodo)
    except ErroCTA as erro:
        item["erro"] = str(erro)
    except envio.ErroEnvio as erro:
        item["alerta"] = str(erro)
    estado.consultas[(indice, periodo)] = item
    return item


def _ler_turma(estado, indice, disciplina, bimestre):
    """Como _ler, mas insiste se antes falhou; levanta ErroCTA se não houver dados."""
    anterior = estado.consultas.get((indice, bimestre))
    if anterior is not None and anterior["dados"] is None:
        del estado.consultas[(indice, bimestre)]
    item = _ler(estado, indice, disciplina, bimestre)
    if item["dados"] is None:
        raise ErroCTA(item["erro"])
    return item


def _atualizar(token, acao, extras, hora):
    return (
        "<p class='suave'>Consultado às %s. %s</p>" % (
            hora.strftime("%H:%M"),
            formulario(token, acao, "Atualizar dados", dict(extras, atualizar=1),
                       classe="linha sem-impressao")))


def tela_turma(estado, indice, disciplina, bimestre):
    token = estado.token
    item = _ler_turma(estado, indice, disciplina, bimestre)
    dados = item["dados"]
    alunos = dados["alunos"]
    periodos = []
    for p in periodos_da_disciplina(disciplina):
        if p == bimestre:
            periodos.append("<b class='escolhido' aria-current='page'>%s</b>"
                            % e(nome_periodo(p)))
        else:
            periodos.append(formulario(token, "/consultar", nome_periodo(p),
                                       {"disciplina": indice, "bimestre": p}))

    corpo = passos(3, PASSOS_CONSULTA)
    corpo += "<p>%s</p>" % formulario(token, "/consultar-turmas", "← Trocar turma")
    corpo += "<h2>%s — %s</h2>" % (e(_turma(disciplina)), e(nome_periodo(bimestre)))
    corpo += "<div class='periodos'>%s</div>" % " ".join(periodos)
    if item["alerta"]:
        corpo += ("<p class='erro'><b>Atenção:</b> %s Não use estes dados sem conferir no "
                  "site.</p>" % e(item["alerta"]))

    com_ficha = sum(1 for a in alunos if ficha.marcados(a.get("ficha")))
    corpo += "<div class='indicadores'>%s</div>" % "".join((
        _indicador("Alunos", len(alunos)),
        _indicador("Aulas previstas", _numero(dados.get("previstas"))),
        _indicador("Aulas dadas", _numero(dados.get("dadas"))),
        _indicador("Encerrado em", _data(dados.get("encerrado"))),
        _indicador("Com item na ficha", com_ficha),
    ))

    editavel = not item["alerta"]

    def caixa(a):
        if not editavel:
            return ""
        return ("<td class='sem-impressao'><input type='checkbox' form='editar' "
                "name='sel_%s' value='1' aria-label='Marcar %s'></td>"
                % (e(a.get("id")), e(a.get("nome"))))

    linhas = "".join(
        "<tr data-busca='%s'>%s<td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            e(a.get("nome")), caixa(a), e(a.get("ordem")),
            formulario(token, "/aluno", str(a.get("nome") or "(sem nome)"), {
                "disciplina": indice, "bimestre": bimestre, "aluno": a.get("id")},
                classe="aluno"),
            e(_numero(a.get("nota"))), e(_numero(a.get("faltas"))),
            ficha.etiquetas(a.get("ficha")))
        for a in alunos
    )
    corpo += cartao(
        "<p class='sem-impressao'>Clique no nome para ver todos os bimestres do aluno.</p>"
        "%s<div id='alunos'><div class='rolagem'><table><tr>%s<th>Nº</th><th>Aluno</th><th>Nota</th><th>Faltas"
        "</th><th>Ficha individual</th></tr>%s</table></div>"
        "<p class='suave' data-vazio hidden>Nenhum aluno encontrado.</p></div>"
        "<p class='suave'>Nota 0 pode ser nota ainda não lançada (o site mostra em branco)."
        "</p>" % (busca.campo("alunos", "Buscar aluno", "Buscar aluno pelo nome…"),
                  "<th class='sem-impressao'></th>" if editavel else "", linhas))
    if editavel:
        corpo += cartao(
            "<h3>Alterar notas, faltas e ficha na mão</h3><p class='suave'>Marque os alunos na "
            "tabela, ou abra a turma toda. Nada é gravado nesta etapa.</p>"
            "<form id='editar' method='post' action='/alterar'>"
            "<input type='hidden' name='token' value='%s'>"
            "<input type='hidden' name='disciplina' value='%d'>"
            "<input type='hidden' name='bimestre' value='%d'>"
            "<button class='principal'>Alterar marcados →</button> "
            "<button name='todos' value='1'>Alterar a turma toda</button></form>"
            % (e(token), indice, bimestre), "sem-impressao")
    corpo += _atualizar(token, "/consultar", {"disciplina": indice, "bimestre": bimestre},
                        item["hora"])
    return corpo


def _soma(linhas, chave, origem):
    """Soma nos períodos regulares com o aluno; None se não der para somar."""
    valores = [linha[origem].get(chave) for linha in linhas]
    if not valores or not all(isinstance(v, int) for v in valores):
        return None
    return sum(valores)


def tela_relatorio(estado, indice, disciplina, bimestre, identificador):
    """Todos os períodos de um aluno nesta disciplina.

    Devolve o texto de erro pronto ou um gerador: cada consulta ao CTA pode
    demorar, então a página aparece logo e cada período entra quando chega.
    """
    token = estado.token
    voltar = formulario(token, "/consultar", "← Voltar à turma",
                        {"disciplina": indice, "bimestre": bimestre})
    alunos = _ler_turma(estado, indice, disciplina, bimestre)["dados"]["alunos"]
    posicao = next((n for n, a in enumerate(alunos) if str(a.get("id")) == identificador), None)
    if posicao is None:
        return (passos(4, PASSOS_CONSULTA) + "<p>%s</p>" % voltar
                + "<p class='erro'><b>Não foi possível montar o relatório:</b> o aluno não "
                  "está na lista deste período.</p>")
    return _relatorio(token, estado, indice, disciplina, bimestre, alunos, posicao, voltar)


def _relatorio(token, estado, indice, disciplina, bimestre, alunos, posicao, voltar):
    aluno = alunos[posicao]
    identificador = str(aluno.get("id"))
    nome = importacao.normalizar(aluno.get("nome") or "")
    extras = {"disciplina": indice, "bimestre": bimestre}

    vizinhos = [
        formulario(token, "/aluno", rotulo, dict(extras, aluno=alunos[n].get("id")))
        for n, rotulo in ((posicao - 1, "‹ Aluno anterior"), (posicao + 1, "Próximo aluno ›"))
        if 0 <= n < len(alunos)
    ]
    yield (
        passos(4, PASSOS_CONSULTA)
        + "<div class='navegacao sem-impressao'>%s<span></span>%s</div>"
        % (voltar, " ".join(vizinhos))
        + "<h2 class='nome'>%s</h2><p class='suave'>%s · nº %s na lista</p>"
        % (e(aluno.get("nome")), e(_turma(disciplina)), e(aluno.get("ordem")))
        + "<section class='cartao'><h3>Por período</h3><div class='rolagem'><table><tr>"
          "<th>Período</th><th>Nota</th><th>Faltas</th><th>Aulas dadas</th>"
          "<th>Ficha individual</th><th class='sem-impressao'></th></tr>"
    )

    encontrados, horas, incompleto = [], [], False
    for p in periodos_da_disciplina(disciplina):
        rotulo = e(nome_periodo(p))
        if (indice, p) not in estado.consultas:
            yield ("<tr id='espera%d'><td colspan='6' class='andamento'>Consultando %s no "
                   "CTA…</td></tr>" % (p, rotulo))
            item = _ler(estado, indice, disciplina, p)
            yield "<style>#espera%d{display:none}</style>" % p
        else:
            item = _ler(estado, indice, disciplina, p)
        horas.append(item["hora"])

        motivo, registro = "", None
        if item["erro"] or item["alerta"]:
            incompleto = True
            motivo = "Não foi possível consultar: %s" % (item["erro"] or item["alerta"])
        else:
            registro = next((a for a in item["dados"]["alunos"]
                             if str(a.get("id")) == identificador), None)
            if registro is None:
                motivo = "Aluno não está na lista deste período."
            elif importacao.normalizar(registro.get("nome") or "") != nome:
                registro = None
                motivo = "O CTA devolveu outro nome para o mesmo registro; dados não exibidos."
        classe = " class='atual'" if p == bimestre else ""
        if registro is None:
            yield ("<tr%s><th>%s</th><td colspan='5' class='suave'>%s</td></tr>"
                   % (classe, rotulo, e(motivo)))
            continue
        encontrados.append({"periodo": p, "dados": item["dados"], "aluno": registro})
        alterar = formulario(token, "/alterar", "Alterar", {
            "disciplina": indice, "bimestre": p, "aluno": identificador})
        yield ("<tr%s><th>%s</th><td>%s</td><td>%s</td><td>%s</td><td>%s</td>"
               "<td class='sem-impressao'>%s</td></tr>") % (
            classe, rotulo, e(_numero(registro.get("nota"))),
            e(_numero(registro.get("faltas"))), e(_numero(item["dados"].get("dadas"))),
            ficha.etiquetas(registro.get("ficha")), alterar)

    fim = ("</table></div><p class='suave'>Nota 0 pode ser nota ainda não lançada.</p>"
           "</section>")
    if incompleto:
        fim += ("<p class='aviso'><b>Relatório incompleto:</b> algum período não pôde ser "
                "consultado. Use “Atualizar dados” para tentar de novo.</p>")
    regulares = [i for i in encontrados if i["periodo"] != 5]
    if regulares:
        fim += "<div class='indicadores'>%s</div>" % "".join((
            _indicador("Bimestres consultados", len(regulares)),
            _indicador("Faltas somadas", _numero(_soma(regulares, "faltas", "aluno"))),
            _indicador("Aulas dadas somadas", _numero(_soma(regulares, "dadas", "dados"))),
        ))
        fim += ("<p class='suave'>As somas não incluem o Exame e não substituem o cálculo "
                "oficial de frequência.</p>")

    quando = []
    for numero, descricao in enumerate(ficha.ITENS):
        periodos = [nome_periodo(i["periodo"]) for i in encontrados
                    if descricao in (ficha.marcados(i["aluno"].get("ficha")) or ())]
        if periodos:
            quando.append("<tr><td>%s</td><td>%s</td></tr>"
                          % (e(descricao), e(", ".join(periodos))))
    resumo = ("<div class='rolagem'><table><tr><th>Item</th><th>Marcado em</th></tr>%s"
              "</table></div>" % "".join(quando)) if quando else (
        "<p>Nenhum item marcado nos períodos consultados.</p>")
    if any(ficha.marcados(i["aluno"].get("ficha")) is None for i in encontrados):
        resumo += ("<p class='aviso'>A ficha de algum período veio em formato não "
                   "reconhecido; confira no site do CTA.</p>")
    fim += cartao("<h3>Resumo da ficha individual</h3>" + resumo)
    if horas:
        fim += _atualizar(token, "/aluno", dict(extras, aluno=identificador), min(horas))
    fim += ("<p class='suave sem-impressao'>Para imprimir ou salvar em PDF, pressione "
            "<b>Ctrl+P</b>. O relatório contém dados pessoais: guarde com cuidado.</p>")
    yield fim
