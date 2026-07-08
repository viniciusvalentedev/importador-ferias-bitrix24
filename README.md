# Importador de férias em lote - Bitrix24

Lê a planilha de férias, casa os nomes com os cards da SPA **Colaboradores**
e dispara o fluxo de trabalho de férias (`bizproc.workflow.start`) para cada
colaborador — sem precisar rodar um por um manualmente.

## Arquivos

| Arquivo | Para quê |
|---|---|
| `bitrix_client.py` | Cliente HTTP genérico (chamadas, paginação, retentativa) |
| `config.example.py` | Modelo do config - copie para `config.py` e preencha |
| `config.py` | **Não vai para o git** (webhook/token real) - cole aqui os IDs descobertos |
| `descobrir.py` | Só leitura — descobre SPA, campos e template |
| `importar_ferias.py` | Script principal — lê a planilha e dispara os fluxos |

## Passo 0 — criar seu config.py

```bash
cp config.example.py config.py
```

Edite `config.py` e cole o `WEBHOOK_URL` do seu portal Bitrix24. Esse arquivo
está no `.gitignore` e nunca deve ser commitado - ele contém o token de
acesso ao seu portal.

## Passo 1 — instalar dependências

```bash
pip install -r requirements.txt
```

## Passo 2 — descobrir os IDs (só leitura, não altera nada)

```bash
# 1. Achar o entityTypeId da SPA "Colaboradores"
python descobrir.py spas
```

Procure na saída a linha com `title` = "Colaboradores" (ou o nome exato que
vocês deram à SPA) e anote o `entityTypeId`.

```bash
# 2. Conferir o campo que guarda o nome do colaborador nessa SPA
python descobrir.py campos <ENTITY_TYPE_ID>
```

Na maioria dos casos é o campo `title`. Se o nome estiver em outro campo
(ex.: um campo customizado `ufCrm6_...`), anote a chave certa.

```bash
# 3. Achar o TEMPLATE_ID do fluxo de trabalho e os "codes" dos parâmetros
python descobrir.py templates <ENTITY_TYPE_ID>
```

Isso lista os fluxos de trabalho vinculados a essa SPA, com os parâmetros
de entrada. Anote:
- o `TEMPLATE_ID` do fluxo certo (o de registrar férias);
- o `code` do parâmetro de data de início e o de data de fim (não é o nome
  bonito que aparece pro usuário, é o code interno, tipo `Parameter0` ou
  `DataInicio`);
- o `tipo` de cada parâmetro (`date` ou `datetime`) — isso ajuda a confirmar
  o formato de data esperado.

```bash
# 4. (opcional) Conferir uma amostra de colaboradores
python descobrir.py colaboradores <ENTITY_TYPE_ID> --limite 20
```

## Passo 3 — preencher `config.py`

Abra `config.py` e preencha:

```python
ENTITY_TYPE_ID_COLABORADOR = 1058   # o que você achou no passo 2.1
CAMPO_NOME_COLABORADOR = "title"    # o que você achou no passo 2.2
TEMPLATE_ID_FERIAS = 37             # o que você achou no passo 2.3
PARAM_DATA_INICIO = "..."           # code do parâmetro de início
PARAM_DATA_FIM = "..."              # code do parâmetro de fim
```

## Passo 4 — rodar em modo relatório (dry-run, não mexe em nada)

```bash
python importar_ferias.py FE_RIAS_2026.xlsx
```

Isso gera `relatorio.csv` com, para cada linha da planilha:
- se o nome bateu **exato**, **aproximado** (parecido, tipo "Hass" vs "Haas"),
  **ambíguo** (dois colaboradores com nome igual) ou **não encontrado**;
- qual card do Bitrix foi encontrado e o ID dele;
- a similaridade do match aproximado.

**Importante:** só linhas com match **exato** são executadas de verdade.
Match aproximado, ambíguo ou não encontrado nunca disparam o fluxo sozinhos —
revise o `relatorio.csv`, corrija o nome na planilha (ou no Bitrix) e rode de
novo até virar "exato".

## Passo 5 — testar em UM colaborador antes de rodar tudo

```bash
python importar_ferias.py FE_RIAS_2026.xlsx --linha 2 --executar
```

(`--linha 2` é a primeira linha de dados da planilha, ou seja, a linha 2 do
Excel). Confira no card de Férias criado no Bitrix se as datas ficaram
certas. Se estiverem erradas (por exemplo, mês e dia trocados), ajuste
`FORMATO_DATA_BIZPROC` em `config.py` e teste de novo antes de rodar o lote
inteiro.

## Passo 6 — rodar para todo mundo

```bash
python importar_ferias.py FE_RIAS_2026.xlsx --executar
```

Vai pedir para digitar `CONFIRMAR` antes de disparar de verdade. No final,
`relatorio.csv` traz o resultado de cada linha (`OK - workflow <id>` ou o
erro retornado pelo Bitrix).

## Observações técnicas

- `bizproc.workflow.start` **não pode ser chamado dentro de um batch** (a
  própria API do Bitrix24 bloqueia isso com `ERROR_BATCH_METHOD_NOT_ALLOWED`),
  por isso cada colaborador dispara uma chamada HTTP individual, com uma
  pequena pausa entre elas.
- O `DOCUMENT_ID` usado para SPAs é
  `["crm", "Bitrix\\Crm\\Integration\\BizProc\\Document\\Dynamic", "DYNAMIC_{entityTypeId}_{itemId}"]`.
- A planilha traz as datas como texto (`"Ter, 12/01/2027"`), não como célula
  de data de verdade — o script já remove o prefixo do dia da semana e
  interpreta `DD/MM/AAAA` antes de reformatar para o Bitrix.
- As duas últimas linhas da planilha ("Resumo"/"Total") são ignoradas
  automaticamente.
