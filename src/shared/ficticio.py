"""Geracao de dado pessoal claramente falso.

Regra do portfolio: nenhum dado pessoal real, em lugar nenhum. O risco aqui
nao e obvio. O Faker gera CPF com digito verificador valido, e um CPF valido
pertence a alguma pessoa de verdade. Publicar uma base com dez mil CPFs
validos no GitHub e publicar dez mil documentos de pessoas que nunca
autorizaram nada, mesmo que o resto da linha seja inventado.

Entao o CPF daqui e propositalmente invalido: o digito verificador esta errado
de proposito. Ele tem o formato certo, serve para mostrar mascara e
deduplicacao no painel, e nao corresponde a ninguem.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from faker import Faker

MARCA_FICTICIA = "FICTICIO"
"""Carimbo nas bases, para que ninguem confunda com extracao de sistema real."""


def _digitos_verificadores(base: str) -> tuple[int, int]:
    """Calcula os dois digitos que tornariam o CPF valido.

    Existe para a funcao de validacao conseguir provar, no teste, que o CPF
    gerado e de fato invalido. Nao e usada para gerar documento valido.
    """
    soma = sum(int(d) * p for d, p in zip(base, range(10, 1, -1), strict=True))
    primeiro = (soma * 10 % 11) % 10
    base2 = base + str(primeiro)
    soma2 = sum(int(d) * p for d, p in zip(base2, range(11, 1, -1), strict=True))
    segundo = (soma2 * 10 % 11) % 10
    return primeiro, segundo


def cpf_valido(documento: str) -> bool:
    """Diz se um CPF passaria na checagem de digito verificador."""
    digitos = "".join(c for c in documento if c.isdigit())
    if len(digitos) != 11 or len(set(digitos)) == 1:
        return False
    primeiro, segundo = _digitos_verificadores(digitos[:9])
    return digitos[9] == str(primeiro) and digitos[10] == str(segundo)


def cpf_ficticio(numero: int) -> str:
    """CPF com formato certo e digito verificador errado de proposito.

    Recebe um inteiro sequencial, entao o mesmo numero devolve sempre o mesmo
    documento: a base fica estavel entre execucoes e da para casar linha com
    linha entre tabelas.

    O truque e somar 1 ao digito correto (modulo 10). O resultado nunca passa
    na validacao, que e justamente o que o teste verifica.
    """
    base = f"{numero % 1_000_000_000:09d}"
    primeiro, segundo = _digitos_verificadores(base)
    invalido_1 = (primeiro + 1) % 10
    invalido_2 = (segundo + 1) % 10
    bruto = f"{base}{invalido_1}{invalido_2}"
    return f"{bruto[:3]}.{bruto[3:6]}.{bruto[6:9]}-{bruto[9:]}"


def cnpj_ficticio(numero: int) -> str:
    """CNPJ no mesmo espirito: formato certo, verificador errado.

    Usado para o credor nas bases de cobranca, que nunca e empresa real.
    """
    base = f"{numero % 100_000_000:08d}0001"
    pesos1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    soma1 = sum(int(d) * p for d, p in zip(base, pesos1, strict=True))
    resto1 = soma1 % 11
    d1 = 0 if resto1 < 2 else 11 - resto1
    pesos2 = [6, *pesos1]
    soma2 = sum(int(d) * p for d, p in zip(base + str(d1), pesos2, strict=True))
    resto2 = soma2 % 11
    d2 = 0 if resto2 < 2 else 11 - resto2
    bruto = f"{base}{(d1 + 1) % 10}{(d2 + 1) % 10}"
    return f"{bruto[:2]}.{bruto[2:5]}.{bruto[5:8]}/{bruto[8:12]}-{bruto[12:]}"


@dataclass(frozen=True)
class GeradorDePessoas:
    """Nomes e e-mails ficticios, estaveis para a mesma semente.

    O e-mail usa o dominio ``exemplo.invalid``. ``.invalid`` e reservado pela
    RFC 2606 justamente para isto: nao existe e nunca vai existir, entao nao ha
    risco de um teste disparar mensagem para endereco de alguem.
    """

    fake: Faker

    def nome(self) -> str:
        nome: str = self.fake.name()
        return nome

    def email_corporativo(self, nome: str, dominio: str = "exemplo.invalid") -> str:
        partes = nome.lower().split()
        usuario = partes[0] if len(partes) == 1 else f"{partes[0]}.{partes[-1]}"
        limpo = (
            usuario.replace("ã", "a")
            .replace("á", "a")
            .replace("â", "a")
            .replace("é", "e")
            .replace("ê", "e")
            .replace("í", "i")
            .replace("ó", "o")
            .replace("ô", "o")
            .replace("õ", "o")
            .replace("ú", "u")
            .replace("ç", "c")
        )
        limpo = "".join(c for c in limpo if c.isalnum() or c == ".")
        return f"{limpo}@{dominio}"

    def telefone(self) -> str:
        """Celular no formato brasileiro com prefixo 9 e DDD de exemplo.

        O DDD 11 com 9 na frente existe de verdade, mas o resto do numero e
        sorteado e a base inteira esta marcada como ficticia.
        """
        numero: str = self.fake.numerify("(##) 9####-####")
        return numero
