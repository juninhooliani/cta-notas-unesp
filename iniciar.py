"""Abre o programa no navegador. Encerre com Ctrl+C ou fechando a janela."""
import os
import sys
import webbrowser

sys.dont_write_bytecode = True  # a pasta é sincronizada pelo Google Drive
# o Python embutido do instalador não inclui a pasta do script no caminho
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cta_notas import atualizacao, config  # noqa: E402
from cta_notas.cliente import ErroCTA  # noqa: E402
from cta_notas.web import criar_servidor  # noqa: E402


def main():
    servidor = criar_servidor(arquivo_config=config.arquivo_padrao())
    atualizacao.procurar_em_segundo_plano(servidor.estado)
    endereco = "http://127.0.0.1:%d/" % servidor.server_address[1]
    print("Programa disponível em %s" % endereco)
    print("Deixe esta janela aberta enquanto usa o programa.")
    print("Para encerrar, clique em \"Sair\" na página e feche esta janela.")
    webbrowser.open(endereco)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if servidor.estado.cliente:
            try:
                servidor.estado.cliente.sair()
            except ErroCTA as erro:
                print(erro)
        servidor.server_close()


if __name__ == "__main__":
    main()
