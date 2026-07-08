# -*- coding: utf-8 -*-
"""
Configuração do importador de férias.

Passo a passo:
1. Copie este arquivo para `config.py` (que fica de fora do git, veja .gitignore).
2. Rode `python descobrir.py spas` para achar o ENTITY_TYPE_ID_COLABORADOR.
3. Rode `python descobrir.py campos <ENTITY_TYPE_ID_COLABORADOR>` para achar
   o nome do campo que guarda o nome do colaborador (normalmente "title").
4. Rode `python descobrir.py templates <ENTITY_TYPE_ID_COLABORADOR>` para achar
   o TEMPLATE_ID do fluxo de trabalho e os "codes" dos parâmetros de data.
5. Preencha as constantes abaixo com o que for encontrado.
"""

# Webhook de entrada (permissões crm + bizproc) - NUNCA cole o valor real
# aqui, isso é o config.example.py que vai para o git.
WEBHOOK_URL = "https://SEU-PORTAL.bitrix24.com.br/rest/SEU_USER_ID/SEU_TOKEN/"

# entityTypeId da SPA "Colaboradores" (descobrir com `descobrir.py spas`)
ENTITY_TYPE_ID_COLABORADOR = None

# Nome do campo da SPA Colaborador que contém o nome completo do colaborador
# (na maioria das SPAs é "title", mas confirme com `descobrir.py campos <id>`)
CAMPO_NOME_COLABORADOR = "title"

# ID do template do fluxo de trabalho que registra as férias
# (confirmar com `descobrir.py templates <id>`)
TEMPLATE_ID_FERIAS = None

# "codes" dos parâmetros do fluxo de trabalho. No designer eles aparecem como
# {=Template:dataInicio} e {=Template:dataFim} - o code real (sem o prefixo
# "Template:", que é só a sintaxe de referência do designer) é dataInicio/dataFim.
# CONFIRMAR com `descobrir.py templates <id>` antes de rodar de verdade.
PARAM_DATA_INICIO = "dataInicio"
PARAM_DATA_FIM = "dataFim"

# Formato de data que o parâmetro do fluxo espera. Para parâmetros do tipo
# "Data" a API REST do Bitrix24 usa ISO 8601 (YYYY-MM-DD) - veja
# https://apidocs.bitrix24.com/api-reference/data-types.html. Teste sempre
# numa linha só (`--linha 2 --executar`) antes de confiar no formato.
FORMATO_DATA_BIZPROC = "%Y-%m-%d"
# FORMATO_DATA_BIZPROC = "%d.%m.%Y"
# FORMATO_DATA_BIZPROC = "%d.%m.%Y %H:%M:%S"

# Limiar de similaridade (0 a 1) para aceitar um "match" aproximado de nome
# como candidato. Nunca é executado automaticamente - só entra no relatório
# de revisão manual.
LIMIAR_SIMILARIDADE = 0.82

# Pausa (em segundos) entre cada chamada à API do Bitrix24. O limite comum
# de portais Bitrix24 é 2 requisições/segundo (intervalo mínimo de 0.5s);
# usamos uma folga acima disso para não esbarrar no limite.
PAUSA_ENTRE_CHAMADAS = 0.6
