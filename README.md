# Horsch Terminal

Terminal para Windows que automatiza tarefas repetitivas no SAP: abrir PDFs de
part numbers, buscar preços de compra, conferir estoque e fazer login. Você digita
um comando, cola uma lista ou aponta uma planilha, e o app faz o trabalho no SAP
numa janela separada, sem atrapalhar a que você está usando.

- **Sem instalar nada**: é feito em Python e usa só o que já vem com ele. Não tem
  `.exe` e não precisa de pacotes extras.
- **Não interrompe o seu trabalho**: as macros abrem uma janela nova do SAP e a
  fecham no fim.
- **Resultados prontos para colar**: o que sai pode ir direto para o Excel ou o
  Google Sheets com Ctrl+V, ou ser gravado numa planilha `.xlsx`.

## Sumário

- [Instalação](#instalação)
- [Como usar](#como-usar)
- [Comandos](#comandos)
- [PDFs da MM03 (`/pdfs`)](#pdfs-da-mm03-pdfs)
- [Preços de compra (`/precos`)](#preços-de-compra-precos)
- [Estoque (`/estoque`)](#estoque-estoque)
- [Busca de materiais (`/buscar`)](#busca-de-materiais-buscar)
- [Login automático (`/login`)](#login-automático-login)
- [Atualização (`/atualizar`)](#atualização-atualizar)
- [Arquivos do usuário](#arquivos-do-usuário)
- [Problemas comuns](#problemas-comuns)
- [Desenvolvimento](#desenvolvimento)

## Instalação

**Requisitos**

- Windows com Python 3.8 ou mais novo.
- SAP GUI com o **SAP GUI Scripting** habilitado (o mesmo exigido pelas macros VBA).

**Passos**

1. Baixe o `horsch-terminal.zip` da versão mais recente em
   [Releases](../../releases). Os arquivos "Source code" de cada Release são uma
   cópia do repositório e não são necessários.
2. Extraia a pasta, mantendo juntos `horsch-terminal.cmd`, `main.py`, `src`, `macros` e `assets`.
3. Dê dois cliques em `horsch-terminal.cmd` (ou rode `python main.py` dentro da pasta).
4. No terminal, rode `/atalho`: ele cria o atalho **Horsch Terminal**, com o ícone da
   HORSCH, na Área de Trabalho e no Menu Iniciar. Daí em diante, abra por ele (e,
   se quiser, fixe na barra de tarefas com o botão direito).

Depois disso, as próximas versões chegam pelo próprio app, com `/atualizar`.

**Dica:** para o SAP não perguntar "Um script está tentando acessar o SAP GUI" a
cada uso, desmarque as duas opções de notificação em Opções do SAP GUI >
Acessibilidade e Scripting > Scripting.

## Como usar

1. Abra o SAP e faça login (ou use [`/login`](#login-automático-login)).
2. No terminal, digite `/` para abrir o menu de comandos, separado em **SAP** (as
   macros) e **APP** (o próprio app). As setas escolhem, Tab completa, Enter executa
   e Esc fecha. O `/ajuda` lista todos os comandos com um exemplo de cada, e
   `/ajuda precos` (ou outro comando) mostra os jeitos de usar e o que sai dele.
3. Nas macros que recebem uma lista, cole os itens (um por linha, ou separados por
   espaço, vírgula ou ponto e vírgula), tecle Enter e depois Enter de novo com a
   linha vazia. Também dá para passar a lista junto do comando: `/pdfs 60103019 60217124`.
4. No fim, o resultado aparece numa tabela: cada linha tem uma barra **verde** (deu
   certo) ou **vermelha** (falhou ou não achou), e a última linha resume a consulta,
   o tempo e se o resultado foi copiado para o Ctrl+V. Numa janela estreita, a coluna de
   descrição encolhe (cortada com "…") para as outras continuarem na tela:

        PART NUMBER   DESCRIÇÃO              PREÇO UN.   ÚLT. PEDIDO
     ▌  60126038      Chicote PWR Relé 038   R$ 443,31   16.11.2026
     ▌  60149998      RELÉ 12V 25A NA DT…   sem pedido   -

     ▌ 1 encontrado   ▌ 1 sem pedido   ·   4,1 s   ·   Copiado para o Ctrl+V

Outras teclas:

- **Esc** cancela a lista que está sendo digitada, ou interrompe uma macro entre um item e outro.
- **Seta para cima/baixo**, com a caixa vazia, percorre os comandos anteriores. Depois de
  uma macro, **↑ + Enter** roda de novo com a mesma lista (ou a mesma planilha), mesmo que
  ela tenha sido colada; nas buscas por texto, os itens aparecem separados por ` | `.
- **Ctrl+C** fecha o app.

Para testar sem SAP, abra com `python main.py --simular`.

## Comandos

| Comando        | O que faz |
|----------------|-----------|
| `/pdfs`        | Abre no navegador o PDF de cada part number (MM03) |
| `/precos`      | Preço do pedido de compra mais recente de cada part number (ME2M, centro 8500) |
| `/estoque`     | Estoque disponível por part number ou pelo texto breve (ex.: `*dt(2)*`) |
| `/buscar`      | Part numbers e descrições pelo texto breve (ex.: `*dt(2)*`), sem estoque |
| `/login`       | Abre o SAP e faz login com as credenciais salvas |
| `/atalho`      | Cria o atalho com o ícone da HORSCH na Área de Trabalho e no Menu Iniciar |
| `/atualizar`   | Instala a versão mais nova (`--dev`: versão em teste; `--main`: volta à publicada) |
| `/customizar`  | Muda o estilo da logo: `/customizar fill` ou `/customizar hollow` |
| `/log`         | Abre o registro do app, para mandar quando algo der errado |
| `/diagnostico` | Testa a conexão com o SAP passo a passo |
| `/ajuda`       | Lista os comandos; `/ajuda <comando>` mostra exemplos e o que sai |
| `/limpar`      | Limpa a tela |
| `/sair`        | Fecha o app |

## PDFs da MM03 (`/pdfs`)

Abre no navegador o PDF (desenho) de cada part number, direto pela MM03.

    /pdfs 60103019 60217124

Roda todos os part numbers numa janela nova do SAP (como `/omm03`) e fecha essa
janela no fim, mesmo se algum item falhar ou você cancelar.

Também aceita uma planilha `.xlsx`: `/pdfs C:\caminho\lista.xlsx`, ou `/pdfs`,
Enter e o caminho (dá para arrastar o arquivo para o terminal). Os part numbers vêm
da coluna A da primeira aba; a linha 1 é pulada quando é um cabeçalho sem números.

## Preços de compra (`/precos`)

Busca na ME2M o preço do pedido de compra mais recente de cada part number, lendo
a lista direto da tela do SAP, sem exportar planilha.

- **Mais recente**: o pedido com a **Data doc.** mais nova. O texto breve mostrado
  é o desse pedido.
- **Unidade de preço**: o preço é dividido por ela (13,03 EUR por 100 vira 0,1303 EUR, antes de passar para reais).
- **Sempre em reais**: pedidos em outra moeda (EUR, USD...) são convertidos pela
  cotação **PTAX de venda** mais recente do Banco Central (o fechamento do último
  dia útil). Sem
  acesso ao site do Banco Central, o part number falha em vez de sair em outra moeda.
- **Taxa do euro**: depois da PTAX, o preço em **EUR** é multiplicado por **1,3**, a taxa
  da empresa (10,00 EUR com a PTAX a 6,20 vira R$ 80,60). Outras moedas usam só a PTAX.
  A taxa fica em `FATORES`, no começo de `macros/precos_me2m.py`. Acima da tabela, o
  app mostra a PTAX usada e a taxa: `Valor EUR: 6,2345 · Taxa importação: 1,3`.
- **Preço original**: a tabela também mostra o preço exato do SAP, na moeda do pedido,
  só dividido pela unidade de preço e sem arredondar (5500,18 EUR por 100 vira
  55,0018 EUR). Ele também vai para o Ctrl+V e para a planilha, depois do preço em reais.
- **Centro 8500**: preenchido na seleção da ME2M e conferido pela coluna Cen.
- **Ignorados**: itens com preço zero e linhas de subtotal.
- **Formato**: sempre 2 casas, arredondado como dinheiro (127,8875 vira 127,89;
  0,1234 vira 0,12). Preço que daria 0,00 (como 0,001) sai como 0,01. Sempre com
  vírgula decimal e sem separador de milhar, como o Excel e o Sheets em português
  leem. No Google Sheets, a planilha precisa estar com a localidade
  **Brasil** (Arquivo > Configurações > Localidade); em Estados Unidos, a vírgula
  vira texto e as contas não funcionam.

### Com o Excel ou o Google Sheets (copiar e colar)

1. Selecione a coluna de part numbers (pode incluir colunas ao lado) e copie.
2. No terminal: `/precos`, cole e tecle Enter duas vezes.
3. Quando aparecer "Copiado para o Ctrl+V", clique na célula onde a tabela
   deve começar e cole. Saem cinco colunas, na mesma ordem da lista: **part number**,
   **texto breve**, **preço** (em reais), **preço original** (o do SAP, dividido pela
   unidade de preço) e **moeda original** (EUR, BRL...). Part numbers sem pedido vêm com a descrição
   e sem preço; linhas vazias continuam vazias.

Part number sem pedido no centro 8500 aparece com a barra vermelha, a descrição e
"sem pedido" no lugar do preço e da data. A descrição vem da MM03
quando a ME2M não mostra nada do material.

### Com uma planilha `.xlsx`

    /precos C:\Users\voce\Documents\precos.xlsx

(ou digite `/precos` e arraste o arquivo para o terminal)

| A          | B         | C     | D     | E              | F              |
|------------|-----------|-------|-------|----------------|----------------|
| PartNumber | Descrição | Preço | Moeda | Preço original | Moeda original |
| 60103019   |           |       |       |                |                |
| 60217124   |           |       |       |                |                |

- Os part numbers vêm da **coluna A** da primeira aba, quantos houver. A linha 1 é
  tratada como cabeçalho quando não tem números.
- O app preenche **Descrição**, **Preço** (unitário em reais, gravado como número),
  **Moeda** (BRL), **Preço original** (o do SAP, sem arredondar, como número) e **Moeda
  original**. As colunas são achadas pelo cabeçalho; sem cabeçalho, usa B a F.
  Títulos que faltarem na linha 1 são escritos com a formatação da A1.
- Só essas células mudam: formatação, outras colunas e outras abas ficam como
  estavam. Linhas sem pedido recebem só a descrição.
- **Feche o arquivo no Excel antes de rodar.** Com o Google Sheets, baixe como
  `.xlsx` (Arquivo > Fazer download), rode o `/precos` e importe de volta.

### Consulta única

Com vários part numbers, o app faz **uma consulta só** na ME2M (seleção múltipla).
Para isso, a lista da ME2M precisa ter a coluna **Material**: inclua-a no layout
(Alterar layout, Ctrl+F8) e salve como layout padrão. Sem ela, o app avisa e
consulta um part number por vez, com o mesmo resultado, só mais devagar.

## Estoque (`/estoque`)

Mostra o estoque disponível por **part number** ou pelo **texto breve**. A lista
pode misturar os dois (cole uma coluna do Excel, um por linha).

    /estoque 60126038 60126040
    /estoque *dt(2)*

### Por part number

Um item só com números (ex.: `60126038`) é um part number.

- **Até 10 part numbers**: um por um na **LS24**. A descrição vem do cabeçalho da
  própria LS24, inclusive dos que não têm estoque.
- **Mais de 10**: todos **numa consulta só da LX02**. A tela da LX02 não tem campo de
  material, então ela traz o depósito inteiro e o app fica só com as linhas dos part
  numbers da lista.

        PART NUMBER   DESCRIÇÃO              DISPONÍVEL   BUSCA
     ▌  60126038      CABO EXT. DT(2) 1000        4 PEÇ   60126038
     ▌  60000000                            sem estoque   60000000

- O estoque é somado por material; na LX02, posições **PERDA** não contam.
- O Ctrl+V traz part number, texto breve e quantidade, na ordem da lista, **inclusive
  os sem estoque** (quantidade 0).
- Se a LX02 falhar, o app avisa e consulta um por um na LS24.

### Por texto breve

1. Pesquisa o texto na busca de material (F4) da LS24, só em português. Sem
   asteriscos, procura as palavras em qualquer parte do texto: `dnh 1000` vira
   `*dnh*1000*` (acha "DNH 1000" e também "DNH TUBO 1000"). Com asteriscos, a busca vai
   como foi digitada.
2. Busca o **estoque disponível**:
   - **até 5 materiais**: na LS24, um por vez;
   - **mais de 5**: direto na LX02, numa consulta só filtrada pelo mesmo texto.
     Posições **PERDA** não contam. Se a LX02 falhar, o app avisa e usa a LS24.
3. Com uma **lista de nomes**, consulta um nome de cada vez e junta tudo numa
   **lista final**, sem repetidos: o material achado por dois nomes (ou por um nome e
   pelo part number) entra uma vez só.
4. Acima da tabela, uma linha de **selos** mostra cada busca e quantos materiais com
   estoque ela achou (em vermelho, as que não acharam nada). A tabela traz só os
   materiais com estoque, com a coluna **Busca** dizendo quais nomes acharam cada um,
   e a lista final vai para o Ctrl+V (material, texto breve e quantidade).

        Buscas   *cabo ext*  4 com estoque     *nada aqui*  nenhum

    /estoque cabo ext dt(2)
    chicote pwr
    *1000*

A LS24 e a LX02 sempre consultam o **depósito 850** e o **centro 8500**.

### Com uma planilha `.xlsx`

    /estoque C:\caminho\buscas.xlsx

- Os part numbers ou buscas vêm da **coluna A** da primeira aba, um por linha. A linha
  1 só é pulada se for um título como **PN**, **Part number**, **Busca**, **Texto** ou
  **Material**, porque uma busca como `cabo ext` também não tem números.
- A tela mostra a mesma tabela, e o resultado é gravado numa planilha nova
  na mesma pasta, **`buscas - estoque.xlsx`**, com as colunas Busca, Material, Texto
  breve, Estoque disponível e UMB, uma linha por material, sem repetidos (a coluna
  Busca lista todos os nomes que acharam o material). Das buscas por texto, só entram
  os materiais com estoque; os part numbers entram todos, com 0 quando não há estoque.
- A planilha de entrada não é alterada e pode continuar aberta no Excel. A de
  resultado é substituída a cada execução; se ela estiver aberta, feche antes.

## Busca de materiais (`/buscar`)

Procura part numbers pelo texto breve e devolve **part number e descrição**, sem
consultar estoque (por isso é mais rápido que o `/estoque`).

    /buscar cabo ext dt(2)
    chicote pwr
    *1000*

1. Cada nome é procurado **de um por vez** na busca de material (F4) da LS24, só em
   português. Sem asteriscos, procura as palavras em qualquer parte do texto: `dnh 1000`
   vira `*dnh*1000*`. Com asteriscos, a busca vai como foi digitada.
2. Uma linha de **selos** mostra cada nome e quantos materiais achou; nome sem
   resultado fica em vermelho.
3. No fim, todos viram uma **lista final**, na ordem da lista colada e sem repetir
   part number (o material achado por dois nomes entra uma vez).
4. A lista vai para o Ctrl+V em duas colunas: **part number** e **descrição**.

Com uma planilha `.xlsx` (nomes na coluna A da primeira aba), a lista também é
gravada em **`<planilha> - busca.xlsx`**, na mesma pasta, com as colunas Busca (os
nomes que acharam o material), Part number e Descrição. A planilha de entrada não muda.

O SAP devolve no máximo 5000 materiais por nome; se uma busca chegar nisso, o app
avisa que a lista foi cortada. Refine o nome nesse caso.

## Login automático (`/login`)

Abre o SAP Logon (se estiver fechado), abre a conexão e entra com o seu usuário.

### 1. Crie o arquivo de conexão

Crie à mão, fora da pasta do app:
`C:\Users\SEU_USUARIO_DO_WINDOWS\.horsch-terminal\sap.ini`

```ini
[sap]
conexao = NOME DA CONEXAO COMO APARECE NO SAP LOGON
mandante = 100
usuario = SEU_USUARIO
idioma = PT
```

- `conexao` e `usuario` são obrigatórios. O nome da conexão tem de ser igual ao da
  lista do SAP Logon.
- Se o app não achar o SAP Logon sozinho, acrescente `saplogon = C:\caminho\para\saplogon.exe`.
- A senha **não** vai nesse arquivo.

### 2. Guarde a senha no Windows

    /login --senha

Digite a senha e tecle Enter. Na tela aparecem só bolinhas, e a senha não entra no
histórico. Ela fica no **Gerenciador de Credenciais do Windows**, criptografada com a
sua conta: só você, logado neste computador, consegue ler. Ela aparece em Painel de
Controle > Gerenciador de Credenciais > Credenciais do Windows, como
`horsch-terminal/sap/SEU_USUARIO`.

| Comando | O que faz |
|---|---|
| `/login` | Entra com a senha guardada. Sem senha guardada, pede a senha na hora e não guarda. |
| `/login --senha` | Guarda a senha (ou troca, quando ela muda no SAP). |
| `/login --esquecer` | Apaga a senha guardada. |

Se você já usava `senha =` no `sap.ini`, ela ainda funciona, mas o app avisa que está
em texto puro. Rode `/login --senha` e apague essa linha do arquivo.

## Atualização (`/atualizar`)

| Comando              | O que faz |
|----------------------|-----------|
| `/atualizar`         | Instala a versão publicada (branch `main`), se for mais nova que a sua |
| `/atualizar --dev`   | Instala a versão em teste (branch `dev`), seja qual for o número |
| `/atualizar --main`  | Volta para a versão publicada, mesmo que seja mais antiga |

Depois de atualizar, o app reinicia sozinho na mesma janela, já na versão nova.

Ao abrir, o app confere sozinho, em segundo plano, se a `main` tem uma versão mais
nova. Se tiver, a linha de dica embaixo da caixa mostra, à direita, um selo
vermelho com a versão nova (`↑ v0.12.0-alpha`) e o `/atualizar` ao lado. Sem acesso ao GitHub, nada aparece e o app
abre normalmente.

- Configurações, histórico e macros que você criou não são tocados, e o app nunca
  apaga arquivos (o que só existia na `dev` continua na pasta ao voltar para a `main`).
- Antes de trocar, cada arquivo é copiado para `.horsch-terminal\backup\v<versão anterior>`.
- O atalho `horsch-terminal.cmd` não é trocado com o app aberto; se ele mudar, o
  app avisa para baixar o zip completo.
- Precisa de acesso a `raw.githubusercontent.com` e `codeload.github.com`.

## Arquivos do usuário

Ficam em `C:\Users\SEU_USUARIO_DO_WINDOWS\.horsch-terminal\`, fora da pasta do app,
e por isso sobrevivem às atualizações:

| Arquivo            | Para que serve |
|--------------------|----------------|
| `sap.ini`          | Conexão e usuário do `/login` (criado por você; a senha fica no Windows) |
| `preferencias.ini` | Estilo da logo escolhido em `/customizar` |
| `historico.txt`    | Últimos 200 comandos, para as setas |
| `backup\`          | Cópias dos arquivos trocados pelo `/atualizar` |
| `log.txt`          | Registro do app: comandos, macros e erros com o rastro (até ~1 MB; o anterior vira `log.1.txt`). Nunca guarda senhas |

## Problemas comuns

Quando algo dá errado, o app mostra um bloco **vermelho** (não concluiu) ou **amarelo**
(concluiu, mas com um porém) com o que aconteceu, a causa e o que fazer:

     ✕  SAP não encontrado
        O SAP Logon não está aberto, ou está aberto sem nenhuma sessão logada.

        → Abra o SAP e faça login, ou digite /login
        → Depois, ↑ + Enter roda o mesmo comando de novo
        → Ainda não funciona? /diagnostico mostra em que passo falha

Se a planilha `.xlsx` não puder ser salva (aberta no Excel), o resultado vai mesmo
assim para o Ctrl+V. Se a cotação do euro não vier, só os part numbers em EUR ficam
sem preço ("sem cotação"); os outros saem normalmente.

| Situação | O que fazer |
|----------|-------------|
| "SAP não encontrado" | Abra o SAP e faça login (ou use `/login`). Se continuar, rode `/diagnostico` e veja em que passo falha. |
| "SAP GUI Scripting indisponível" | Peça à TI para habilitar o scripting no SAP GUI e no servidor. |
| `/precos` consulta um por vez | Inclua a coluna Material no layout da ME2M (veja [Consulta única](#consulta-única)). |
| "feche o arquivo no Excel" | A planilha está aberta; feche e rode de novo. |
| Erro no `/atualizar` | A rede pode estar bloqueando o GitHub; baixe o zip pela página de Releases. |
| "elemento ... não encontrado na tela do SAP" | A tela do SAP é diferente da esperada pela macro; mande um print da tela e a mensagem. |
| Qualquer erro estranho, ou o app fechou sozinho | Rode `/log`: ele abre o registro no Bloco de Notas. Mande o arquivo (ou o trecho do horário do erro) junto com a descrição. |

## Desenvolvimento

### Estrutura

| Caminho | Conteúdo |
|---------|----------|
| `main.py` | Ponto de entrada e número da versão |
| `src/app.py` | Teclado, comandos e caixa de entrada |
| `src/execucao.py` | Lista de itens, leitura do `.xlsx` de entrada e execução das macros |
| `src/tela.py` | Desenho da tela e leitura do teclado |
| `src/tabela.py` | Tabela de resultados no fim das macros |
| `src/ajuda.py` | O `/ajuda` e a página de cada comando |
| `src/erros.py` | Blocos de erro e aviso com causa e o que fazer |
| `src/sap.py` | Conexão com o SAP GUI Scripting, login, leitura de grades ALV e listas |
| `src/simulacao.py` | SAP de mentira usado com `--simular` |
| `src/planilha.py` | Leitura e preenchimento de `.xlsx` sem bibliotecas externas |
| `src/formatos.py` | Números e datas no formato do SAP |
| `src/area_de_transferencia.py` | Copiar texto para o Ctrl+V |
| `src/cambio.py` | Cotação PTAX do Banco Central para converter preços em reais |
| `src/atualizador.py` | `/atualizar` |
| `src/credenciais.py`, `src/preferencias.py`, `src/historico.py` | Arquivos do usuário |
| `src/cofre.py` | Senha do SAP no Gerenciador de Credenciais do Windows |
| `src/logo.py` | Logo do topo |
| `src/registro.py` | Registro (`log.txt`) e o `/log` |
| `tests/` | Testes automáticos |
| `src/atalho.py`, `assets/horsch-terminal.ico` | `/atalho` e o ícone |
| `macros/` | Uma macro por arquivo |
| `.github/` | Workflow que testa e empacota o app, changelog das Releases e checagem de versão |

### Branches e versões

1. Cada mudança é feita numa branch com nome descritivo (`feat/...`, `fix/...`,
   `docs/...`), criada a partir da `dev`.
2. A branch entra na `dev` por PR. Quem quiser testar instala com `/atualizar --dev`.
3. Quando a `dev` estiver pronta, ela entra na `main` por PR e a versão é publicada:
   em Releases > Draft a new release, crie a tag com a versão de `main.py` (ex.:
   `v0.11.0-alpha`, marcando pré-lançamento se tiver sufixo). O workflow anexa o zip
   e escreve o changelog a partir dos commits.

Os commits seguem o padrão `tipo: descrição` (`feat:`, `fix:`, `style:`, `refactor:`,
`docs:`, `ci:`, `chore:`), que também organiza o changelog.

### Testes

Os testes usam só a biblioteca padrão e o SAP simulado, numa pasta de usuário
temporária (não tocam no seu `sap.ini`, histórico ou log). Na pasta do app:

    python -m unittest discover -s tests -t . -v

O GitHub Actions roda os testes em todo PR, no Windows e no Python 3.8, e confere a versão:

- **PR para a `main`**: falha se o `VERSAO` do `main.py` não for maior que o da `main`
  (sem isso, o `/atualizar` não percebe a mudança).
- **Tag da release**: falha se a tag não for `v` + o `VERSAO` do `main.py`.

### Criar uma macro

Cada arquivo `.py` em `macros` é uma macro e vira um comando sozinho. Copie
`macros/pdfs_mm03.py`, troque `COMANDO`, `TITULO`, `DESCRICAO` e `RESUMO` (o texto
curto do menu de comandos; sem ele, o menu usa a `DESCRICAO`) e escreva os passos
em `por_item(sap, item)`. Os passos gravados pelo SAP em VBA viram:

| VBA                                         | Aqui |
|---------------------------------------------|------|
| `session.findById(id).Text = valor`         | `sap.texto(id, valor)` |
| `session.findById(janela).sendVKey n`       | `sap.tecla(janela, n)` |
| `session.findById(id).press`                | `sap.clicar(id)` |
| `session.findById(id).pressButton botao`    | `sap.botao(id, botao)` |
| `session.findById(id).setFocus`             | `sap.focar(id)` |
| `session.findById(janela).maximize`         | `sap.maximizar(janela)` |

Outras ajudas da sessão: `sap.conferir_status()` (erro com a mensagem do SAP),
`sap.grade()` (lê uma lista ALV em grade), `sap.linhas_da_lista()` (lê uma lista
clássica, como a LS24), `sap.selecao_multipla()` e `sap.titulo()`.

O que a macro pode definir, além de `por_item`:

| Nome | Para que serve |
|------|----------------|
| `inicio(sap)` / `fim(sap)` | Antes e depois de tudo. Devolva `sap.nova_janela("transacao")` em `inicio` e chame `sap.fechar()` em `fim` para rodar numa janela nova. |
| `por_lote(sap, itens)` | Trata todos os itens de uma vez; se der erro, o app usa `por_item`. |
| `concluir(linhas, resultados)` | Roda no fim (ex.: copiar resultados para o Ctrl+V). Devolva `[COPIADO]` (de `src.tabela`) para o resumo mostrar "Copiado para o Ctrl+V". |
| `tabela(itens, resultados, erros)` | Devolve uma `Tabela` (`src/tabela.py`): colunas, linhas com barra verde ou vermelha, resumo e selos. Sem ela, o app mostra uma linha por item. |
| `CONTEXTO = "..."` | Texto cinza no título, depois da quantidade de itens (ex.: `centro 8500`). |
| `EXEMPLO = "..."` | Exemplo da macro na lista do `/ajuda` (ex.: `/precos 60126038`). |
| `USOS = ((exemplo, nota), ...)` | Seção "Como usar" do `/ajuda <comando>`. |
| `SAIDAS = ((nome, texto), ...)` | Seção "O que sai" do `/ajuda <comando>` (ex.: as colunas do Ctrl+V). |
| `preencher_planilha(...)` | Grava os resultados quando a lista veio de um `.xlsx`. |
| `LINHAS = True` | Recebe a lista linha a linha, com repetidos e linhas vazias. |
| `TEXTO_LIVRE = True` | Cada linha é um item inteiro, mesmo com espaços. |
| `CABECALHOS = (...)` | Títulos que fazem a linha 1 do `.xlsx` ser pulada (no lugar da regra "sem números"). |
| `PLANILHA_NOVA = True` | `preencher_planilha` grava em outro arquivo: a planilha de entrada não precisa estar fechada. |
| `andamento(texto)` / `cancelado()` | Mostram o progresso e checam o Esc dentro de um item demorado. |

Exemplos completos: `macros/precos_me2m.py` (lote, planilha e Ctrl+V) e
`macros/estoque_ls24.py` (texto livre, listas clássicas e duas transações).
