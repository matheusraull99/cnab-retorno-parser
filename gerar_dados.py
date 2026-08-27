# -*- coding: utf-8 -*-
"""Gera os dados FICTÍCIOS do projeto com seed fixa (determinístico).

Produz:
* ``dados/retorno_ficticio.ret``  — arquivo de retorno CNAB 240 com ~120 pares T/U,
  incluindo os casos chatos: pagamento a menor, liquidação em duplicidade,
  título que não existe no contas a receber, baixas e tarifas;
* ``dados/contas_a_receber.csv`` — o contas a receber fake contra o qual o
  robô concilia.

Nenhum dado aqui é real: banco 999, empresa de exemplo, clientes inventados.
"""
from __future__ import annotations

import csv
import datetime
import os
import random

SEED = 240
DATA_GERACAO = datetime.date(2026, 10, 2)
BANCO = "999"
NOME_BANCO = "BANCO FICTICIO S.A."
NOME_EMPRESA = "COMERCIO EXEMPLO LTDA"

CLIENTES = [
    "Padaria Aurora", "Mercado Bons Ventos", "Otica Horizonte", "Auto Pecas Delta",
    "Farmacia Central", "Livraria Alameda", "Petshop Amigo Fiel", "Salao Bela Vista",
    "Lanchonete do Porto", "Papelaria Ideal", "Academia Corpo Sao", "Floricultura Iris",
    "Sorveteria Polar", "Barbearia Navalha", "Doceria Mel", "Pizzaria Forno Alto",
]


class LinhaCnab:
    """Monta uma linha de 240 posições campo a campo (posições 1-based)."""

    def __init__(self):
        self.chars = [" "] * 240

    def alfa(self, ini, fim, valor):
        largura = fim - ini + 1
        self.chars[ini - 1 : fim] = list(str(valor)[:largura].ljust(largura))
        return self

    def num(self, ini, fim, valor):
        largura = fim - ini + 1
        self.chars[ini - 1 : fim] = list(str(int(valor)).rjust(largura, "0"))
        return self

    def data(self, ini, fim, data):
        if data is None:
            return self.num(ini, fim, 0)
        return self.alfa(ini, fim, data.strftime("%d%m%Y"))

    def texto(self):
        return "".join(self.chars)


def linha_base(tipo_registro):
    return LinhaCnab().alfa(1, 3, BANCO).num(4, 7, 1).alfa(8, 8, tipo_registro)


def header_arquivo():
    linha = LinhaCnab().alfa(1, 3, BANCO).num(4, 7, 0).alfa(8, 8, "0")
    linha.alfa(73, 102, NOME_EMPRESA)
    linha.alfa(103, 132, NOME_BANCO)
    linha.data(144, 151, DATA_GERACAO)
    return linha.texto()


def segmento_t(seq, evento):
    linha = linha_base("3").num(9, 13, seq).alfa(14, 14, "T")
    linha.alfa(16, 17, evento["mov"])
    linha.alfa(38, 57, evento["nosso_numero"])
    linha.data(74, 81, evento["vencimento"])
    linha.num(82, 96, evento["valor_nominal"])
    linha.alfa(106, 130, evento["seu_numero"])
    linha.num(199, 213, evento["tarifa"])
    return linha.texto()


def segmento_u(seq, evento):
    linha = linha_base("3").num(9, 13, seq).alfa(14, 14, "U")
    linha.alfa(16, 17, evento["mov"])
    linha.num(18, 32, evento["juros"])
    linha.num(33, 47, evento["desconto"])
    linha.num(78, 92, evento["pago"])
    linha.num(93, 107, max(evento["pago"] - evento["tarifa"], 0))
    linha.data(138, 145, evento["ocorrencia"])
    linha.data(146, 153, evento["credito"])
    return linha.texto()


def gera_titulos(rng):
    titulos = []
    for i in range(130):
        venc = datetime.date(2026, 7, 10) + datetime.timedelta(days=rng.randint(0, 130))
        titulos.append(
            {
                "nosso_numero": f"109{i + 1:017d}",
                "cliente": CLIENTES[i % len(CLIENTES)],
                "vencimento": venc,
                "valor": rng.randint(200, 5000) * 100 + rng.randint(0, 99),
            }
        )
    return titulos


def gera_eventos(rng, titulos):
    """Monta os eventos do retorno com os casos chatos do mundo real."""

    def base(titulo, mov):
        ocorrencia = DATA_GERACAO - datetime.timedelta(days=rng.randint(1, 4))
        return {
            "mov": mov,
            "nosso_numero": titulo["nosso_numero"],
            "seu_numero": f"NF-{titulo['nosso_numero'][-5:]}",
            "vencimento": titulo["vencimento"],
            "valor_nominal": titulo["valor"],
            "tarifa": 0,
            "juros": 0,
            "desconto": 0,
            "pago": 0,
            "ocorrencia": ocorrencia,
            "credito": None,
        }

    eventos = []
    # 98 liquidações certinhas (tarifa de cobrança em todas)
    for titulo in titulos[:98]:
        ev = base(titulo, "06")
        ev["pago"] = titulo["valor"]
        ev["tarifa"] = 210
        ev["credito"] = ev["ocorrencia"] + datetime.timedelta(days=1)
        eventos.append(ev)
    # 2 liquidações em DUPLICIDADE (o banco reenviou a ocorrência)
    for idx in (5, 42):
        eventos.append(dict(eventos[idx]))
    # 6 pagamentos A MENOR (desconto que ninguém autorizou)
    for titulo in titulos[98:104]:
        ev = base(titulo, "06")
        falta = rng.randint(500, 9900)
        ev["pago"] = titulo["valor"] - falta
        ev["desconto"] = falta
        ev["tarifa"] = 210
        ev["credito"] = ev["ocorrencia"] + datetime.timedelta(days=1)
        eventos.append(ev)
    # 3 liquidações de título que NÃO EXISTE no contas a receber
    for i in range(3):
        fantasma = {
            "nosso_numero": f"999{i + 1:017d}",
            "vencimento": datetime.date(2026, 9, rng.randint(1, 28)),
            "valor": rng.randint(200, 5000) * 100 + rng.randint(0, 99),
        }
        ev = base(fantasma, "06")
        ev["pago"] = fantasma["valor"]
        ev["tarifa"] = 210
        ev["credito"] = ev["ocorrencia"] + datetime.timedelta(days=1)
        eventos.append(ev)
    # 4 baixas sem pagamento (mov 09)
    for titulo in titulos[104:108]:
        eventos.append(base(titulo, "09"))
    # 6 entradas confirmadas (mov 02): título registrado, segue em aberto
    for titulo in titulos[108:114]:
        eventos.append(base(titulo, "02"))
    # títulos 115..130 não aparecem no retorno: seguem em aberto
    rng.shuffle(eventos)
    return eventos


def monta_arquivo(eventos):
    linhas = [header_arquivo(), linha_base("1").texto()]
    seq = 0
    for evento in eventos:
        seq += 1
        linhas.append(segmento_t(seq, evento))
        seq += 1
        linhas.append(segmento_u(seq, evento))
    trailer_lote = linha_base("5")
    trailer_lote.num(18, 23, len(eventos) * 2 + 2)
    trailer_lote.num(24, 29, len(eventos))
    trailer_lote.num(30, 46, sum(e["valor_nominal"] for e in eventos))
    linhas.append(trailer_lote.texto())
    trailer_arq = linha_base("9")
    trailer_arq.num(18, 23, 1)
    trailer_arq.num(24, 29, len(linhas) + 1)
    linhas.append(trailer_arq.texto())
    return "\r\n".join(linhas) + "\r\n"


def main():
    rng = random.Random(SEED)
    pasta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dados")
    os.makedirs(pasta, exist_ok=True)

    titulos = gera_titulos(rng)
    eventos = gera_eventos(rng, titulos)

    caminho_ret = os.path.join(pasta, "retorno_ficticio.ret")
    with open(caminho_ret, "w", encoding="latin-1", newline="") as f:
        f.write(monta_arquivo(eventos))

    caminho_csv = os.path.join(pasta, "contas_a_receber.csv")
    with open(caminho_csv, "w", encoding="utf-8", newline="") as f:
        escritor = csv.writer(f)
        escritor.writerow(["nosso_numero", "cliente", "vencimento", "valor"])
        for t in titulos:
            escritor.writerow(
                [
                    t["nosso_numero"],
                    t["cliente"],
                    t["vencimento"].isoformat(),
                    f"{t['valor'] // 100}.{t['valor'] % 100:02d}",
                ]
            )

    print(f"gerado {caminho_ret} ({len(eventos)} pares T/U)")
    print(f"gerado {caminho_csv} ({len(titulos)} titulos)")


if __name__ == "__main__":
    main()
