# -*- coding: utf-8 -*-
"""Testes da conciliação retorno × contas a receber."""
import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cnab_retorno.conciliacao import (
    TituloReceber,
    concilia,
    decimal_para_centavos,
)
from cnab_retorno.parser import Evento

HOJE = datetime.date(2026, 10, 2)


def titulo(nosso_numero, valor, vencimento=None):
    return TituloReceber(
        nosso_numero=nosso_numero,
        cliente="Cliente Teste",
        vencimento=vencimento or datetime.date(2026, 10, 20),
        valor=valor,
    )


def evento(nosso_numero, mov="06", pago=0, valor_nominal=0, tarifa=0):
    return Evento(
        nosso_numero=nosso_numero,
        seu_numero="NF-1",
        codigo_movimento=mov,
        vencimento=datetime.date(2026, 9, 30),
        valor_nominal=valor_nominal or pago,
        valor_tarifa=tarifa,
        juros_multa=0,
        desconto=0,
        valor_pago=pago,
        valor_liquido=max(pago - tarifa, 0),
        data_ocorrencia=datetime.date(2026, 10, 1),
        data_credito=None,
    )


class TestDecimalParaCentavos(unittest.TestCase):
    def test_conversao_sem_float(self):
        self.assertEqual(decimal_para_centavos("1234.56"), 123456)
        self.assertEqual(decimal_para_centavos("1234.5"), 123450)
        self.assertEqual(decimal_para_centavos("1234"), 123400)
        self.assertEqual(decimal_para_centavos("0.05"), 5)

    def test_valor_invalido(self):
        with self.assertRaises(ValueError):
            decimal_para_centavos("12,34")


class TestConciliacao(unittest.TestCase):
    def test_liquidacao_casada_centavo_a_centavo(self):
        resultado = concilia([evento("A", pago=10000)], [titulo("A", 10000)], HOJE)
        self.assertEqual(len(resultado.por_situacao("ok")), 1)
        self.assertEqual(resultado.total_liquidado, 10000)
        self.assertEqual(resultado.em_aberto, [])

    def test_pagamento_a_menor_vira_divergencia(self):
        resultado = concilia([evento("A", pago=9000)], [titulo("A", 10000)], HOJE)
        item = resultado.por_situacao("divergente")[0]
        self.assertEqual(item.diferenca, -1000)
        self.assertEqual(resultado.total_divergencia, 1000)

    def test_pagamento_sem_titulo_correspondente(self):
        resultado = concilia([evento("FANTASMA", pago=5000)], [titulo("A", 10000)], HOJE)
        self.assertEqual(len(resultado.por_situacao("sem_titulo")), 1)
        self.assertEqual(len(resultado.em_aberto), 1)  # o título A segue em aberto

    def test_liquidacao_em_duplicidade_nao_soma_duas_vezes(self):
        eventos = [evento("A", pago=10000), evento("A", pago=10000)]
        resultado = concilia(eventos, [titulo("A", 10000)], HOJE)
        self.assertEqual(len(resultado.por_situacao("ok")), 1)
        self.assertEqual(len(resultado.por_situacao("duplicidade")), 1)
        self.assertEqual(resultado.total_liquidado, 10000)

    def test_baixa_tira_o_titulo_do_aberto_sem_liquidar(self):
        resultado = concilia([evento("A", mov="09")], [titulo("A", 10000)], HOJE)
        self.assertEqual(len(resultado.por_situacao("baixado")), 1)
        self.assertEqual(resultado.total_liquidado, 0)
        self.assertEqual(resultado.em_aberto, [])

    def test_entrada_confirmada_mantem_em_aberto(self):
        resultado = concilia([evento("A", mov="02")], [titulo("A", 10000)], HOJE)
        self.assertEqual(len(resultado.por_situacao("confirmado")), 1)
        self.assertEqual(len(resultado.em_aberto), 1)

    def test_tarifas_somadas(self):
        eventos = [evento("A", pago=10000, tarifa=210), evento("B", pago=5000, tarifa=210)]
        titulos = [titulo("A", 10000), titulo("B", 5000)]
        self.assertEqual(concilia(eventos, titulos, HOJE).total_tarifas, 420)

    def test_aging_classifica_por_faixa_de_atraso(self):
        titulos = [
            titulo("V1", 100, HOJE + datetime.timedelta(days=5)),   # a vencer
            titulo("V2", 200, HOJE - datetime.timedelta(days=10)),  # 1-30
            titulo("V3", 300, HOJE - datetime.timedelta(days=45)),  # 31-60
            titulo("V4", 400, HOJE - datetime.timedelta(days=70)),  # 61-90
            titulo("V5", 500, HOJE - datetime.timedelta(days=120)),  # acima de 90
        ]
        aging = concilia([], titulos, HOJE).aging()
        self.assertEqual(aging["a vencer"], (1, 100))
        self.assertEqual(aging["1-30 dias"], (1, 200))
        self.assertEqual(aging["31-60 dias"], (1, 300))
        self.assertEqual(aging["61-90 dias"], (1, 400))
        self.assertEqual(aging["acima de 90 dias"], (1, 500))

    def test_resumo_financeiro(self):
        eventos = [evento("A", pago=10000), evento("B", pago=7000)]
        titulos = [titulo("A", 10000), titulo("B", 8000), titulo("C", 5000)]
        resultado = concilia(eventos, titulos, HOJE)
        self.assertEqual(resultado.total_liquidado, 17000)
        self.assertEqual(resultado.total_divergencia, 1000)
        self.assertEqual(resultado.total_em_aberto, 5000)


class TestModoOffline(unittest.TestCase):
    def test_pacote_nao_importa_nada_de_rede(self):
        """O robô é 100% offline: nenhum módulo de rede no pacote."""
        proibidos = {"socket", "urllib", "http", "requests", "smtplib"}
        pasta = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "cnab_retorno",
        )
        for nome in os.listdir(pasta):
            if not nome.endswith(".py"):
                continue
            with open(os.path.join(pasta, nome), encoding="utf-8") as f:
                fonte = f.read()
            for modulo in proibidos:
                self.assertNotIn(f"import {modulo}", fonte, f"{nome} importa {modulo}")


if __name__ == "__main__":
    unittest.main()
