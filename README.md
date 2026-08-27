# cnab-retorno-parser

Parser de arquivo de **retorno CNAB 240** (cobrança bancária) em Python puro —
zero dependência externa — com conciliação automática contra o contas a receber,
aging da carteira e resumo financeiro.

## O problema de negócio

Toda empresa que emite boleto recebe do banco, todo dia útil, um arquivo de
retorno: um texto de posição fixa, 240 caracteres por linha, no leiaute que a
FEBRABAN padronizou nos anos 90 — e que até hoje carrega a cobrança do país.
Não tem JSON, não tem vírgula, não tem header de coluna: o valor `R$ 1.234,56`
viaja como `000000000123456`, e quem lê precisa saber que o campo começa na
posição 82 e termina na 96.

Na prática, muita operação ainda concilia isso na mão: alguém abre o retorno no
sistema, confere quem pagou, marca os títulos na planilha e torce para não passar
nada. E passa — pagamento a menor entra como liquidado, ocorrência reenviada em
duplicidade infla o caixa, e dinheiro cai na conta sem título correspondente
(erro de portador, nosso número digitado errado) sem ninguém perceber.

Este robô lê o retorno, valida a estrutura (sequência dos registros e somas dos
trailers — se o arquivo veio truncado ou adulterado, ele rejeita antes de
conciliar), casa cada liquidação com o contas a receber centavo a centavo e
separa o que precisa de gente: divergência, duplicidade e pagamento órfão.

## Como funciona

1. **`cnab_retorno/leiaute.py`** — as posições fixas do leiaute FEBRABAN e os
   conversores: numérico com zeros à esquerda, valor em centavos (2 casas
   implícitas), data `DDMMAAAA`.
2. **`cnab_retorno/parser.py`** — parseia header/trailer de arquivo e de lote e
   os segmentos de detalhe **T** (identificação do título: nosso número,
   vencimento, valor, tarifa) e **U** (valores da ocorrência: pago, juros,
   desconto, datas). Valida: linha de 240 posições, T sempre seguido de U,
   sequencial contínuo, contagens e soma declaradas nos trailers.
3. **`cnab_retorno/conciliacao.py`** — cruza os eventos com o CSV do contas a
   receber por código de movimento (`02` entrada confirmada, `06` liquidação,
   `09` baixa) e produz conciliação, aging dos em aberto e resumo em centavos.

## Como rodar

```bash
python gerar_dados.py   # regenera os dados fictícios (seed fixa, determinístico)
python demo.py          # parseia o .RET, concilia e imprime o relatório
python -m unittest discover -s tests -v
```

O demo processa um retorno fictício com 119 pares T/U contra um contas a
receber de 130 títulos e encontra: 98 liquidações casadas, 6 pagamentos a
menor, 2 duplicidades, 3 pagamentos sem título, 4 baixas e 22 títulos que
seguem em aberto.

## Decisões de projeto

- **Dinheiro é `int` em centavos, nunca `float`** — float erra centavo, e
  conciliação que erra centavo não concilia. Até o CSV é convertido por string.
- **Validação estrutural antes da conciliação** — trailer com soma ou contagem
  errada derruba o arquivo inteiro (`ErroLeiaute`), porque retorno truncado
  conciliado pela metade é pior que retorno rejeitado.
- **Python puro, stdlib** — o leiaute é string e posição; biblioteca aqui só
  esconderia o que o formato realmente é.
- **Dados 100% fictícios com seed fixa** — banco 999, clientes inventados,
  demo reprodutível byte a byte.
- **Duplicidade não soma duas vezes** — a segunda liquidação do mesmo nosso
  número vira alerta, não caixa.

## Limitações (honestas)

- Implementa o essencial do leiaute (cobrança, segmentos T/U, um lote); não
  cobre segmentos opcionais (Y), multa detalhada nem os leiautes específicos
  que cada banco desvia do padrão FEBRABAN.
- O arquivo de exemplo é gerado, não vem de banco real — as posições seguem o
  manual, mas todo banco tem manias próprias que só aparecem em produção.
- Conciliação casa por nosso número; não tenta casamento aproximado por
  valor+data quando o número não bate.

## Por que isso importa numa vaga de RPA

Boa parte da automação financeira no Brasil é isto: arquivo posicional entrando
e saindo de ERP e de banco (CNAB 240/400, EDI, SPED). Saber ler posição fixa,
respeitar centavos como inteiro e validar trailer antes de confiar no conteúdo
é o que separa um robô de conciliação confiável de uma planilha automatizada
que quebra no primeiro arquivo truncado.

## Licença

MIT — veja [LICENSE](LICENSE).
