# -*- coding: utf-8 -*-
"""
Script de descoberta - roda só leituras (nada é criado ou alterado no Bitrix24).

Uso:
    python descobrir.py spas
        -> lista todas as SPAs (Smart Process Automation) do portal, com o
           entityTypeId de cada uma. Procure "Colaboradores" e "Férias".

    python descobrir.py campos <ENTITY_TYPE_ID>
        -> lista os campos disponíveis nos itens dessa SPA (útil pra achar
           o campo que guarda o nome do colaborador).

    python descobrir.py templates <ENTITY_TYPE_ID>
        -> lista os templates de fluxo de trabalho vinculados a essa SPA,
           incluindo os parâmetros de entrada (code, tipo, nome exibido).

    python descobrir.py colaboradores <ENTITY_TYPE_ID> [--limite 10]
        -> mostra uma amostra dos itens (colaboradores) dessa SPA, pra
           conferir como o nome aparece de fato no Bitrix.
"""
import argparse
import json
import sys

from bitrix_client import BitrixClient, BitrixError
import config


def cmd_spas(client):
    tipos = client.call("crm.type.list", {"filter": {}})
    tipos = tipos.get("types", tipos) if isinstance(tipos, dict) else tipos
    print(f"{'entityTypeId':<14} {'title':<40} code")
    print("-" * 70)
    for t in tipos:
        print(f"{t.get('entityTypeId'):<14} {t.get('title', ''):<40} {t.get('code', '')}")


def cmd_campos(client, entity_type_id):
    resultado = client.call("crm.item.fields", {"entityTypeId": entity_type_id})
    campos = resultado.get("fields", {})
    print(f"{'chave (usar no código)':<30} {'type':<12} title")
    print("-" * 70)
    for chave, info in campos.items():
        print(f"{chave:<30} {info.get('type', ''):<12} {info.get('title', '')}")


def cmd_templates(client, entity_type_id):
    # A API devolve DOCUMENT_TYPE como array (ex.:
    # ['crm', 'Bitrix\\Crm\\Integration\\BizProc\\Document\\Dynamic', 'DYNAMIC_1038']),
    # então filtrar DOCUMENT_TYPE como string simples nunca bate - por isso
    # buscamos todos os templates de CRM e filtramos localmente.
    document_type = f"DYNAMIC_{entity_type_id}"
    todos = client.call(
        "bizproc.workflow.template.list",
        {
            "select": ["ID", "NAME", "MODULE_ID", "ENTITY", "DOCUMENT_TYPE", "PARAMETERS", "AUTO_EXECUTE"],
            "filter": {"MODULE_ID": "crm"},
        },
    )
    templates = [t for t in todos if document_type in (t.get("DOCUMENT_TYPE") or [])]
    if not templates:
        print(f"Nenhum template encontrado para DOCUMENT_TYPE={document_type}.")
        print("Confira se o entityTypeId está certo (rode 'descobrir.py spas').")
        return

    for tpl in templates:
        print("=" * 70)
        print(f"TEMPLATE_ID: {tpl.get('ID')}   NOME: {tpl.get('NAME')}")
        params = tpl.get("PARAMETERS") or {}
        if not params:
            print("  (esse template não tem parâmetros de entrada)")
            continue
        print("  Parâmetros de entrada:")
        for code, info in params.items():
            if isinstance(info, dict):
                tipo = info.get("Type", info.get("type", "?"))
                nome = info.get("Name", info.get("name", ""))
                default = info.get("Default", info.get("default", ""))
                print(f"    code={code!r:<25} tipo={tipo:<12} nome={nome!r}  default={default!r}")
            else:
                print(f"    code={code!r}  {info!r}")


def cmd_colaboradores(client, entity_type_id, limite):
    resultado = client.call(
        "crm.item.list",
        {
            "entityTypeId": entity_type_id,
            "select": ["id", "title"],
            "start": 0,
        },
    )
    itens = resultado.get("items", [])[:limite]
    print(f"{'id':<8} title")
    print("-" * 50)
    for item in itens:
        print(f"{item.get('id'):<8} {item.get('title')}")
    print(f"\n(mostrando até {limite} de possivelmente mais itens - use crm.item.list com paginação pra ver todos)")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="comando", required=True)

    sub.add_parser("spas")

    p_campos = sub.add_parser("campos")
    p_campos.add_argument("entity_type_id", type=int)

    p_templates = sub.add_parser("templates")
    p_templates.add_argument("entity_type_id", type=int)

    p_colab = sub.add_parser("colaboradores")
    p_colab.add_argument("entity_type_id", type=int)
    p_colab.add_argument("--limite", type=int, default=10)

    args = parser.parse_args()
    client = BitrixClient(config.WEBHOOK_URL)

    try:
        if args.comando == "spas":
            cmd_spas(client)
        elif args.comando == "campos":
            cmd_campos(client, args.entity_type_id)
        elif args.comando == "templates":
            cmd_templates(client, args.entity_type_id)
        elif args.comando == "colaboradores":
            cmd_colaboradores(client, args.entity_type_id, args.limite)
    except BitrixError as exc:
        print(f"Erro do Bitrix24: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
