"""Inventário de campos e tipos. Guarda só nomes e tipos, nunca valores."""

ESPERADOS = {
    "Conta (login)": ("status", "nome", "usr", "disciplinas"),
    "Disciplina": (
        "id", "nome", "ano", "ensino", "ensinoF", "serie", "serieF",
        "turma", "turmaF", "periodoLetivo",
    ),
    "Turma (consulta)": (
        "status", "disciplina", "ano", "periodoLetivo", "serie", "turma", "ch",
        "criterioMedia", "bimestre", "encerrado", "previstas", "dadas", "alunos",
    ),
    "Aluno": ("id", "ordem", "nome", "nota", "faltas", "fichaAssunto", "ficha"),
}

_TIPOS = {
    type(None): "nulo", bool: "booleano", int: "inteiro", float: "decimal",
    str: "texto", list: "lista", dict: "objeto",
}


def _tipo(valor):
    if valor == "":
        return "texto vazio"
    return _TIPOS.get(type(valor), type(valor).__name__)


class Inventario:
    def __init__(self):
        self._niveis = {nivel: [] for nivel in ESPERADOS}

    def registrar(self, nivel, objeto):
        self._niveis[nivel].append({campo: _tipo(v) for campo, v in objeto.items()})

    def resumo(self):
        """Lista de (nível, quantidade de objetos, linhas de campo)."""
        saida = []
        for nivel, objetos in self._niveis.items():
            campos = list(ESPERADOS[nivel])
            for objeto in objetos:
                campos += [c for c in objeto if c not in campos]
            linhas = []
            for campo in campos:
                presentes = [o[campo] for o in objetos if campo in o]
                tipos = sorted(set(presentes))
                avisos = []
                if objetos and len(presentes) < len(objetos):
                    avisos.append("ausente em %d" % (len(objetos) - len(presentes)))
                if campo not in ESPERADOS[nivel]:
                    avisos.append("campo novo")
                if len(set(tipos) - {"nulo", "texto vazio"}) > 1:
                    avisos.append("tipos diferentes")
                linhas.append((campo, ", ".join(tipos) or "-", "; ".join(avisos)))
            saida.append((nivel, len(objetos), linhas))
        return saida
