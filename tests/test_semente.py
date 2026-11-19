"""Testes da semente.

O que precisa ficar provado aqui e simples de enunciar e facil de quebrar sem
perceber: rodar duas vezes com a mesma semente da o mesmo resultado, e rodar
com sementes diferentes da resultados diferentes. Se a primeira parte falhar,
todo numero do portfolio vira folclore.
"""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from shared.semente import SEMENTE_PADRAO, Semente, semente_de


class TestSementeDe:
    def test_mesmo_texto_mesma_semente(self):
        assert semente_de("fato_acordo") == semente_de("fato_acordo")

    def test_textos_diferentes_sementes_diferentes(self):
        assert semente_de("fato_acordo") != semente_de("fato_pagamento")

    @pytest.mark.parametrize(
        ("nome", "esperado"),
        [
            ("fato_acionamento", 727_539_474),
            ("fato_acordo", 1_571_298_392),
            ("fato_pagamento", 582_336_983),
        ],
    )
    def test_valor_conhecido_nao_muda_entre_versoes(self, nome, esperado):
        # Valores medidos na primeira execucao e fixados aqui. Servem de
        # alarme: se o algoritmo mudar um dia, toda base gerada antes deixa de
        # ser reproduzivel, e este teste avisa antes de alguem descobrir pelo
        # hash do Parquet que nao bate mais.
        assert semente_de(nome) == esperado

    def test_texto_vazio_funciona(self):
        assert isinstance(semente_de(""), int)

    def test_acento_nao_quebra(self):
        assert semente_de("acionação") != semente_de("acionacao")

    @given(st.text(min_size=1, max_size=50))
    def test_sempre_no_intervalo_aceito_pelo_numpy(self, texto: str):
        valor = semente_de(texto)
        assert 0 <= valor < 2**31 - 1

    @given(st.text(min_size=1, max_size=50))
    def test_determinismo_para_qualquer_texto(self, texto: str):
        assert semente_de(texto) == semente_de(texto)


class TestSemente:
    def test_padrao_e_a_data_de_inicio(self):
        assert Semente().valor == SEMENTE_PADRAO == 20261016

    def test_numpy_reproduz(self):
        a = Semente(42).numpy().integers(0, 1_000_000, size=100)
        b = Semente(42).numpy().integers(0, 1_000_000, size=100)
        assert (a == b).all()

    def test_numpy_sementes_diferentes_produzem_series_diferentes(self):
        a = Semente(42).numpy().integers(0, 1_000_000, size=100)
        b = Semente(43).numpy().integers(0, 1_000_000, size=100)
        assert not (a == b).all()

    def test_python_reproduz(self):
        a = [Semente(7).python().random() for _ in range(3)]
        b = [Semente(7).python().random() for _ in range(3)]
        assert a == b

    def test_python_nao_mexe_no_estado_global(self):
        import random as modulo_global

        modulo_global.seed(999)
        antes = modulo_global.random()
        modulo_global.seed(999)
        Semente(1).python().random()  # nao pode interferir
        depois = modulo_global.random()
        assert antes == depois

    def test_faker_reproduz(self):
        a = [Semente(5).faker().name() for _ in range(1)]
        b = [Semente(5).faker().name() for _ in range(1)]
        assert a == b

    def test_faker_vem_em_portugues(self):
        # Nome brasileiro gerado pelo locale pt_BR. A checagem e indireta: o
        # Faker em en_US praticamente nunca produz "da", "de" ou "dos" no meio.
        nomes = [Semente(i).faker().name() for i in range(40)]
        assert any(" d" in n.lower() for n in nomes), nomes[:5]

    def test_derivar_gera_semente_diferente_da_mae(self):
        mae = Semente(100)
        assert mae.derivar("tabela_a").valor != mae.valor

    def test_derivar_e_estavel(self):
        assert Semente(100).derivar("x").valor == Semente(100).derivar("x").valor

    def test_derivar_separa_tabelas(self):
        mae = Semente(100)
        assert mae.derivar("fato").valor != mae.derivar("dimensao").valor

    def test_derivar_depende_da_mae(self):
        assert Semente(1).derivar("x").valor != Semente(2).derivar("x").valor

    def test_derivar_nao_estoura_o_limite_do_numpy(self):
        enorme = Semente(2**31 - 2)
        assert 0 <= enorme.derivar("qualquer").valor < 2**31 - 1

    def test_e_imutavel(self):
        with pytest.raises(Exception):  # noqa: B017 - dataclass frozen levanta FrozenInstanceError
            Semente(1).valor = 2  # type: ignore[misc]

    def test_semear_tudo_afeta_o_estado_global(self):
        import random as modulo_global

        Semente(321).semear_tudo()
        primeiro = modulo_global.random()
        Semente(321).semear_tudo()
        assert modulo_global.random() == primeiro

    @given(st.integers(min_value=0, max_value=2**31 - 2))
    def test_qualquer_semente_valida_gera_numpy(self, valor: int):
        amostra = Semente(valor).numpy().random(3)
        assert len(amostra) == 3
        assert all(0.0 <= x <= 1.0 for x in amostra)
