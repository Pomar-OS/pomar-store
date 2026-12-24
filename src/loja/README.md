🇧🇷 Português · [🇺🇸 English](README.en.md)

# Feira: loja de apps (macbook-loja)

Loja de apps no estilo da loja do macOS, para Ubuntu 24.04 com KDE Plasma 5.
Faz parte do [Pomar OS](../../../../README.md), mas funciona sozinha.

![Feira: vitrine Descobrir](../../../../docs/imagens/feira.webp)

## O que faz
| Na loja do Mac | Na Feira |
|---|---|
| Barra lateral com busca, Descobrir, Criar, Trabalhar, Jogar, Desenvolver, Categorias, Atualizações | Igual, com ícones na cor de destaque e o número de atualizações pendentes |
| Vitrine com banners e listas | Banners em degradê (Krita, Kdenlive), "Apps essenciais" e uma lista por seção, com "Ver Tudo" |
| Página do app | Ícone, nome, resumo, desenvolvedor, faixa de informações (categoria, desenvolvedor, licença, pacote), capturas de tela e descrição |
| Obter → anel de progresso → Abrir | Igual; o sistema pede a senha (polkit); pedidos seguidos entram numa fila |
| Atualizar / Atualizar Tudo | Igual; atualizações do sistema aparecem resumidas |
| Apagar um app | "Remover…" na página do app, com confirmação; pacotes do sistema ficam protegidos |
| Modo claro e escuro | Segue o tema do sistema na hora |
| Links da loja | Links `appstream://<id>` abrem a página do app |

Atalhos: Cmd+F busca, Cmd+[ volta, Cmd+R recarrega, Cmd+W fecha, Cmd+Q sai (com o keyd, Cmd vira Ctrl).

## Como funciona
```
catálogo AppStream do Ubuntu            PackageKit (pkcon)          dpkg / apt
/var/lib/swcatalog/yaml/*.yml.gz        install / remove / update   instalados / atualizáveis
/var/lib/swcatalog/icons/                        │                         │
        │                                        │                         │
        ▼                                        ▼                         ▼
 ler_catalogo() ─► cache JSON ─► Loja (estado) ◄── Operacoes (fila) ── recarregar_estado()
                                    │
                                    ▼
             Janela: barra lateral, páginas (Descobrir, seções, categorias,
             busca, app, atualizações, instalados), BotaoObter, Imagens (rede)
```
- **Catálogo:** lê os arquivos DEP-11 do apt, só os componentes `desktop-application` com pacote. A ordem é base, depois `-updates` e `-security`, e os mais novos sobrescrevem; backports e proposed ficam de fora. Os textos saem em pt_BR, depois pt, depois o original. Na primeira vez a leitura leva uns 10 s num i7 de 2011; depois vem de `~/.cache/macbook-loja/catalogo.json`, invalidado quando os arquivos do apt mudam.
- **Ícones:** primeiro o tema de ícones do sistema (com MacTahoe, ficam no estilo do Mac), depois o ícone em cache do catálogo, e na página do app o ícone de 128 px baixado da internet.
- **Capturas:** baixadas de `appstream.ubuntu.com` e guardadas em `~/.cache/macbook-loja/imagens/`.
- **Instalação:** roda `pkcon install|remove|update --noninteractive --plain`, com `LANG=C`. O progresso sai das linhas `Status:` e `Percentage:`: baixar é 0–50%, instalar é 50–100%. A senha é pedida pelo agente do polkit da sessão. Por isso a loja precisa ser aberta na sessão gráfica (pela Dock, pela Colheita ou pelo menu), não por SSH. Se o usuário cancelar a senha, a loja não mostra erro.
- **Instalados e atualizações:** `dpkg-query` e `apt list --upgradable`, sem root. Ao abrir, roda `pkcon refresh` em segundo plano e relê as atualizações.
- **Remoção segura:** antes de remover, simula com `apt-get -s remove`. Recusa se a remoção levar um pacote protegido, como o Plasma, o KWin, o PackageKit ou o Python, ou mais de 15 pacotes.

Tudo está em um arquivo, `loja.py` (Python 3 + PyQt5), sem compilação.

## Requisitos
Ubuntu 24.04 (ou derivado com AppStream 1.0 e PackageKit) e KDE Plasma 5:
```bash
sudo apt install python3-pyqt5 python3-yaml packagekit-tools appstream kde-cli-tools
```
`kde-cli-tools` fornece o `kioclient5`, que abre os apps instalados.

## Instalar
```bash
sudo make install                 # /usr/local/bin/macbook-loja e o atalho da Feira
sudo make install PREFIX=/usr     # ou em /usr
sudo make uninstall
```
Ou como pacote:
```bash
make deb                          # dist/macbook-loja_1.0.0_all.deb
sudo apt install ./dist/macbook-loja_1.0.0_all.deb
```
Para os links `appstream://` abrirem na loja:
`xdg-mime default macbook-loja.desktop x-scheme-handler/appstream`.

No Pomar OS, a etapa `75-macos.sh` faz tudo isso e também:
- põe a loja na Dock, no lugar do Discover;
- aponta o item "Feira…" do menu da pera para ela;
- esconde o Discover da Colheita.

## Desenvolver
```bash
make run                          # abre a loja a partir dos fontes
python3 loja.py appstream://org.kde.krita   # abre direto na página de um app
```
Variáveis para testar sem mexer no sistema:

| Variável | Padrão | Uso |
|---|---|---|
| `MACBOOK_LOJA_YAML` | `/var/lib/swcatalog/yaml` | Pasta do catálogo DEP-11 |
| `MACBOOK_LOJA_ICONES` | `/var/lib/swcatalog/icons` | Pasta dos ícones do catálogo |
| `MACBOOK_LOJA_PKCON` | `pkcon` | Programa chamado para instalar, remover e atualizar |
| `XDG_CACHE_HOME` | `~/.cache` | Onde ficam o cache do catálogo e as imagens |

Para mudar a vitrine, edite as listas `ESSENCIAIS` e `DESTAQUES` no início de `loja.py`. As seções e categorias ficam em `SECOES` e `CATEGORIAS`, que fazem o mapeamento das categorias do freedesktop. Ao mudar o formato do cache, aumente `VERSAO_CACHE`.

## Testes
```bash
make test        # ou: python3 teste_loja.py [caminho/do/loja.py]
SO=busca make test               # só os casos com "busca" no nome
DEPURAR=1 make test              # mostra o traceback das falhas
```
São 17 casos, todos sem tela (`QT_QPA_PLATFORM=offscreen`) e sem instalar nada. Eles usam:
- um catálogo de mentira, gerado na hora;
- um `pkcon` falso que registra os pedidos e simula o progresso;
- e, no último caso, o catálogo real do Ubuntu, quando existe na máquina.

| Caso | Confere |
|---|---|
| catálogo | pt-BR, backports de fora, `-updates` sobrescreve, ícones, URLs das capturas, campo `Developer` novo |
| cache | segunda leitura não relê o YAML |
| vitrine, seções, categorias | conteúdo e ordem; Cmd+[ volta |
| busca | sem acento, palavras-chave em pt-BR, "Nenhum resultado", Cmd+F, limpar a busca |
| página do app | textos, botão Obter, Remover escondido |
| Obter | chama o pkcon certo, mostra progresso, vira Abrir, Abrir abre |
| fila | duas instalações em sequência, clique duplo não duplica |
| remover | confirmação lista os pacotes extras; recusa pacotes do sistema |
| atualizações | contador na lateral, Atualizar Tudo, contador zera |
| falha | avisa erro de rede; não avisa quando o usuário cancela a senha |
| link appstream | abre a página do app |
| modo escuro | troca a cor de destaque e volta |
| catálogo real | mais de 1.500 apps, GIMP em pt-BR, mais de 80% com ícone, cache rápido |

Na suíte completa do Pomar OS (`85-testes.sh`), estes casos rodam no computador instalado, junto das capturas da vitrine e da página do GIMP nos modos claro e escuro.

## Limitações
- Só pacotes .deb do Ubuntu. Snap e Flatpak não aparecem; o Discover, que fica de reserva, mostra esses formatos.
- Não há notas, avaliações nem tamanho do download: o catálogo do Ubuntu não traz esses dados.
- Alguns resumos e descrições estão em inglês porque o catálogo não tem a tradução.
- Não dá para cancelar uma instalação em andamento.
