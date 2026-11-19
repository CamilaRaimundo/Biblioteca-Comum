"""Configuracao comum dos testes.

O perfil do Hypothesis existe por um motivo concreto: o padrao da biblioteca
reprova um exemplo que leve mais de 200 ms, e a primeira chamada que importa o
pandera passa disso com folga. O resultado era um teste que passava sozinho e
falhava quando a suite inteira rodava, o que e pior que falhar sempre: da para
culpar o acaso e seguir em frente.

Entao o prazo sai e a quantidade de exemplos fica fixa, para que duas
execucoes facam o mesmo trabalho.
"""

from __future__ import annotations

from hypothesis import HealthCheck, settings

settings.register_profile(
    "portfolio",
    deadline=None,
    max_examples=100,
    # O tempo de importar pandera na primeira chamada contaria como teste
    # lento demais e abortaria a propriedade sem necessidade.
    suppress_health_check=[HealthCheck.too_slow],
    print_blob=True,
)
settings.register_profile(
    "rapido",
    deadline=None,
    max_examples=20,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.load_profile("portfolio")
