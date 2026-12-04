#!/bin/sh
# Abre o Notas CTA no Mac e no Linux, sem instalar nada no sistema.
#
# Usa o Python que já houver (3.9 ou mais novo). Se não houver, baixa um Python
# portátil para a subpasta "python" deste programa. Não pede senha de
# administrador e não mexe no resto do computador.
#   ./abrir.sh --preparar   só deixa o Python pronto, sem abrir o programa.

cd "$(dirname "$0")" || exit 1
AQUI=$(pwd)
export NOTASCTA_PORTATIL=1

# Python portátil (https://github.com/astral-sh/python-build-standalone).
# Ao trocar a versão, trocar também os quatro SHA-256 (arquivo SHA256SUMS da versão).
PYTHON_VERSAO="3.14.10"
PYTHON_DATA="20261201"
SOMA_MAC_ARM="3106ec6408d5b9ebbb759ca09a1206e5191223d571af57de5fb34fe8c30fa703"
SOMA_MAC_INTEL="644e71fbc22f61118444e0efaa3a20ef1d427c4ebe345916acded7f02f44d8ad"
SOMA_LINUX_ARM="c621a9b25eeca6cd6f5d0d7c5b555c3a5d6035703986b0e14625cc181e83a34c"
SOMA_LINUX_INTEL="5fb0ad8fb10728de5e0edc7d70b816263cbeed6760cea9d0bcd9846fd2039589"

SO=$(uname -s)
ARQUITETURA=$(uname -m)
PY=""

falhar() {
  printf '\n%s\n' "$1" >&2
  if [ -t 0 ]; then
    printf 'Pressione Enter para fechar.'
    read -r _resposta
  fi
  exit 1
}

serve() {
  "$1" -c 'import sys, ssl; sys.exit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1
}

achar_python() {
  if [ -x "$AQUI/python/bin/python3" ] && serve "$AQUI/python/bin/python3"; then
    PY="$AQUI/python/bin/python3"
    return 0
  fi
  [ -n "$NOTASCTA_IGNORAR_PYTHON_DO_SISTEMA" ] && return 1
  for nome in python3 python; do
    caminho=$(command -v "$nome" 2>/dev/null) || continue
    # no Mac sem as ferramentas de desenvolvimento, este atalho abre uma janela de instalação
    if [ "$SO" = "Darwin" ] && [ "$caminho" = "/usr/bin/python3" ] \
        && ! xcode-select -p >/dev/null 2>&1; then
      continue
    fi
    if serve "$caminho"; then
      PY="$caminho"
      return 0
    fi
  done
  return 1
}

soma_do_arquivo() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | cut -d' ' -f1
  elif command -v shasum >/dev/null 2>&1; then
    shasum -a 256 "$1" | cut -d' ' -f1
  elif command -v openssl >/dev/null 2>&1; then
    openssl dgst -sha256 "$1" | sed 's/^.*= *//'
  else
    return 1
  fi
}

baixar_python() {
  case "$SO-$ARQUITETURA" in
    Darwin-arm64)            alvo="aarch64-apple-darwin";      esperada=$SOMA_MAC_ARM ;;
    Darwin-x86_64)           alvo="x86_64-apple-darwin";       esperada=$SOMA_MAC_INTEL ;;
    Linux-aarch64|Linux-arm64) alvo="aarch64-unknown-linux-gnu"; esperada=$SOMA_LINUX_ARM ;;
    Linux-x86_64|Linux-amd64)  alvo="x86_64-unknown-linux-gnu";  esperada=$SOMA_LINUX_INTEL ;;
    *) falhar "Este computador ($SO, $ARQUITETURA) não é compatível com o Python portátil.
Instale o Python 3.9 ou mais novo (https://www.python.org/downloads/) e abra este arquivo de novo." ;;
  esac
  if [ "$SO" = "Linux" ] && ldd --version 2>&1 | grep -qi musl; then
    falhar "Esta versão do Linux (musl) não é compatível com o Python portátil.
Instale o pacote python3 pela loja de programas do sistema e abra este arquivo de novo."
  fi

  arquivo="cpython-$PYTHON_VERSAO+$PYTHON_DATA-$alvo-install_only_stripped.tar.gz"
  url="https://github.com/astral-sh/python-build-standalone/releases/download/$PYTHON_DATA/cpython-$PYTHON_VERSAO%2B$PYTHON_DATA-$alvo-install_only_stripped.tar.gz"
  trabalho="$AQUI/.baixando"
  rm -rf "$trabalho"
  mkdir -p "$trabalho" || falhar "Não foi possível criar uma pasta de trabalho em $AQUI."
  trap 'rm -rf "$trabalho"' EXIT

  echo "Python não encontrado. Baixando um Python portátil (só na primeira vez, cerca de 30 MB)..."
  if command -v curl >/dev/null 2>&1; then
    curl -fsSL --proto '=https' --tlsv1.2 -o "$trabalho/python.tar.gz" "$url" \
      || falhar "Não foi possível baixar o Python. Confira a internet e tente de novo."
  elif command -v wget >/dev/null 2>&1; then
    wget -q --https-only -O "$trabalho/python.tar.gz" "$url" \
      || falhar "Não foi possível baixar o Python. Confira a internet e tente de novo."
  else
    falhar "Falta o curl ou o wget para baixar o Python. Instale um deles, ou instale o Python 3.9 ou mais novo."
  fi

  obtida=$(soma_do_arquivo "$trabalho/python.tar.gz") \
    || falhar "Não foi possível conferir o arquivo baixado (falta sha256sum, shasum ou openssl)."
  if [ "$obtida" != "$esperada" ]; then
    falhar "O Python baixado não confere com o esperado. Nada foi instalado."
  fi

  tar -xzf "$trabalho/python.tar.gz" -C "$trabalho" \
    || falhar "Não foi possível extrair o Python baixado."
  [ -x "$trabalho/python/bin/python3" ] || falhar "O Python baixado veio em formato inesperado."
  rm -rf "$AQUI/python"
  mv "$trabalho/python" "$AQUI/python" || falhar "Não foi possível guardar o Python em $AQUI."
  serve "$AQUI/python/bin/python3" \
    || falhar "O Python baixado não abriu neste computador (versão do sistema muito antiga?)."
  PY="$AQUI/python/bin/python3"
  rm -rf "$trabalho"  # o "exec" abaixo não executa o trap
}

achar_python || baixar_python

if [ "$1" = "--preparar" ]; then
  echo "Python pronto: $PY"
  exit 0
fi

exec "$PY" -B "$AQUI/app/iniciar.py"
