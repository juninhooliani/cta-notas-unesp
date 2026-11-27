"""Regras de importação: colunas, correspondência por nome e comparação.

Nada aqui fala com o CTA nem altera a planilha.
"""
import re
import unicodedata
from decimal import ROUND_HALF_UP, Decimal

from .xlsx import letra_da_coluna

LINHAS_DE_CABECALHO = 15
NOMES_DE_ALUNO = ("aluno", "nome", "nome do aluno")


def normalizar(texto):
    """Sem acentos, sem diferença de maiúsculas e com espaços simples."""
    decomposto = unicodedata.normalize("NFKD", str(texto))
    sem_acentos = "".join(c for c in decomposto if not unicodedata.combining(c))
    return " ".join(sem_acentos.casefold().split())


def _textos(aba, ultima_linha):
    for linha in sorted(aba.linhas):
        if linha > ultima_linha:
            break
        for coluna, celula in sorted(aba.linhas[linha].items()):
            if isinstance(celula.valor, str) and celula.valor.strip():
                yield linha, coluna, celula.valor.strip()


def sugerir_aba(abas, bimestre):
    prefixo = "exame" if bimestre == 5 else "%dobim" % bimestre  # NFKD: º vira o
    for indice, aba in enumerate(abas):
        nome = normalizar(aba.nome).replace(" ", "")
        if nome.startswith(prefixo) and "frequencia" in nome:
            return indice
    return None


def colunas_da_aba(aba):
    """Devolve (opções {coluna: rótulo}, sugestões {campo: coluna ou None})."""
    sugestoes = {"nome": None, "nota": None, "faltas": None}
    linha_nome = None
    for linha, coluna, texto in _textos(aba, LINHAS_DE_CABECALHO):
        if normalizar(texto) in NOMES_DE_ALUNO:
            sugestoes["nome"], linha_nome = coluna, linha
            break
    if linha_nome is None:
        return {}, sugestoes
    rotulos = {}
    for linha, coluna, texto in _textos(aba, linha_nome + 1):
        rotulos[coluna] = texto
    rotulos[sugestoes["nome"]] = "Aluno"
    for campo, esperado in (("nota", "media final"), ("faltas", "faltas")):
        achadas = [c for c, t in rotulos.items() if normalizar(t) == esperado]
        if len(achadas) == 1:  # duas iguais: o professor escolhe
            sugestoes[campo] = achadas[0]
    opcoes = {
        c: "%s — %s" % (letra_da_coluna(c), t[:40]) for c, t in sorted(rotulos.items())
    }
    return opcoes, sugestoes


def cabecalho_da_planilha(aba):
    """Valores abaixo de 'Disciplina:', 'Série:' etc. no topo da aba."""
    rotulos = ("disciplina", "serie", "ano", "bimestre", "previstas", "dadas")
    achados = {}
    for linha, coluna, texto in _textos(aba, LINHAS_DE_CABECALHO):
        chave = normalizar(texto).rstrip(":")
        if chave in rotulos and texto.endswith(":") and chave not in achados:
            celula = aba.linhas.get(linha + 1, {}).get(coluna)
            if celula is not None and celula.valor is not None:
                valor = celula.valor
                if isinstance(valor, float) and valor == int(valor):
                    valor = int(valor)
                achados[chave] = str(valor).strip()
    return achados


def _turma(texto):
    """'3ºI' -> ('3', 'i')."""
    partes = re.match(r"\D*(\d+).*?([a-z])$", normalizar(texto).replace(" ", ""))
    return partes.groups() if partes else None


def conferir_cabecalho(cabecalho, disciplina, bimestre, dados):
    """Lista de alertas quando a planilha parece ser de outra turma ou período."""
    alertas = []

    def ausente(rotulo):
        alertas.append("A planilha não informa %s; confira manualmente." % rotulo)

    nome = cabecalho.get("disciplina")
    if not nome:
        ausente("a disciplina")
    else:
        a, b = normalizar(nome), normalizar(disciplina.get("nome"))
        if not (a.startswith(b) or b.startswith(a)):
            alertas.append("Disciplina da planilha: “%s”; escolhida no CTA: “%s”."
                           % (nome, disciplina.get("nome")))
    serie = cabecalho.get("serie")
    no_cta = "%s %s" % (disciplina.get("serieF"), disciplina.get("turmaF"))
    if not serie:
        ausente("a série")
    elif _turma(serie) is None or _turma(serie) != _turma(no_cta):
        alertas.append("Série/turma da planilha: “%s”; no CTA: “%s”." % (serie, no_cta))
    ano = cabecalho.get("ano")
    if not ano:
        ausente("o ano")
    elif ano != str(disciplina.get("ano")):
        alertas.append("Ano da planilha: %s; no CTA: %s." % (ano, disciplina.get("ano")))
    periodo = cabecalho.get("bimestre")
    if not periodo:
        ausente("o bimestre")
    else:
        digito = re.match(r"\s*(\d)", periodo)
        lido = 5 if normalizar(periodo) == "exame" else int(digito.group(1)) if digito else None
        if lido != bimestre:
            alertas.append("A planilha é do período “%s”, diferente do escolhido." % periodo)
    for chave, rotulo in (("previstas", "Aulas previstas"), ("dadas", "Aulas dadas")):
        if chave in cabecalho and dados.get(chave) is not None:
            if cabecalho[chave] != str(dados[chave]):
                alertas.append("%s: %s na planilha e %s no CTA (não são importadas)."
                               % (rotulo, cabecalho[chave], dados[chave]))
    return alertas


def ler_valor(celula, inteiro):
    """Devolve (número ou None se vazio, problema ou None)."""
    if celula is None:
        return None, None
    if celula.erro:
        return None, "erro de fórmula na planilha (%s)" % celula.valor
    if celula.valor is None:
        return None, "fórmula sem valor calculado; abra e salve a planilha"
    valor = celula.valor
    if isinstance(valor, str):
        texto = valor.strip()
        if not texto:
            return None, None
        if not re.match(r"\d+([.,]\d+)?$", texto):
            return None, "texto no lugar de número: “%s”" % texto[:30]
        valor = float(texto.replace(",", "."))
    if inteiro:
        if valor < 0 or valor != int(valor):
            return None, "faltas devem ser um número inteiro (veio %s)" % formatar(valor)
        return int(valor), None
    if not 0 <= valor <= 10:
        return None, "nota fora da escala 0 a 10 (veio %s)" % formatar(valor)
    return valor, None


def formatar(valor):
    if valor is None:
        return ""
    if isinstance(valor, float):
        texto = ("%.6f" % valor).rstrip("0").rstrip(".")
        return texto.replace(".", ",")
    return str(valor)


def arredondar_nota(valor):
    """Duas casas, metade para cima (decisão do professor: 7,255 vira 7,26).

    O "%.9f" desfaz o ruído binário de médias calculadas (7,2549999999999999).
    """
    if valor is None:
        return None
    return float(Decimal("%.9f" % valor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def ler_alunos(aba, col_nome, col_nota, col_faltas):
    """Linhas de alunos abaixo do cabeçalho 'Aluno'/'Nome'."""
    inicio = next(
        (l for l, c, t in _textos(aba, LINHAS_DE_CABECALHO)
         if c == col_nome and normalizar(t) in NOMES_DE_ALUNO),
        None,
    )
    if inicio is None:
        return []
    cabecalhos = ("media final", "faltas")
    alunos = []
    for numero in sorted(aba.linhas):
        celulas = aba.linhas[numero]
        nome = celulas.get(col_nome)
        if numero <= inicio or nome is None or not isinstance(nome.valor, str):
            continue
        if not nome.valor.strip() or normalizar(nome.valor) in cabecalhos:
            continue
        aviso = next(
            (c.valor.strip() for _, c in sorted(celulas.items())
             if isinstance(c.valor, str) and normalizar(c.valor).startswith("transferid")),
            None,
        )
        aluno = {"linha": numero, "nome": nome.valor.strip(), "aviso": aviso}
        for campo, coluna, inteiro in (("nota", col_nota, False), ("faltas", col_faltas, True)):
            if coluna is None:
                aluno[campo], aluno["problema_" + campo] = None, None
            else:
                aluno[campo], aluno["problema_" + campo] = ler_valor(
                    celulas.get(coluna), inteiro)
        aluno["nota_original"] = aluno["nota"]
        aluno["nota"] = arredondar_nota(aluno["nota"])
        alunos.append(aluno)
    return alunos


def corresponder(da_planilha, do_cta, manuais=None):
    """Associa por nome exato (normalizado) e pelas escolhas do professor.

    Devolve (pares {linha: (índice no CTA, 'nome' ou 'manual')},
    índices do CTA sem par, avisos). Homônimos nunca são associados sozinhos.
    """
    nomes_planilha, nomes_cta = {}, {}
    for aluno in da_planilha:
        nomes_planilha.setdefault(normalizar(aluno["nome"]), []).append(aluno["linha"])
    for indice, aluno in enumerate(do_cta):
        nomes_cta.setdefault(normalizar(aluno.get("nome")), []).append(indice)
    pares, avisos = {}, []
    for nome, linhas in nomes_planilha.items():
        indices = nomes_cta.get(nome, [])
        if len(linhas) == 1 and len(indices) == 1:
            pares[linhas[0]] = (indices[0], "nome")
        elif indices:
            avisos.append("Nome repetido (%s): associe manualmente."
                          % do_cta[indices[0]].get("nome"))
    usados = {i for i, _ in pares.values()}
    por_id = {str(a.get("id")): i for i, a in enumerate(do_cta)}
    linhas_validas = {a["linha"] for a in da_planilha}
    escolhas = {}
    for linha, identificador in (manuais or {}).items():
        indice = por_id.get(identificador)
        if indice is None or indice in usados or linha not in linhas_validas or linha in pares:
            continue
        escolhas.setdefault(indice, []).append(linha)
    for indice, linhas in escolhas.items():
        if len(linhas) > 1:
            avisos.append("O aluno %s foi escolhido para %d linhas; nenhuma foi associada."
                          % (do_cta[indice].get("nome"), len(linhas)))
        else:
            pares[linhas[0]] = (indice, "manual")
    usados = {i for i, _ in pares.values()}
    return pares, [i for i in range(len(do_cta)) if i not in usados], avisos


def comparar(valor, problema, atual):
    """Situação de um campo: 'problema', 'mantem', 'igual' ou 'muda'."""
    if problema:
        return "problema"
    if valor is None:
        return "mantem"
    try:
        igual = abs(float(atual) - float(valor)) < 1e-6
    except (TypeError, ValueError):
        igual = False
    return "igual" if igual else "muda"
