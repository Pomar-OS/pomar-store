# App Store (macbook-loja): instalar, testar e empacotar.
#   make install            instala em /usr/local (precisa de sudo)
#   make install PREFIX=/usr
#   make uninstall
#   make test               testes sem tela (não instalam nada)
#   make deb                gera dist/macbook-loja_<versão>_all.deb
PREFIX  ?= /usr/local
DESTDIR ?=
VERSAO  := $(shell python3 loja.py --version | cut -d' ' -f2)

.PHONY: install uninstall test deb run clean

install:
	install -Dm755 loja.py $(DESTDIR)$(PREFIX)/bin/macbook-loja
	install -Dm644 macbook-loja.desktop $(DESTDIR)$(PREFIX)/share/applications/macbook-loja.desktop
	-[ -z "$(DESTDIR)" ] && update-desktop-database -q $(PREFIX)/share/applications

uninstall:
	rm -f $(DESTDIR)$(PREFIX)/bin/macbook-loja $(DESTDIR)$(PREFIX)/share/applications/macbook-loja.desktop

test:
	python3 teste_loja.py loja.py

run:
	python3 loja.py

deb:
	bash empacotar-deb.sh

clean:
	rm -rf dist __pycache__
