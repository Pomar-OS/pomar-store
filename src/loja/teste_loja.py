#!/usr/bin/env python3
"""Testes da App Store (loja.py), sem tela (offscreen) e sem instalar nada de verdade.

Usa um catálogo de mentira, um pkcon falso que registra os pedidos e simula o progresso, e o catálogo
real do Ubuntu numa checagem final (quando existe). Uso: python3 teste_loja.py [caminho/loja.py]
SO=trecho roda só os casos cujo nome contém o trecho.
"""
import gzip
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import time
import traceback
from pathlib import Path

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
BASE = Path(tempfile.mkdtemp(prefix='teste-loja-'))
os.environ['XDG_CACHE_HOME'] = str(BASE / 'cache')
YAML = BASE / 'yaml'
ICONES = BASE / 'icones'
os.environ['MACBOOK_LOJA_YAML'] = str(YAML)
os.environ['MACBOOK_LOJA_ICONES'] = str(ICONES)
LOG = BASE / 'pkcon.log'
ESTADO = BASE / 'instalados'
FALSO = BASE / 'pkcon'
FALSO.write_text(f"""#!/bin/bash
echo "$*" >> {LOG}
verbo=$1; shift; [ "$verbo" = refresh ] && exit 0
[ -f {BASE}/falhar ] && {{ cat {BASE}/falhar; exit 1; }}
printf 'Transaction:\\tResolving\\nPercentage:\\t100\\nTransaction:\\tInstalling\\nStatus: \\tRunning\\n'
printf 'Status: \\tDownloading packages\\n'
for x in 0 50 100; do printf 'Percentage:\\t%s\\n' $x; sleep 0.15; done
printf 'Status: \\tInstalling packages\\n'
for x in 40 80; do printf 'Percentage:\\t%s\\n' $x; sleep 0.15; done
for x in "$@"; do
  case "$verbo:$x" in
    *:--*) ;;
    install:*) echo "$x" >> {ESTADO};;
    remove:*) grep -vx "$x" {ESTADO} > {ESTADO}.n; mv {ESTADO}.n {ESTADO};;
  esac
done
[ "$verbo" = update ] && : > {BASE}/atualizacoes
printf 'Status: \\tFinished\\n'
""")
FALSO.chmod(0o755)
os.environ['MACBOOK_LOJA_PKCON'] = str(FALSO)

LOJA = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).with_name('loja.py'))


def doc(ident, pacote, nome, resumo, cats, stock='', capturas=0, nome_pt=None, extra=None):
    d = {'Type': 'desktop-application', 'ID': ident, 'Package': pacote,
         'Name': {'C': nome, **({'pt_BR': nome_pt} if nome_pt else {})},
         'Summary': {'C': resumo + ' (en)', 'pt_BR': resumo},
         'Description': {'C': '<p>English.</p>', 'pt_BR': f'<p>Descrição de {nome}. ' + 'x' * 220 + '</p>'},
         'Categories': cats, 'DeveloperName': {'C': f'Equipe {nome}'}, 'ProjectLicense': 'GPL-3.0+',
         'Url': {'homepage': f'https://exemplo.invalid/{pacote}'},
         'Icon': {'cached': [{'name': f'{pacote}.png', 'width': 64, 'height': 64}], **({'stock': stock} if stock else {})},
         'Launchable': {'desktop-id': [f'{pacote}.desktop']},
         'Keywords': {'C': ['paint'], 'pt_BR': ['pintura', 'desenho']} if 'Graphics' in cats else {}}
    if capturas:
        d['Screenshots'] = [{'default': True, 'thumbnails': [{'url': f'{pacote}/t.png', 'width': 752, 'height': 423}]}]
    d.update(extra or {})
    return d


def gravar(nome, origem, docs):
    import yaml
    YAML.mkdir(parents=True, exist_ok=True)
    cab = {'File': 'DEP-11', 'Version': '0.14', 'Origin': origem, 'MediaBaseUrl': 'https://media.invalid/noble'}
    with gzip.open(YAML / nome, 'wt') as f:
        yaml.safe_dump_all([cab] + docs, f, allow_unicode=True)


def preparar_catalogo():
    from PyQt5.QtGui import QColor, QImage
    base = [
        doc('org.gimp.GIMP', 'gimp', 'GNU Image Manipulation Program', 'Crie e edite imagens', ['Graphics', '2DGraphics'],
            capturas=1, nome_pt='Programa de manipulação de imagem do GNU'),
        doc('org.kde.krita', 'krita', 'Krita', 'Pintura digital', ['Graphics'], capturas=1,
            extra={'DeveloperName': None, 'Developer': {'id': 'kde.org', 'name': {'C': 'KDE'}}}),
        doc('org.kde.kdenlive', 'kdenlive', 'Kdenlive', 'Editor de vídeo', ['AudioVideo', 'AudioVideoEditing']),
        doc('supertuxkart', 'supertuxkart', 'SuperTuxKart', 'Corrida de kart', ['Game']),
        doc('org.example.musica', 'musicaapp', 'Tocador', 'Ouça música à vontade', ['Audio', 'Player']),
        doc('org.example.ide', 'idezinha', 'Idezinha', 'Ambiente de programação', ['Development', 'IDE']),
        doc('org.example.velho', 'velhoapp', 'Nome Velho', 'Resumo velho', ['Office']),
        doc('org.example.sistema', 'plasma-desktop', 'Área de Trabalho', 'Parte do sistema', ['System']),
        {'Type': 'addon', 'ID': 'gimp-extras', 'Package': 'gimp-data-extras', 'Name': {'C': 'Extras'}},
        {'Type': 'desktop-application', 'ID': 'sem.pacote', 'Name': {'C': 'Sem pacote'}},
    ]
    gravar('x_dists_noble_main_dep11_Components-amd64.yml.gz', 'ubuntu-noble-main', base)
    gravar('x_dists_noble-updates_main_dep11_Components-amd64.yml.gz', 'ubuntu-noble-updates-main',
           [doc('org.example.velho', 'velhoapp', 'Nome Novo', 'Resumo novo', ['Office'])])
    gravar('x_dists_noble-backports_main_dep11_Components-amd64.yml.gz', 'ubuntu-noble-backports-main',
           [doc('org.example.backport', 'backportapp', 'Backport', 'Não deve aparecer', ['Office'])])
    for origem in ('ubuntu-noble-main', 'ubuntu-noble-updates-main'):
        d = ICONES / origem / '64x64'
        d.mkdir(parents=True, exist_ok=True)
        for p in ('gimp', 'krita', 'kdenlive', 'supertuxkart', 'musicaapp', 'idezinha', 'velhoapp', 'plasma-desktop'):
            im = QImage(64, 64, QImage.Format_ARGB32)
            im.fill(QColor('#3366cc'))
            im.save(str(d / f'{p}.png'))


casos = []


def caso(f):
    casos.append(f)
    return f


def main():
    from PyQt5.QtCore import Qt, QTimer
    from PyQt5.QtGui import QColor, QPalette
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication, QLabel, QMessageBox

    app = QApplication(sys.argv)
    from importlib.machinery import SourceFileLoader   # o instalado não tem extensão .py
    spec = importlib.util.spec_from_file_location('loja', LOJA, loader=SourceFileLoader('loja', str(LOJA)))
    lj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lj)
    preparar_catalogo()
    ESTADO.write_text('krita\n')
    (BASE / 'atualizacoes').write_text('krita/noble-updates 5.2 amd64 [upgradable from: 5.1]\n'
                                       'libfoo1/noble-updates 2.0 amd64 [upgradable from: 1.0]\n')
    lj.pacotes_instalados = lambda: set(ESTADO.read_text().split())
    lj.atualizacoes = lambda: lj.ler_lista_apt((BASE / 'atualizacoes').read_text())
    remocao = {'gimp': ['gimp', 'gimp-data'], 'plasma-desktop': ['plasma-desktop', 'kwin-x11']}
    lj.simular_remocao = lambda p: remocao.get(p, [p])
    abertos = []
    lj.Loja.abrir = lambda self, a: abertos.append(a['pacote']) or True

    def esperar(cond, t=8.0):
        fim = time.time() + t
        while time.time() < fim:
            app.processEvents()
            if cond():
                return True
            time.sleep(0.02)
        app.processEvents()
        return bool(cond())

    def textos(w):
        return [l.text() for l in w.findChildren(QLabel)]

    def pedidos():
        return [l for l in LOG.read_text().splitlines() if not l.startswith('refresh')] if LOG.exists() else []

    estado = {}

    def janela():
        if 'j' not in estado:
            loja = lj.Loja()
            j = lj.Janela(loja)
            j.show()
            j.carregar()
            assert esperar(lambda: loja.apps and loja.atualizacoes_lidas), 'loja não carregou'
            estado['j'] = j
        return estado['j']

    def cartoes(w=None):
        w = w or janela().pilha.currentWidget()
        return [c for c in w.findChildren(lj.Cartao)]

    @caso
    def catalogo_em_portugues_e_sem_backports():
        apps = lj.ler_catalogo()
        por = {a['id']: a for a in apps}
        assert 'org.example.backport' not in por, 'backports entrou no catálogo'
        assert 'gimp-extras' not in por and 'sem.pacote' not in por, 'complemento ou app sem pacote entrou'
        assert por['org.gimp.GIMP']['nome'] == 'GIMP', 'nome curto do GIMP'
        assert por['org.kde.krita']['resumo'] == 'Pintura digital', 'resumo não está em pt-BR'
        assert por['org.kde.krita']['dev'] == 'KDE', 'desenvolvedor no formato novo (Developer)'
        assert por['org.example.velho']['nome'] == 'Nome Novo', 'noble-updates não substituiu o catálogo base'
        assert por['org.kde.krita']['icone'].endswith('64x64/krita.png'), 'ícone local não achado'
        assert por['org.kde.krita']['capturas'] == ['https://media.invalid/noble/krita/t.png'], 'URL da captura'

    @caso
    def catalogo_usa_cache():
        lj.ler_catalogo()
        c = Path(os.environ['XDG_CACHE_HOME']) / 'macbook-loja' / 'catalogo.json'
        assert c.exists(), 'cache não gravado'
        antes = c.stat().st_mtime_ns
        import yaml
        orig = yaml.load_all
        yaml.load_all = lambda *a, **k: (_ for _ in ()).throw(AssertionError('releu o YAML com cache válido'))
        try:
            lj.ler_catalogo()
        finally:
            yaml.load_all = orig
        assert c.stat().st_mtime_ns == antes, 'cache regravado sem mudança'

    @caso
    def abre_em_descobrir_com_destaques():
        j = janela()
        assert j.nav.currentItem().data(Qt.UserRole) == 'descobrir'
        w = j.pilha.currentWidget()
        assert 'Descobrir' in textos(w) and 'Apps essenciais' in textos(w), textos(w)[:6]
        assert w.findChildren(lj.Destaque), 'sem banner de destaque'
        nomes = [c.app['pacote'] for c in cartoes()]
        assert nomes[:2] == ['gimp', 'krita'], f'ordem dos essenciais: {nomes[:4]}'

    @caso
    def secoes_da_barra_lateral():
        j = janela()
        for chave, esperado, ausente in [('criar', 'gimp', 'supertuxkart'), ('jogar', 'supertuxkart', 'gimp'),
                                         ('desenvolver', 'idezinha', 'gimp'), ('trabalhar', 'velhoapp', 'gimp')]:
            j.selecionar(chave)
            app.processEvents()
            p = [c.app['pacote'] for c in cartoes()]
            assert esperado in p and ausente not in p, f'{chave}: {p}'

    @caso
    def categorias_abrem_lista():
        j = janela()
        j.selecionar('categorias')
        app.processEvents()
        tiles = [t for t in j.pilha.currentWidget().findChildren(lj.QFrame) if t.objectName() == 'tile']
        assert len(tiles) == len(lj.CATEGORIAS), len(tiles)
        musica = tiles[[c[1] for c in lj.CATEGORIAS].index('Música')]
        QTest.mouseClick(musica, Qt.LeftButton)
        app.processEvents()
        assert [c.app['pacote'] for c in cartoes()] == ['musicaapp'], [c.app['pacote'] for c in cartoes()]
        assert j.voltar_bt.isVisible(), 'sem botão voltar'
        QTest.keyClick(j, Qt.Key_BracketLeft, Qt.ControlModifier)
        app.processEvents()
        assert 'Categorias' in textos(j.pilha.currentWidget()), 'Cmd+[ não voltou'

    @caso
    def busca_sem_acento_e_por_palavra_chave():
        j = janela()
        loja = j.loja
        assert loja.buscar('gimp')[0]['pacote'] == 'gimp'
        assert loja.buscar('MUSICA')[0]['pacote'] == 'musicaapp', 'busca não ignora acento/maiúscula'
        assert loja.buscar('pintura')[0]['pacote'] in ('gimp', 'krita'), 'palavra-chave em pt-BR'
        assert loja.buscar('zzzz') == []
        QTest.keyClicks(j.busca, 'kart')
        assert esperar(lambda: any('Resultados para' in t for t in textos(j.pilha.currentWidget())))
        assert [c.app['pacote'] for c in cartoes()] == ['supertuxkart']
        j.busca.clear()
        QTest.keyClicks(j.busca, 'nadaassim')
        assert esperar(lambda: any('Nenhum resultado' in t for t in textos(j.pilha.currentWidget())))
        QTest.keyClick(j, Qt.Key_F, Qt.ControlModifier)
        assert j.busca.hasFocus() or QApplication.focusWidget() is j.busca, 'Cmd+F não focou a busca'
        j.busca.clear()
        assert esperar(lambda: 'Descobrir' in textos(j.pilha.currentWidget())), 'limpar a busca não voltou à seção'
        QTest.keyClicks(j.busca, 'gimp')
        j.busca.clear()
        j.mostrar_app(j.loja.por_pacote['krita'])  # abrir algo logo depois de limpar não pode ser desfeito
        esperar(lambda: False, 0.6)
        assert 'Pintura digital' in textos(j.pilha.currentWidget()), 'limpar a busca fechou a página aberta'

    @caso
    def pagina_do_app():
        j = janela()
        j.mostrar_app(j.loja.por_pacote['gimp'])
        w = j.pilha.currentWidget()
        t = textos(w)
        for esperado in ('GIMP', 'Crie e edite imagens', 'Equipe GNU Image Manipulation Program', 'CATEGORIA',
                         'Gráficos e Design', 'Pré-visualização', 'gimp'):
            assert esperado in t, f'faltou “{esperado}” na página'
        b = w.findChild(lj.BotaoObter)
        assert b.text() == 'Obter' and b.objectName() == 'obterGrande', (b.text(), b.objectName())
        assert not j.bt_remover.isVisible(), 'Remover aparece em app não instalado'

    @caso
    def obter_instala_com_progresso():
        j = janela()
        LOG.write_text('')
        j.mostrar_app(j.loja.por_pacote['gimp'])
        b = j.pilha.currentWidget().findChild(lj.BotaoObter)
        QTest.mouseClick(b, Qt.LeftButton)
        assert esperar(lambda: j.loja.ops.atual == 'gimp', 3), 'instalação não começou'
        vistos = set()
        assert esperar(lambda: vistos.add(j.loja.ops.pct) or j.loja.ops.atual is None, 10), 'não terminou'
        assert pedidos() == ['install --noninteractive --plain gimp'], pedidos()
        assert any(0 < p < 100 for p in vistos), f'sem progresso: {sorted(vistos)}'
        assert esperar(lambda: b.text() == 'Abrir'), f'botão ficou “{b.text()}”'
        assert esperar(lambda: j.bt_remover.isVisible()), 'Remover não apareceu após instalar'
        QTest.mouseClick(b, Qt.LeftButton)
        assert abertos[-1:] == ['gimp'], 'Abrir não abriu o app'

    @caso
    def progresso_e_selo_na_dock():
        # barra de progresso no ícone da Loja enquanto instala (LauncherEntry pelo comum/dock_emblema.py)
        if lj.dock_emblema is None:
            return
        os.environ['POMAR_DOCK_EMBLEMA_MUDO'] = '1'
        lj.dock_emblema._ultimo.clear()
        lj.dock_emblema.enviados.clear()
        j = janela()
        j.loja.ops.pedir('instalar', ['gimp'], 'gimp')
        assert esperar(lambda: j.loja.ops.atual is None, 10), 'não terminou'
        env = [p for a, p in lj.dock_emblema.enviados if a == 'macbook-loja']
        assert any(p.get('progress-visible') for p in env), env
        assert any(0 < p.get('progress', 0) < 1 for p in env), env
        assert env[-1].get('progress-visible') is False or any(p.get('progress-visible') is False for p in env[-2:]), env
        # selo: o número de atualizações
        j.loja.atualizaveis = {}
        lj.dock_emblema.contagem('macbook-loja', 0)
        j.loja.recarregar_estado()
        assert esperar(lambda: any('count' in p for a, p in lj.dock_emblema.enviados if a == 'macbook-loja'), 8), \
            lj.dock_emblema.enviados

    @caso
    def fila_de_varias_instalacoes():
        j = janela()
        LOG.write_text('')
        j.loja.ops.pedir('instalar', ['kdenlive'], 'kdenlive')
        j.loja.ops.pedir('instalar', ['idezinha'], 'idezinha')
        j.loja.ops.pedir('instalar', ['idezinha'], 'idezinha')  # clique duplo não duplica
        assert j.loja.situacao('idezinha') == 'fila'
        assert esperar(lambda: not j.loja.ops.atual and not j.loja.ops.fila, 15)
        assert pedidos() == ['install --noninteractive --plain kdenlive', 'install --noninteractive --plain idezinha'], \
            pedidos()
        assert esperar(lambda: {'kdenlive', 'idezinha'} <= j.loja.instalados)

    @caso
    def remover_pede_confirmacao():
        j = janela()
        LOG.write_text('')
        app_ = j.loja.por_pacote['gimp']
        mensagens = []
        j._confirmar = lambda caixa: (mensagens.append(caixa.informativeText()),
                                      [b for b in caixa.buttons() if b.text() == 'Remover'][0])[1]
        j.remover(app_)
        assert mensagens and 'gimp-data' in mensagens[0], mensagens
        assert esperar(lambda: not j.loja.ops.atual and pedidos() == ['remove --noninteractive --plain gimp'], 8), \
            pedidos()
        assert esperar(lambda: 'gimp' not in j.loja.instalados)

    @caso
    def nao_remove_parte_do_sistema():
        j = janela()
        LOG.write_text('')
        avisos = []
        orig = QMessageBox.information
        QMessageBox.information = lambda *a, **k: avisos.append(a[2])
        try:
            j.remover(j.loja.por_pacote['plasma-desktop'])
        finally:
            QMessageBox.information = orig
        app.processEvents()
        assert avisos and 'faz parte do sistema' in avisos[0], avisos
        assert pedidos() == [], 'tentou remover pacote do sistema'

    @caso
    def atualizacoes_com_contador():
        j = janela()
        LOG.write_text('')
        it = [j.nav.item(i) for i in range(j.nav.count()) if j.nav.item(i).data(Qt.UserRole) == 'atualizacoes'][0]
        assert it.data(Qt.UserRole + 1) == 2, f'contador: {it.data(Qt.UserRole + 1)}'
        j.selecionar('atualizacoes')
        app.processEvents()
        w = j.pilha.currentWidget()
        assert [c.app['pacote'] for c in cartoes(w)] == ['krita'], [c.app['pacote'] for c in cartoes(w)]
        assert any('libfoo1' in t for t in textos(w)), 'pacotes do sistema não listados'
        b = [x for x in w.findChildren(lj.QPushButton) if x.text() == 'Atualizar Tudo']
        assert b, 'sem Atualizar Tudo'
        assert cartoes(w)[0].botao.text() == 'Atualizar'
        QTest.mouseClick(b[0], Qt.LeftButton)
        assert esperar(lambda: not j.loja.ops.atual and pedidos() == ['update --noninteractive --plain'], 8), pedidos()
        assert esperar(lambda: it.data(Qt.UserRole + 1) is None), 'contador não zerou'
        assert esperar(lambda: any('Todos os apps estão atualizados' in t for t in textos(j.pilha.currentWidget())))

    @caso
    def instalados():
        j = janela()
        j.selecionar('instalados')
        app.processEvents()
        p = [c.app['pacote'] for c in cartoes()]
        assert 'krita' in p and 'supertuxkart' not in p, p
        assert all(c.botao.text() == 'Abrir' for c in cartoes()), [c.botao.text() for c in cartoes()]

    @caso
    def falha_avisa_e_cancelar_senha_nao():
        j = janela()
        (BASE / 'falhar').write_text('Fatal error: falhou o download\n')
        try:
            j.loja.ops.pedir('instalar', ['supertuxkart'], 'supertuxkart')
            assert esperar(lambda: not j.loja.ops.atual, 5)
            caixas = [c for c in j.findChildren(QMessageBox) if c.isVisible()]
            assert caixas and 'SuperTuxKart' in caixas[-1].text(), [c.text() for c in caixas]
            for c in caixas:
                c.close()
            (BASE / 'falhar').write_text('Fatal error: Not authorized\n')
            j.loja.ops.pedir('instalar', ['supertuxkart'], 'supertuxkart')
            assert esperar(lambda: not j.loja.ops.atual, 5)
            assert not [c for c in j.findChildren(QMessageBox) if c.isVisible()], 'avisou quando o usuário cancelou'
            assert j.loja.situacao('supertuxkart') == 'obter'
        finally:
            (BASE / 'falhar').unlink()

    @caso
    def link_appstream_abre_o_app():
        assert lj.id_do_argumento('appstream://org.kde.krita') == 'org.kde.krita'
        assert lj.id_do_argumento('appstream:org.kde.krita') == 'org.kde.krita'
        loja = lj.Loja()
        j = lj.Janela(loja, 'org.kde.krita')
        j.show()
        j.carregar()
        assert esperar(lambda: 'Pintura digital' in textos(j.pilha.currentWidget())), 'link não abriu o Krita'
        assert j.pilha.count() == 2, 'voltar deveria levar à vitrine'
        j.close()

    @caso
    def modo_escuro():
        j = janela()
        pal = QPalette(j.palette())
        pal.setColor(QPalette.Window, QColor('#2b2b2d'))
        pal.setColor(QPalette.Base, QColor('#1e1e1e'))
        pal.setColor(QPalette.WindowText, QColor('#ffffff'))
        app.setPalette(pal)
        assert esperar(lambda: j.loja.acento == '#0a84ff'), 'não mudou para o azul do modo escuro'
        assert '#1e1e1e' in j.styleSheet()
        pal.setColor(QPalette.Window, QColor('#efefef'))
        pal.setColor(QPalette.Base, QColor('#ffffff'))
        pal.setColor(QPalette.WindowText, QColor('#000000'))
        app.setPalette(pal)
        assert esperar(lambda: j.loja.acento == '#007aff'), 'não voltou ao claro'

    @caso
    def catalogo_real_do_ubuntu():
        real = Path('/var/lib/swcatalog/yaml')
        if not list(real.glob('*.yml.gz')):
            print('        (sem catálogo real nesta máquina: pulado)')
            return
        lj.YAML_DIR, lj.ICONES_DIR = real, Path('/var/lib/swcatalog/icons')
        t = time.time()
        apps = lj.ler_catalogo()
        t1 = time.time() - t
        t = time.time()
        lj.ler_catalogo()
        t2 = time.time() - t
        por = {a['pacote']: a for a in apps}
        assert len(apps) > 1500, f'só {len(apps)} apps'
        assert 'gimp' in por and por['gimp']['nome'] == 'GIMP' and 'imagens' in por['gimp']['resumo'].lower(), \
            por.get('gimp', {}).get('resumo')
        com_icone = sum(1 for a in apps if a['icone'] or a['stock'])
        assert com_icone > len(apps) * 0.8, f'poucos ícones: {com_icone}/{len(apps)}'
        assert t2 < 3, f'cache lento: {t2:.1f}s'
        print(f'        ({len(apps)} apps; leitura {t1:.1f}s, com cache {t2:.2f}s)')

    so = os.environ.get('SO', '')
    ok = 0
    sel = [c for c in casos if so in c.__name__]
    for c in sel:
        nome = c.__name__.replace('_', ' ')
        try:
            c()
            ok += 1
            print(f'OK    loja: {nome}')
        except Exception as e:
            print(f'FALHA loja: {nome}\n        → {e}')
            if os.environ.get('DEPURAR'):
                traceback.print_exc()
    print(f'== App Store: {ok}/{len(sel)} OK')
    shutil.rmtree(BASE, ignore_errors=True)
    return 0 if ok == len(sel) else 1


if __name__ == '__main__':
    sys.exit(main())
