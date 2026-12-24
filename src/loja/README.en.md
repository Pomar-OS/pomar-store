[🇧🇷 Português](README.md) · 🇺🇸 English

# Feira: app store (macbook-loja)

An app store in the style of the macOS store, for Ubuntu 24.04 with KDE Plasma 5. *Feira* means "market" in
Portuguese; the interface is in Brazilian Portuguese.
It is part of [Pomar OS](../../../../README.en.md), but it also works on its own.

![Feira: the Descobrir (Discover) showcase](../../../../docs/imagens/feira.webp)

## What it does
| In the Mac store | In Feira |
|---|---|
| Sidebar with search, Discover, Create, Work, Play, Develop, Categories, Updates | The same, with icons in the accent color and the number of pending updates |
| Showcase with banners and lists | Gradient banners (Krita, Kdenlive), "Apps essenciais" (essential apps) and one list per section, with "Ver Tudo" (See All) |
| App page | Icon, name, summary, developer, info strip (category, developer, license, package), screenshots and description |
| Get → progress ring → Open | The same; the system asks for the password (polkit); requests made in a row go into a queue |
| Update / Update All | The same; system updates are shown in summary |
| Deleting an app | "Remover…" (Remove…) on the app page, with confirmation; system packages are protected |
| Light and dark mode | Follows the system theme instantly |
| Store links | `appstream://<id>` links open the app's page |

Shortcuts: Cmd+F search, Cmd+[ back, Cmd+R reload, Cmd+W close, Cmd+Q quit (with keyd, Cmd becomes Ctrl).

## How it works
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
(The labels in the diagram are the Portuguese names used in the code: *catálogo* = catalog, *instalados /
atualizáveis* = installed / upgradable, *fila* = queue, *Janela* = window, *barra lateral* = sidebar.)

- **Catalog:** reads apt's DEP-11 files, only the `desktop-application` components that have a package. The order
  is base, then `-updates` and `-security`, with newer entries overriding older ones; backports and proposed are
  left out. Texts come in pt_BR, then pt, then the original. The first read takes about 10 s on a 2011 i7; after
  that it comes from `~/.cache/macbook-loja/catalogo.json`, which is invalidated when apt's files change.
- **Icons:** first the system icon theme (with MacTahoe, they look Mac-like), then the catalog's cached icon, and on
  the app page the 128 px icon downloaded from the internet.
- **Screenshots:** downloaded from `appstream.ubuntu.com` and kept in `~/.cache/macbook-loja/imagens/`.
- **Installing:** runs `pkcon install|remove|update --noninteractive --plain`, with `LANG=C`. Progress comes from
  the `Status:` and `Percentage:` lines: downloading is 0–50%, installing is 50–100%. The password is requested by
  the session's polkit agent, so the store has to be opened in the graphical session (from the Dock, Colheita or
  the menu), not over SSH. If the user cancels the password prompt, the store shows no error.
- **Installed apps and updates:** `dpkg-query` and `apt list --upgradable`, without root. On startup it runs
  `pkcon refresh` in the background and rereads the updates.
- **Safe removal:** before removing, it simulates with `apt-get -s remove`. It refuses if the removal would take a
  protected package with it, such as Plasma, KWin, PackageKit or Python, or more than 15 packages.

Everything is in a single file, `loja.py` (Python 3 + PyQt5), with no build step.

## Requirements
Ubuntu 24.04 (or a derivative with AppStream 1.0 and PackageKit) and KDE Plasma 5:
```bash
sudo apt install python3-pyqt5 python3-yaml packagekit-tools appstream kde-cli-tools
```
`kde-cli-tools` provides `kioclient5`, which opens the installed apps.

## Install
```bash
sudo make install                 # /usr/local/bin/macbook-loja e o atalho da Feira
sudo make install PREFIX=/usr     # ou em /usr
sudo make uninstall
```
(`make install` puts `macbook-loja` in `/usr/local/bin` together with the Feira launcher; `PREFIX=/usr` installs
under `/usr` instead.)

Or as a package:
```bash
make deb                          # dist/macbook-loja_1.0.0_all.deb
sudo apt install ./dist/macbook-loja_1.0.0_all.deb
```
To make `appstream://` links open in the store:
`xdg-mime default macbook-loja.desktop x-scheme-handler/appstream`.

In Pomar OS, step `75-macos.sh` does all of this and also:
- puts the store in the Dock, in place of Discover;
- points the "Feira…" item of the pear menu to it;
- hides Discover from Colheita.

## Development
```bash
make run                          # abre a loja a partir dos fontes
python3 loja.py appstream://org.kde.krita   # abre direto na página de um app
```
(`make run` opens the store from the source files; passing an `appstream://` link opens that app's page directly.)

Variables for testing without touching the system:

| Variable | Default | Use |
|---|---|---|
| `MACBOOK_LOJA_YAML` | `/var/lib/swcatalog/yaml` | Folder of the DEP-11 catalog |
| `MACBOOK_LOJA_ICONES` | `/var/lib/swcatalog/icons` | Folder of the catalog icons |
| `MACBOOK_LOJA_PKCON` | `pkcon` | Program called to install, remove and update |
| `XDG_CACHE_HOME` | `~/.cache` | Where the catalog cache and the images are kept |

To change the showcase, edit the `ESSENCIAIS` and `DESTAQUES` lists at the top of `loja.py`. Sections and
categories are in `SECOES` and `CATEGORIAS`, which map the freedesktop categories. When you change the cache
format, increase `VERSAO_CACHE`.

## Tests
```bash
make test        # ou: python3 teste_loja.py [caminho/do/loja.py]
SO=busca make test               # só os casos com "busca" no nome
DEPURAR=1 make test              # mostra o traceback das falhas
```
(`make test` is the same as `python3 teste_loja.py [path/to/loja.py]`; `SO=busca` runs only the cases with "busca"
(search) in their name; `DEPURAR=1` shows the traceback of failures.)

There are 17 cases, all headless (`QT_QPA_PLATFORM=offscreen`) and without installing anything. They use:
- a fake catalog, generated on the fly;
- a fake `pkcon` that records the requests and simulates progress;
- and, in the last case, the real Ubuntu catalog, when the machine has it.

| Case | Checks |
|---|---|
| catalog | pt-BR, backports left out, `-updates` overrides, icons, screenshot URLs, new `Developer` field |
| cache | the second read does not reread the YAML |
| showcase, sections, categories | content and order; Cmd+[ goes back |
| search | accent-insensitive, pt-BR keywords, "Nenhum resultado" (no results), Cmd+F, clearing the search |
| app page | texts, Get button, Remove hidden |
| Get | calls the right pkcon, shows progress, turns into Open, Open opens |
| queue | two installs in a row, a double click does not duplicate |
| remove | the confirmation lists the extra packages; refuses system packages |
| updates | counter in the sidebar, Update All, counter goes back to zero |
| failure | reports a network error; does not report when the user cancels the password prompt |
| appstream link | opens the app page |
| dark mode | switches the accent color and back |
| real catalog | more than 1,500 apps, GIMP in pt-BR, more than 80% with an icon, fast cache |

In the full Pomar OS suite (`85-testes.sh`), these cases run on the installed computer, together with screenshots
of the showcase and of the GIMP page in light and dark mode.

## Limitations
- Only Ubuntu .deb packages. Snap and Flatpak do not show up; Discover, which is kept as a fallback, shows those
  formats.
- No ratings, reviews or download size: the Ubuntu catalog does not include that data.
- Some summaries and descriptions are in English because the catalog has no translation for them.
- An installation in progress cannot be cancelled.
