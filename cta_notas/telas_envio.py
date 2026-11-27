"""Telas do envio: preparar -> confirmar -> gravar uma vez -> reler.

O único caminho até a gravação é o botão da tela de confirmação.
"""
import secrets

from . import envio, importacao, telas_importacao
from .base_html import e, formulario, nome_periodo, passos
from .cliente import ErroCTA

ROTULOS = {"nota": "Nota", "faltas": "Faltas", "ficha": "Ficha individual",
           "encerrado": "Encerrado em", "previstas": "Aulas previstas",
           "dadas": "Aulas dadas"}


def chave_da_turma(importado):
    return (str(importado["disciplina"].get("id")), importado["bimestre"])


def _valor(valor):
    return importacao.formatar(valor) if valor not in (None, "") else "(vazio)"


def _tabela(titulos, linhas):
    return "<div class='rolagem'><table><tr>%s</tr>%s</table></div>" % (
        "".join("<th>%s</th>" % e(t) for t in titulos),
        "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % e(c) for c in linha)
                for linha in linhas))


def _voltar_a_previa(token, campos):
    """Volta à prévia mantendo colunas e associações (descarta a confirmação)."""
    mantidos = {k: v for k, v in campos.items()
                if k in ("nome", "nota", "faltas") or k.startswith(("par_", "so_"))}
    return formulario(token, "/previa", "← Cancelar e voltar à prévia", mantidos)


def _lista_de_itens(itens):
    return "<ul>%s</ul>" % "".join("<li>%s</li>" % e(i) for i in itens)


def preparar(token, estado, campos):
    """Calcula as alterações e mostra a confirmação. Só consulta."""
    estado.pendente = None
    analise, erro = telas_importacao.analisar(estado, campos)
    if erro:
        return telas_importacao.tela_colunas(token, estado, erro)

    def voltar(mensagem):
        return telas_importacao.desenhar_previa(token, estado, campos, analise, mensagem)

    importado, dados = estado.importacao, analise["dados"]
    alvo = campos.get("alvo")
    if alvo == "marcados":
        linhas = sorted(l for l in analise["pares"] if campos.get("so_%d" % l))
        if not linhas:
            return voltar("Marque, na coluna “Enviar”, ao menos um aluno.")
        if len(linhas) > 1 and chave_da_turma(importado) not in estado.liberadas:
            return voltar("No primeiro envio desta turma e período, marque um aluno só. "
                          "Depois de confirmado, você pode marcar vários.")
    elif alvo == "todos":
        if chave_da_turma(importado) not in estado.liberadas:
            return voltar("Primeiro envie e confirme um único aluno desta turma e período.")
        linhas = sorted(analise["pares"])
    else:
        return voltar("Escolha o que enviar.")
    try:
        envio.conferir_turma(dados, importado["disciplina"], importado["bimestre"])
    except envio.ErroEnvio as erro_envio:
        return voltar("%s Nada foi enviado." % erro_envio)

    mudancas, tabela, fora = {}, [], []
    por_linha = {a["linha"]: a for a in analise["alunos"]}
    for linha in linhas:
        aluno = por_linha[linha]
        atual = dados["alunos"][analise["pares"][linha][0]]
        for campo in ("nota", "faltas"):
            if analise["col"][campo] is None:
                continue
            problema = aluno["problema_" + campo]
            situacao = importacao.comparar(aluno[campo], problema, atual.get(campo))
            if situacao == "problema":
                fora.append("%s — %s: %s" % (atual.get("nome"), ROTULOS[campo], problema))
            elif situacao == "muda":
                mudancas.setdefault(str(atual.get("id")), {})[campo] = aluno[campo]
                observacao = ""
                if campo == "nota" and aluno["nota_original"] != aluno["nota"]:
                    observacao = "arredondada de %s" % importacao.formatar(
                        aluno["nota_original"])
                if aluno["aviso"]:
                    observacao = (observacao + " Planilha: " + aluno["aviso"]).strip()
                tabela.append((atual.get("nome"), ROTULOS[campo], _valor(atual.get(campo)),
                               _valor(aluno[campo]), observacao))
    if not mudancas:
        return voltar("Não há nada a alterar nessa escolha.%s"
                      % (" Há campos com problema." if fora else ""))

    antes = envio.foto(dados)
    encerrado = antes["cabecalho"]["encerrado"]
    data_atual = envio.data_valida(encerrado)
    try:
        # ensaio da montagem: se a turma não puder ser reenviada, avisa já
        envio.montar(dados, mudancas, encerrado if data_atual else "2000-01-01")
    except envio.ErroEnvio as erro_envio:
        return voltar("%s Nada foi enviado." % erro_envio)

    codigo = secrets.token_urlsafe(16)
    estado.pendente = {
        "codigo": codigo, "disciplina": importado["disciplina"],
        "bimestre": importado["bimestre"], "alvo": alvo, "mudancas": mudancas,
        "antes": antes,
    }

    d = importado["disciplina"]
    corpo = passos(5) + "<h2>Confirmar envio — %s — %s %s — %s</h2>" % (
        e(d.get("nome")), e(d.get("serieF")), e(d.get("turmaF")),
        e(nome_periodo(importado["bimestre"])))
    corpo += "<p><b>Nada foi enviado ainda.</b> %d aluno(s) terão alteração:</p>" % len(mudancas)
    corpo += _tabela(("Aluno", "Campo", "No CTA agora", "Vai ficar", "Observação"), tabela)
    avisos = analise["alertas"] + analise["avisos"]
    if avisos:
        corpo += "<div class='erro'><b>Atenção:</b>%s</div>" % _lista_de_itens(avisos)
    if fora:
        corpo += "<p class='aviso'>Não serão alterados (ficam como no CTA):</p>"
        corpo += _lista_de_itens(fora)
    zeros = sum(1 for i, a in envio.esperado(antes, mudancas, encerrado)["alunos"].items()
                if a.get("nota") == 0)
    corpo += (
        "<p class='aviso'>O CTA só grava a turma inteira: os %d alunos são reenviados, e "
        "os que não aparecem na tabela vão com os valores atuais (nota, faltas e ficha). "
        "%s</p>" % (len(antes["alunos"]),
                    ("%d aluno(s) ficam com nota 0 (o site mostra em branco; a gravação "
                     "exige um valor para todos)." % zeros) if zeros else "")
    )
    conteudo = "<p class='suave'>Aulas previstas: %s. Aulas dadas: %s (mantidas).</p>" % (
        e(antes["cabecalho"]["previstas"]), e(antes["cabecalho"]["dadas"]))
    if data_atual:
        conteudo += "<p>Encerrado em: %s (mantida).</p>" % e(
            "/".join(reversed(encerrado.split("-"))))
    else:
        conteudo += (
            "<label>O CTA não tem data de encerramento para este período e exige uma. "
            "Encerrado em:<input type='date' name='encerrado' required></label>")
    conteudo += (
        "<p><label><input type='checkbox' name='autorizo' value='sim' required "
        "style='display:inline'> Conferi e autorizo gravar no CTA</label></p>")
    corpo += formulario(estado.token, "/gravar", "Gravar no CTA", {"codigo": codigo},
                        conteudo, classe="gravar")
    return corpo + "<p>%s</p>" % _voltar_a_previa(token, campos)


def gravar(token, estado, campos):
    """Reconsulta, aborta se algo mudou, grava uma única vez e relê."""
    codigo = campos.get("codigo")
    if estado.ultimo and codigo == estado.ultimo[0]:
        return estado.ultimo[1]  # clique duplo ou recarga: não reenvia
    pendente = estado.pendente
    if pendente is None or codigo != pendente["codigo"]:
        return ("<p class='erro'>Esta confirmação não vale mais. Nada foi enviado agora. "
                "<a href='/'>Voltar</a></p>")
    if campos.get("autorizo") != "sim":
        estado.pendente = None
        return ("<p class='erro'>Sem a autorização marcada, nada foi enviado. "
                "<a href='/'>Voltar</a></p>")
    estado.pendente = None  # vale para uma única tentativa
    disciplina, bimestre = pendente["disciplina"], pendente["bimestre"]
    antes, mudancas = pendente["antes"], pendente["mudancas"]

    def nada(motivo):
        return ("<p class='erro'><b>Nada foi enviado.</b> %s</p><p>%s</p>"
                % (e(motivo), formulario(token, "/colunas", "Voltar à conferência")))

    try:
        # também deixa esta turma selecionada na sessão do CTA
        dados = estado.cliente.consultar(disciplina, bimestre)
        envio.conferir_turma(dados, disciplina, bimestre)
        if envio.diferencas(antes, envio.foto(dados)):
            return nada("Os valores no CTA mudaram desde a conferência. Refaça a prévia.")
        encerrado = antes["cabecalho"]["encerrado"]
        if not envio.data_valida(encerrado):
            encerrado = campos.get("encerrado")
        parametros = envio.montar(dados, mudancas, encerrado)
    except (ErroCTA, envio.ErroEnvio) as erro:
        return nada(str(erro))

    falha = None
    try:
        estado.cliente.gravar(parametros)
    except ErroCTA as erro:
        falha = str(erro)
    depois = None
    try:
        relido = estado.cliente.consultar(disciplina, bimestre)
        envio.conferir_turma(relido, disciplina, bimestre)
        depois = envio.foto(relido)
    except (ErroCTA, envio.ErroEnvio) as erro:
        erro_releitura = str(erro)

    corpo = passos(5) + "<h2>Resultado do envio — %s — %s</h2>" % (
        e(disciplina.get("nome")), e(nome_periodo(bimestre)))
    alvo = envio.esperado(antes, mudancas, encerrado)
    if depois is None:
        corpo += (
            "<p class='erro'><b>Resultado DESCONHECIDO.</b> O envio foi tentado, mas não "
            "foi possível reler a turma (%s). Não envie de novo antes de conferir no site "
            "do CTA.</p>" % e(erro_releitura))
    else:
        divergencias = envio.diferencas(alvo, depois)
        if not divergencias and falha is None:
            corpo += ("<p class='ok'><b>Gravado e confirmado.</b> A releitura da turma "
                      "inteira confere: o que mudou e o que não devia mudar.</p>")
            chave = (str(disciplina.get("id")), bimestre)
            if chave not in estado.liberadas:
                estado.liberadas.add(chave)
                corpo += ("<p>O envio de vários alunos ou da turma foi liberado para esta "
                          "disciplina e período. Se quiser, confira antes também no site do "
                          "CTA.</p>")
        elif not divergencias:
            corpo += ("<p class='erro'>O CTA não confirmou o envio (%s), mas a releitura "
                      "mostra os valores esperados. Confira no site do CTA.</p>" % e(falha))
        else:
            if not envio.diferencas(antes, depois):
                resumo = "A releitura mostra que NADA mudou no CTA."
            else:
                resumo = "O CTA ficou DIFERENTE do esperado. Confira no site do CTA."
            corpo += "<p class='erro'><b>%s</b> %s</p>" % (e(resumo), e(falha or ""))
            corpo += _tabela(
                ("Quem", "Campo", "Esperado", "Está no CTA"),
                [(q, ROTULOS.get(c, c), _valor(x), _valor(y)) for q, c, x, y in divergencias])
    corpo += "<h3>Valores anteriores ao envio</h3><p>Guarde se precisar desfazer.</p>"
    corpo += _tabela(
        ("Aluno", "Campo", "Antes", "Enviado"),
        [(antes["alunos"][i]["nome"], ROTULOS[c], _valor(antes["alunos"][i][c]), _valor(v))
         for i, alterados in mudancas.items() for c, v in alterados.items()])
    if encerrado != antes["cabecalho"]["encerrado"]:
        corpo += "<p>Encerrado em: antes %s, enviado %s.</p>" % (
            e(_valor(antes["cabecalho"]["encerrado"])), e(encerrado))
    corpo += "<p>%s</p><p><a href='/'>Início</a></p>" % formulario(
        token, "/colunas", "Voltar à conferência")
    estado.ultimo = (codigo, corpo)
    return corpo
