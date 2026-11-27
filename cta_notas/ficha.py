"""Ficha individual: do texto de 13 posições do CTA para frases legíveis.

A ordem é a das colunas da ficha na tela do CTA; a posição 12 foi
conferida contra o site, as demais seguem a mesma ordem (docs/api-cta.md).
"""
from .base_html import e

ITENS = (
    "Falta de atenção",
    "Indisciplinado",
    "Pede sempre para sair da aula",
    "Baixa frequência nas aulas",
    "Não traz material escolar",
    "Desinteresse pelo conteúdo ministrado",
    "Ausência de conceitos básicos anteriores",
    "Falta de hábitos de estudos",
    "Ritmo lento de aprendizagem",
    "Desorganizado",
    "Não é pontual em trabalhos e tarefas",
    "Não faz tarefas",
    "Uso excessivo de aparelhos eletrônicos",
)


def marcados(ficha):
    """Itens marcados; None se o texto não vier no formato esperado."""
    if (not isinstance(ficha, str) or len(ficha) != len(ITENS)
            or not set(ficha) <= {"0", "1"}):
        return None
    return [item for item, marca in zip(ITENS, ficha) if marca == "1"]


def texto(ficha):
    itens = marcados(ficha)
    if itens is None:
        return "não reconhecida (confira no site do CTA)"
    return "; ".join(itens) or "nenhum item marcado"


CONFERIDAS = (11,)  # índices (a partir de 0) comparados com a tela do CTA


def aplicar(atual, antes_da_tela, marcadas, adicionar):
    """Nova ficha: o que o professor mudou na tela, aplicado sobre a atual.

    antes_da_tela é a ficha que a tela mostrava (None se o aluno não tinha
    caixas), marcadas são os índices marcados ao enviar e adicionar são os
    índices a marcar em todos. Posições não tocadas ficam como no CTA.
    """
    nova = list(atual)
    if antes_da_tela is not None and marcados(antes_da_tela) is not None:
        for i, antes in enumerate(antes_da_tela):
            agora = "1" if i in marcadas else "0"
            if agora != antes:
                nova[i] = agora
    for i in adicionar:
        nova[i] = "1"
    return "".join(nova)


def etiquetas(ficha):
    """HTML para as tabelas de consulta."""
    itens = marcados(ficha)
    if itens is None:
        return "<span class='suave'>%s</span>" % e(texto(ficha))
    if not itens:
        return "<span class='suave'>Nenhum item marcado</span>"
    return "<ul class='etiquetas'>%s</ul>" % "".join("<li>%s</li>" % e(i) for i in itens)
