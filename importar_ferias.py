# -*- coding: utf-8 -*-
"""
Importador em lote de férias para o Bitrix24.

Fluxo:
  1. Lê a planilha (Nome, Data de início, Data de término).
  2. Busca todos os colaboradores da SPA "Colaboradores" no Bitrix24.
  3. Casa o nome da planilha com o nome no Bitrix (exato ou aproximado).
  4. Por padrão só GERA UM RELATÓRIO (dry-run) - nada é criado no Bitrix.
  5. Só dispara os fluxos de trabalho de verdade se você passar --executar
     E digitar "CONFIRMAR" quando for perguntado.

Exemplos de uso:
    # 1) Ver o relatório de matches, sem mexer em nada:
    python importar_ferias.py FE_RIAS_2026.xlsx

    # 2) Testar em uma linha só (linha 2 = primeiro colaborador da planilha):
    python importar_ferias.py FE_RIAS_2026.xlsx --linha 2 --executar

    # 3) Rodar de verdade para todo mundo que deu match exato:
    python importar_ferias.py FE_RIAS_2026.xlsx --executar
"""
import argparse
import csv
import datetime
import difflib
import re
import sys
import unicodedata

import openpyxl

from bitrix_client import BitrixClient, BitrixError
import config


PREFIXO_DIA_SEMANA = re.compile(r"^\s*[A-Za-zÀ-ÿ]{3}\s*,\s*", re.UNICODE)
LINHAS_IGNORAR = {"resumo", "total", "totais"}


# ----------------------------------------------------------------------
# Leitura e limpeza da planilha
# ----------------------------------------------------------------------
def parse_data_planilha(valor):
    """Aceita tanto texto 'Ter, 12/01/2027' quanto célula já formatada como data."""
    if valor is None:
        return None
    if isinstance(valor, datetime.datetime):
        return valor.date()
    if isinstance(valor, datetime.date):
        return valor

    texto = str(valor).strip()
    texto = PREFIXO_DIA_SEMANA.sub("", texto)
    return datetime.datetime.strptime(texto, "%d/%m/%Y").date()


def ler_planilha(caminho):
    wb = openpyxl.load_workbook(caminho, data_only=True)
    ws = wb.active

    linhas = []
    for idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        nome, data_ini_raw, data_fim_raw = (row + (None, None, None))[:3]

        if nome is None or str(nome).strip() == "":
            continue
        if str(nome).strip().lower() in LINHAS_IGNORAR:
            continue

        try:
            data_ini = parse_data_planilha(data_ini_raw)
            data_fim = parse_data_planilha(data_fim_raw)
        except ValueError as exc:
            print(f"[linha {idx}] AVISO: não consegui interpretar as datas ({data_ini_raw!r} / {data_fim_raw!r}): {exc}")
            data_ini = data_fim = None

        linhas.append(
            {
                "linha": idx,
                "nome": str(nome).strip(),
                "data_inicio": data_ini,
                "data_fim": data_fim,
            }
        )
    return linhas


# ----------------------------------------------------------------------
# Normalização e matching de nomes
# ----------------------------------------------------------------------
def normalizar_nome(nome):
    if not nome:
        return ""
    nome = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode("ascii")
    nome = nome.lower().strip()
    nome = re.sub(r"\s+", " ", nome)
    return nome


def carregar_colaboradores(client):
    itens = client.list_all(
        "crm.item.list",
        {
            "entityTypeId": config.ENTITY_TYPE_ID_COLABORADOR,
            "select": ["id", config.CAMPO_NOME_COLABORADOR],
        },
    )

    por_nome_normalizado = {}
    for item in itens:
        nome_original = item.get(config.CAMPO_NOME_COLABORADOR, "") or ""
        chave = normalizar_nome(nome_original)
        por_nome_normalizado.setdefault(chave, []).append((item["id"], nome_original))
    return por_nome_normalizado


def casar_nome(nome_planilha, indice_colaboradores):
    chave = normalizar_nome(nome_planilha)

    # 1) match exato
    candidatos = indice_colaboradores.get(chave)
    if candidatos:
        if len(candidatos) == 1:
            colaborador_id, nome_bitrix = candidatos[0]
            return {"tipo": "exato", "id": colaborador_id, "nome_bitrix": nome_bitrix, "similaridade": 1.0}
        else:
            # mais de um colaborador com o mesmo nome normalizado -> não decide sozinho
            return {"tipo": "ambiguo", "id": None, "nome_bitrix": "; ".join(n for _, n in candidatos), "similaridade": 1.0}

    # 2) match aproximado (nunca é executado automaticamente)
    chaves = list(indice_colaboradores.keys())
    proximos = difflib.get_close_matches(chave, chaves, n=1, cutoff=config.LIMIAR_SIMILARIDADE)
    if proximos:
        melhor_chave = proximos[0]
        similaridade = difflib.SequenceMatcher(None, chave, melhor_chave).ratio()
        colaborador_id, nome_bitrix = indice_colaboradores[melhor_chave][0]
        return {"tipo": "aproximado", "id": colaborador_id, "nome_bitrix": nome_bitrix, "similaridade": round(similaridade, 3)}

    return {"tipo": "nao_encontrado", "id": None, "nome_bitrix": "", "similaridade": 0.0}


# ----------------------------------------------------------------------
# Disparo do fluxo de trabalho
# ----------------------------------------------------------------------
def montar_document_id(colaborador_id):
    return [
        "crm",
        "Bitrix\\Crm\\Integration\\BizProc\\Document\\Dynamic",
        f"DYNAMIC_{config.ENTITY_TYPE_ID_COLABORADOR}_{colaborador_id}",
    ]


def iniciar_fluxo_ferias(client, colaborador_id, data_inicio, data_fim):
    params = {
        "TEMPLATE_ID": config.TEMPLATE_ID_FERIAS,
        "DOCUMENT_ID": montar_document_id(colaborador_id),
        "PARAMETERS": {
            config.PARAM_DATA_INICIO: data_inicio.strftime(config.FORMATO_DATA_BIZPROC),
            config.PARAM_DATA_FIM: data_fim.strftime(config.FORMATO_DATA_BIZPROC),
        },
    }
    # OBS: bizproc.workflow.start NÃO pode ser chamado dentro de um batch
    # (a própria API do Bitrix24 bloqueia isso), por isso cada linha
    # dispara uma chamada HTTP individual.
    workflow_id = client.call("bizproc.workflow.start", params)
    return workflow_id


# ----------------------------------------------------------------------
# Relatório
# ----------------------------------------------------------------------
def gerar_relatorio(linhas_processadas, caminho_saida):
    campos = [
        "linha", "nome_planilha", "data_inicio", "data_fim",
        "match", "nome_bitrix", "colaborador_id", "similaridade",
        "resultado",
    ]
    with open(caminho_saida, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=campos)
        writer.writeheader()
        for linha in linhas_processadas:
            writer.writerow(linha)


def imprimir_resumo(linhas_processadas):
    contagem = {}
    for linha in linhas_processadas:
        contagem[linha["match"]] = contagem.get(linha["match"], 0) + 1

    print("\nResumo do casamento de nomes:")
    for tipo in ("exato", "aproximado", "ambiguo", "nao_encontrado"):
        if tipo in contagem:
            print(f"  {tipo:<15}: {contagem[tipo]}")

    if "aproximado" in contagem or "ambiguo" in contagem or "nao_encontrado" in contagem:
        print(
            "\n  -> Linhas 'aproximado', 'ambiguo' e 'nao_encontrado' NUNCA são executadas\n"
            "     automaticamente. Revise o relatorio.csv e corrija o nome na planilha\n"
            "     (ou rode de novo só a linha específica com --linha) até virar 'exato'."
        )


# ----------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("planilha", help="Caminho para o arquivo .xlsx")
    parser.add_argument("--linha", type=int, default=None, help="Processar só esta linha da planilha (número da linha do Excel, ex.: 2)")
    parser.add_argument("--pular-linha", type=int, action="append", default=None, help="Excluir esta linha do processamento (pode repetir a flag para excluir várias)")
    parser.add_argument("--executar", action="store_true", help="Disparar de verdade o fluxo de trabalho (senão só gera relatório)")
    parser.add_argument("--saida", default="relatorio.csv", help="Nome do arquivo de relatório CSV")
    args = parser.parse_args()

    if config.ENTITY_TYPE_ID_COLABORADOR is None or config.TEMPLATE_ID_FERIAS is None:
        print(
            "ERRO: config.py ainda não foi preenchido.\n"
            "Rode 'python descobrir.py spas' e 'python descobrir.py templates <id>' primeiro,\n"
            "e preencha ENTITY_TYPE_ID_COLABORADOR / TEMPLATE_ID_FERIAS em config.py."
        )
        sys.exit(1)

    print(f"Lendo planilha: {args.planilha}")
    linhas = ler_planilha(args.planilha)
    print(f"  {len(linhas)} colaboradores encontrados na planilha.")

    if args.linha is not None:
        linhas = [l for l in linhas if l["linha"] == args.linha]
        if not linhas:
            print(f"Não encontrei a linha {args.linha} na planilha.")
            sys.exit(1)

    if args.pular_linha:
        linhas = [l for l in linhas if l["linha"] not in args.pular_linha]

    client = BitrixClient(config.WEBHOOK_URL, pausa_entre_chamadas=config.PAUSA_ENTRE_CHAMADAS)

    print("Buscando colaboradores cadastrados no Bitrix24...")
    indice_colaboradores = carregar_colaboradores(client)
    total_colaboradores = sum(len(v) for v in indice_colaboradores.values())
    print(f"  {total_colaboradores} colaboradores carregados do Bitrix24.")

    if args.executar:
        print("\n*** MODO EXECUÇÃO ***")
        print(f"Isso vai iniciar de verdade o fluxo de trabalho (TEMPLATE_ID={config.TEMPLATE_ID_FERIAS})")
        print(f"para até {len(linhas)} colaborador(es) com match EXATO.")
        resposta = input('Digite "CONFIRMAR" para prosseguir: ').strip()
        if resposta != "CONFIRMAR":
            print("Cancelado. Nada foi executado.")
            sys.exit(0)

    linhas_processadas = []
    for linha in linhas:
        match = casar_nome(linha["nome"], indice_colaboradores)
        registro = {
            "linha": linha["linha"],
            "nome_planilha": linha["nome"],
            "data_inicio": linha["data_inicio"].isoformat() if linha["data_inicio"] else "",
            "data_fim": linha["data_fim"].isoformat() if linha["data_fim"] else "",
            "match": match["tipo"],
            "nome_bitrix": match["nome_bitrix"],
            "colaborador_id": match["id"] or "",
            "similaridade": match["similaridade"],
            "resultado": "",
        }

        pode_executar = (
            args.executar
            and match["tipo"] == "exato"
            and linha["data_inicio"] is not None
            and linha["data_fim"] is not None
        )

        if pode_executar:
            try:
                workflow_id = iniciar_fluxo_ferias(client, match["id"], linha["data_inicio"], linha["data_fim"])
                registro["resultado"] = f"OK - workflow {workflow_id}"
                print(f"[linha {linha['linha']}] {linha['nome']} -> OK (workflow {workflow_id})")
            except BitrixError as exc:
                registro["resultado"] = f"ERRO: {exc}"
                print(f"[linha {linha['linha']}] {linha['nome']} -> ERRO: {exc}")
        elif args.executar and match["tipo"] == "exato" and (linha["data_inicio"] is None or linha["data_fim"] is None):
            registro["resultado"] = "PULADO - data inválida na planilha"
            print(f"[linha {linha['linha']}] {linha['nome']} -> pulado (data inválida)")
        elif args.executar:
            registro["resultado"] = "PULADO - sem match exato"
            print(f"[linha {linha['linha']}] {linha['nome']} -> pulado ({match['tipo']}, revisar manualmente)")

        linhas_processadas.append(registro)

    gerar_relatorio(linhas_processadas, args.saida)
    print(f"\nRelatório salvo em: {args.saida}")
    imprimir_resumo(linhas_processadas)


if __name__ == "__main__":
    main()
