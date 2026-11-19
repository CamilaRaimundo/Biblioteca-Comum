"""Gravação dos resultados que o site do portfólio lê.

Cada projeto grava um `resultados.json` com os números que ele mediu. O site
lê esses arquivos e nunca tem número escrito à mão: quando o projeto é
reprocessado, o site muda junto.

Três armadilhas que este módulo existe para evitar, porque nenhuma delas dá
erro na hora:

* `json.dump` escreve `NaN` e `Infinity` sem aspas. Isso não é JSON pela RFC
  8259, e o `JSON.parse` do navegador recusa o arquivo inteiro;
* `numpy.float32` não herda de `float`. Um filtro que olha `isinstance(x,
  float)` deixa ele passar, e o `default=str` transforma NaN na string
  `"nan"`, que é JSON válido e chega ao site como texto onde se esperava
  número;
* `bool` é subclasse de `int` em Python. Converter inteiro antes de booleano
  transforma `True` em `1`.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


class ValorNaoSerializavel(ValueError):
    """Valor que não pode ir para o JSON do site."""


def normalizar(valor: Any) -> Any:
    """Converte o valor para um tipo que o JSON aceita sem perda.

    Número não finito vira `None` (que o JSON grava como `null`), porque um
    indicador que não pode ser calculado é ausente, não zero.
    """
    if valor is None or isinstance(valor, str):
        return valor
    if isinstance(valor, bool | np.bool_):
        return bool(valor)
    if isinstance(valor, np.generic) and np.ndim(valor) == 0:
        return normalizar(valor.item())
    if isinstance(valor, int):
        return valor
    if isinstance(valor, float):
        return valor if math.isfinite(valor) else None
    if isinstance(valor, datetime | date | pd.Timestamp):
        return valor.isoformat()
    if isinstance(valor, Mapping):
        return {str(chave): normalizar(item) for chave, item in valor.items()}
    if isinstance(valor, pd.DataFrame):
        return [normalizar(linha) for linha in valor.to_dict(orient="records")]
    if isinstance(valor, Sequence | np.ndarray | pd.Series):
        return [normalizar(item) for item in list(valor)]
    raise ValorNaoSerializavel(f"tipo sem conversão para JSON: {type(valor).__name__}")


def gravar_resultados(dados: Mapping[str, Any], destino: Path) -> Path:
    """Grava o JSON do projeto, com chaves ordenadas para o diff ser legível.

    `allow_nan=False` é a última barreira: se algo escapar da normalização,
    a gravação quebra aqui, e não no navegador de quem abriu o site.
    """
    destino.parent.mkdir(parents=True, exist_ok=True)
    texto = json.dumps(
        normalizar(dados), ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False
    )
    destino.write_text(texto + "\n", encoding="utf-8")
    return destino
