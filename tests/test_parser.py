# -*- coding: utf-8 -*-
"""Testes do leiaute e do parser do retorno CNAB 240."""
import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import gerar_dados
from cnab_retorno import ErroLeiaute, formata_reais, parse_retorno
from cnab_retorno import leiaute as lt

VENC = datetime.date(2026, 10, 15)
OCORR = datetime.date(2026, 10, 1)


def evento_ficticio(**ajustes):
    evento = {
        "mov": "06",
        "nosso_numero": "10900000000000000001",
        "seu_numero": "NF-00001",
        "vencimento": VENC,
        "valor_nominal": 123456,
        "tarifa": 210,
        "juros": 0,
        "desconto": 0,
        "pago": 123456,
        "ocorrencia": OCORR,
        "credito": OCORR + datetime.timedelta(days=1),
    }
    evento.update(ajustes)
    return evento


def arquivo_com(eventos):
    return gerar_dados.monta_arquivo(eventos)


def troca_linha(conteudo, indice, nova_linha):
    linhas = conteudo.splitlines()
    linhas[indice] = nova_linha
    return "\r\n".join(linhas) + "\r\n"


class TestLeiaute(unittest.TestCase):
    def test_valor_em_centavos_com_zeros_a_esquerda(self):
        linha = "000000000012345"
        self.assertEqual(lt.centavos(linha, 1, 15), 12345)  # R$ 123,45

    def test_campo_numerico_com_lixo_levanta_erro(self):
        with self.assertRaises(ErroLeiaute):
            lt.numero("12 45", 1, 5)

    def test_data_ddmmaaaa(self):
        self.assertEqual(
            lt.data_ddmmaaaa("15102026", 1, 8), datetime.date(2026, 10, 15)
        )

    def test_data_zerada_significa_sem_data(self):
        self.assertIsNone(lt.data_ddmmaaaa("00000000", 1, 8))

    def test_data_invalida_levanta_erro(self):
        with self.assertRaises(ErroLeiaute):
            lt.data_ddmmaaaa("32132026", 1, 8)

    def test_formata_reais(self):
        self.assertEqual(formata_reais(123456789), "R$ 1.234.567,89")
        self.assertEqual(formata_reais(5), "R$ 0,05")


class TestParser(unittest.TestCase):
    def test_arquivo_minimo_valido(self):
        retorno = parse_retorno(arquivo_com([evento_ficticio()]))
        self.assertEqual(len(retorno.eventos), 1)
        self.assertEqual(retorno.header.banco, gerar_dados.BANCO)
        self.assertEqual(retorno.header.data_geracao, gerar_dados.DATA_GERACAO)
        self.assertEqual(retorno.trailer_arquivo.qtd_lotes, 1)

    def test_campos_do_segmento_t(self):
        retorno = parse_retorno(arquivo_com([evento_ficticio()]))
        evento = retorno.eventos[0]
        self.assertEqual(evento.nosso_numero, "10900000000000000001")
        self.assertEqual(evento.seu_numero, "NF-00001")
        self.assertEqual(evento.vencimento, VENC)
        self.assertEqual(evento.valor_nominal, 123456)
        self.assertEqual(evento.valor_tarifa, 210)
        self.assertEqual(evento.codigo_movimento, "06")
        self.assertEqual(evento.descricao_movimento, "liquidação")

    def test_campos_do_segmento_u(self):
        evento = evento_ficticio(pago=120000, desconto=3456)
        parseado = parse_retorno(arquivo_com([evento])).eventos[0]
        self.assertEqual(parseado.valor_pago, 120000)
        self.assertEqual(parseado.desconto, 3456)
        self.assertEqual(parseado.valor_liquido, 120000 - 210)
        self.assertEqual(parseado.data_ocorrencia, OCORR)
        self.assertEqual(parseado.data_credito, OCORR + datetime.timedelta(days=1))

    def test_linha_com_tamanho_errado(self):
        conteudo = arquivo_com([evento_ficticio()])
        quebrado = troca_linha(conteudo, 2, conteudo.splitlines()[2][:239])
        with self.assertRaisesRegex(ErroLeiaute, "240"):
            parse_retorno(quebrado)

    def test_trailer_de_lote_com_soma_errada(self):
        conteudo = arquivo_com([evento_ficticio()])
        linhas = conteudo.splitlines()
        trailer = linhas[4]  # header arq, header lote, T, U, trailer lote
        adulterado = trailer[:29] + "1".rjust(17, "0") + trailer[46:]
        with self.assertRaisesRegex(ErroLeiaute, "soma do trailer"):
            parse_retorno(troca_linha(conteudo, 4, adulterado))

    def test_trailer_de_lote_com_contagem_errada(self):
        conteudo = arquivo_com([evento_ficticio()])
        linhas = conteudo.splitlines()
        trailer = linhas[4]
        adulterado = trailer[:17] + "000099" + trailer[23:]
        with self.assertRaisesRegex(ErroLeiaute, "registros"):
            parse_retorno(troca_linha(conteudo, 4, adulterado))

    def test_segmento_u_sem_t_anterior(self):
        conteudo = arquivo_com([evento_ficticio()])
        linhas = conteudo.splitlines()
        linha_u = linhas[3][:8] + "00001" + linhas[3][13:]  # U vira o 1º detalhe
        quebrado = "\r\n".join([linhas[0], linhas[1], linha_u] + linhas[4:])
        with self.assertRaisesRegex(ErroLeiaute, "U sem segmento T"):
            parse_retorno(quebrado)

    def test_segmento_t_repetido_sem_par_u(self):
        conteudo = arquivo_com([evento_ficticio()])
        linhas = conteudo.splitlines()
        segundo_t = linhas[2][:8] + "00002" + linhas[2][13:]
        quebrado = "\r\n".join(
            [linhas[0], linhas[1], linhas[2], segundo_t] + linhas[4:]
        )
        with self.assertRaisesRegex(ErroLeiaute, "T sem o segmento U"):
            parse_retorno(quebrado)

    def test_sequencial_fora_de_ordem(self):
        conteudo = arquivo_com([evento_ficticio(), evento_ficticio()])
        linhas = conteudo.splitlines()
        linhas[4] = linhas[4][:8] + "00007" + linhas[4][13:]  # 2º T pula do 2 p/ 7
        with self.assertRaisesRegex(ErroLeiaute, "sequencial fora de ordem"):
            parse_retorno("\r\n".join(linhas) + "\r\n")

    def test_trailer_de_arquivo_com_total_errado(self):
        conteudo = arquivo_com([evento_ficticio()])
        linhas = conteudo.splitlines()
        trailer = linhas[-1]
        adulterado = trailer[:23] + "000099" + trailer[29:]
        with self.assertRaisesRegex(ErroLeiaute, "registros"):
            parse_retorno(troca_linha(conteudo, len(linhas) - 1, adulterado))

    def test_arquivo_sem_header(self):
        conteudo = arquivo_com([evento_ficticio()])
        linhas = conteudo.splitlines()[1:]
        with self.assertRaises(ErroLeiaute):
            parse_retorno("\r\n".join(linhas) + "\r\n")

    def test_arquivo_gerado_completo_parseia(self):
        rng = gerar_dados.random.Random(gerar_dados.SEED)
        titulos = gerar_dados.gera_titulos(rng)
        eventos = gerar_dados.gera_eventos(rng, titulos)
        retorno = parse_retorno(gerar_dados.monta_arquivo(eventos))
        self.assertEqual(len(retorno.eventos), len(eventos))
        self.assertEqual(retorno.total_linhas, len(eventos) * 2 + 4)


if __name__ == "__main__":
    unittest.main()
