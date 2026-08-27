# -*- coding: utf-8 -*-
"""Leiaute FEBRABAN CNAB 240 (cobrança — arquivo de retorno).

Todo campo é definido por posição FIXA (1-based, inclusiva nas duas pontas),
como manda o manual da FEBRABAN. Aqui ficam as fatias e os conversores de
tipo: no CNAB não existe vírgula, aspas nem separador — número vem com zeros
à esquerda e valor monetário vem em CENTAVOS (2 casas implícitas).
"""
from __future__ import annotations

import datetime

TAMANHO_LINHA = 240

# Tipos de registro (posição 8 de toda linha)
REG_HEADER_ARQUIVO = "0"
REG_HEADER_LOTE = "1"
REG_DETALHE = "3"
REG_TRAILER_LOTE = "5"
REG_TRAILER_ARQUIVO = "9"

# Códigos de movimento de retorno (posições 16-17 dos segmentos T/U)
MOV_ENTRADA_CONFIRMADA = "02"
MOV_LIQUIDACAO = "06"
MOV_BAIXA = "09"
MOV_DEBITO_TARIFAS = "28"

DESCRICAO_MOVIMENTO = {
    MOV_ENTRADA_CONFIRMADA: "entrada confirmada",
    MOV_LIQUIDACAO: "liquidação",
    MOV_BAIXA: "baixa",
    MOV_DEBITO_TARIFAS: "débito de tarifas",
}


class ErroLeiaute(ValueError):
    """Erro de leiaute: linha, campo ou valor fora do padrão CNAB 240."""

    def __init__(self, mensagem, numero_linha=None):
        self.numero_linha = numero_linha
        if numero_linha is not None:
            mensagem = f"linha {numero_linha}: {mensagem}"
        super().__init__(mensagem)


def fatia(linha: str, inicio: int, fim: int) -> str:
    """Recorta o campo entre as posições 1-based `inicio` e `fim` (inclusivas)."""
    return linha[inicio - 1 : fim]


def texto(linha: str, inicio: int, fim: int) -> str:
    """Campo alfanumérico: recorta e tira os espaços de preenchimento à direita."""
    return fatia(linha, inicio, fim).rstrip()


def numero(linha: str, inicio: int, fim: int, numero_linha=None) -> int:
    """Campo numérico: zeros à esquerda, sem sinal, sem separador."""
    bruto = fatia(linha, inicio, fim)
    if not bruto.isdigit():
        raise ErroLeiaute(
            f"campo numérico nas posições {inicio}-{fim} contém {bruto!r}",
            numero_linha,
        )
    return int(bruto)


def centavos(linha: str, inicio: int, fim: int, numero_linha=None) -> int:
    """Valor monetário CNAB: inteiro em centavos (duas casas implícitas).

    '000000000012345' significa R$ 123,45 — não existe vírgula no arquivo.
    """
    return numero(linha, inicio, fim, numero_linha)


def data_ddmmaaaa(linha: str, inicio: int, fim: int, numero_linha=None):
    """Data no formato DDMMAAAA. Campo zerado significa 'sem data' (None)."""
    bruto = fatia(linha, inicio, fim)
    if not bruto.isdigit():
        raise ErroLeiaute(
            f"campo de data nas posições {inicio}-{fim} contém {bruto!r}",
            numero_linha,
        )
    if int(bruto) == 0:
        return None
    dia, mes, ano = int(bruto[0:2]), int(bruto[2:4]), int(bruto[4:8])
    try:
        return datetime.date(ano, mes, dia)
    except ValueError as exc:
        raise ErroLeiaute(f"data inválida {bruto!r}: {exc}", numero_linha) from exc


def formata_reais(valor_centavos: int) -> str:
    """Centavos → 'R$ 1.234,56' (pt-BR), só para exibição."""
    sinal = "-" if valor_centavos < 0 else ""
    valor_centavos = abs(valor_centavos)
    reais, cent = divmod(valor_centavos, 100)
    inteiro = f"{reais:,}".replace(",", ".")
    return f"{sinal}R$ {inteiro},{cent:02d}"
