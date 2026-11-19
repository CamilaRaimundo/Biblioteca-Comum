"""Divisao segura e variacao.

Todo KPI deste portfolio e uma razao, e toda razao tem um denominador que pode
ser zero. Num painel, o resultado de dividir por zero costuma aparecer como
infinito, como "NaN" ou, pior, como zero, que parece um numero legitimo e
engana quem le.

A regra aqui e uma so: denominador zero devolve ``None``, nao zero. ``None``
vira celula vazia no Power BI e deixa visivel que nao havia base para calcular,
que e diferente de "calculou e deu zero".
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

if TYPE_CHECKING:
    from collections.abc import Sequence


def dividir(numerador: float, denominador: float) -> float | None:
    """Razao com denominador zero devolvendo ``None``.

    Equivale ao ``DIVIDE(a, b)`` do DAX com o terceiro argumento omitido, que e
    exatamente a ponte que o teste de paridade verifica: o mesmo calculo em
    Python, em SQL e em DAX precisa dar o mesmo resultado, inclusive no caso de
    denominador zero.
    """
    # bool() explicito porque pd.isna devolve um escalar do numpy, e o mypy
    # em modo estrito nao consegue estreitar o tipo a partir dele.
    if denominador == 0 or bool(pd.isna(denominador)):
        return None
    if bool(pd.isna(numerador)):
        return None
    resultado = float(numerador) / float(denominador)
    # Denominador muito perto de zero, mas nao zero, estoura para infinito em
    # ponto flutuante. Num painel isso aparece como KPI absurdo em vez de
    # celula vazia. O caso foi encontrado por teste de propriedade com
    # denominador subnormal (2.2e-308), nao por inspecao do codigo.
    if not math.isfinite(resultado):
        return None
    return resultado


def dividir_series(numerador: pd.Series, denominador: pd.Series) -> pd.Series:
    """Versao vetorizada. Zero no denominador vira ``pd.NA``, nao infinito."""
    resultado = numerador.astype("float64") / denominador.replace(0, np.nan).astype("float64")
    return resultado.replace([np.inf, -np.inf], np.nan)


def variacao_percentual(novo: float, antigo: float) -> float | None:
    """(novo - antigo) / antigo.

    Devolve fracao, nao porcentagem: 0.12 e nao 12. A formatacao fica na
    camada de apresentacao, porque misturar as duas e como nasce o erro de
    multiplicar por cem duas vezes.
    """
    return dividir(novo - antigo, antigo)


def pontos_percentuais(nova_taxa: float, antiga_taxa: float) -> float:
    """Diferenca entre duas taxas, em pontos percentuais.

    Existe como funcao separada de proposito. Taxa de quebra que vai de 20%
    para 25% subiu 5 pontos percentuais e 25% em termos relativos. Escrever um
    pelo outro no relatorio e o erro que mais derruba a credibilidade de um
    analista, e ter duas funcoes com nomes diferentes obriga a escolher.
    """
    return float(nova_taxa) - float(antiga_taxa)


def media_ponderada(valores: Sequence[float], pesos: Sequence[float]) -> float | None:
    """Media ponderada, com soma de pesos zero devolvendo ``None``.

    Necessaria porque a media das taxas por equipe nao e a taxa da operacao:
    uma equipe com 10 acionamentos nao pode pesar o mesmo que outra com 10 mil.
    Fazer a media simples e um caso concreto do paradoxo de Simpson.
    """
    if len(valores) != len(pesos):
        raise ValueError(f"valores ({len(valores)}) e pesos ({len(pesos)}) com tamanhos diferentes")
    soma_pesos = float(sum(pesos))
    if soma_pesos == 0:
        return None
    return float(sum(v * p for v, p in zip(valores, pesos, strict=True))) / soma_pesos


def formatar_reais(valor: float | None) -> str:
    """Moeda no padrao brasileiro, para memo e relatorio."""
    if valor is None or pd.isna(valor):
        return "nao aplicavel"
    texto = f"{valor:,.2f}"
    # Troca o separador americano pelo brasileiro em dois passos, usando um
    # marcador temporario para nao trocar duas vezes o mesmo caractere.
    texto = texto.replace(",", "#").replace(".", ",").replace("#", ".")
    return f"R$ {texto}"


def formatar_percentual(fracao: float | None, casas: int = 1) -> str:
    """Fracao em porcentagem, com virgula decimal."""
    if fracao is None or pd.isna(fracao):
        return "nao aplicavel"
    return f"{fracao * 100:.{casas}f}".replace(".", ",") + "%"
