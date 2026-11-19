"""Testes do gerador de dado pessoal falso.

O teste mais importante deste arquivo e o que prova que o CPF gerado e
invalido. Ele e a garantia tecnica da regra de etica do portfolio: a base pode
ir para o GitHub porque nenhum documento dela pertence a alguem.
"""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from shared.ficticio import (
    MARCA_FICTICIA,
    GeradorDePessoas,
    cnpj_ficticio,
    cpf_ficticio,
    cpf_valido,
)
from shared.semente import Semente


class TestValidadorDeCpf:
    """Primeiro o validador, porque e ele que da autoridade ao teste seguinte."""

    @pytest.mark.parametrize(
        "documento",
        [
            "529.982.247-25",  # exemplos de CPF valido usados em documentacao publica
            "52998224725",
            "111.444.777-35",
        ],
    )
    def test_reconhece_cpf_valido(self, documento):
        assert cpf_valido(documento) is True

    @pytest.mark.parametrize(
        "documento",
        [
            "529.982.247-26",  # digito trocado
            "111.111.111-11",  # todos iguais
            "123",  # curto
            "",
            "abc.def.ghi-jk",
            "000.000.000-00",
        ],
    )
    def test_recusa_cpf_invalido(self, documento):
        assert cpf_valido(documento) is False


class TestCpfFicticio:
    def test_formato_com_mascara(self):
        documento = cpf_ficticio(1)
        assert len(documento) == 14
        assert documento[3] == "." and documento[7] == "." and documento[11] == "-"

    def test_e_sempre_invalido(self):
        """A regra de etica do portfolio, verificada."""
        assert cpf_valido(cpf_ficticio(1)) is False

    @given(st.integers(min_value=0, max_value=999_999_999))
    def test_nenhum_numero_gera_cpf_valido(self, numero: int):
        # Esta propriedade e o coracao da garantia: para qualquer entrada, o
        # documento gerado nao pertence a ninguem.
        assert cpf_valido(cpf_ficticio(numero)) is False

    def test_mesmo_numero_mesmo_documento(self):
        assert cpf_ficticio(42) == cpf_ficticio(42)

    def test_numeros_diferentes_documentos_diferentes(self):
        assert cpf_ficticio(1) != cpf_ficticio(2)

    def test_mil_documentos_sem_repeticao(self):
        documentos = {cpf_ficticio(i) for i in range(1000)}
        assert len(documentos) == 1000

    def test_numero_gigante_nao_quebra(self):
        assert len(cpf_ficticio(10**15)) == 14


class TestCnpjFicticio:
    def test_formato(self):
        documento = cnpj_ficticio(1)
        assert len(documento) == 18
        assert documento[2] == "." and documento[6] == "." and documento[10] == "/"

    def test_estavel(self):
        assert cnpj_ficticio(7) == cnpj_ficticio(7)

    def test_distintos(self):
        assert len({cnpj_ficticio(i) for i in range(200)}) == 200

    def test_matriz_termina_em_0001_antes_do_verificador(self):
        assert "/0001-" in cnpj_ficticio(5)


class TestGeradorDePessoas:
    @pytest.fixture
    def gerador(self):
        return GeradorDePessoas(Semente(2026).faker())

    def test_nome_nao_vem_vazio(self, gerador):
        assert len(gerador.nome()) > 3

    def test_nome_reproduz_com_a_mesma_semente(self):
        a = GeradorDePessoas(Semente(9).faker()).nome()
        b = GeradorDePessoas(Semente(9).faker()).nome()
        assert a == b

    def test_email_usa_dominio_reservado(self, gerador):
        # .invalid e reservado pela RFC 2606: nunca vai existir, entao nenhum
        # teste consegue mandar mensagem para endereco de pessoa real.
        assert gerador.email_corporativo("Maria Silva").endswith("@exemplo.invalid")

    def test_email_no_formato_nome_ponto_sobrenome(self, gerador):
        assert gerador.email_corporativo("Maria Silva") == "maria.silva@exemplo.invalid"

    def test_email_tira_acento(self, gerador):
        assert gerador.email_corporativo("João Conceição") == "joao.conceicao@exemplo.invalid"

    def test_email_com_nome_do_meio_usa_primeiro_e_ultimo(self, gerador):
        assert gerador.email_corporativo("Ana Paula Souza") == "ana.souza@exemplo.invalid"

    def test_email_com_nome_unico(self, gerador):
        assert gerador.email_corporativo("Madonna") == "madonna@exemplo.invalid"

    def test_email_aceita_dominio_proprio(self, gerador):
        assert gerador.email_corporativo("Ana Lima", "empresa.invalid").endswith("@empresa.invalid")

    def test_telefone_no_formato_celular_brasileiro(self, gerador):
        telefone = gerador.telefone()
        assert len(telefone) == 15
        assert telefone.startswith("(") and telefone[3:4] == ")"
        assert telefone[5] == "9"


def test_marca_existe_para_carimbar_as_bases():
    assert MARCA_FICTICIA == "FICTICIO"
