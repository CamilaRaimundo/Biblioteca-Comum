from __future__ import annotations

import json
from datetime import date

import numpy as np
import pandas as pd
import pytest
from hypothesis import given
from hypothesis import strategies as st

from shared.resultados import ValorNaoSerializavel, gravar_resultados, normalizar


class TestNormalizar:
    def test_nan_e_infinito_viram_nulo(self):
        assert normalizar(float("nan")) is None
        assert normalizar(float("inf")) is None
        assert normalizar(np.float32("nan")) is None

    def test_float32_vira_numero_e_nao_texto(self):
        resultado = normalizar(np.float32(0.25))
        assert isinstance(resultado, float)
        assert resultado == pytest.approx(0.25)

    def test_booleano_continua_booleano(self):
        assert normalizar(True) is True
        assert normalizar(np.bool_(False)) is False

    def test_inteiro_do_numpy_vira_int(self):
        assert normalizar(np.int64(7)) == 7
        assert isinstance(normalizar(np.int64(7)), int)

    def test_data_vira_texto_iso(self):
        assert normalizar(date(2026, 11, 19)) == "2026-11-19"

    def test_dataframe_vira_lista_de_registros(self):
        df = pd.DataFrame({"a": [1, 2], "b": [0.5, float("nan")]})
        assert normalizar(df) == [{"a": 1, "b": 0.5}, {"a": 2, "b": None}]

    def test_tipo_desconhecido_levanta_erro(self):
        with pytest.raises(ValorNaoSerializavel):
            normalizar(object())

    @given(st.floats(allow_nan=True, allow_infinity=True))
    def test_qualquer_float_sai_finito_ou_nulo(self, valor):
        saida = normalizar(valor)
        assert saida is None or np.isfinite(saida)


class TestGravar:
    def test_arquivo_abre_em_leitor_estrito(self, tmp_path):
        destino = gravar_resultados(
            {"auc": np.float32(0.81), "falha": float("nan"), "ok": np.bool_(True)},
            tmp_path / "r.json",
        )
        texto = destino.read_text(encoding="utf-8")
        assert "NaN" not in texto
        assert '"nan"' not in texto

        def recusar(constante: str) -> None:
            raise AssertionError(constante)

        assert json.loads(texto, parse_constant=recusar) == {
            "auc": pytest.approx(0.81),
            "falha": None,
            "ok": True,
        }

    def test_acento_fica_legivel(self, tmp_path):
        destino = gravar_resultados({"rótulo": "safra madura"}, tmp_path / "r.json")
        assert "rótulo" in destino.read_text(encoding="utf-8")
