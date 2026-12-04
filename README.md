# Notas CTA

Programa para professores enviarem notas e faltas de uma planilha ao sistema CTA, consultarem as turmas e alterarem valores na mão. Roda no próprio computador.

> Projeto independente, **sem vínculo oficial com a UNESP**. Sem garantia: confira sempre o resultado no site do CTA.
>
> A consulta, a conferência da planilha e o envio já funcionaram no CTA real. No primeiro uso, é recomendável enviar um aluno e conferir no site antes de atualizar a turma.

**[Manual em PDF](https://github.com/juninhooliani/cta-notas-unesp/releases/latest/download/Manual-NotasCTA.pdf)**: instalação e uso, passo a passo, com imagens.

## Instalar (Windows 10 ou 11, 64 bits)

1. Baixe o [NotasCTA-Setup.exe](https://github.com/juninhooliani/cta-notas-unesp/releases/latest/download/NotasCTA-Setup.exe).
2. Execute o arquivo. O instalador não tem assinatura digital, então o Windows pode mostrar "O Windows protegeu o computador": clique em **Mais informações** e em **Executar assim mesmo**. Faça isso somente com o arquivo baixado desta página.
3. Conclua a instalação e abra **Notas CTA** pelo atalho.

O Python necessário já vem dentro do instalador. Não é preciso instalar mais nada nem ter senha de administrador.

### Sem instalar (Windows, Mac e Linux)

Baixe o pacote do seu sistema na [página de versões](https://github.com/juninhooliani/cta-notas-unesp/releases/latest), extraia e abra o arquivo de abrir. O programa roda da própria pasta e não altera o computador. O arquivo `LEIA-ME.txt` dentro do pacote tem o passo a passo.

- **Windows:** [NotasCTA-Portatil-Windows.zip](https://github.com/juninhooliani/cta-notas-unesp/releases/latest/download/NotasCTA-Portatil-Windows.zip). Extraia e abra `Abrir-Windows.bat`.
- **Mac e Linux:** [NotasCTA-Portatil-Mac-Linux.tar.gz](https://github.com/juninhooliani/cta-notas-unesp/releases/latest/download/NotasCTA-Portatil-Mac-Linux.tar.gz). Extraia e abra `Abrir-Mac.command` (no Mac, na primeira vez, botão direito e **Abrir**) ou rode `./Abrir-Linux.sh`.
- Se o computador tiver Python 3.9 ou mais novo (Mac e Linux), ele é usado. Se não tiver, o próprio arquivo de abrir baixa um Python portátil para a pasta do programa, só na primeira vez, sem senha de administrador. O arquivo é conferido por SHA-256 antes de ser usado. No Mac e no Linux esse Python vem do projeto python-build-standalone.
- Na versão portátil, o aviso de versão nova leva à página de versões: baixe o pacote novo e abra por lá.

## Atualizar

Ao abrir, o programa procura uma versão nova. Se houver, a tela de entrada e a tela inicial mostram o botão **Atualizar agora**: ele baixa o instalador, fecha o programa, instala e abre de novo. Sem o clique, nada é instalado.

Isso vale a partir da versão seguinte à 0.5.0. Quem tem a 0.5.0 ou anterior precisa baixar o instalador mais uma vez, pelo link acima, e instalar por cima.

## Usar

Ao abrir, aparece uma janela preta e a página do programa no navegador. Deixe a janela aberta enquanto estiver usando.

1. **Só na primeira vez:** abra o CTA no navegador, como de costume, copie o endereço da barra e cole no programa. O manual mostra onde achar o endereço na planilha.
2. Entre com seu usuário e senha do CTA.
3. Na tela inicial, escolha **Enviar notas e faltas**.
4. Baixe sua planilha como `.xlsx`, escolha disciplina e período e arraste o arquivo para a área tracejada.
5. Confirme a aba e as colunas de nome, nota e faltas.
6. Revise a prévia. A prévia não grava nada.
7. Para enviar, marque os alunos na coluna "Enviar" e clique em "Preparar envio dos marcados", ou clique em "Atualizar tudo". Confira, marque a autorização e clique em "Gravar no CTA".

Sobre o envio:

- Notas são arredondadas para duas casas (7,255 vira 7,26).
- Célula de nota ou falta em branco mantém o valor do CTA.
- O CTA grava a turma inteira de uma vez: os demais valores são reenviados como estão.
- O resultado não é salvo em arquivo. Guarde a tela se quiser os valores anteriores.

### Consultar e alterar sem planilha

- **Consultar turma e alunos** mostra notas, faltas e ficha de cada turma e o relatório de cada aluno, com todos os períodos da disciplina.
- As buscas filtram enquanto você digita, com ou sem acento.
- Marque alunos (ou abra a turma toda) para alterar notas, faltas e ficha na mão. Um item da ficha pode ser atribuído de uma vez aos alunos que você marcar.
- Nada é gravado sem a conferência e a sua autorização.
- Na ficha individual, **só a coluna "Não faz tarefas" foi conferida contra o site**. Ao gravar outro item, confira no CTA se ele caiu na coluna certa.
- A alteração na mão e a ficha ainda foram testadas apenas com um CTA simulado.

Ao terminar, clique em **Sair** e feche a janela preta.

## Segurança

- A senha fica só na memória enquanto o programa está aberto. A única coisa gravada no computador é o endereço do CTA.
- Antes de entrar, confira o endereço mostrado na tela de login: a senha é enviada para ele.
- Se o endereço do CTA começar com `http://`, a conexão não é criptografada. Não use em Wi-Fi público ou compartilhado.
- A página do programa só é acessível no próprio computador.
- Ao abrir, o programa consulta o GitHub para saber se há versão nova. Não são enviados usuário, senha, endereço do CTA nem dados de alunos.
- A atualização confere se o arquivo baixado está inteiro (SHA-256). Como o instalador não é assinado, essa conferência não protege contra uma invasão da conta que publica as versões.

## Para quem desenvolve

Python 3.9 ou mais recente, somente biblioteca padrão.

```powershell
python iniciar.py
```

Testes (CTA simulado, dados fictícios):

```powershell
python -m unittest discover -s tests
```

O manual (`manual/Manual-NotasCTA.pdf`) é gerado com `python manual/gerar.py` (precisa do Microsoft Edge). Gere de novo quando as telas mudarem.

O instalador e os pacotes portáteis são gerados pelo GitHub Actions (`.github/workflows/instalador.yml`), que testa também em Mac e Linux. Uma tag `vX.Y.Z` publica uma nova versão. Os arquivos de abrir ficam em `portatil/`; ao trocar a versão do Python, mude o workflow e esses arquivos.

Licença [MIT](LICENSE).
