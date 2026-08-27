# -*- coding: utf-8 -*-
"""Parser do arquivo de RETORNO CNAB 240 (cobrança).

Implementa o essencial do leiaute FEBRABAN:

* header e trailer de ARQUIVO (registros 0 e 9);
* header e trailer de LOTE (registros 1 e 5);
* segmentos de detalhe T e U — sempre em par, T primeiro;
* validação de sequência dos registros de detalhe;
* validação das somas e contagens declaradas nos trailers.

Nada de biblioteca externa: é string, posição fixa e disciplina.
"""
from __future__ import annotations

import dataclasses
import datetime

from . import leiaute as lt
from .leiaute import ErroLeiaute


@dataclasses.dataclass
class HeaderArquivo:
    banco: str
    nome_banco: str
    nome_empresa: str
    data_geracao: datetime.date | None


@dataclasses.dataclass
class TrailerLote:
    qtd_registros: int
    qtd_titulos: int
    soma_valores: int  # centavos


@dataclasses.dataclass
class TrailerArquivo:
    qtd_lotes: int
    qtd_registros: int


@dataclasses.dataclass
class Evento:
    """Um par T/U do retorno: uma ocorrência sobre um título."""

    nosso_numero: str
    seu_numero: str
    codigo_movimento: str
    vencimento: datetime.date | None
    valor_nominal: int  # centavos
    valor_tarifa: int  # centavos
    juros_multa: int  # centavos
    desconto: int  # centavos
    valor_pago: int  # centavos
    valor_liquido: int  # centavos
    data_ocorrencia: datetime.date | None
    data_credito: datetime.date | None

    @property
    def descricao_movimento(self) -> str:
        return lt.DESCRICAO_MOVIMENTO.get(
            self.codigo_movimento, f"movimento {self.codigo_movimento}"
        )


@dataclasses.dataclass
class RetornoCnab240:
    header: HeaderArquivo
    eventos: list[Evento]
    trailer_lote: TrailerLote
    trailer_arquivo: TrailerArquivo
    total_linhas: int


def _parse_header_arquivo(linha: str, n: int) -> HeaderArquivo:
    return HeaderArquivo(
        banco=lt.fatia(linha, 1, 3),
        nome_banco=lt.texto(linha, 103, 132),
        nome_empresa=lt.texto(linha, 73, 102),
        data_geracao=lt.data_ddmmaaaa(linha, 144, 151, n),
    )


def _parse_segmento_t(linha: str, n: int) -> dict:
    return {
        "codigo_movimento": lt.fatia(linha, 16, 17),
        "nosso_numero": lt.texto(linha, 38, 57),
        "seu_numero": lt.texto(linha, 106, 130),
        "vencimento": lt.data_ddmmaaaa(linha, 74, 81, n),
        "valor_nominal": lt.centavos(linha, 82, 96, n),
        "valor_tarifa": lt.centavos(linha, 199, 213, n),
    }


def _parse_segmento_u(linha: str, n: int) -> dict:
    return {
        "juros_multa": lt.centavos(linha, 18, 32, n),
        "desconto": lt.centavos(linha, 33, 47, n),
        "valor_pago": lt.centavos(linha, 78, 92, n),
        "valor_liquido": lt.centavos(linha, 93, 107, n),
        "data_ocorrencia": lt.data_ddmmaaaa(linha, 138, 145, n),
        "data_credito": lt.data_ddmmaaaa(linha, 146, 153, n),
    }


def _parse_trailer_lote(linha: str, n: int) -> TrailerLote:
    return TrailerLote(
        qtd_registros=lt.numero(linha, 18, 23, n),
        qtd_titulos=lt.numero(linha, 24, 29, n),
        soma_valores=lt.centavos(linha, 30, 46, n),
    )


def _parse_trailer_arquivo(linha: str, n: int) -> TrailerArquivo:
    return TrailerArquivo(
        qtd_lotes=lt.numero(linha, 18, 23, n),
        qtd_registros=lt.numero(linha, 24, 29, n),
    )


def parse_retorno(conteudo: str) -> RetornoCnab240:
    """Parseia o texto completo de um arquivo .RET e valida a estrutura.

    Levanta ``ErroLeiaute`` na primeira inconsistência: linha com tamanho
    errado, segmento fora de ordem, sequencial quebrado ou trailer cuja
    contagem/soma não bate com o que foi lido.
    """
    linhas = [l for l in conteudo.splitlines() if l.strip()]
    if not linhas:
        raise ErroLeiaute("arquivo vazio")

    header: HeaderArquivo | None = None
    trailer_lote: TrailerLote | None = None
    trailer_arquivo: TrailerArquivo | None = None
    eventos: list[Evento] = []
    qtd_lotes = 0
    registros_no_lote = 0
    dentro_de_lote = False
    t_pendente: dict | None = None
    ultimo_sequencial = 0

    for n, linha in enumerate(linhas, start=1):
        if len(linha) != lt.TAMANHO_LINHA:
            raise ErroLeiaute(
                f"esperava {lt.TAMANHO_LINHA} posições, veio {len(linha)}", n
            )
        tipo = lt.fatia(linha, 8, 8)

        if tipo == lt.REG_HEADER_ARQUIVO:
            if n != 1:
                raise ErroLeiaute("header de arquivo fora da primeira linha", n)
            header = _parse_header_arquivo(linha, n)

        elif tipo == lt.REG_HEADER_LOTE:
            if dentro_de_lote:
                raise ErroLeiaute("header de lote dentro de outro lote", n)
            dentro_de_lote = True
            qtd_lotes += 1
            registros_no_lote = 1
            ultimo_sequencial = 0

        elif tipo == lt.REG_DETALHE:
            if not dentro_de_lote:
                raise ErroLeiaute("registro de detalhe fora de lote", n)
            registros_no_lote += 1
            sequencial = lt.numero(linha, 9, 13, n)
            if sequencial != ultimo_sequencial + 1:
                raise ErroLeiaute(
                    f"sequencial fora de ordem: esperava {ultimo_sequencial + 1}, "
                    f"veio {sequencial}",
                    n,
                )
            ultimo_sequencial = sequencial
            segmento = lt.fatia(linha, 14, 14)
            if segmento == "T":
                if t_pendente is not None:
                    raise ErroLeiaute("segmento T sem o segmento U do par anterior", n)
                t_pendente = _parse_segmento_t(linha, n)
            elif segmento == "U":
                if t_pendente is None:
                    raise ErroLeiaute("segmento U sem segmento T anterior", n)
                dados_u = _parse_segmento_u(linha, n)
                eventos.append(Evento(**t_pendente, **dados_u))
                t_pendente = None
            else:
                raise ErroLeiaute(f"segmento desconhecido {segmento!r}", n)

        elif tipo == lt.REG_TRAILER_LOTE:
            if not dentro_de_lote:
                raise ErroLeiaute("trailer de lote sem header de lote", n)
            if t_pendente is not None:
                raise ErroLeiaute("lote terminou com segmento T sem par U", n)
            registros_no_lote += 1
            trailer_lote = _parse_trailer_lote(linha, n)
            _valida_trailer_lote(trailer_lote, registros_no_lote, eventos, n)
            dentro_de_lote = False

        elif tipo == lt.REG_TRAILER_ARQUIVO:
            if dentro_de_lote:
                raise ErroLeiaute("trailer de arquivo com lote aberto", n)
            trailer_arquivo = _parse_trailer_arquivo(linha, n)
            if n != len(linhas):
                raise ErroLeiaute("trailer de arquivo antes do fim do arquivo", n)
            if trailer_arquivo.qtd_lotes != qtd_lotes:
                raise ErroLeiaute(
                    f"trailer declara {trailer_arquivo.qtd_lotes} lotes, "
                    f"arquivo tem {qtd_lotes}",
                    n,
                )
            if trailer_arquivo.qtd_registros != len(linhas):
                raise ErroLeiaute(
                    f"trailer declara {trailer_arquivo.qtd_registros} registros, "
                    f"arquivo tem {len(linhas)}",
                    n,
                )
        else:
            raise ErroLeiaute(f"tipo de registro desconhecido {tipo!r}", n)

    if header is None:
        raise ErroLeiaute("arquivo sem header de arquivo (registro 0)")
    if trailer_arquivo is None:
        raise ErroLeiaute("arquivo sem trailer de arquivo (registro 9)")
    if trailer_lote is None:
        raise ErroLeiaute("arquivo sem lote de cobrança")

    return RetornoCnab240(
        header=header,
        eventos=eventos,
        trailer_lote=trailer_lote,
        trailer_arquivo=trailer_arquivo,
        total_linhas=len(linhas),
    )


def _valida_trailer_lote(trailer, registros_no_lote, eventos, n):
    if trailer.qtd_registros != registros_no_lote:
        raise ErroLeiaute(
            f"trailer do lote declara {trailer.qtd_registros} registros, "
            f"lote tem {registros_no_lote}",
            n,
        )
    if trailer.qtd_titulos != len(eventos):
        raise ErroLeiaute(
            f"trailer do lote declara {trailer.qtd_titulos} títulos, "
            f"lote tem {len(eventos)}",
            n,
        )
    soma = sum(e.valor_nominal for e in eventos)
    if trailer.soma_valores != soma:
        raise ErroLeiaute(
            f"soma do trailer não bate: declarado {trailer.soma_valores} centavos, "
            f"somado {soma}",
            n,
        )


def parse_arquivo(caminho: str) -> RetornoCnab240:
    """Lê e parseia um arquivo .RET do disco (encoding ASCII/latin-1 do mundo bancário)."""
    with open(caminho, encoding="latin-1") as f:
        return parse_retorno(f.read())
