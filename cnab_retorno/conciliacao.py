# -*- coding: utf-8 -*-
"""Conciliação do retorno CNAB 240 contra o contas a receber.

Recebe os eventos do retorno (pares T/U já parseados) e a lista de títulos
em aberto do contas a receber (CSV), e produz:

* conciliação — liquidados casados centavo a centavo, divergências de valor,
  duplicidades e pagamentos sem título correspondente;
* aging do que segue em aberto;
* resumo financeiro em centavos (nunca float).
"""
from __future__ import annotations

import csv
import dataclasses
import datetime

from . import leiaute as lt

FAIXAS_AGING = ((1, 30), (31, 60), (61, 90))


@dataclasses.dataclass
class TituloReceber:
    nosso_numero: str
    cliente: str
    vencimento: datetime.date
    valor: int  # centavos


@dataclasses.dataclass
class ItemConciliado:
    evento: object
    titulo: TituloReceber | None
    situacao: str  # 'ok' | 'divergente' | 'duplicidade' | 'sem_titulo' | 'baixado' | 'confirmado'
    diferenca: int = 0  # centavos (pago - esperado)


@dataclasses.dataclass
class ResultadoConciliacao:
    itens: list[ItemConciliado]
    em_aberto: list[TituloReceber]
    data_referencia: datetime.date

    def por_situacao(self, situacao: str) -> list[ItemConciliado]:
        return [i for i in self.itens if i.situacao == situacao]

    @property
    def total_liquidado(self) -> int:
        """Centavos efetivamente pagos (liquidações OK + divergentes, sem duplicatas)."""
        return sum(
            i.evento.valor_pago
            for i in self.itens
            if i.situacao in ("ok", "divergente")
        )

    @property
    def total_divergencia(self) -> int:
        """Soma absoluta das diferenças entre pago e esperado (centavos)."""
        return sum(abs(i.diferenca) for i in self.por_situacao("divergente"))

    @property
    def total_em_aberto(self) -> int:
        return sum(t.valor for t in self.em_aberto)

    @property
    def total_tarifas(self) -> int:
        return sum(i.evento.valor_tarifa for i in self.itens)

    def aging(self) -> dict[str, tuple[int, int]]:
        """Faixas de atraso → (quantidade, soma em centavos) dos títulos em aberto."""
        faixas = {"a vencer": [0, 0]}
        for ini, fim in FAIXAS_AGING:
            faixas[f"{ini}-{fim} dias"] = [0, 0]
        faixas[f"acima de {FAIXAS_AGING[-1][1]} dias"] = [0, 0]
        for titulo in self.em_aberto:
            atraso = (self.data_referencia - titulo.vencimento).days
            chave = "a vencer"
            if atraso > 0:
                chave = f"acima de {FAIXAS_AGING[-1][1]} dias"
                for ini, fim in FAIXAS_AGING:
                    if ini <= atraso <= fim:
                        chave = f"{ini}-{fim} dias"
                        break
            faixas[chave][0] += 1
            faixas[chave][1] += titulo.valor
        return {k: tuple(v) for k, v in faixas.items()}


def carrega_contas_a_receber(caminho: str) -> list[TituloReceber]:
    """Lê o CSV do contas a receber (nosso_numero, cliente, vencimento, valor).

    O valor vem como decimal com ponto ('1234.56') e é convertido para
    centavos SEM passar por float: parte inteira e parte fracionária são
    tratadas como strings.
    """
    titulos = []
    with open(caminho, newline="", encoding="utf-8") as f:
        for linha in csv.DictReader(f):
            titulos.append(
                TituloReceber(
                    nosso_numero=linha["nosso_numero"].strip(),
                    cliente=linha["cliente"].strip(),
                    vencimento=datetime.date.fromisoformat(linha["vencimento"]),
                    valor=decimal_para_centavos(linha["valor"]),
                )
            )
    return titulos


def decimal_para_centavos(texto: str) -> int:
    """'1234.56' → 123456, sem float no caminho (float erra centavo)."""
    texto = texto.strip()
    if "." in texto:
        inteiro, frac = texto.split(".", 1)
    else:
        inteiro, frac = texto, ""
    frac = (frac + "00")[:2]
    if not inteiro.isdigit() or not frac.isdigit():
        raise ValueError(f"valor decimal inválido: {texto!r}")
    return int(inteiro) * 100 + int(frac)


def concilia(
    eventos, titulos: list[TituloReceber], data_referencia: datetime.date
) -> ResultadoConciliacao:
    """Casa os eventos do retorno com o contas a receber."""
    por_nosso_numero = {t.nosso_numero: t for t in titulos}
    liquidados: set[str] = set()
    baixados: set[str] = set()
    itens: list[ItemConciliado] = []

    for evento in eventos:
        titulo = por_nosso_numero.get(evento.nosso_numero)

        if evento.codigo_movimento == lt.MOV_LIQUIDACAO:
            if titulo is None:
                itens.append(ItemConciliado(evento, None, "sem_titulo"))
            elif evento.nosso_numero in liquidados:
                itens.append(ItemConciliado(evento, titulo, "duplicidade"))
            else:
                liquidados.add(evento.nosso_numero)
                diferenca = evento.valor_pago - titulo.valor
                situacao = "ok" if diferenca == 0 else "divergente"
                itens.append(ItemConciliado(evento, titulo, situacao, diferenca))

        elif evento.codigo_movimento == lt.MOV_BAIXA:
            if titulo is not None:
                baixados.add(evento.nosso_numero)
            itens.append(ItemConciliado(evento, titulo, "baixado"))

        else:  # entrada confirmada, débito de tarifas etc.: título segue em aberto
            itens.append(ItemConciliado(evento, titulo, "confirmado"))

    em_aberto = [
        t
        for t in titulos
        if t.nosso_numero not in liquidados and t.nosso_numero not in baixados
    ]
    return ResultadoConciliacao(itens, em_aberto, data_referencia)
