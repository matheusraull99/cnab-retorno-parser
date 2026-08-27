# -*- coding: utf-8 -*-
"""Demo determinístico: parseia o retorno CNAB 240 fictício e concilia.

Uso: python demo.py
Tudo roda offline sobre os arquivos de ``dados/`` (gerados por gerar_dados.py
com seed fixa). Nenhum acesso externo.
"""
from __future__ import annotations

import os

from cnab_retorno import (
    ErroLeiaute,
    carrega_contas_a_receber,
    concilia,
    formata_reais,
    parse_arquivo,
)

PASTA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dados")
ARQUIVO_RET = os.path.join(PASTA, "retorno_ficticio.ret")
ARQUIVO_CSV = os.path.join(PASTA, "contas_a_receber.csv")


def main():
    print("=== cnab-retorno-parser | retorno CNAB 240 -> conciliacao ===")
    print()

    try:
        retorno = parse_arquivo(ARQUIVO_RET)
    except ErroLeiaute as erro:
        print(f"[ERRO] arquivo rejeitado: {erro}")
        raise SystemExit(1)

    header = retorno.header
    print(f"[OK] {os.path.basename(ARQUIVO_RET)}: {retorno.total_linhas} linhas de 240 posicoes fixas")
    print(f"[OK] banco {header.banco} ({header.nome_banco}) | gerado em "
          f"{header.data_geracao:%d/%m/%Y} | empresa {header.nome_empresa}")
    print(f"[OK] estrutura valida: 1 lote, {len(retorno.eventos)} pares T/U, "
          f"sequencial continuo, somas do trailer conferem")
    print(f"[OK] trailer do lote declara {formata_reais(retorno.trailer_lote.soma_valores)} "
          f"em titulos — soma dos segmentos bate centavo a centavo")
    print()

    titulos = carrega_contas_a_receber(ARQUIVO_CSV)
    print(f"[OK] contas a receber carregado: {len(titulos)} titulos em aberto no CSV")
    print()

    resultado = concilia(retorno.eventos, titulos, header.data_geracao)

    print("--- conciliacao ---")
    ok = resultado.por_situacao("ok")
    print(f"[OK] {len(ok)} liquidacoes casadas centavo a centavo — "
          f"{formata_reais(sum(i.evento.valor_pago for i in ok))}")

    for item in resultado.por_situacao("divergente"):
        print(f"[WARN] pago a menor: {item.titulo.nosso_numero[-6:]} {item.titulo.cliente} — "
              f"esperado {formata_reais(item.titulo.valor)}, pago "
              f"{formata_reais(item.evento.valor_pago)}, falta {formata_reais(-item.diferenca)}")

    for item in resultado.por_situacao("duplicidade"):
        print(f"[WARN] duplicidade: titulo {item.titulo.nosso_numero[-6:]} "
              f"({item.titulo.cliente}) ja liquidado — segunda ocorrencia ignorada")

    for item in resultado.por_situacao("sem_titulo"):
        print(f"[ERRO] pago sem titulo no contas a receber: nosso numero "
              f"{item.evento.nosso_numero} — {formata_reais(item.evento.valor_pago)} recebidos")

    baixas = resultado.por_situacao("baixado")
    print(f"[WARN] {len(baixas)} baixas sem pagamento (mov 09) — "
          f"{formata_reais(sum(i.evento.valor_nominal for i in baixas))} sairam da carteira")

    confirmadas = resultado.por_situacao("confirmado")
    print(f"[OK] {len(confirmadas)} entradas confirmadas (mov 02) — titulos seguem em aberto")
    print()

    print(f"--- aging dos {len(resultado.em_aberto)} titulos que seguem em aberto "
          f"(ref. {resultado.data_referencia:%d/%m/%Y}) ---")
    for faixa, (qtd, soma) in resultado.aging().items():
        print(f"  {faixa:<18} {qtd:>3} titulos  {formata_reais(soma):>15}")
    print()

    print("--- resumo financeiro ---")
    print(f"  liquidado no periodo      {formata_reais(resultado.total_liquidado):>15}")
    print(f"  divergencia (pago a menor){formata_reais(resultado.total_divergencia):>15}")
    print(f"  tarifas bancarias         {formata_reais(resultado.total_tarifas):>15}")
    print(f"  segue em aberto           {formata_reais(resultado.total_em_aberto):>15}")
    print()
    print(f"[OK] conciliacao encerrada: {len(retorno.eventos)} eventos processados, "
          f"{len(resultado.por_situacao('divergente')) + len(resultado.por_situacao('sem_titulo')) + len(resultado.por_situacao('duplicidade'))} exigem acao humana")


if __name__ == "__main__":
    main()
