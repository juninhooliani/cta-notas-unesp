"""Regras do envio: montar a gravação, fotografar a turma e comparar.

Nada aqui fala com o CTA. O contrato está em docs/envio-e-verificacao.md.
"""
import datetime
import re

from .importacao import normalizar

CAMPOS_DO_CABECALHO = ("encerrado", "previstas", "dadas")
POSICOES_DA_FICHA = 13


class ErroEnvio(Exception):
    """Motivo, em texto exibível, para não enviar."""


def _inteiro(valor):
    return isinstance(valor, int) and not isinstance(valor, bool) and valor >= 0


def _nota_valida(valor):
    return (isinstance(valor, (int, float)) and not isinstance(valor, bool)
            and 0 <= valor <= 10)


def data_valida(texto):
    if not isinstance(texto, str) or not re.match(r"\d{4}-\d{2}-\d{2}$", texto):
        return False
    try:
        datetime.date(*map(int, texto.split("-")))
    except ValueError:
        return False
    return True


def limite_de_faltas(dados):
    """O site do CTA limita faltas à carga horária (ou 100, se não houver)."""
    ch = dados.get("ch")
    return ch if _inteiro(ch) and ch > 0 else 100


def conferir_turma(dados, disciplina, bimestre):
    """A resposta do CTA é mesmo da turma e do período pedidos?"""
    a, b = normalizar(dados.get("disciplina") or ""), normalizar(disciplina.get("nome") or "")
    if not a or not b or not (a.startswith(b) or b.startswith(a)):
        raise ErroEnvio("O CTA devolveu outra disciplina (ou não informou qual).")
    if str(dados.get("ano")) != str(disciplina.get("ano")):
        raise ErroEnvio("O CTA devolveu outro ano.")
    if str(dados.get("bimestre")) != str(bimestre):
        raise ErroEnvio("O CTA devolveu outro período.")


def foto(dados):
    """Tudo o que a gravação reenvia, para comparar antes e depois."""
    return {
        "cabecalho": {campo: dados.get(campo) for campo in CAMPOS_DO_CABECALHO},
        "alunos": {
            str(a.get("id")): {c: a.get(c) for c in ("nome", "nota", "faltas", "ficha")}
            for a in dados["alunos"]
        },
    }


def esperado(antes, mudancas, encerrado):
    """Como a turma deve ficar depois da gravação."""
    cabecalho = dict(antes["cabecalho"], encerrado=encerrado)
    alunos = {i: dict(a, **mudancas.get(i, {})) for i, a in antes["alunos"].items()}
    return {"cabecalho": cabecalho, "alunos": alunos}


def _igual(a, b):
    if _nota_valida(a) and _nota_valida(b):
        return abs(a - b) < 1e-6
    return a == b


def diferencas(a, b):
    """Lista de (quem, campo, valor em a, valor em b)."""
    achadas = [
        ("Turma", campo, a["cabecalho"].get(campo), b["cabecalho"].get(campo))
        for campo in CAMPOS_DO_CABECALHO
        if not _igual(a["cabecalho"].get(campo), b["cabecalho"].get(campo))
    ]
    for identificador in list(a["alunos"]) + [i for i in b["alunos"] if i not in a["alunos"]]:
        x, y = a["alunos"].get(identificador), b["alunos"].get(identificador)
        if x is None or y is None:
            nome = (x or y).get("nome")
            achadas.append((nome, "presença na lista", x is not None, y is not None))
            continue
        achadas += [
            (x.get("nome"), campo, x.get(campo), y.get(campo))
            for campo in ("nota", "faltas", "ficha") if not _igual(x.get(campo), y.get(campo))
        ]
    return achadas


def _numero(valor):
    """Como o site serializa: 7 e não 7.0; ponto decimal."""
    return str(int(valor)) if valor == int(valor) else repr(float(valor))


def montar(dados, mudancas, encerrado):
    """Parâmetros do S3ND, na ordem do site: a turma inteira.

    mudancas = {id em texto: {"nota": v, "faltas": v, "ficha": "0…1"}}. O que não estiver ali
    é reenviado como o CTA acabou de devolver. Qualquer dado fora do formato
    esperado impede o envio.
    """
    if not data_valida(encerrado):
        raise ErroEnvio("Informe a data de encerramento.")
    for campo in ("previstas", "dadas"):
        if not _inteiro(dados.get(campo)):
            raise ErroEnvio("O CTA devolveu “%s” em formato inesperado." % campo)
    parametros = [("encerrado", encerrado), ("previstas", str(dados["previstas"])),
                  ("dadas", str(dados["dadas"]))]
    vistos = set()
    for aluno in dados["alunos"]:
        identificador = aluno.get("id")
        if not _inteiro(identificador) or str(identificador) in vistos:
            raise ErroEnvio("A lista do CTA veio com identificador ausente ou repetido.")
        chave = str(identificador)
        vistos.add(chave)
        novo = dict(aluno, **mudancas.get(chave, {}))
        ficha = novo.get("ficha")
        if not (_nota_valida(novo.get("nota")) and _inteiro(novo.get("faltas"))
                and isinstance(ficha, str) and len(ficha) == POSICOES_DA_FICHA
                and set(ficha) <= {"0", "1"}):
            raise ErroEnvio("Nota, faltas ou ficha de %s em formato inesperado."
                            % aluno.get("nome"))
        parametros.append(("nota" + chave, _numero(novo["nota"])))
        parametros.append(("falta" + chave, str(novo["faltas"])))
        parametros += [
            ("f%02d%s" % (posicao, chave), "true" if marca == "1" else "false")
            for posicao, marca in enumerate(ficha, 1)
        ]
    if set(mudancas) - vistos:
        raise ErroEnvio("Um aluno a alterar não está mais na lista do CTA.")
    return parametros
