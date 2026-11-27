"""Gera manual/Manual-NotasCTA.pdf. Uso: python manual/gerar.py

As telas do programa são as reais, abertas contra o CTA simulado dos testes, com
nomes inventados. Instalador, Windows e planilha são ilustrações. O endereço do
CTA nunca aparece. Precisa do Microsoft Edge; nada é instalado.
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.parse
import urllib.request

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
sys.path[:0] = [RAIZ, os.path.join(RAIZ, "tests")]

import cta_falso  # noqa: E402
from cta_notas.web import criar_servidor  # noqa: E402
from test_importacao import planilha  # noqa: E402

SAIDA = os.path.join(AQUI, "Manual-NotasCTA.pdf")
DOWNLOAD = ("https://github.com/juninhooliani/cta-notas-unesp/releases/latest/"
            "download/NotasCTA-Setup.exe")
OCULTO = "••••••••••/cta/"
LARGURA = 900

# ---- dados inventados --------------------------------------------------------

cta_falso.DISCIPLINA.update(nome="Disciplina Exemplo")
ALUNOS = [
    dict(cta_falso.ALUNO, nome="Ana Exemplo", nota=7.5, faltas=2,
         ficha="0000000000000"),
    dict(cta_falso.ALUNO, id=202, ordem=2, nome="Bruno Exemplo", nota=0.0, faltas=0,
         ficha="1000000000001"),
    dict(cta_falso.ALUNO, id=303, ordem=3, nome="Carla Exemplo", nota=8.0, faltas=1,
         ficha="0000000000000"),
]
CELULAS = {
    "A3": "Disciplina:", "D3": "Série:", "H3": "Ano:", "L3": "Bimestre:",
    "A4": "Disciplina Exemplo", "D4": "3ºI", "H4": 2026, "L4": "1º",
    "A6": "Nº", "B6": "Aluno", "AX7": "Faltas", "AY7": "Nota 1", "BA7": "Média Final",
    "A8": 1, "B8": "Ana Exemplo", "AX8": ("f", 4), "BA8": 9.255,
    "A9": 2, "B9": "Bruno Exemplo", "AX9": ("f", 2), "BA9": 6.5,
    "A10": 3, "B10": "Carla Exemplo", "AX10": ("f", 1), "BA10": 8,
}
COLUNAS = {"nome": "2", "nota": "53", "faltas": "50"}


# ---- telas reais -------------------------------------------------------------

def telas_do_programa():
    """Percorre o programa contra o CTA simulado e devolve o HTML de cada tela."""
    falso = cta_falso.criar_falso()
    falso.alunos[:] = [dict(a) for a in ALUNOS]
    app = criar_servidor("")
    threading.Thread(target=app.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % app.server_address[1]
    abridor = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def pedir(caminho, campos=None, corpo=None, tipo=None):
        if campos is not None:
            corpo = urllib.parse.urlencode(dict(campos, token=app.estado.token)).encode()
        pedido = urllib.request.Request(
            base + caminho, corpo, {"Content-Type": tipo} if tipo else {})
        return abridor.open(pedido, timeout=10).read().decode("utf-8")

    telas = {"endereco": pedir("/")}
    app.estado.url_cta = "https://%s" % OCULTO
    telas["login"] = pedir("/")
    app.estado.url_cta = falso.url
    telas["inicio"] = pedir("/entrar", {"usuario": cta_falso.USUARIO,
                                        "senha": cta_falso.SENHA})
    telas["planilha"] = pedir("/enviar-notas", {})
    partes = b""
    for nome, valor in (("token", app.estado.token), ("disciplina", "0"), ("bimestre", "1")):
        partes += ('--x\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n'
                   % (nome, valor)).encode()
    partes += (b'--x\r\nContent-Disposition: form-data; name="arquivo"; '
               b'filename="minha-planilha.xlsx"\r\n\r\n'
               + planilha({"1\xbaBim-Frequ\xeancia": CELULAS}) + b"\r\n--x--\r\n")
    telas["colunas"] = pedir("/planilha", corpo=partes,
                             tipo="multipart/form-data; boundary=x")
    telas["previa"] = pedir("/previa", COLUNAS)
    marcados = dict(COLUNAS, alvo="marcados", so_8="sim", so_9="sim")
    telas["confirmar"] = pedir("/preparar", marcados)
    codigo = re.search(r"name='codigo' value='([^']+)'", telas["confirmar"]).group(1)
    telas["resultado"] = pedir("/gravar", {"codigo": codigo, "autorizo": "sim"})
    turma = {"disciplina": 0, "bimestre": 1}
    telas["escolha"] = pedir("/consultar-turmas", {})
    telas["turma"] = pedir("/consultar", dict(turma, atualizar=1))
    telas["relatorio"] = pedir("/aluno", dict(turma, aluno=101))
    marcados = dict(turma, sel_101=1, sel_202=1, sel_303=1)
    telas["alterar"] = pedir("/alterar", dict(turma, todos=1))
    # a lista de itens aparece aberta na foto
    telas["atribuir"] = telas["alterar"].replace(
        "<details class='atribuir'", "<details open class='atribuir'")
    assert telas["atribuir"] != telas["alterar"]
    telas["conferir_mao"] = pedir("/preparar-manual", dict(
        marcados, alvo_101=1, alvo_303=1, add_12=1))
    assert "Gravar no CTA" in telas["conferir_mao"]
    app.shutdown()
    falso.shutdown()
    return telas


# ---- marcações -----------------------------------------------------------------

# Cada marca: (número, seletor CSS ou "texto:rótulo do botão").
MARCADOR = """
<style>
.marca{position:absolute;border:3px solid #e0245e;border-radius:9px;pointer-events:none}
.numero{position:absolute;width:30px;height:30px;border-radius:50%%;background:#e0245e;
color:#fff;font:700 17px/30px Segoe UI,Arial,sans-serif;text-align:center;
box-shadow:0 0 0 2px #fff}
</style>
<script>
for (const [numero, alvo, valor] of %s) {
  let el = alvo.startsWith("texto:")
    ? [...document.querySelectorAll("button,summary,td,span,div,a")]
        .find(x => x.textContent.trim() === alvo.slice(6))
    : document.querySelector(alvo);
  if (!el) { document.body.dataset.falta = alvo; continue; }
  if (valor !== null) { if (el.type === "checkbox" || el.type === "radio") el.checked = !!valor;
                        else el.value = valor; }
  if (!numero) continue;
  if (el.type === "checkbox" && el.parentElement.tagName === "LABEL") el = el.parentElement;
  if (el.type === "radio") el = el.parentElement;
  const r = el.getBoundingClientRect();
  const caixa = document.createElement("div"), n = document.createElement("div");
  caixa.className = "marca"; n.className = "numero"; n.textContent = numero;
  const x = r.left + scrollX - 6, y = r.top + scrollY - 6;
  caixa.style.cssText = `left:${x}px;top:${y}px;width:${r.width + 12}px;height:${r.height + 12}px`;
  n.style.cssText = `left:${Math.max(2, x - 24)}px;top:${Math.max(2, y - 12)}px`;
  document.body.append(caixa, n);
}
document.body.dataset.altura = Math.ceil(
  document.querySelector("[data-fim]")?.getBoundingClientRect().bottom
  || document.documentElement.getBoundingClientRect().height);
</script>
"""


def achar_edge():
    for pasta in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        caminho = os.path.join(pasta or "", "Microsoft", "Edge", "Application", "msedge.exe")
        if os.path.exists(caminho):
            return caminho
    raise SystemExit("Microsoft Edge não encontrado.")


def edge(pasta, *opcoes):
    return subprocess.run(
        [achar_edge(), "--headless", "--disable-gpu", "--no-first-run", "--lang=pt-BR",
         "--user-data-dir=" + os.path.join(pasta, "perfil"), "--hide-scrollbars",
         "--virtual-time-budget=2000"] + list(opcoes),
        capture_output=True, timeout=90, check=True).stdout.decode("utf-8", "replace")


def fotografar(pasta, nome, pagina, marcas, largura=LARGURA):
    """Salva a página com as marcações e tira o retrato na altura do conteúdo."""
    # largura fixa: a medição e o retrato do Edge usam janelas de larguras diferentes
    estilo = "html{width:%dpx}" % largura
    if largura == LARGURA:  # nas telas do programa, folga para os números das marcas
        estilo += "body>:not(.marca):not(.numero){padding-left:44px!important}header button{margin-left:34px}"
    pagina = pagina.replace("</head>", "<style>%s</style></head>" % estilo)
    pagina = pagina.replace("</body>", MARCADOR % json.dumps(
        [list(m) + [None] * (3 - len(m)) for m in marcas]) + "</body>")
    arquivo = os.path.join(pasta, nome + ".html")
    with io.open(arquivo, "w", encoding="utf-8") as saida:
        saida.write(pagina)
    url = "file:///" + urllib.request.pathname2url(arquivo).lstrip("/")
    dom = edge(pasta, "--window-size=%d,900" % largura, "--dump-dom", url)
    faltou = re.search(r'data-falta="([^"]*)"', dom)
    if faltou:
        raise SystemExit("%s: não achei %s" % (nome, faltou.group(1)))
    altura = int(re.search(r'data-altura="(\d+)"', dom).group(1))
    foto = os.path.join(pasta, nome + ".png")
    edge(pasta, "--window-size=%d,%d" % (largura, altura + 4),
         "--force-device-scale-factor=1.5", "--screenshot=" + foto, url)
    return foto


# ---- ilustrações ---------------------------------------------------------------

BASE = """<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'><style>
*{box-sizing:border-box}body{margin:0;padding:26px 30px;font:15px/1.4 Segoe UI,Arial,sans-serif;
color:#1d2433;background:#eef0f4}
.janela{background:#fff;border:1px solid #b9c0cd;border-radius:10px;overflow:hidden;
box-shadow:0 6px 18px #0002;max-width:620px;margin:0 auto}
.titulo{background:#f4f5f8;border-bottom:1px solid #dde1e9;padding:8px 14px;font-size:13px}
.corpo{padding:18px 22px}.botoes{display:flex;gap:10px;justify-content:flex-end;
background:#f4f5f8;padding:12px 18px}
.b{display:inline-block;border:1px solid #a9b1c0;border-radius:5px;background:#fff;
padding:6px 22px}.p{background:#1b5fbd;border-color:#1b5fbd;color:#fff}
.endereco{background:#fff;border:1px solid #c9d1e0;border-radius:18px;padding:7px 16px;
font-size:13px;word-break:break-all}
table{border-collapse:collapse;background:#fff;font-size:13px}
td,th{border:1px solid #cfd5df;padding:5px 12px;text-align:left}th{background:#f1f3f7}
.link{color:#1155cc;text-decoration:underline;font-weight:600}
.balao{display:inline-block;background:#fff;border:1px solid #c3cad6;border-radius:8px;
box-shadow:0 6px 18px #0003;padding:10px 14px;font-size:13px}
.abas{display:flex;gap:2px;margin-top:14px}.abas span{border:1px solid #cfd5df;background:#fff;
padding:5px 14px;font-size:13px}.abas .a{background:#d3e3fd;font-weight:700}
.menu{background:#fff;border:1px solid #c3cad6;border-radius:6px;box-shadow:0 6px 18px #0003;
display:inline-block;vertical-align:top;font-size:14px;min-width:200px;padding:6px 0}
.menu div{padding:6px 18px}.menu .s{background:#e8f0fe}
</style></head><body><div data-fim>%s</div></body></html>"""


def janela(titulo, corpo, botoes=""):
    return ("<div class='janela'><div class='titulo'>%s</div><div class='corpo'>%s</div>%s"
            "</div>" % (titulo, corpo,
                        "<div class='botoes'>%s</div>" % botoes if botoes else ""))


def botao(texto, ident, principal=False):
    return "<span class='b%s' id='%s'>%s</span>" % (" p" if principal else "", ident, texto)


AZUL = "<div style='background:#0067b8;color:#fff;padding:22px 26px;min-height:230px'>%s</div>"
AVISO_AZUL = ("<h2 style='font-weight:400;margin:0 0 14px'>O Windows protegeu o computador</h2>"
              "<p>O Microsoft Defender SmartScreen impediu a inicialização de um aplicativo "
              "não reconhecido. A execução desse aplicativo pode colocar o computador em "
              "risco.</p>")


def grade(aluno_extra=""):
    return (
        "<table><tr><th></th><th>A</th><th>B</th><th>…</th><th>AX</th><th>…</th>"
        "<th>BA</th></tr><tr><th>2</th><td></td><td></td><td></td><td></td><td></td>"
        "<td><span class='link' id='media'>Média Final</span></td></tr>"
        "<tr><th>6</th><td>Nº</td><td>Aluno</td><td></td><td></td><td></td><td></td></tr>"
        "<tr><th>7</th><td></td><td></td><td></td><td>Faltas</td><td></td><td></td></tr>"
        "<tr><th>8</th><td>1</td><td>Ana Exemplo</td><td></td><td>4</td><td></td>"
        "<td>9,26</td></tr></table>")


ILUSTRACOES = {
    "baixar": (
        "<div class='endereco' id='url'>%s</div><br>" % DOWNLOAD
        + janela("Downloads", "<p id='arq'>📄 <b>NotasCTA-Setup.exe</b><br>"
                              "<span style='color:#5b6579'>cerca de 12 MB</span></p>"),
        [(1, "#url"), (2, "#arq")]),
    "aviso1": (
        janela("", AZUL % (AVISO_AZUL + "<p><u id='mais'>Mais informações</u></p>"
                           "<p style='text-align:right;margin-top:40px'>"
                           "<span class='b' style='color:#1d2433'>Não executar</span></p>")),
        [(1, "#mais")]),
    "aviso2": (
        janela("", AZUL % (AVISO_AZUL + "<p>Aplicativo: NotasCTA-Setup.exe<br>"
                           "Fornecedor: Fornecedor desconhecido</p>"
                           "<p style='text-align:right;margin-top:30px'>"
                           "<span class='b' id='mesmo' style='color:#1d2433'>Executar assim "
                           "mesmo</span> &nbsp; <span class='b' style='color:#1d2433'>Não "
                           "executar</span></p>")),
        [(2, "#mesmo")]),
    "tarefas": (
        janela("Instalar - Notas CTA", "<b>Selecionar Tarefas Adicionais</b>"
               "<p>Atalhos adicionais:</p><p><label id='atalho'><input type='checkbox' checked> "
               "Criar um atalho na área de trabalho</label></p>",
               botao("Avançar", "avancar", True) + botao("Cancelar", "x")),
        [(1, "#atalho"), (2, "#avancar")]),
    "instalar": (
        janela("Instalar - Notas CTA", "<b>Pronto para Instalar</b>"
               "<p>O programa está pronto para ser instalado neste computador.</p>",
               botao("Voltar", "v") + botao("Instalar", "inst", True)
               + botao("Cancelar", "x")),
        [(3, "#inst")]),
    "concluir": (
        janela("Instalar - Notas CTA", "<b>Concluindo o assistente de instalação</b>"
               "<p><label id='abrir'><input type='checkbox' checked> Executar Notas CTA"
               "</label></p>", botao("Concluir", "fim", True)),
        [(4, "#abrir"), (5, "#fim")]),
    "abrir": (
        "<div style='display:flex;gap:40px;align-items:center;justify-content:center'>"
        "<div id='atalho' style='text-align:center;width:110px'><div style='font-size:46px'>"
        "🎓</div>Notas CTA</div><div style='width:520px'>"
        + janela("Notas CTA", "<pre style='margin:-18px -22px;padding:16px;background:#0c0c0c;"
                 "color:#ddd;font-size:13px'>Programa disponível em http://127.0.0.1:…/\n"
                 "Deixe esta janela aberta enquanto usa o programa.\n"
                 "Para encerrar, clique em \"Sair\" na página e feche esta janela.</pre>")
        + "</div></div>",
        [(1, "#atalho"), (2, ".janela")]),
    "link_planilha": (
        grade() + "<div style='margin:6px 0 0 300px' class='balao' id='balao'>"
        "<span class='link'>https://%s</span> &nbsp; <span id='copiar' title='Copiar link' "
        "style='border:1px solid #c3cad6;border-radius:5px;padding:2px 8px'>⧉ Copiar link"
        "</span></div><div class='abas'><span>Plano Anual</span>"
        "<span class='a' id='aba'>1ºBim-Frequência</span><span>2ºBim-Frequência</span>"
        "<span>…</span></div>" % OCULTO,
        [(1, "#aba"), (2, "#media"), (3, "#copiar")]),
    "comentario": (
        "<table><tr><th></th><th>A</th><th>B</th><th>C</th></tr><tr><th>1</th>"
        "<td id='a1' style='width:110px;position:relative'>&nbsp;<span style='position:absolute;"
        "top:0;right:0;border-top:12px solid #f4a100;border-left:12px solid transparent'>"
        "</span></td><td style='width:110px'></td><td style='width:110px'></td></tr>"
        "<tr><th>2</th><td></td><td></td><td></td></tr></table>"
        "<div class='balao' id='nota' style='margin:6px 0 0 150px'>Copiar para o SISTEMA DE "
        "NOTAS<br><span class='link'>https://%s</span></div>"
        "<div class='abas'><span class='a' id='aba'>Plano Anual</span>"
        "<span>1ºBim-Frequência</span><span>…</span></div>" % OCULTO,
        [(1, "#aba"), (2, "#a1"), (3, "#nota")]),
    "xlsx": (
        "<div class='menu'><div class='s' id='arquivo'>Arquivo</div></div> "
        "<div class='menu'><div>Novo</div><div>Abrir</div><div class='s' id='baixar'>Fazer "
        "download ▸</div></div> <div class='menu'><div class='s' id='tipo'>Microsoft Excel "
        "(.xlsx)</div><div>PDF (.pdf)</div></div>",
        [(1, "#arquivo"), (2, "#baixar"), (3, "#tipo")]),
}

# ---- marcas nas telas reais ------------------------------------------------------

MARCAS = {
    "endereco": [(1, "input[name=endereco]", "https://" + OCULTO),
                 (2, "texto:Salvar endereço")],
    "login": [(1, ".estreito .suave"), (2, "input[name=usuario]", "seu.usuario"),
              (3, "input[name=senha]", "senha123"), (4, "texto:Entrar")],
    "planilha": [(1, "input[name=disciplina]", True), (2, "input[name=bimestre]", True),
                 (3, "input[type=file]"), (4, "button.principal")],
    "colunas": [(1, "select[name=aba]"), (2, ".campos"), (3, "texto:Comparar com o CTA →")],
    "previa": [(1, "input[name=so_8]", True), (0, "input[name=so_9]", True),
               (2, "texto:Preparar envio dos marcados"), (3, "button[value=todos]")],
    "confirmar": [(1, ".rolagem"), (2, "input[name=autorizo]", True),
                  (3, "texto:Gravar no CTA")],
    "resultado": [(1, "p.ok"), (2, "header button")],
    "inicio": [(1, "form[action='/enviar-notas'] button"),
               (2, "form[action='/consultar-turmas'] button")],
    "escolha": [(1, "input.busca"), (2, ".turma-linha button")],
    "turma": [(1, "input.busca"), (2, "texto:Ana Exemplo"), (0, "input[name=sel_101]", True),
              (3, "input[name=sel_303]", True), (4, "texto:Alterar marcados →"),
              (5, "texto:Alterar a turma toda")],
    "relatorio": [(1, ".navegacao"), (2, "tr.atual button")],
    "alterar": [(1, "input[name=nota_101]"), (2, "tr[data-busca] details summary"),
                (3, "input[name=alvo_101]", True), (0, "input[name=alvo_303]", True),
                (4, "details.atribuir summary")],
    "atribuir": [(0, "input[name=alvo_101]", True), (0, "input[name=alvo_303]", True),
                 (1, "input[name=add_12]", True), (2, "button.principal")],
    "conferir_mao": [(1, ".rolagem"), (2, "input[name=autorizo]", True),
                     (3, "texto:Gravar no CTA")],
}

# ---- o manual ----------------------------------------------------------------

# (título, [(texto em HTML, imagem ou None, "tela" | "ilustração")])
SECOES = [
    ("Instalar", [
        ("<b>Baixe o instalador.</b> Abra o endereço abaixo no navegador (1). O arquivo "
         "<b>NotasCTA-Setup.exe</b> vai para a pasta Downloads; dê um duplo clique nele (2). "
         "<br><a href='%s'>%s</a>" % (DOWNLOAD, DOWNLOAD), "baixar"),
        ("<b>Se aparecer a tela azul do Windows</b>, clique em <b>Mais informações</b> (1). "
         "Ela aparece porque o instalador não tem assinatura digital. Continue apenas se o "
         "arquivo foi baixado do endereço acima.", "aviso1"),
        ("Clique em <b>Executar assim mesmo</b> (2).", "aviso2"),
        ("Deixe marcado o atalho na área de trabalho (1) e clique em <b>Avançar</b> (2).",
         "tarefas"),
        ("Clique em <b>Instalar</b> (3). Não é preciso senha de administrador nem instalar o "
         "Python: ele já vem junto.", "instalar"),
        ("Deixe marcado <b>Executar Notas CTA</b> (4) e clique em <b>Concluir</b> (5).",
         "concluir"),
        ("<b>Nas próximas vezes</b>, abra pelo atalho <b>Notas CTA</b> (1). Aparece uma "
         "janela preta (2) e a página do programa no navegador. <b>Não feche a janela "
         "preta</b> enquanto estiver usando.", "abrir"),
    ]),
    ("Primeiro uso: o endereço do CTA", [
        ("Na primeira vez, o programa pede o endereço do CTA. Cole o endereço (1) e clique "
         "em <b>Salvar endereço</b> (2). Ele fica guardado no computador. Se você costuma "
         "abrir o CTA no navegador, copie da barra de endereços. Se não tiver o endereço à "
         "mão, veja abaixo onde ele está na planilha.", "endereco"),
        ("<b>Onde está na planilha:</b> abra uma aba de frequência, como "
         "<b>1ºBim-Frequência</b> (1). O título <b>Média Final</b> (2), no alto, é um link. "
         "No Google Planilhas, passe o mouse sobre ele e clique no ícone de copiar o link "
         "(3). No Excel, clique com o botão direito sobre o título e escolha <b>Copiar "
         "link</b>. O link termina em <b>/cta/</b>.", "link_planilha"),
        ("<b>Outro lugar:</b> na aba <b>Plano Anual</b> (1), a célula <b>A1</b> (2) tem um "
         "comentário. Passe o mouse e copie o endereço que está nele (3).", "comentario"),
        ("<b>Não use</b> o link do título <b>Aluno</b>: ele abre o carômetro (fotos), não "
         "serve como endereço do programa.", None),
    ]),
    ("Enviar notas e faltas", [
        ("<b>Antes:</b> baixe a planilha como <b>.xlsx</b>. No Google Planilhas: "
         "<b>Arquivo</b> (1) → <b>Fazer download</b> (2) → <b>Microsoft Excel</b> (3).",
         "xlsx"),
        ("<b>Entre.</b> Confira para onde a senha será enviada (1): deve ser o endereço "
         "oficial do CTA (aqui está oculto). Digite usuário (2) e senha (3) do CTA e clique "
         "em <b>Entrar</b> (4). Se o programa avisar que o endereço é HTTP, sem "
         "criptografia, evite Wi-Fi público.", "login"),
        ("<b>O que fazer.</b> Para enviar a planilha, clique em <b>Começar o envio</b> (1). "
         "Para ver ou alterar sem planilha, clique em <b>Consultar</b> (2), explicado mais "
         "adiante.", "inicio"),
        ("<b>Planilha.</b> Escolha a turma (1) e o período (2), arraste o arquivo .xlsx para "
         "a área tracejada, ou clique para escolher (3), e clique em <b>Abrir planilha</b> "
         "(4).", "planilha"),
        ("<b>Colunas.</b> Confira a aba (1) e as colunas de nome, nota e faltas (2). Clique "
         "em <b>Comparar com o CTA</b> (3). Nada é enviado neste passo.", "colunas"),
        ("<b>Conferir.</b> A tela mostra o que está no CTA e como vai ficar. Para enviar "
         "alguns, marque os alunos na coluna <b>Enviar</b> (1) e clique em <b>Preparar envio "
         "dos marcados</b> (2). Para enviar todos os que mudaram, clique em <b>Atualizar "
         "tudo</b> (3). Esses botões ainda não gravam.", "previa"),
        ("<b>Confirmar.</b> Revise as alterações (1), marque <b>Conferi e autorizo gravar no "
         "CTA</b> (2) e clique em <b>Gravar no CTA</b> (3). <b>Só aqui os valores são "
         "gravados.</b>", "confirmar"),
        ("<b>Resultado.</b> Espere a mensagem <b>Gravado e confirmado</b> (1). Guarde os "
         "valores anteriores se achar necessário. Ao terminar, clique em <b>Sair</b> (2) e "
         "feche a janela preta.", "resultado"),
    ]),
    ("Consultar turmas e alunos", [
        ("<b>Turma.</b> Na tela inicial, clique em <b>Consultar</b>. Digite parte do nome para "
         "filtrar (1), com ou sem acento, e clique no período da turma (2).", "escolha"),
        ("<b>Alunos.</b> Busque pelo nome (1) ou clique em um aluno para ver o relatório dele "
         "(2). Para alterar, marque os alunos (3) e clique em <b>Alterar marcados</b> (4), ou "
         "em <b>Alterar a turma toda</b> (5).", "turma"),
        ("<b>Relatório do aluno.</b> Mostra todos os períodos da disciplina. Passe ao aluno "
         "anterior ou ao próximo (1) e altere um período por ele (2). <b>Ctrl+P</b> imprime "
         "ou salva em PDF.", "relatorio"),
    ]),
    ("Alterar na mão, sem planilha", [
        ("<b>Notas e faltas.</b> Troque só o que precisa mudar (1). Em <b>Marcar ou desmarcar "
         "itens</b> (2) fica a ficha de cada aluno. Para dar o mesmo item a vários, marque "
         "quem vai recebê-lo na coluna da esquerda (3) e clique em <b>Atribuir item da ficha "
         "aos alunos marcados</b> (4), que aparece quando há alguém marcado.", "alterar"),
        ("<b>Item da ficha.</b> Marque o item (1) e clique em <b>Ver o que vai mudar</b> (2).",
         "atribuir"),
        ("<b>Confirmar.</b> Revise as alterações (1), marque <b>Conferi e autorizo gravar no "
         "CTA</b> (2) e clique em <b>Gravar no CTA</b> (3). <b>Só aqui os valores são "
         "gravados.</b>", "conferir_mao"),
        ("<b>Ficha individual:</b> só a coluna <b>Não faz tarefas</b> foi conferida contra o "
         "site do CTA. Ao gravar outro item, abra o site e veja se ele caiu na coluna certa.",
         None),
    ]),
]

CUIDADOS = """
<h2>Cuidados e dúvidas</h2>
<ul>
<li>No primeiro uso, é recomendável enviar um aluno e conferir no site do CTA antes de
atualizar a turma.</li>
<li>Confira sempre o resultado no site do CTA.</li>
<li>Notas são arredondadas para duas casas (7,255 vira 7,26).</li>
<li>Célula de nota ou falta em branco mantém o valor que está no CTA.</li>
<li>O CTA grava a turma inteira de uma vez: os demais valores são reenviados como estão.
Aluno sem nota é gravado com 0.</li>
<li>Se aparecer <b>Resultado DESCONHECIDO</b> ou outro erro depois de gravar, confira no
site do CTA antes de enviar de novo.</li>
<li>A senha não é salva. Só o endereço do CTA fica gravado no computador.</li>
<li>Endereço colado errado? Na tela de entrada, clique em <b>Trocar endereço</b>.</li>
<li>Nome da planilha diferente do nome no CTA: associe o aluno na própria tela de
conferência e clique em <b>Atualizar prévia</b>.</li>
<li>Para atualizar o programa, feche-o, baixe o instalador de novo e execute.</li>
<li>Para desinstalar: Configurações do Windows → Aplicativos → Notas CTA.</li>
</ul>
"""

PAGINA = """<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'>
<title>Notas CTA - Manual de instalação e uso</title><style>
@page{size:A4;margin:14mm}
body{font:11pt/1.45 Segoe UI,Arial,sans-serif;color:#1d2433;margin:0}
h1{font-size:24pt;color:#14335c;margin:0}
h2{font-size:15pt;color:#14335c;border-bottom:2px solid #14335c;padding-bottom:3px;
margin:18px 0 10px;break-after:avoid}
.passo{break-inside:avoid;margin:0 0 16px}
.passo p{margin:0 0 6px}
img{display:block;max-width:100%%;max-height:178mm;margin:0 auto;border:1px solid #c9d1e0;
border-radius:6px}
.legenda{font-size:8.5pt;color:#6b7488;text-align:center;margin-top:3px}
.nota{background:#fff6d6;border:1px solid #e3c366;border-radius:6px;padding:8px 12px;
font-size:10pt}
a{color:#1b5fbd;word-break:break-all}
</style></head><body>%s</body></html>"""


def montar(fotos):
    corpo = ("<h1>Notas CTA</h1><p>Manual de instalação e uso — Windows 10 ou 11 (64 bits)</p>"
             "<p class='nota'>Programa independente, sem vínculo oficial com a UNESP. As "
             "<b>marcas vermelhas numeradas</b> mostram onde clicar. Os nomes, notas e "
             "disciplinas das imagens são inventados, e o endereço do CTA está oculto. As "
             "imagens marcadas como <i>ilustração</i> representam o Windows, o instalador e "
             "a planilha; a aparência no seu computador pode ser um pouco diferente.</p>")
    numero = 0
    for titulo, passos_da_secao in SECOES:
        cabecalho = "<h2>%s</h2>" % titulo
        for texto, nome in passos_da_secao:
            if nome is None:
                corpo += "<p class='nota passo'>%s</p>" % texto
                continue
            numero += 1
            tipo = "Ilustração" if nome in ILUSTRACOES else "Tela do programa"
            # o título vai no mesmo bloco do primeiro passo para não ficar órfão
            corpo += ("<div class='passo'>%s<p><b>Passo %d.</b> %s</p><img src='%s' alt=''>"
                      "<div class='legenda'>%s</div></div>"
                      % (cabecalho, numero, texto, os.path.basename(fotos[nome]), tipo))
            cabecalho = ""
    return PAGINA % (corpo + CUIDADOS)


def main():
    pasta = tempfile.mkdtemp(prefix="manual-cta-")
    try:
        fotos = {}
        for nome, (corpo, marcas) in ILUSTRACOES.items():
            fotos[nome] = fotografar(pasta, nome, BASE % corpo, marcas, 760)
        telas = telas_do_programa()
        for nome, marcas in MARCAS.items():
            fotos[nome] = fotografar(pasta, nome, telas[nome], marcas)
        manual = os.path.join(pasta, "manual.html")
        with io.open(manual, "w", encoding="utf-8") as saida:
            saida.write(montar(fotos))
        edge(pasta, "--no-pdf-header-footer", "--print-to-pdf=" + SAIDA,
             "file:///" + urllib.request.pathname2url(manual).lstrip("/"))
        if "--manter" in sys.argv:
            print("Imagens e HTML em", pasta)
        print("Gerado:", SAIDA, os.path.getsize(SAIDA) // 1024, "KB")
    finally:
        if "--manter" not in sys.argv:
            shutil.rmtree(pasta, ignore_errors=True)


if __name__ == "__main__":
    main()
