"""Alterar notas, faltas e ficha na mão: digitar -> conferir -> confirmar.

Não grava nada: monta as mudanças e usa a mesma confirmação, gravação única e
releitura do envio por planilha (telas_envio).
"""
import collections

from . import busca, envio, ficha, importacao, telas_envio
from .base_html import cartao, e, formulario, nome_periodo, passos
from .cliente import ErroCTA

ETAPAS = ("Entrar", "Turma", "Alunos", "Alterar", "Conferir", "Gravar")
CAMPOS = (("nota", "Nota"), ("faltas", "Faltas"))

_Celula = collections.namedtuple("_Celula", "valor erro")
_PREFIXOS = ("sel_", "nota_", "faltas_", "orig_", "f_", "add_", "alvo_")


def _caixas(nome, marcadas, quem):
    """As 13 caixas da ficha; nome(posição) dá o nome do campo."""
    return "<div class='itens'>%s</div>" % "".join(
        "<label><input type='checkbox' name='%s' value='1'%s aria-label='%s: %s'>"
        "<span>%s</span></label>" % (
            e(nome(i + 1)), " checked" if i in marcadas else "", e(item), e(quem), e(item))
        for i, item in enumerate(ficha.ITENS))


def _marcadas(campos, chave):
    return {i for i in range(len(ficha.ITENS)) if campos.get("f_%d_%s" % (i + 1, chave))}


def _celula_da_ficha(aluno, chave, campos, aberta):
    atual = aluno.get("ficha")
    if ficha.marcados(atual) is None:
        return ficha.etiquetas(atual)
    original = campos.get("orig_ficha_%s" % chave)
    if original is None:
        original = atual
        marcadas = {i for i, marca in enumerate(atual) if marca == "1"}
    else:
        marcadas = _marcadas(campos, chave)
    return (
        "<input type='hidden' name='orig_ficha_%s' value='%s'>%s"
        "<details%s><summary>Marcar ou desmarcar itens</summary>%s</details>" % (
            e(chave), e(original), ficha.etiquetas(atual), " open" if aberta else "",
            _caixas(lambda p: "f_%d_%s" % (p, chave), marcadas, aluno.get("nome"))))


def _voltar_a_turma(token, indice, bimestre, rotulo="← Voltar à turma"):
    return formulario(token, "/consultar", rotulo,
                      {"disciplina": indice, "bimestre": bimestre})


def _escolhidos(alunos, campos):
    if campos.get("todos"):
        return alunos
    return [a for a in alunos
            if campos.get("sel_%s" % a.get("id")) or campos.get("aluno") == str(a.get("id"))]


def _falha(token, indice, bimestre, mensagem):
    return (passos(4, ETAPAS) + "<p class='erro'>%s</p><p>%s</p>"
            % (e(mensagem), _voltar_a_turma(token, indice, bimestre)))


def _ler(estado, disciplina, bimestre):
    dados = estado.cliente.consultar(disciplina, bimestre)
    envio.conferir_turma(dados, disciplina, bimestre)
    return dados


def editar(estado, indice, disciplina, bimestre, campos):
    """Tela de digitação, com os valores atuais já preenchidos."""
    try:
        dados = _ler(estado, disciplina, bimestre)
    except (ErroCTA, envio.ErroEnvio) as erro:
        return _falha(estado.token, indice, bimestre, "%s Nada foi alterado." % erro)
    alunos = _escolhidos(dados["alunos"], campos)
    if not alunos:
        return _falha(estado.token, indice, bimestre,
                      "Marque ao menos um aluno na tabela da turma.")
    return _desenhar(estado.token, indice, disciplina, bimestre, dados, alunos, campos)


def _desenhar(token, indice, disciplina, bimestre, dados, alunos, campos, erros=()):
    linhas, ocultos = [], ""
    varios = len(alunos) > 1
    # de volta de um erro ou da confirmação, vale o que o professor deixou marcado;
    # na primeira vez, vêm marcados os que ele já tinha escolhido na turma
    voltando = any(c.startswith("orig_") for c in campos)
    for aluno in alunos:
        chave = str(aluno.get("id"))
        ocultos += "<input type='hidden' name='sel_%s' value='1'>" % e(chave)
        celulas = ""
        for campo, rotulo in CAMPOS:
            atual = importacao.formatar(aluno.get(campo))
            # voltando de um erro ou da confirmação, mantém o que foi digitado
            original = campos.get("orig_%s_%s" % (campo, chave), atual)
            digitado = campos.get("%s_%s" % (campo, chave), atual)
            ocultos += "<input type='hidden' name='orig_%s_%s' value='%s'>" % (
                campo, e(chave), e(original))
            celulas += (
                "<td><input type='text' inputmode='%s' name='%s_%s' value='%s' "
                "autocomplete='off' aria-label='%s de %s'></td>" % (
                    "decimal" if campo == "nota" else "numeric", campo, e(chave),
                    e(digitado), rotulo, e(aluno.get("nome"))))
        alvo = ""
        if varios:
            marcado = campos.get("alvo_%s" % chave) if voltando else not campos.get("todos")
            alvo = ("<td><input type='checkbox' class='alvo' name='alvo_%s' value='1'%s "
                    "aria-label='Dar item da ficha a %s'></td>"
                    % (e(chave), " checked" if marcado else "", e(aluno.get("nome"))))
        linhas.append("<tr data-busca='%s'>%s<td>%s</td><td>%s</td>%s<td>%s</td></tr>" % (
            e(aluno.get("nome")), alvo, e(aluno.get("ordem")), e(aluno.get("nome")), celulas,
            _celula_da_ficha(aluno, chave, campos, len(alunos) == 1)))
    atribuir, marcar_todos = "", ""
    if varios:
        escolhidos = {i for i in range(len(ficha.ITENS)) if campos.get("add_%d" % (i + 1))}
        atribuir = (
            "<p class='suave sem-marcados'>Para dar o mesmo item da ficha a vários alunos, "
            "marque-os na coluna da esquerda.</p>"
            "<details class='atribuir'%s><summary>Atribuir item da ficha aos alunos "
            "marcados</summary><p class='suave'>Escolha os itens e clique em “Ver o que vai "
            "mudar”. O que cada aluno já tinha continua.</p>%s</details>"
            % (" open" if escolhidos else "",
               _caixas(lambda p: "add_%d" % p, escolhidos, "marcados")))
        marcar_todos = ("<th><input type='checkbox' data-todos "
                        "aria-label='Marcar todos os alunos da lista'></th>")

    corpo = passos(4, ETAPAS)
    corpo += "<p>%s</p>" % _voltar_a_turma(token, indice, bimestre, "← Cancelar")
    corpo += "<h2>Alterar — %s %s %s — %s</h2>" % (
        e(disciplina.get("nome")), e(disciplina.get("serieF")), e(disciplina.get("turmaF")),
        e(nome_periodo(bimestre)))
    if erros:
        corpo += "<div class='erro'><b>Corrija antes de continuar:</b><ul>%s</ul></div>" % (
            "".join("<li>%s</li>" % e(i) for i in erros))
    corpo += cartao(
        "<p>Troque só o que precisa mudar. O que não for mexido fica como está no CTA."
        "</p><form method='post' action='/preparar-manual'>"
        "<input type='hidden' name='token' value='%s'>"
        "<input type='hidden' name='disciplina' value='%d'>"
        "<input type='hidden' name='bimestre' value='%d'>%s"
        "%s<div id='alunos'><div class='rolagem'><table><tr>%s<th>Nº</th><th>Aluno</th><th>Nota (0 a 10)</th>"
        "<th>Faltas</th><th>Ficha individual</th></tr>%s</table></div>"
        "<p class='suave' data-vazio hidden>Nenhum aluno encontrado.</p></div>%s"
        "<button class='principal'>Ver o que vai mudar →</button></form>"
        % (e(token), indice, bimestre, ocultos,
           busca.campo("alunos", "Buscar aluno", "Buscar aluno pelo nome…") if varios else "",
           marcar_todos, "".join(linhas), atribuir))
    return corpo


def preparar(estado, indice, disciplina, bimestre, campos):
    """Compara o digitado com o CTA de agora e abre a confirmação."""
    token = estado.token
    try:
        dados = _ler(estado, disciplina, bimestre)
    except (ErroCTA, envio.ErroEnvio) as erro:
        return _falha(token, indice, bimestre, "%s Nada foi enviado." % erro)
    alunos = _escolhidos(dados["alunos"], campos)
    marcados = sum(1 for c in campos if c.startswith("sel_"))
    if not alunos or len(alunos) != marcados:
        return _falha(token, indice, bimestre,
                      "A lista da turma mudou no CTA. Escolha os alunos de novo.")

    limite = envio.limite_de_faltas(dados)
    dadas = dados.get("dadas")
    mudancas, tabela, erros = {}, [], []
    adicionar = [i for i in range(len(ficha.ITENS)) if campos.get("add_%d" % (i + 1))]
    nao_conferida = False
    if adicionar and not any(campos.get("alvo_%s" % a.get("id")) for a in alunos):
        erros.append("Marque na coluna da esquerda os alunos que vão receber o item da ficha.")
    for aluno in alunos:
        chave = str(aluno.get("id"))
        for campo, rotulo in CAMPOS:
            texto = campos.get("%s_%s" % (campo, chave), "").strip()
            if not texto or texto == campos.get("orig_%s_%s" % (campo, chave), ""):
                continue
            valor, problema = importacao.ler_valor(
                _Celula(texto, False), campo == "faltas")
            if campo == "faltas" and problema is None and valor > limite:
                problema = "%d faltas passam do limite de %d" % (valor, limite)
            if problema:
                erros.append("%s — %s: %s" % (aluno.get("nome"), rotulo, problema))
                continue
            observacao = ""
            if campo == "nota":
                digitada, valor = valor, importacao.arredondar_nota(valor)
                if digitada != valor:
                    observacao = "arredondada de %s" % importacao.formatar(digitada)
            elif isinstance(dadas, int) and valor > dadas:
                observacao = "acima das %d aulas dadas" % dadas
            if importacao.comparar(valor, None, aluno.get(campo)) == "muda":
                mudancas.setdefault(chave, {})[campo] = valor
                tabela.append((aluno.get("nome"), rotulo,
                               importacao.formatar(aluno.get(campo)),
                               importacao.formatar(valor), observacao))
        atual = aluno.get("ficha")
        original = campos.get("orig_ficha_%s" % chave)
        novos = adicionar if campos.get("alvo_%s" % chave) else []
        if ficha.marcados(atual) is None:
            if novos or original is not None:
                erros.append("%s — a ficha veio do CTA em formato não reconhecido."
                             % aluno.get("nome"))
            continue
        nova = ficha.aplicar(atual, original, _marcadas(campos, chave), novos)
        if nova != atual:
            trocadas = [i for i in range(len(ficha.ITENS)) if nova[i] != atual[i]]
            nao_conferida = nao_conferida or any(
                i not in ficha.CONFERIDAS for i in trocadas)
            mudancas.setdefault(chave, {})["ficha"] = nova
            tabela.append((
                aluno.get("nome"), "Ficha individual", ficha.texto(atual), ficha.texto(nova),
                "; ".join("%s “%s”" % ("marca" if nova[i] == "1" else "desmarca",
                                       ficha.ITENS[i]) for i in trocadas)))

    def refazer(mensagens):
        return _desenhar(token, indice, disciplina, bimestre, dados, alunos, campos,
                         mensagens)

    if erros:
        return refazer(erros)
    if not mudancas:
        return refazer(["Nenhum valor diferente do que já está no CTA."])

    mantidos = {c: v for c, v in campos.items()
                if c.startswith(_PREFIXOS)}
    mantidos.update(disciplina=indice, bimestre=bimestre)
    try:
        return telas_envio.confirmar(
            token, estado, disciplina, bimestre, dados, mudancas, tabela,
            avisos=([
                "Só a coluna “Não faz tarefas” da ficha foi conferida contra o site do CTA. "
                "Depois de gravar, abra o site e veja se os outros itens caíram na coluna "
                "certa."] if nao_conferida else []),
            cancelar=formulario(token, "/alterar", "← Voltar à digitação", mantidos),
            etapas=ETAPAS, voltar=_voltar_a_turma(token, indice, bimestre))
    except envio.ErroEnvio as erro:
        return refazer(["%s Nada foi enviado." % erro])
