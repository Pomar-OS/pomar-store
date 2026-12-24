🇧🇷 Português · [🇺🇸 English](README.en.md)

# Pomar Feira

A loja de apps: vitrine, categorias, busca, página do app com capturas e Obter/Abrir/Atualizar, sobre o catálogo oficial do Ubuntu.

Faz parte do **[Pomar OS](https://github.com/Pomar-OS/pomar-os)**, que dá o jeito do Mac a qualquer computador com Ubuntu 24.04, principalmente aos Macs antigos. O desenvolvimento acontece no `pomar-os`; este repositório é uma cópia sincronizada a cada versão, para quem quer estudar ou reaproveitar só este programa.

![Feira](https://raw.githubusercontent.com/Pomar-OS/pomar-os/main/docs/imagens/feira.webp)

## O que faz

- Catálogo AppStream do próprio Ubuntu (o mesmo do apt), com textos em português
- Instala, atualiza e remove pelo PackageKit; a senha é pedida pelo sistema
- Botão Obter com anel de progresso, fila de instalações e página de Atualizações
- Funciona sozinha: projeto independente, com Makefile e pacote .deb

## Atalhos

| Atalho | O que faz |
|---|---|
| ⌘F | buscar |
| ⌘⇧U | atualizações |
| ⌘R | recarregar |

## Usar

O jeito mais simples é instalar o Pomar OS inteiro: veja o [guia de instalação](https://github.com/Pomar-OS/pomar-os/blob/main/docs/INSTALAR.md).

Para estudar ou rodar só este programa num Ubuntu 24.04 com KDE Plasma 5, o código está em `src/` (com `src/comum/`, a biblioteca comum dos apps). As dependências de cada app estão na etapa `75-macos.sh` do pomar-os.

Os nomes que aparecem na tela vêm do pacote de marca (`src/comum/marca.py`).

## Testes

Os arquivos `teste_*.py` rodam sem tela (`QT_QPA_PLATFORM=offscreen`), com dados e serviços falsos.

## Licença e autores

GPL-3.0. Criado por **Alan Grossi** e **Claude** (Anthropic), 2026.

