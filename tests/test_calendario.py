"""Testes do calendario.

Feriado movel e o que mais erra em tabela calendario feita na mao. Carnaval e
Corpus Christi mudam de data todo ano, e numa operacao de cobranca a semana de
carnaval derruba o volume de contato: sem marcar isso, a comparacao mes a mes
acusa uma queda que e so calendario.

As datas conferidas abaixo sao de conhecimento publico e foram checadas contra
o calendario civil brasileiro de cada ano.
"""

from __future__ import annotations

from datetime import date

import pytest

from shared.calendario import _pascoa, feriados_nacionais, montar


class TestPascoa:
    @pytest.mark.parametrize(
        ("ano", "esperado"),
        [
            (2024, date(2024, 3, 31)),
            (2025, date(2025, 4, 20)),
            (2026, date(2026, 4, 5)),
            (2027, date(2027, 3, 28)),
            (2028, date(2028, 4, 16)),
            (2000, date(2000, 4, 23)),
            (2033, date(2033, 4, 17)),
        ],
    )
    def test_datas_conhecidas(self, ano, esperado):
        assert _pascoa(ano) == esperado

    @pytest.mark.parametrize("ano", range(2020, 2041))
    def test_sempre_cai_num_domingo(self, ano):
        assert _pascoa(ano).weekday() == 6

    @pytest.mark.parametrize("ano", range(2020, 2041))
    def test_sempre_entre_22_de_marco_e_25_de_abril(self, ano):
        # Limite definido pela propria regra do calendario gregoriano.
        pascoa = _pascoa(ano)
        assert date(ano, 3, 22) <= pascoa <= date(ano, 4, 25)


class TestFeriados:
    def test_natal_e_feriado(self):
        assert date(2026, 12, 25) in feriados_nacionais(2026)

    def test_carnaval_de_2026_cai_na_data_certa(self):
        # Pascoa 2026 e 5 de abril; carnaval e 48 e 47 dias antes.
        feriados = feriados_nacionais(2026)
        assert date(2026, 2, 16) in feriados  # segunda
        assert date(2026, 2, 17) in feriados  # terca

    def test_sexta_feira_santa_de_2026(self):
        assert date(2026, 4, 3) in feriados_nacionais(2026)

    def test_corpus_christi_de_2026(self):
        assert date(2026, 6, 4) in feriados_nacionais(2026)

    def test_consciencia_negra_vale_de_2024_em_diante(self):
        # Lei 14.759/2023 tornou nacional a partir de 2024.
        assert date(2024, 11, 20) in feriados_nacionais(2024)

    def test_consciencia_negra_nao_vale_antes_de_2024(self):
        assert date(2023, 11, 20) not in feriados_nacionais(2023)

    @pytest.mark.parametrize("ano", [2024, 2025, 2026, 2027])
    def test_quantidade_de_feriados_por_ano(self, ano):
        # 9 fixos (com Consciencia Negra) + 4 moveis = 13.
        assert len(feriados_nacionais(ano)) == 13

    @pytest.mark.parametrize("ano", range(2024, 2031))
    def test_todo_feriado_cai_no_ano_pedido(self, ano):
        assert all(d.year == ano for d in feriados_nacionais(ano))


class TestMontar:
    @pytest.fixture(scope="class")
    @staticmethod
    def calendario_2026() -> object:
        """Montado uma vez para a classe: sao 365 linhas reaproveitadas em 15 testes."""
        return montar(date(2026, 1, 1), date(2026, 12, 31))

    def test_cobre_o_ano_inteiro_sem_buraco(self, calendario_2026):
        assert len(calendario_2026) == 365

    def test_ano_bissexto_tem_366_dias(self):
        assert len(montar(date(2024, 1, 1), date(2024, 12, 31))) == 366

    def test_inclui_as_duas_pontas(self):
        periodo = montar(date(2026, 3, 1), date(2026, 3, 5))
        assert len(periodo) == 5
        assert periodo["data"].min().date() == date(2026, 3, 1)
        assert periodo["data"].max().date() == date(2026, 3, 5)

    def test_um_dia_so(self):
        assert len(montar(date(2026, 5, 1), date(2026, 5, 1))) == 1

    def test_inicio_depois_do_fim_levanta_erro(self):
        with pytest.raises(ValueError, match="depois do fim"):
            montar(date(2026, 12, 31), date(2026, 1, 1))

    def test_sabado_e_domingo_nao_sao_dia_util(self, calendario_2026):
        fins = calendario_2026[calendario_2026["fim_de_semana"]]
        assert not fins["dia_util"].any()

    def test_feriado_em_dia_de_semana_nao_e_dia_util(self, calendario_2026):
        # 25/12/2026 cai numa sexta-feira.
        natal = calendario_2026[calendario_2026["data"] == "2026-12-25"].iloc[0]
        assert natal["dia_da_semana"] == 4
        assert natal["feriado"]
        assert not natal["dia_util"]

    def test_dias_uteis_de_2026(self, calendario_2026):
        # 365 dias - 104 de fim de semana - feriados que caem em dia de semana.
        uteis = int(calendario_2026["dia_util"].sum())
        assert 240 <= uteis <= 255, f"deu {uteis}, fora da faixa plausivel"

    def test_contagem_de_dia_util_do_mes_reinicia_a_cada_mes(self, calendario_2026):
        for mes in range(1, 13):
            do_mes = calendario_2026[calendario_2026["mes"] == mes]
            uteis = do_mes[do_mes["dia_util"]]
            assert uteis["dia_util_do_mes"].min() == 1
            assert uteis["dia_util_do_mes"].max() == len(uteis)

    def test_dia_nao_util_tem_contagem_zero(self, calendario_2026):
        nao_uteis = calendario_2026[~calendario_2026["dia_util"]]
        assert (nao_uteis["dia_util_do_mes"] == 0).all()

    def test_ano_mes_ordena_como_texto(self, calendario_2026):
        valores = calendario_2026["ano_mes"].unique().tolist()
        assert valores == sorted(valores)
        assert valores[0] == "2026-01" and valores[-1] == "2026-12"

    def test_nome_do_mes_em_portugues(self, calendario_2026):
        assert calendario_2026.iloc[0]["nome_do_mes"] == "Janeiro"

    def test_nome_do_dia_em_portugues(self):
        # 1/1/2026 foi uma quinta-feira.
        primeiro = montar(date(2026, 1, 1), date(2026, 1, 1)).iloc[0]
        assert primeiro["nome_do_dia"] == "Quinta"

    def test_colunas_que_o_power_bi_precisa(self, calendario_2026):
        obrigatorias = {
            "data",
            "ano",
            "mes",
            "dia",
            "ano_mes",
            "trimestre",
            "dia_da_semana",
            "dia_util",
            "feriado",
            "fim_de_semana",
            "dia_util_do_mes",
        }
        assert obrigatorias <= set(calendario_2026.columns)

    def test_nao_tem_data_repetida(self, calendario_2026):
        assert calendario_2026["data"].is_unique

    def test_atravessa_a_virada_de_ano(self):
        virada = montar(date(2025, 12, 30), date(2026, 1, 2))
        assert len(virada) == 4
        assert set(virada["ano"]) == {2025, 2026}

    def test_trimestre_bate_com_o_mes(self, calendario_2026):
        for mes, trimestre in [(1, 1), (3, 1), (4, 2), (6, 2), (7, 3), (9, 3), (10, 4), (12, 4)]:
            do_mes = calendario_2026[calendario_2026["mes"] == mes]
            assert (do_mes["trimestre"] == trimestre).all()
