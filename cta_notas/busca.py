"""Busca que filtra a tela enquanto se digita, ignorando acentos e maiúsculas,
e a caixa "marcar todos".

É o único JavaScript da página. A CSP libera somente este texto, pelo resumo
SHA-256 dele; qualquer outro script continua bloqueado. Ele só esconde e mostra
elementos e marca caixas: não envia nem guarda nada.

Marcação: <input data-filtra='ID'> filtra, dentro do elemento ID, tudo que tem
data-busca. data-grupo some quando fica sem itens; data-vazio aparece quando
nada é encontrado; data-fixa mantém visível o item que está marcado.
<input data-todos> no cabeçalho de uma tabela marca os alunos visíveis.
"""
import base64
import hashlib

SCRIPT = r"""
(function () {
  function limpo(texto) {
    return texto.normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  }
  document.querySelectorAll('input[data-filtra]').forEach(function (campo) {
    var area = document.getElementById(campo.getAttribute('data-filtra'));
    if (!area) { return; }
    var anos = area.querySelectorAll('details[data-grupo]');
    var abertos = [];
    var procurando = false;
    function filtrar() {
      var palavras = limpo(campo.value).split(/\s+/).filter(Boolean);
      var achados = 0;
      area.querySelectorAll('[data-busca]').forEach(function (item) {
        var texto = limpo(item.getAttribute('data-busca'));
        var serve = palavras.every(function (p) { return texto.indexOf(p) >= 0; });
        if (serve) { achados += 1; }
        item.hidden = !serve &&
          !(item.hasAttribute('data-fixa') && item.querySelector('input:checked'));
      });
      area.querySelectorAll('[data-grupo]').forEach(function (grupo) {
        grupo.hidden = !grupo.querySelector('[data-busca]:not([hidden])');
      });
      anos.forEach(function (ano, n) {
        if (palavras.length) {
          if (!procurando) { abertos[n] = ano.open; }
          ano.open = true;
        } else if (procurando) {
          ano.open = abertos[n];
        }
      });
      procurando = palavras.length > 0;
      var vazio = area.querySelector('[data-vazio]');
      if (vazio) { vazio.hidden = achados > 0; }
    }
    campo.addEventListener('input', filtrar);
    campo.addEventListener('keydown', function (evento) {
      if (evento.key !== 'Enter') { return; }
      evento.preventDefault();
      var opcoes = area.querySelectorAll('[data-busca]:not([hidden]) input[type=radio]');
      if (opcoes.length === 1) { opcoes[0].checked = true; }
    });
    filtrar();
  });
  // caixa do cabeçalho: marca ou desmarca os alunos que estão na tela
  document.querySelectorAll('input[data-todos]').forEach(function (todos) {
    todos.addEventListener('change', function () {
      todos.closest('table').querySelectorAll('tr[data-busca]:not([hidden]) input.alvo')
        .forEach(function (caixa) { caixa.checked = todos.checked; });
    });
  });
}());
"""

RESUMO = "sha256-" + base64.b64encode(
    hashlib.sha256(SCRIPT.encode("utf-8")).digest()).decode("ascii")


def campo(alvo, rotulo, exemplo):
    """Caixa que filtra o elemento de id `alvo`. Sem name: não é enviada."""
    return ("<input type='search' class='busca sem-impressao' data-filtra='%s' "
            "autocomplete='off' aria-label='%s' placeholder='%s'>" % (alvo, rotulo, exemplo))
