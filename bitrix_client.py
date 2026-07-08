# -*- coding: utf-8 -*-
"""
Cliente simples para o REST API do Bitrix24 via webhook de entrada.

Não usa nenhuma biblioteca de terceiros além do 'requests'.
"""
import time
import requests


class BitrixError(Exception):
    """Erro retornado pela API do Bitrix24 (campo 'error' na resposta)."""
    pass


class BitrixClient:
    def __init__(self, webhook_url, timeout=30, pausa_entre_chamadas=0.4):
        # garante que a URL termina com "/"
        self.webhook_url = webhook_url.rstrip("/") + "/"
        self.timeout = timeout
        self.pausa = pausa_entre_chamadas

    # ------------------------------------------------------------------
    # Chamada "crua": devolve o dict completo da resposta (result/next/erro)
    # ------------------------------------------------------------------
    def _post(self, metodo, params, tentativas=6):
        url = self.webhook_url + metodo
        ultimo_erro = None

        for tentativa in range(1, tentativas + 1):
            try:
                resp = requests.post(url, json=params, timeout=self.timeout)
            except requests.RequestException as exc:
                ultimo_erro = exc
                time.sleep(1.5 * tentativa)
                continue

            # Limite de chamadas por segundo / operating limit do Bitrix24
            if resp.status_code == 503:
                time.sleep(2 * tentativa)
                continue

            try:
                data = resp.json()
            except ValueError:
                raise BitrixError(
                    f"Resposta inválida (status {resp.status_code}) para {metodo}: "
                    f"{resp.text[:300]!r}"
                )

            if data.get("error") in ("QUERY_LIMIT_EXCEEDED", "OVERLOAD_LIMIT"):
                time.sleep(2 * tentativa)
                continue

            time.sleep(self.pausa)
            return data

        raise BitrixError(
            f"Falha ao chamar {metodo} após {tentativas} tentativas. "
            f"Último erro de transporte: {ultimo_erro}"
        )

    # ------------------------------------------------------------------
    # Chamada simples: devolve só o campo 'result', lançando erro se houver
    # ------------------------------------------------------------------
    def call(self, metodo, params=None):
        data = self._post(metodo, params or {})
        if "error" in data:
            raise BitrixError(f"{metodo} -> {data.get('error')}: {data.get('error_description')}")
        return data["result"]

    # ------------------------------------------------------------------
    # Pagina métodos *.list automaticamente usando o campo 'next'
    # ------------------------------------------------------------------
    def list_all(self, metodo, params=None, items_key="items"):
        params = dict(params or {})
        start = 0
        saida = []

        while True:
            params["start"] = start
            data = self._post(metodo, params)
            if "error" in data:
                raise BitrixError(f"{metodo} -> {data.get('error')}: {data.get('error_description')}")

            result = data["result"]
            if isinstance(result, dict) and items_key in result:
                itens = result[items_key]
            elif isinstance(result, list):
                itens = result
            else:
                itens = []

            saida.extend(itens)

            proximo = data.get("next")
            if proximo is None:
                break
            start = proximo

        return saida
