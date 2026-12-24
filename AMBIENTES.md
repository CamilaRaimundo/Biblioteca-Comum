# Homologação e produção

| Ambiente | Branch | Onde | Para quê |
| --- | --- | --- | --- |
| Homologação | `develop` | não publica nada | integrar e validar antes de liberar |
| Produção | `main` | versões com tag, instaladas pelos outros repositórios | o que os projetos usam |

São as duas únicas branches, e nenhuma pode ser apagada nem ter o histórico
reescrito. A `main` só recebe pull request vindo da `develop`.

## O que barra uma promoção

O pull request só entra com tudo verde:

- **Qualidade:** estilo, formato, `mypy --strict` e testes com cobertura mínima.
- **Segurança:** segredo no histórico, autoria, OSV-Scanner, `pip-audit`,
  Semgrep, Bandit e CodeQL.
- **Esteira:** actionlint e zizmor sobre os próprios workflows.
- Os testes próprios deste repositório, descritos em
  [`ci.yml`](.github/workflows/ci.yml).

A esteira de segurança roda de novo toda segunda-feira, mesmo sem mudança.
Teste que falha é investigado e corrigido na causa; ele não é desligado nem
tem o limite afrouxado para passar.

## Liberar versão

Depois do merge na `main`, a versão ganha uma tag `vX.Y.Z`. Quem depende deste
repositório escolhe quando trocar a tag, então uma versão nova não quebra
ninguém sozinha. Tag publicada não é movida: correção sai em tag nova.
