"""Controle de aleatoriedade.

O portfolio inteiro depende de poder gerar a mesma base duas vezes. Sem isso,
o numero que aparece no README de hoje nao e o numero que alguem veria ao
clonar o repositorio amanha, e o teste que compara um total com valor esperado
passa a falhar sozinho.

A dificuldade e que cada biblioteca guarda o seu proprio estado: o modulo
``random``, o ``numpy`` e o ``Faker`` sorteiam de geradores diferentes. Semear
so um deles e o erro classico: a base sai "quase" igual, o que e pior que sair
diferente, porque demora para alguem notar.
"""

from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from faker import Faker

SEMENTE_PADRAO = 20261016
"""Data em que o portfolio comecou. Serve so para ser um numero fixo e citavel."""


def semente_de(texto: str) -> int:
    """Converte um texto em semente estavel entre execucoes e maquinas.

    ``hash()`` do Python nao serve: ele e aleatorizado a cada processo por causa
    do PYTHONHASHSEED, entao daria uma base diferente a cada rodada. O sha256
    devolve sempre o mesmo numero para o mesmo texto.

    Isto permite dar a cada tabela a sua propria semente derivada de um nome
    (``semente_de("fato_acordo")``), sem precisar escolher numeros na mao e sem
    que duas tabelas acabem com o mesmo fluxo de sorteios.
    """
    digest = hashlib.sha256(texto.encode("utf-8")).digest()
    # 2**31 - 1 porque alguns geradores do numpy recusam semente acima disso.
    return int.from_bytes(digest[:4], "big") % (2**31 - 1)


@dataclass(frozen=True)
class Semente:
    """Semente unica que alimenta os tres geradores de uma vez.

    Uso tipico::

        semente = Semente(20261016)
        rng = semente.numpy()
        fake = semente.faker()

    Duas chamadas de ``Semente(42).numpy()`` devolvem geradores independentes
    que produzem a mesma sequencia, o que e exatamente o que o teste de
    reprodutibilidade verifica.
    """

    valor: int = SEMENTE_PADRAO

    def derivar(self, nome: str) -> Semente:
        """Gera uma semente filha a partir de um nome.

        Usada quando um pipeline monta varias tabelas: cada uma recebe
        ``semente.derivar("fato_acionamento")``, e mexer na ordem em que as
        tabelas sao geradas deixa de mudar o conteudo das outras.
        """
        return Semente((self.valor + semente_de(nome)) % (2**31 - 1))

    def numpy(self) -> np.random.Generator:
        """Gerador do numpy. ``default_rng`` e o recomendado hoje; ``np.random.seed``
        mexe num estado global e qualquer biblioteca pode atropelar."""
        return np.random.default_rng(self.valor)

    def python(self) -> random.Random:
        """Instancia propria de ``random.Random``, e nao o modulo global, para
        nao disputar estado com outra parte do programa."""
        return random.Random(self.valor)

    def faker(self, locale: str = "pt_BR") -> Faker:
        """Faker em portugues do Brasil, ja semeado.

        O import fica dentro da funcao porque o Faker e pesado para carregar e
        nem todo projeto do portfolio precisa dele.
        """
        from faker import Faker

        fake = Faker(locale)
        fake.seed_instance(self.valor)
        return fake

    def semear_tudo(self) -> None:
        """Semeia tambem os estados globais.

        Necessario quando uma biblioteca de terceiro sorteia por conta propria
        (o scikit-learn faz isso em varios pontos) e nao aceita receber um
        gerador. Fora desse caso, prefira os geradores dedicados acima.
        """
        random.seed(self.valor)
        np.random.seed(self.valor % (2**32 - 1))
