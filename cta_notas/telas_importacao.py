"""Telas e passos da importação: arquivo -> colunas -> prévia.

A prévia não grava; o envio está em telas_envio.py.
"""
from . import envio, importacao, xlsx
from .base_html import cartao, e, formulario, nome_periodo, passos
from .cliente import ErroCTA, periodos_da_disciplina


def painel_de_envio(token, disciplinas):
    """Formulário de turma, período e arquivo, na tela inicial."""
    if not disciplinas:
        return ""
    turmas = "".join(
        "<label><input type='radio' name='disciplina' value='%d' required%s>"
        "<span><b>%s</b><br><span class='suave'>%s %s · %s</span></span></label>"
        % (i, " checked" if len(disciplinas) == 1 else "", e(d.get("nome")),
           e(d.get("serieF")), e(d.get("turmaF")), e(d.get("ano")))
        for i, d in enumerate(disciplinas)
    )
    periodos = "".join(
        "<label><input type='radio' name='bimestre' value='%d' required>%s</label>"
        % (p, nome_periodo(p)) for p in range(1, 6)
    )
    return cartao(
        "<form method='post' action='/planilha' enctype='multipart/form-data'>"
        "<input type='hidden' name='token' value='%s'>"
        "<fieldset><legend>Qual turma?</legend><div class='opcoes'>%s</div></fieldset>"
        "<fieldset><legend>Qual período?</legend><div class='opcoes'>%s</div></fieldset>"
        "<fieldset><legend>Planilha de notas (.xlsx)</legend>"
        "<input type='file' name='arquivo' accept='.xlsx' required "
        "aria-label='Planilha de notas'>"
        "<p class='suave'>Arraste o arquivo para dentro da área tracejada ou clique para "
        "escolher. No Google Planilhas: Arquivo → Fazer download → Microsoft Excel.</p>"
        "</fieldset><button class='principal'>Abrir planilha →</button></form>"
        % (e(token), turmas, periodos)
    )


def abrir(estado, campos, arquivo):
    """Lê o arquivo enviado. Levanta ErroPlanilha com mensagem segura."""
    try:
        indice, bimestre = int(campos["disciplina"]), int(campos["bimestre"])
        if indice < 0:
            raise IndexError
        disciplina = estado.conta["disciplinas"][indice]
    except (KeyError, ValueError, IndexError):
        raise xlsx.ErroPlanilha("Escolha a disciplina e o período.") from None
    if bimestre not in periodos_da_disciplina(disciplina):
        raise xlsx.ErroPlanilha("Esse período não existe para a disciplina escolhida.")
    if arquivo is None or not arquivo[1]:
        raise xlsx.ErroPlanilha("Selecione o arquivo .xlsx.")
    abas = xlsx.ler(arquivo[1])
    estado.importacao = {
        "arquivo": arquivo[0], "abas": abas, "disciplina": disciplina,
        "bimestre": bimestre, "aba": importacao.sugerir_aba(abas, bimestre),
    }


def _titulo(importado):
    d = importado["disciplina"]
    return (
        "<h2>%s — %s %s — %s</h2><p class='suave'>Arquivo: %s · "
        "<a href='/'>trocar turma ou arquivo</a></p>"
        % (e(d.get("nome")), e(d.get("serieF")), e(d.get("turmaF")),
           e(nome_periodo(importado["bimestre"])), e(importado["arquivo"])))


def _lista(nome, opcoes, escolhida, vazio):
    itens = "<option value=''>%s</option>" % e(vazio) + "".join(
        "<option value='%s'%s>%s</option>"
        % (e(k), " selected" if k == escolhida else "", e(v))
        for k, v in opcoes.items()
    )
    return "<select name='%s'>%s</select>" % (e(nome), itens)


def tela_colunas(token, estado, erro=""):
    importado = estado.importacao
    abas = {i: a.nome + (" (oculta)" if a.oculta else "")
            for i, a in enumerate(importado["abas"])}
    corpo = passos(3) + _titulo(importado)
    if erro:
        corpo += "<p class='erro'>%s</p>" % e(erro)
    corpo += cartao("<h3>Aba da planilha</h3>" + formulario(
        token, "/aba", "Trocar para esta aba",
        conteudo="%s " % _lista("aba", abas, importado["aba"], "Escolha..."),
    ))
    if importado["aba"] is None:
        return corpo
    opcoes, sugestoes = importacao.colunas_da_aba(importado["abas"][importado["aba"]])
    if not opcoes:
        return corpo + ("<p class='erro'>Não encontrei uma coluna “Aluno” ou “Nome” nesta "
                        "aba. Escolha outra aba.</p>")
    campos = "<div class='campos'>%s</div>" % "".join(
        "<label>%s %s</label>"
        % (rotulo, _lista(campo, opcoes, sugestoes[campo], vazio))
        for campo, rotulo, vazio in (
            ("nome", "Nome do aluno", "Escolha..."),
            ("nota", "Nota (média final)", "Não importar"),
            ("faltas", "Faltas (total)", "Não importar"),
        )
    )
    return corpo + cartao(
        "<h3>Confira as colunas</h3><p class='suave'>Já preenchemos pelo cabeçalho da "
        "planilha. Ajuste se necessário. Nada é enviado neste passo.</p>"
        + formulario(token, "/previa", "Comparar com o CTA →", conteudo=campos,
                     classe="principal"))


def escolher_aba(estado, campos):
    try:
        indice = int(campos["aba"])
        if not 0 <= indice < len(estado.importacao["abas"]):
            raise ValueError
    except (KeyError, ValueError):
        indice = None
    estado.importacao["aba"] = indice


def _coluna(campos, nome):
    try:
        return int(campos.get(nome) or "")
    except ValueError:
        return None


def _celula_comparada(valor, problema, atual, original):
    """Célula 'como está no CTA → como vai ficar'."""
    situacao = importacao.comparar(valor, problema, atual)
    antes = e(importacao.formatar(atual))
    if situacao == "problema":
        return situacao, "<td class='erro'>%s<br><small>%s</small></td>" % (antes, e(problema))
    if situacao == "mantem":
        return situacao, ("<td>%s<br><small class='suave'>sem valor na planilha</small></td>"
                          % antes)
    arredondada = ""
    if original is not None and original != valor:
        arredondada = " <small>(arredondada de %s)</small>" % e(importacao.formatar(original))
    if situacao == "igual":
        return situacao, "<td>%s%s</td>" % (antes, arredondada)
    return situacao, "<td class='muda'><span class='antes'>%s</span> → <b>%s</b>%s</td>" % (
        antes, e(importacao.formatar(valor)), arredondada)


def analisar(estado, campos):
    """Lê as colunas, consulta o CTA e associa. Devolve (análise, erro)."""
    importado = estado.importacao
    if importado["aba"] is None:
        return None, "Escolha a aba."
    aba = importado["abas"][importado["aba"]]
    opcoes, _ = importacao.colunas_da_aba(aba)
    col = {c: _coluna(campos, c) for c in ("nome", "nota", "faltas")}
    escolhidas = [v for v in col.values() if v is not None]
    if (col["nome"] not in opcoes or any(v not in opcoes for v in escolhidas)
            or len(set(escolhidas)) != len(escolhidas)
            or (col["nota"] is None and col["faltas"] is None)):
        return None, "Escolha a coluna do nome e ao menos nota ou faltas, sem repetir colunas."
    alunos = importacao.ler_alunos(aba, col["nome"], col["nota"], col["faltas"])
    if not alunos:
        return None, "Nenhum aluno encontrado nessa coluna de nome."
    try:
        dados = estado.cliente.consultar(importado["disciplina"], importado["bimestre"])
    except ErroCTA as erro:
        return None, str(erro)
    do_cta = dados["alunos"]
    manuais = {}
    for chave, valor in campos.items():
        if chave.startswith("par_") and valor and chave[4:].isdigit():
            manuais[int(chave[4:])] = valor
    pares, sem_par, avisos = importacao.corresponder(alunos, do_cta, manuais)
    limite = envio.limite_de_faltas(dados)
    for aluno in alunos:
        if aluno["faltas"] is not None and aluno["faltas"] > limite:
            aluno["problema_faltas"] = "%d faltas passam do limite de %d" % (
                aluno["faltas"], limite)
    alertas = importacao.conferir_cabecalho(
        importacao.cabecalho_da_planilha(aba), importado["disciplina"],
        importado["bimestre"], dados)
    return {"aba": aba, "col": col, "alunos": alunos, "dados": dados, "pares": pares,
            "sem_par": sem_par, "avisos": avisos, "alertas": alertas}, None


def tela_previa(token, estado, campos):
    analise, erro = analisar(estado, campos)
    if erro:
        return tela_colunas(token, estado, erro)
    return desenhar_previa(token, estado, campos, analise)


def desenhar_previa(token, estado, campos, analise, erro=""):
    importado = estado.importacao
    aba, col, alunos, dados, pares, sem_par, avisos, alertas = (
        analise[c] for c in ("aba", "col", "alunos", "dados", "pares", "sem_par",
                             "avisos", "alertas"))
    do_cta = dados["alunos"]
    livres = {
        str(a.get("id")): "%s (nº %s no CTA)" % (a.get("nome"), a.get("ordem"))
        for i, a in enumerate(do_cta)
        if i in sem_par or any(p == (i, "manual") for p in pares.values())
    }

    totais = {"muda": 0, "igual": 0, "mantem": 0, "problema": 0}
    destaque, demais, pendentes = [], [], []
    com_mudanca, tem_manual = 0, False
    for aluno in alunos:
        par = pares.get(aluno["linha"])
        notas = []
        if aluno["aviso"]:
            notas.append("Planilha: " + aluno["aviso"])
        if par is None or par[1] == "manual":
            tem_manual = True
            escolhido = str(do_cta[par[0]].get("id")) if par else None
            seletor = _lista("par_%d" % aluno["linha"], livres, escolhido, "Sem associação")
        if par is None:
            pendentes.append(
                "<tr><td>%d</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
                % (aluno["linha"], e(aluno["nome"]),
                   e(aluno["problema_nota"] or importacao.formatar(aluno["nota"])),
                   e(aluno["problema_faltas"] or importacao.formatar(aluno["faltas"])),
                   seletor))
            continue
        atual = do_cta[par[0]]
        celulas, muda, problema = "", False, False
        for campo in ("nota", "faltas"):
            if col[campo] is None:
                celulas += "<td>%s<br><small class='suave'>não importar</small></td>" % e(
                    importacao.formatar(atual.get(campo)))
                continue
            situacao, html_celula = _celula_comparada(
                aluno[campo], aluno["problema_" + campo], atual.get(campo),
                aluno["nota_original"] if campo == "nota" else None)
            muda = muda or situacao == "muda"
            problema = problema or situacao == "problema"
            totais[situacao] += 1
            celulas += html_celula
        dadas = dados.get("dadas")
        if isinstance(dadas, int) and aluno["faltas"] is not None and aluno["faltas"] > dadas:
            notas.append("Faltas acima das %d aulas dadas." % dadas)
        nome = e(atual.get("nome"))
        if par[1] == "manual":
            nome += "<br><small>planilha: %s</small><br>%s" % (e(aluno["nome"]), seletor)
        escolha = ""
        if muda:
            com_mudanca += 1
            marcado = " checked" if campos.get("so_%d" % aluno["linha"]) else ""
            escolha = ("<input type='checkbox' name='so_%d' value='sim' aria-label="
                       "'Enviar %s'%s>" % (aluno["linha"], e(atual.get("nome")), marcado))
        linha = "<tr><td>%s</td>%s<td>%s</td><td>%s</td></tr>" % (
            nome, celulas, "<br>".join(e(n) for n in notas), escolha)
        # o que muda ou pede atenção fica à vista; o resto, recolhido
        (destaque if muda or problema or notas or par[1] == "manual" else demais).append(linha)

    def tabela(linhas):
        return ("<div class='rolagem'><table><tr><th>Aluno</th><th>Nota</th><th>Faltas</th>"
                "<th>Observação</th><th>Enviar</th></tr>%s</table></div>"
                % "".join(linhas))

    corpo = passos(4) + _titulo(importado)
    if erro:
        corpo += "<p class='erro'>%s</p>" % e(erro)
    if alertas or avisos:
        corpo += "<div class='erro'><b>Confira antes de prosseguir:</b><ul>%s</ul></div>" % (
            "".join("<li>%s</li>" % e(a) for a in alertas + avisos))
    if com_mudanca:
        classe, titulo = "aviso", "%d aluno(s) com alteração para enviar" % com_mudanca
    elif totais["problema"] or pendentes:
        classe, titulo = "aviso", "Nada para enviar por enquanto: veja os pontos abaixo"
    else:
        classe, titulo = "ok", "Tudo já está igual no CTA. Não há nada para enviar."
    corpo += (
        "<div class='%s'><h3>%s</h3><b>Prévia: nada foi enviado ao CTA.</b><br>"
        "%d aluno(s) associado(s), %d linha(s) da planilha sem associação, %d aluno(s) do "
        "CTA sem linha.<br>Campos: %d mudariam, %d iguais, %d sem valor, %d com problema."
        "<br><span class='suave'>Aba: %s.%s</span></div>"
        % (classe, titulo, len(pares), len(pendentes), len(sem_par), totais["muda"],
           totais["igual"], totais["mantem"], totais["problema"], e(aba.nome),
           "" if alertas or avisos else
           " Disciplina, turma, ano e período da planilha conferem com o CTA.")
    )

    ocultos = {c: "" if v is None else v for c, v in col.items()}
    ocultos["token"] = token
    conteudo = "".join("<input type='hidden' name='%s' value='%s'>" % (e(k), e(v))
                       for k, v in ocultos.items())
    # o primeiro botão é o do Enter: só atualiza a prévia
    atualizar = "<button>Atualizar prévia</button>"
    conteudo += "<p>%s <span class='suave'>%s</span></p>" % (
        atualizar, "Use depois de associar um aluno." if tem_manual
        else "Relê o CTA.")
    if pendentes:
        conteudo += cartao(
            "<h3>Linhas sem associação</h3><div class='rolagem'><table><tr><th>Linha</th>"
            "<th>Nome na planilha</th><th>Nota</th><th>Faltas</th><th>É o aluno do CTA</th>"
            "</tr>%s</table></div>" % "".join(pendentes))
    if destaque:
        conteudo += cartao("<h3>Alterações e pontos de atenção</h3>" + tabela(destaque))
    if demais:
        conteudo += cartao("<details><summary>Alunos sem alteração (%d)</summary>%s</details>"
                           % (len(demais), tabela(demais)))
    if sem_par:
        conteudo += cartao("<h3>No CTA, mas sem linha na planilha</h3><ul>%s</ul>" % "".join(
            "<li>%s</li>" % e(do_cta[i].get("nome")) for i in sem_par))
    if com_mudanca:
        envio_html = (
            "<h3>Enviar ao CTA</h3><p class='suave'>Os botões abaixo ainda não gravam: "
            "abrem a tela de confirmação.</p><p><button class='principal' "
            "formaction='/preparar' name='alvo' value='marcados'>Preparar envio dos "
            "marcados</button> ")
        if (str(importado["disciplina"].get("id")), importado["bimestre"]) in estado.liberadas:
            envio_html += ("<button formaction='/preparar' name='alvo' value='todos'>"
                           "Preparar envio da turma</button></p>")
        else:
            envio_html += (
                "</p><p class='suave'>No primeiro envio desta turma e período, marque um "
                "aluno só na coluna “Enviar”. Depois de confirmado, você pode marcar vários "
                "ou enviar a turma.</p>")
        conteudo += cartao(envio_html)
    corpo += "<form method='post' action='/previa'>%s</form>" % conteudo
    return corpo + "<p>%s</p>" % formulario(token, "/colunas", "← Trocar aba ou colunas")
