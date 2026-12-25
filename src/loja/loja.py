#!/usr/bin/env python3
"""App Store: loja de apps com a cara e o uso da App Store do macOS.

Catálogo: AppStream do Ubuntu (/var/lib/swcatalog), com nomes, descrições, ícones e capturas em pt-BR.
Instalação: PackageKit (pkcon), que pede a senha pelo agente do polkit da sessão, como o Discover.
O Discover continua instalado como reserva.
"""
import gzip
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

try:
    import marca                      # comum/marca.py: nomes da marca ativa (Pomar, ou o pacote instalado)
except ImportError:
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'comum'))
    import marca
try:
    import dock_emblema               # comum/dock_emblema.py: selo e barra de progresso no ícone da Dock
except ImportError:
    try:
        sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'comum'))
        import dock_emblema
    except ImportError:
        dock_emblema = None
from PyQt5 import sip
from PyQt5.QtCore import (QEvent, QObject, QProcess, QProcessEnvironment, QRectF, QSize, QThread, QTimer, QUrl, Qt,
                          pyqtSignal)
from PyQt5.QtGui import (QColor, QDesktopServices, QFont, QFontMetrics, QIcon, QKeySequence, QLinearGradient,
                         QPainter, QPainterPath, QPalette, QPen, QPixmap)
from PyQt5.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PyQt5.QtWidgets import (QAction, QApplication, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                             QListWidgetItem, QMainWindow, QMessageBox, QPushButton, QScrollArea, QShortcut,
                             QSizePolicy, QStackedWidget, QStyledItemDelegate, QVBoxLayout, QWidget)

__version__ = '1.0.0'

YAML_DIR = Path(os.environ.get('MACBOOK_LOJA_YAML', '/var/lib/swcatalog/yaml'))
ICONES_DIR = Path(os.environ.get('MACBOOK_LOJA_ICONES', '/var/lib/swcatalog/icons'))
CACHE = Path(os.environ.get('XDG_CACHE_HOME', str(Path.home() / '.cache'))) / 'macbook-loja'
VERSAO_CACHE = 3
IDIOMAS = ('pt_BR', 'pt', 'C')
PKCON = os.environ.get('MACBOOK_LOJA_PKCON', 'pkcon')
APP_DOCK = 'macbook-loja'  # o .desktop da Loja na Dock (selo de atualizações e barra de progresso)

# Seções da barra lateral (como na App Store) e categorias do freedesktop que cada uma reúne
SECOES = [
    ('criar', 'Criar', 'applications-graphics',
     {'Graphics', '2DGraphics', '3DGraphics', 'VectorGraphics', 'RasterGraphics', 'Photography', 'AudioVideoEditing',
      'Recorder', 'Sequencer', 'Midi', 'Publishing', 'Mixer'}),
    ('trabalhar', 'Trabalhar', 'applications-office',
     {'Office', 'WordProcessor', 'Spreadsheet', 'Presentation', 'Finance', 'ProjectManagement', 'Calendar',
      'ContactManagement', 'Email'}),
    ('jogar', 'Jogar', 'applications-games', {'Game'}),
    ('desenvolver', 'Desenvolver', 'applications-development', {'Development', 'IDE', 'RevisionControl', 'Debugger'}),
]
CATEGORIAS = [
    ('educacao', 'Educação', 'applications-education', {'Education'}),
    ('ciencia', 'Ciência', 'applications-science', {'Science', 'Math', 'Astronomy', 'Chemistry', 'Physics'}),
    ('design', 'Gráficos e Design', 'applications-graphics', {'Graphics'}),
    ('foto-video', 'Foto e Vídeo', 'applications-multimedia', {'Photography', 'Video', 'AudioVideo'}),
    ('musica', 'Música', 'applications-multimedia', {'Audio', 'Music'}),
    ('produtividade', 'Produtividade', 'applications-office', {'Office'}),
    ('financas', 'Finanças', 'applications-office', {'Finance'}),
    ('internet', 'Internet e Redes Sociais', 'applications-internet',
     {'Network', 'WebBrowser', 'InstantMessaging', 'Chat', 'Email', 'FileTransfer', 'P2P'}),
    ('jogos', 'Jogos', 'applications-games', {'Game'}),
    ('desenvolvedores', 'Ferramentas de Desenvolvimento', 'applications-development', {'Development'}),
    ('utilitarios', 'Utilitários', 'applications-utilities', {'Utility'}),
    ('sistema', 'Sistema', 'applications-system', {'System', 'Settings', 'Monitor'}),
    ('acessibilidade', 'Acessibilidade', 'preferences-desktop-accessibility', {'Accessibility'}),
]
# Apps conhecidos que abrem a vitrine (os que existirem no catálogo), por pacote
ESSENCIAIS = ['gimp', 'inkscape', 'krita', 'kdenlive', 'obs-studio', 'audacity', 'blender', 'darktable', 'shotcut',
              'handbrake', 'thunderbird', 'calibre', 'gnucash', 'scribus', 'freecad', 'kicad', 'stellarium',
              'musescore3', 'ardour', 'lmms', 'telegram-desktop', 'filezilla', 'qbittorrent', 'remmina',
              'kdeconnect', 'gnome-boxes', 'geany', 'kdevelop', 'supertuxkart', '0ad', 'minetest', 'supertux',
              'kpat', 'gnome-chess', 'hedgewars', 'wesnoth']
DESTAQUES = [('krita', 'DESTAQUE', ('#ff6b6b', '#c3306b')), ('kdenlive', 'EDITE SEUS VÍDEOS', ('#4a7bff', '#6a3de8')),
             ('supertuxkart', 'PARA JOGAR', ('#21c07a', '#127a9c'))]
NOMES_CURTOS = {'gimp': 'GIMP'}
# Pacotes que a loja nunca remove (o sistema e este projeto dependem deles)
PROTEGIDOS = {'plasma-desktop', 'plasma-workspace', 'kwin-x11', 'sddm', 'plank', 'touchegg', 'keyd', 'network-manager',
              'plasma-discover', 'dolphin', 'konsole', 'systemsettings', 'sudo', 'openssh-server', 'python3',
              'python3-pyqt5', 'kio', 'packagekit', 'apt', 'dpkg', 'systemd', 'ubuntu-minimal', 'linux-generic',
              'google-chrome-stable', 'grub-efi-amd64', 'policykit-1', 'polkitd'}


def sem_acento(s):
    return ''.join(c for c in unicodedata.normalize('NFD', (s or '').lower()) if unicodedata.category(c) != 'Mn')


def loc(v):
    """Texto no idioma do usuário (pt_BR, depois pt, depois o original)."""
    if isinstance(v, dict):
        for l in IDIOMAS:
            if v.get(l):
                return v[l]
        return next((x for x in v.values() if x), '')
    return v or ''


def _url(base, u):
    if not u:
        return ''
    return u if '://' in u else f"{base.rstrip('/')}/{u.lstrip('/')}"


def _componente(d, origem, base):
    ic = d.get('Icon') or {}
    icone = ''
    for c in sorted(ic.get('cached') or [], key=lambda c: -int(c.get('width', 0))):
        p = ICONES_DIR / origem / f"{c.get('width')}x{c.get('height')}" / c.get('name', '')
        if p.is_file():
            icone = str(p)
            break
    remoto = ''
    for r in sorted(ic.get('remote') or [], key=lambda c: -int(c.get('width', 0))):
        remoto = _url(base, r.get('url'))
        break
    capturas = []
    for s in sorted(d.get('Screenshots') or [], key=lambda s: not s.get('default')):
        th = sorted(s.get('thumbnails') or [], key=lambda t: abs(int(t.get('width', 0)) - 752))
        u = _url(base, th[0].get('url')) if th else _url(base, (s.get('source-image') or {}).get('url'))
        if u:
            capturas.append(u)
    kw = d.get('Keywords') or {}
    palavras = []
    if isinstance(kw, dict):
        for l in IDIOMAS:
            palavras += [str(x) for x in kw.get(l) or []]
    lanc = (d.get('Launchable') or {}).get('desktop-id') or []
    ident = str(d['ID'])
    pacote = str(d['Package'])
    nome = NOMES_CURTOS.get(pacote) or loc(d.get('Name')) or ident
    return {
        'id': ident, 'pacote': pacote, 'nome': nome, 'resumo': loc(d.get('Summary')),
        'desc': loc(d.get('Description')), 'cats': [str(c) for c in d.get('Categories') or []],
        'dev': loc(d.get('DeveloperName')) or loc((d.get('Developer') or {}).get('name')), 'licenca': d.get('ProjectLicense') or '',
        'site': (d.get('Url') or {}).get('homepage', ''), 'icone': icone, 'icone_url': remoto,
        'stock': ic.get('stock') or '', 'capturas': capturas[:6],
        'desktop': lanc[0] if lanc else (ident if ident.endswith('.desktop') else ident + '.desktop'),
        'kw': ' '.join(palavras),
    }


def _ordem(f):
    """Base antes de updates e security (as mais novas sobrescrevem); backports ficam de fora."""
    m = re.search(r'_dists_([A-Za-z0-9.-]+?)_[a-z]+_dep11', f.name)
    suite = m.group(1) if m else ''
    if suite.endswith('-backports') or suite.endswith('-proposed'):
        return None
    return (2 if suite.endswith('-security') else 1 if suite.endswith('-updates') else 0, f.name)


def arquivos_catalogo():
    fs = [(o, f) for f in sorted(YAML_DIR.glob('*.yml.gz')) if (o := _ordem(f)) is not None]
    return [f for _, f in sorted(fs, key=lambda x: x[0])]


def ler_catalogo():
    """Lê o catálogo AppStream (com cache: a primeira leitura leva uns 10 s nesta CPU)."""
    fs = arquivos_catalogo()
    assinatura = [VERSAO_CACHE, str(ICONES_DIR)] + [[f.name, f.stat().st_mtime, f.stat().st_size] for f in fs]
    cache = CACHE / 'catalogo.json'
    try:
        dados = json.loads(cache.read_text())
        if dados.get('assinatura') == assinatura:
            return dados['apps']
    except (OSError, ValueError, KeyError):
        pass
    import yaml
    carregador = getattr(yaml, 'CSafeLoader', yaml.SafeLoader)
    por_id = {}
    for f in fs:
        try:
            with gzip.open(f) as g:
                docs = yaml.load_all(g, Loader=carregador)
                cab = next(docs) or {}
                origem, base = cab.get('Origin', ''), cab.get('MediaBaseUrl', '')
                for d in docs:
                    if d and d.get('Type') == 'desktop-application' and d.get('Package') and d.get('ID'):
                        por_id[str(d['ID'])] = _componente(d, origem, base)
        except Exception as e:  # um arquivo corrompido não derruba a loja
            print(f'catálogo: {f.name}: {e}', file=sys.stderr)
    apps = sorted(por_id.values(), key=lambda a: sem_acento(a['nome']))
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        tmp = cache.with_suffix('.tmp')
        tmp.write_text(json.dumps({'assinatura': assinatura, 'apps': apps}, ensure_ascii=False))
        tmp.replace(cache)
    except OSError:
        pass
    return apps


def _ambiente_c():
    return {**os.environ, 'LANG': 'C', 'LC_ALL': 'C'}


def pacotes_instalados():
    r = subprocess.run(['dpkg-query', '-W', '-f=${Package}\t${db:Status-Abbrev}\n'], capture_output=True, text=True,
                       env=_ambiente_c())
    return {p for p, s in (l.split('\t', 1) for l in r.stdout.splitlines() if '\t' in l) if s.startswith('ii')}


def atualizacoes():
    """[(pacote, versão instalada, versão nova)] a partir da lista do apt (sem precisar de root)."""
    r = subprocess.run(['apt', 'list', '--upgradable'], capture_output=True, text=True, env=_ambiente_c())
    return ler_lista_apt(r.stdout)


def ler_lista_apt(texto):
    out = []
    for l in texto.splitlines():
        m = re.match(r'^([^/\s]+)/\S+\s+(\S+)\s+\S+\s+\[upgradable from: ([^\]]+)\]', l)
        if m:
            out.append((m.group(1), m.group(3), m.group(2)))
    return out


def simular_remocao(pacote):
    r = subprocess.run(['apt-get', '-s', 'remove', pacote], capture_output=True, text=True, env=_ambiente_c())
    return re.findall(r'^Remv (\S+)', r.stdout, re.M)


def achar_desktop(app):
    nomes = [app['desktop'], app['id'] if app['id'].endswith('.desktop') else app['id'] + '.desktop']
    dirs = [Path(d) / 'applications' for d in
            [os.environ.get('XDG_DATA_HOME', str(Path.home() / '.local/share'))] +
            os.environ.get('XDG_DATA_DIRS', '/usr/local/share:/usr/share').split(':')] + \
        [Path('/var/lib/snapd/desktop/applications')]
    for n in nomes:
        for d in dirs:
            if (d / n).is_file():
                return str(d / n)
    r = subprocess.run(['dpkg', '-L', app['pacote']], capture_output=True, text=True)
    for l in r.stdout.splitlines():
        if l.startswith('/usr/share/applications/') and l.endswith('.desktop'):
            return l
    return ''


class Tarefa(QThread):
    pronto = pyqtSignal(object)

    def __init__(self, f, pai):
        super().__init__(pai)
        self.f = f

    def run(self):
        try:
            r = self.f()
        except Exception as e:
            r = e
        self.pronto.emit(r)


class Operacoes(QObject):
    """Fila de instalações, remoções e atualizações, uma de cada vez, como na App Store."""
    mudou = pyqtSignal(str)               # chave (pacote, ou '*' para atualizar tudo)
    terminou = pyqtSignal(str, str, bool, str)  # ação, chave, sucesso, mensagem

    def __init__(self, pai=None):
        super().__init__(pai)
        self.fila = []
        self.atual = None
        self.acao = None
        self.proc = None
        self.pct = 0
        self.fase = ''
        self.saida = ''

    def ocupado(self, chave):
        return self.atual == chave or any(c == chave for _, _, c in self.fila)

    def na_fila(self, chave):
        return any(c == chave for _, _, c in self.fila)

    def pedir(self, acao, pacotes, chave):
        if self.ocupado(chave):
            return
        self.fila.append((acao, list(pacotes), chave))
        self.mudou.emit(chave)
        self._proxima()

    def _proxima(self):
        if self.proc or not self.fila:
            return
        self.acao, pacotes, self.atual = self.fila.pop(0)
        self.pct, self.fase, self.saida = 0, '', ''
        p = QProcess(self)
        amb = QProcessEnvironment.systemEnvironment()
        amb.insert('LANG', 'C')
        amb.insert('LC_ALL', 'C')
        p.setProcessEnvironment(amb)
        p.setProcessChannelMode(QProcess.MergedChannels)
        p.readyReadStandardOutput.connect(self._ler)
        p.finished.connect(self._fim)
        verbo = {'instalar': 'install', 'remover': 'remove', 'atualizar': 'update'}[self.acao]
        self.proc = p
        p.start(PKCON, [verbo, '--noninteractive', '--plain'] + pacotes)
        self.mudou.emit(self.atual)
        self.na_dock()

    def _ler(self):
        texto = bytes(self.proc.readAllStandardOutput()).decode('utf-8', 'replace')
        self.saida += texto
        for l in texto.splitlines():
            if l.startswith('Status:'):
                s = l.split(':', 1)[1].strip()
                if s == 'Downloading packages':
                    self.fase = 'baixar'
                elif s in ('Installing packages', 'Removing packages', 'Updating packages', 'Running') and self.fase:
                    self.fase = 'instalar' if s != 'Running' else self.fase
            elif l.startswith('Percentage:') and self.fase:
                try:
                    v = int(l.split(':', 1)[1])
                except ValueError:
                    continue
                novo = v // 2 if self.fase == 'baixar' else 50 + v // 2
                self.pct = max(self.pct, min(novo, 99))
        self.mudou.emit(self.atual)
        self.na_dock()

    def na_dock(self):
        """Barra de progresso no ícone da Loja na Dock enquanto instala, remove ou atualiza (como a App Store)."""
        if dock_emblema is not None:
            dock_emblema.progresso(APP_DOCK, self.pct / 100 if self.proc else None)

    def _fim(self, codigo, status):
        chave, acao = self.atual, self.acao
        ok = status == QProcess.NormalExit and (codigo == 0 or (codigo == 5 and acao == 'atualizar'))
        msg = ''
        if not ok:
            linhas = [l for l in self.saida.splitlines() if re.search(r'error|fatal|not authori|failed', l, re.I)]
            msg = '\n'.join(linhas[-3:]) or self.saida.strip()[-400:]
        self.proc.deleteLater()
        self.proc, self.atual, self.acao = None, None, None
        self.na_dock()
        self.terminou.emit(acao, chave, ok, msg)
        self.mudou.emit(chave)
        self._proxima()


class Imagens(QObject):
    """Baixa ícones e capturas da internet uma vez e guarda em cache."""

    def __init__(self, pai=None):
        super().__init__(pai)
        self.rede = QNetworkAccessManager(self)
        self.dir = CACHE / 'imagens'
        self.memoria = {}

    def carregar(self, url, rotulo, largura, altura, arredondar=10):
        if not url:
            return
        f = self.dir / (hashlib.sha1(url.encode()).hexdigest() + '.img')
        if f.is_file():
            self._aplicar(QPixmap(str(f)), rotulo, largura, altura, arredondar)
            return
        req = QNetworkRequest(QUrl(url))
        req.setAttribute(QNetworkRequest.FollowRedirectsAttribute, True)
        r = self.rede.get(req)
        r.finished.connect(lambda: self._chegou(r, f, rotulo, largura, altura, arredondar))

    def _chegou(self, r, f, rotulo, largura, altura, arredondar):
        dados = bytes(r.readAll())
        ok = r.error() == QNetworkReply.NoError
        r.deleteLater()
        if not ok or not dados:
            return
        px = QPixmap()
        if not px.loadFromData(dados):
            return
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            f.write_bytes(dados)
        except OSError:
            pass
        self._aplicar(px, rotulo, largura, altura, arredondar)

    @staticmethod
    def _aplicar(px, rotulo, largura, altura, arredondar):
        if sip.isdeleted(rotulo) or px.isNull():
            return
        dpr = rotulo.devicePixelRatioF()
        px = px.scaled(int(largura * dpr), int(altura * dpr), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        if arredondar:
            px = arredondado(px, arredondar * dpr)
        px.setDevicePixelRatio(dpr)
        rotulo.setPixmap(px)


def arredondado(px, raio):
    out = QPixmap(px.size())
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.Antialiasing)
    caminho = QPainterPath()
    caminho.addRoundedRect(QRectF(0, 0, px.width(), px.height()), raio, raio)
    p.setClipPath(caminho)
    p.drawPixmap(0, 0, px)
    p.end()
    return out


class Loja(QObject):
    """Estado compartilhado: catálogo, pacotes instalados, atualizações e a fila de operações."""
    mudou = pyqtSignal()

    def __init__(self, pai=None):
        super().__init__(pai)
        self.apps = []
        self.por_pacote = {}
        self.por_id = {}
        self.instalados = set()
        self.atualizaveis = {}
        self.atualizacoes_lidas = False
        self.ops = Operacoes(self)
        self.imagens = Imagens(self)
        self.tarefas = []
        self.acento = '#007aff'
        self._icones = {}
        self.ops.terminou.connect(lambda *_: self.recarregar_estado())

    def definir_apps(self, apps):
        self.apps = apps
        self.por_id = {a['id']: a for a in apps}
        self.por_pacote = {}
        essenciais = {p: i for i, p in enumerate(ESSENCIAIS)}
        for a in apps:
            self.por_pacote.setdefault(a['pacote'], a)
            a['_n'] = sem_acento(a['nome'])
            a['_r'] = sem_acento(a['resumo'])
            a['_kw'] = sem_acento(a['kw'])
            peso = 0
            if a['pacote'] in essenciais:
                peso += 200 - essenciais[a['pacote']]
            peso += 3 if a['capturas'] else 0
            peso += 2 if (a['icone'] or a['stock']) else 0
            peso += 1 if len(a['desc']) > 200 else 0
            a['_peso'] = peso

    def em_segundo_plano(self, f, fim):
        t = Tarefa(f, self)
        self.tarefas.append(t)

        def pronto(r):
            if t in self.tarefas:
                self.tarefas.remove(t)
            fim(r)
        t.pronto.connect(pronto)
        t.start()
        return t

    def recarregar_estado(self, buscar_atualizacoes=True):
        def ler():
            return pacotes_instalados(), (atualizacoes() if buscar_atualizacoes else None)

        def fim(r):
            if isinstance(r, Exception):
                return
            self.instalados = r[0]
            if r[1] is not None:
                self.atualizaveis = {p: (v1, v2) for p, v1, v2 in r[1]}
                self.atualizacoes_lidas = True
                if dock_emblema is not None:      # selo com o número de atualizações, como a App Store
                    dock_emblema.contagem(APP_DOCK, len(self.atualizaveis))
            self.mudou.emit()
        self.em_segundo_plano(ler, fim)

    def situacao(self, pacote):
        if self.ops.atual == pacote:
            return 'rodando'
        if self.ops.na_fila(pacote):
            return 'fila'
        if pacote in self.atualizaveis:
            return 'atualizar'
        if pacote in self.instalados:
            return 'abrir'
        return 'obter'

    def icone(self, app, tamanho):
        chave = (app.get('id'), tamanho)
        if chave in self._icones:
            return self._icones[chave]
        px = QPixmap()
        for nome in (app.get('stock'), Path(app.get('desktop', '')).stem):
            if nome and QIcon.hasThemeIcon(nome):
                px = QIcon.fromTheme(nome).pixmap(tamanho, tamanho)
                break
        if px.isNull() and app.get('icone'):
            px = QPixmap(app['icone']).scaled(tamanho, tamanho, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        if px.isNull():
            px = QIcon.fromTheme('application-x-executable').pixmap(tamanho, tamanho)
        self._icones[chave] = px
        return px

    def abrir(self, app):
        d = achar_desktop(app)
        if d:
            QProcess.startDetached('kioclient5', ['exec', d])
            return True
        return False

    def secao(self, cats):
        return sorted((a for a in self.apps if cats.intersection(a['cats'])), key=lambda a: (-a['_peso'], a['_n']))

    def buscar(self, termo):
        t = sem_acento(termo).strip()
        if not t:
            return []
        res = []
        for a in self.apps:
            n = a['_n']
            if n.startswith(t):
                s = 0
            elif any(w.startswith(t) for w in n.split()):
                s = 1
            elif t in n or t == a['pacote']:
                s = 2
            elif t in a['_kw']:
                s = 3
            elif t in a['_r'] or t in a['pacote']:
                s = 4
            else:
                continue
            res.append((s, -a['_peso'], n, a['id'], a))
        return [x[-1] for x in sorted(res)]


class BotaoObter(QPushButton):
    """Obter / Abrir / Atualizar, e o anel de progresso enquanto instala."""

    def __init__(self, loja, app, grande=False):
        super().__init__()
        self.loja, self.app, self.grande = loja, app, grande
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(QSize(96, 30) if grande else QSize(74, 26))
        self.clicked.connect(self._clicar)
        loja.mudou.connect(self.atualizar)
        loja.ops.mudou.connect(self._op)
        self.giro = QTimer(self)
        self.giro.setInterval(40)
        self.giro.timeout.connect(self.update)
        self.atualizar()

    def _op(self, chave):
        if chave in (self.app['pacote'], '*'):
            self.atualizar()

    def situacao(self):
        s = self.loja.situacao(self.app['pacote'])
        if s in ('atualizar', 'abrir') and self.loja.ops.atual == '*' and self.app['pacote'] in self.loja.atualizaveis:
            return 'rodando'
        return s

    def atualizar(self):
        s = self.situacao()
        self.setText({'obter': 'Obter', 'abrir': 'Abrir', 'atualizar': 'Atualizar'}.get(s, ''))
        self.setObjectName('obterGrande' if self.grande and s in ('obter', 'atualizar') else 'obter')
        self.setToolTip({'fila': 'Aguardando', 'rodando': 'Instalando…'}.get(s, ''))
        self.style().unpolish(self)
        self.style().polish(self)
        if s in ('rodando', 'fila'):
            self.giro.start()
        else:
            self.giro.stop()
        self.update()

    def paintEvent(self, e):
        s = self.situacao()
        if s not in ('rodando', 'fila'):
            return super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        d = self.height() - 6
        r = QRectF((self.width() - d) / 2, 3, d, d)
        p.setPen(QPen(QColor(128, 128, 128, 90), 2.4))
        p.drawEllipse(r)
        ac = QColor(self.loja.acento)
        pen = QPen(ac, 2.4)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        pct = self.loja.ops.pct if self.loja.ops.atual in (self.app['pacote'], '*') else 0
        if s == 'rodando' and pct > 0:
            p.drawArc(r, 90 * 16, -int(pct * 3.6 * 16))
        else:  # aguardando ou preparando: arco girando
            ang = int(time.monotonic() * 360) % 360
            p.drawArc(r, -ang * 16, 70 * 16)
        if s == 'rodando':
            q = d / 4.2
            p.fillRect(QRectF(self.width() / 2 - q / 2, 3 + d / 2 - q / 2, q, q), ac)

    def _clicar(self):
        s = self.situacao()
        p = self.app['pacote']
        if s == 'obter':
            self.loja.ops.pedir('instalar', [p], p)
        elif s == 'atualizar':
            self.loja.ops.pedir('atualizar', [p], p)
        elif s == 'abrir':
            if not self.loja.abrir(self.app):
                QMessageBox.information(self.window(), marca.nome('appstore'),
                                        f'“{self.app["nome"]}” está instalado, mas não tem atalho para abrir.')


class Rotulo(QLabel):
    """Rótulo de uma linha que corta o texto com reticências conforme a largura."""

    def __init__(self, texto, nome=None, linhas=1):
        super().__init__()
        self.completo = texto or ''
        self.linhas = linhas
        if nome:
            self.setObjectName(nome)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setWordWrap(linhas > 1)
        self.setTextFormat(Qt.PlainText)
        self.setText(self.completo)

    def resizeEvent(self, e):
        fm = QFontMetrics(self.font())
        w = max(10, self.width())
        if self.linhas == 1:
            self.setText(fm.elidedText(self.completo, Qt.ElideRight, w))
        else:
            self.setText(fm.elidedText(self.completo, Qt.ElideRight, w * self.linhas - fm.averageCharWidth() * 6))
        super().resizeEvent(e)


class Cartao(QFrame):
    """Linha de app da App Store: ícone, nome, resumo e o botão Obter."""

    def __init__(self, loja, app, ao_abrir, tamanho_icone=56):
        super().__init__()
        self.app, self.ao_abrir = app, ao_abrir
        self.setObjectName('cartao')
        self.setCursor(Qt.PointingHandCursor)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 8, 4, 8)
        h.setSpacing(12)
        ic = QLabel()
        ic.setPixmap(loja.icone(app, tamanho_icone))
        ic.setFixedSize(tamanho_icone, tamanho_icone)
        h.addWidget(ic)
        v = QVBoxLayout()
        v.setSpacing(1)
        v.addStretch()
        v.addWidget(Rotulo(app['nome'], 'nomeApp'))
        v.addWidget(Rotulo(app['resumo'], 'cinza', linhas=2))
        v.addStretch()
        h.addLayout(v, 1)
        self.botao = BotaoObter(loja, app)
        h.addWidget(self.botao, 0, Qt.AlignVCenter)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.ao_abrir(self.app)


class Grade(QWidget):
    """Grade de cartões que se rearranja com a largura da janela."""

    def __init__(self, largura=300, altura=84, gap_h=24, gap_v=0):
        super().__init__()
        self.itens = []
        self.largura, self.altura, self.gap_h, self.gap_v = largura, altura, gap_h, gap_v
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def adicionar(self, w):
        w.setParent(self)
        self.itens.append(w)
        w.show()
        self._arrumar()

    def colunas(self, largura=None):
        w = largura or self.width()
        return max(1, (w + self.gap_h) // (self.largura + self.gap_h))

    def resizeEvent(self, e):
        self._arrumar()

    def _arrumar(self):
        W = max(self.largura, self.width())
        cols = self.colunas(W)
        larg = (W - (cols - 1) * self.gap_h) // cols
        for i, w in enumerate(self.itens):
            r, c = divmod(i, cols)
            w.setGeometry(c * (larg + self.gap_h), r * (self.altura + self.gap_v), larg, self.altura)
        linhas = (len(self.itens) + cols - 1) // cols
        self.setFixedHeight(max(0, linhas * (self.altura + self.gap_v) - self.gap_v))


class Destaque(QWidget):
    """Banner grande da vitrine, com degradê."""

    def __init__(self, loja, app, chamada, cores, ao_abrir):
        super().__init__()
        self.loja, self.app, self.chamada, self.cores, self.ao_abrir = loja, app, chamada, cores, ao_abrir
        self.setMinimumHeight(220)
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, QColor(self.cores[0]))
        g.setColorAt(1, QColor(self.cores[1]))
        caminho = QPainterPath()
        caminho.addRoundedRect(r, 14, 14)
        p.fillPath(caminho, g)
        px = self.loja.icone(self.app, 128)
        p.drawPixmap(int(r.width() - 128 - 28), int((r.height() - 128) / 2), px)
        p.setPen(QColor(255, 255, 255, 200))
        f = QFont(self.font())
        f.setPointSizeF(f.pointSizeF() * 0.85)
        f.setBold(True)
        f.setLetterSpacing(QFont.PercentageSpacing, 104)
        p.setFont(f)
        p.drawText(QRectF(24, 22, r.width() - 200, 20), Qt.AlignLeft, self.chamada)
        f = QFont(self.font())
        f.setPointSizeF(f.pointSizeF() * 2.1)
        f.setBold(True)
        p.setFont(f)
        p.setPen(Qt.white)
        p.drawText(QRectF(24, 46, r.width() - 200, 44), Qt.AlignLeft, self.app['nome'])
        f = QFont(self.font())
        f.setPointSizeF(f.pointSizeF() * 1.05)
        p.setFont(f)
        p.setPen(QColor(255, 255, 255, 225))
        p.drawText(QRectF(24, 96, r.width() - 200, r.height() - 110), Qt.TextWordWrap | Qt.AlignLeft,
                   self.app['resumo'])

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.ao_abrir(self.app)


class Delegado(QStyledItemDelegate):
    """Item da barra lateral com o número de atualizações à direita, como na App Store."""

    def __init__(self, pai, loja):
        super().__init__(pai)
        self.loja = loja

    def paint(self, p, opt, idx):
        super().paint(p, opt, idx)
        n = idx.data(Qt.UserRole + 1)
        if not n:
            return
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        texto = str(n)
        f = QFont(opt.font)
        f.setBold(True)
        f.setPointSizeF(f.pointSizeF() * 0.85)
        fm = QFontMetrics(f)
        w = max(20, fm.horizontalAdvance(texto) + 12)
        r = QRectF(opt.rect.right() - w - 8, opt.rect.center().y() - 9, w, 18)
        caminho = QPainterPath()
        caminho.addRoundedRect(r, 9, 9)
        p.fillPath(caminho, QColor(self.loja.acento))
        p.setPen(Qt.white)
        p.setFont(f)
        p.drawText(r, Qt.AlignCenter, texto)
        p.restore()


def separador():
    s = QFrame()
    s.setObjectName('linha')
    s.setFixedHeight(1)
    return s


class Janela(QMainWindow):
    def __init__(self, loja, abrir_id=None):
        super().__init__()
        self.loja = loja
        self.abrir_id = abrir_id
        self.setWindowTitle(marca.nome('appstore'))
        self.resize(1120, 740)
        self.setMinimumSize(820, 560)
        self.paginas = []

        raiz = QWidget()
        h = QHBoxLayout(raiz)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        lateral = QWidget()
        lateral.setObjectName('lateral')
        lateral.setAttribute(Qt.WA_StyledBackground, True)
        lateral.setFixedWidth(232)
        lv = QVBoxLayout(lateral)
        lv.setContentsMargins(12, 12, 12, 12)
        lv.setSpacing(10)
        self.busca = QLineEdit()
        self.busca.setObjectName('busca')
        self.busca.setPlaceholderText('Buscar')
        self.busca.setClearButtonEnabled(True)
        self.busca.addAction(QIcon.fromTheme('edit-find'), QLineEdit.LeadingPosition)
        lv.addWidget(self.busca)
        self.nav = QListWidget()
        self.nav.setObjectName('nav')
        self.nav.setItemDelegate(Delegado(self.nav, loja))
        self.nav.setIconSize(QSize(18, 18))
        self.nav.setFocusPolicy(Qt.NoFocus)
        itens = [('descobrir', 'Descobrir', 'starred')] + [(k, n, i) for k, n, i, _ in SECOES] + \
            [('categorias', 'Categorias', 'view-app-grid'), ('atualizacoes', 'Atualizações', 'system-software-update'),
             (None, '', ''), ('instalados', 'Instalados', 'drive-harddisk')]
        self.icones_nav = {}
        for chave, nome, icone in itens:
            it = QListWidgetItem(nome)
            self.icones_nav[chave] = icone
            if chave is None:
                it.setFlags(Qt.NoItemFlags)
                it.setSizeHint(QSize(10, 14))
            else:
                it.setSizeHint(QSize(10, 32))
            it.setData(Qt.UserRole, chave)
            self.nav.addItem(it)
        lv.addWidget(self.nav, 1)
        h.addWidget(lateral)

        direita = QWidget()
        direita.setObjectName('conteudo')
        direita.setAttribute(Qt.WA_StyledBackground, True)
        dv = QVBoxLayout(direita)
        dv.setContentsMargins(0, 0, 0, 0)
        dv.setSpacing(0)
        barra = QHBoxLayout()
        barra.setContentsMargins(16, 8, 16, 0)
        self.voltar_bt = QPushButton('‹')
        self.voltar_bt.setObjectName('voltar')
        self.voltar_bt.setToolTip('Voltar (⌘[)')
        self.voltar_bt.setFixedSize(30, 26)
        self.voltar_bt.clicked.connect(self.voltar)
        barra.addWidget(self.voltar_bt)
        barra.addStretch()
        dv.addLayout(barra)
        self.pilha = QStackedWidget()
        dv.addWidget(self.pilha, 1)
        h.addWidget(direita, 1)
        self.setCentralWidget(raiz)

        self.nav.currentItemChanged.connect(self._nav)
        self._tempo_busca = QTimer(self)
        self._tempo_busca.setSingleShot(True)
        self._tempo_busca.setInterval(280)
        self._tempo_busca.timeout.connect(self._buscar)
        self.busca.textChanged.connect(lambda _: self._tempo_busca.start())
        loja.mudou.connect(self._estado_mudou)
        loja.ops.terminou.connect(self._terminou)
        self._menus()
        self.aplicar_estilo()
        self.ir(self._aviso('Carregando a loja…'), raiz=True)
        self.pilha.setFocus()
        self.voltar_bt.setVisible(False)

    # ---------- menus e atalhos (Cmd vira Ctrl pelo keyd) ----------
    def _menus(self):
        m = self.menuBar().addMenu('Loja')
        for nome, atalho, f in [('Buscar', 'Ctrl+F', self.focar_busca), ('Atualizações', 'Ctrl+Shift+U',
                                lambda: self.selecionar('atualizacoes')),
                                ('Recarregar', 'Ctrl+R', lambda: self.loja.recarregar_estado()),
                                (None, None, None), (marca.texto('Sair {do:appstore}'), 'Ctrl+Q', QApplication.quit)]:
            if nome is None:
                m.addSeparator()
                continue
            a = QAction(nome, self)
            a.setShortcut(QKeySequence(atalho))
            a.triggered.connect(f)
            m.addAction(a)
        v = self.menuBar().addMenu('Visualizar')
        a = QAction('Voltar', self)
        a.setShortcuts([QKeySequence('Ctrl+['), QKeySequence('Alt+Left')])
        a.triggered.connect(self.voltar)
        v.addAction(a)
        j = self.menuBar().addMenu('Janela')
        a = QAction('Fechar', self)
        a.setShortcut(QKeySequence('Ctrl+W'))
        a.triggered.connect(self.close)
        j.addAction(a)
        a = QAction('Minimizar', self)
        a.setShortcut(QKeySequence('Ctrl+M'))
        a.triggered.connect(self.showMinimized)
        j.addAction(a)
        QShortcut(QKeySequence('Escape'), self.busca, activated=lambda: self.busca.clear())

    def focar_busca(self):
        self.busca.setFocus()
        self.busca.selectAll()

    # ---------- aparência (segue claro/escuro do sistema) ----------
    def escuro(self):
        return self.palette().color(QPalette.Window).lightness() < 128

    def aplicar_estilo(self):
        e = self.escuro()
        pal = self.palette()
        ac = '#0a84ff' if e else '#007aff'
        self.loja.acento = ac
        fundo = pal.color(QPalette.Base).name() if not e else '#1e1e1e'
        lateral = '#2b2b2d' if e else '#f2f2f4'
        texto = pal.color(QPalette.WindowText).name()
        cinza = '#98989d' if e else '#6e6e73'
        linha = 'rgba(255,255,255,0.10)' if e else 'rgba(0,0,0,0.09)'
        pilula = 'rgba(120,120,128,0.32)' if e else 'rgba(120,120,128,0.13)'
        pilula2 = 'rgba(120,120,128,0.45)' if e else 'rgba(120,120,128,0.26)'
        self.setStyleSheet(f"""
            QWidget#lateral {{ background: {lateral}; border-right: 1px solid {linha}; }}
            QWidget#conteudo, QStackedWidget, QScrollArea, QWidget#corpo {{ background: {fundo}; }}
            QLabel {{ color: {texto}; background: transparent; }}
            QLabel#titulo {{ font-size: 26px; font-weight: 700; }}
            QLabel#tituloApp {{ font-size: 24px; font-weight: 700; }}
            QLabel#secao {{ font-size: 19px; font-weight: 700; }}
            QLabel#nomeApp {{ font-weight: 600; }}
            QLabel#cinza, QLabel#rotuloInfo {{ color: {cinza}; }}
            QLabel#rotuloInfo {{ font-size: 10px; font-weight: 600; }}
            QLabel#valorInfo {{ color: {cinza}; font-size: 15px; font-weight: 700; }}
            QLabel#dev {{ color: {ac}; }}
            QLabel#aviso {{ color: {cinza}; font-size: 17px; }}
            QFrame#cartao {{ background: transparent; border: none; border-bottom: 1px solid {linha}; }}
            QFrame#linha {{ background: {linha}; border: none; }}
            QFrame#tile {{ background: {pilula}; border-radius: 12px; }}
            QFrame#tile:hover {{ background: {pilula2}; }}
            QPushButton#obter {{ background: {pilula}; color: {ac}; font-weight: 700; border: none;
                                 border-radius: 13px; padding: 0 10px; }}
            QPushButton#obter:pressed {{ background: {pilula2}; }}
            QPushButton#obterGrande {{ background: {ac}; color: white; font-weight: 700; border: none;
                                       border-radius: 15px; padding: 0 14px; }}
            QPushButton#obterGrande:pressed {{ background: {'#409cff' if e else '#0062cc'}; }}
            QPushButton#link {{ color: {ac}; background: transparent; border: none; padding: 2px; }}
            QPushButton#link:hover {{ text-decoration: underline; }}
            QPushButton#perigo {{ color: #ff453a; background: transparent; border: none; padding: 2px; }}
            QPushButton#voltar {{ color: {texto}; background: transparent; border: none; font-size: 26px;
                                  border-radius: 6px; padding-bottom: 4px; }}
            QPushButton#voltar:hover {{ background: {pilula}; }}
            QLineEdit#busca {{ background: {pilula}; border: 1px solid transparent; border-radius: 7px;
                               padding: 4px 4px; color: {texto}; }}
            QLineEdit#busca:focus {{ border: 2px solid {ac}; }}
            QListWidget#nav {{ background: transparent; border: none; outline: none; color: {texto}; }}
            QListWidget#nav::item {{ border-radius: 6px; padding-left: 4px; }}
            QListWidget#nav::item:selected {{ background: {pilula2}; color: {texto}; }}
        """)
        if hasattr(self, 'nav'):
            self.pintar_icones_nav()

    def pintar_icones_nav(self):
        """Símbolos da barra lateral na cor de destaque, como na App Store."""
        for i in range(self.nav.count()):
            it = self.nav.item(i)
            nome = self.icones_nav.get(it.data(Qt.UserRole))
            if not nome:
                continue
            ic = QIcon.fromTheme(nome + '-symbolic', QIcon.fromTheme(nome))
            px = ic.pixmap(QSize(18, 18) * self.devicePixelRatioF())
            if px.isNull():
                continue
            p = QPainter(px)
            p.setCompositionMode(QPainter.CompositionMode_SourceIn)
            p.fillRect(px.rect(), QColor(self.loja.acento))
            p.end()
            px.setDevicePixelRatio(self.devicePixelRatioF())
            it.setIcon(QIcon(px))

    def changeEvent(self, e):
        if e.type() in (QEvent.PaletteChange, QEvent.ApplicationPaletteChange) and not getattr(self, '_estilando', 0):
            self._estilando = 1
            self.loja._icones.clear()   # o tema de ícones muda entre claro e escuro
            self.aplicar_estilo()
            for i in range(self.pilha.count()):
                self.pilha.widget(i).update()
            self._estilando = 0
        super().changeEvent(e)

    # ---------- navegação ----------
    def ir(self, w, raiz=False):
        if raiz:
            while self.pilha.count():
                x = self.pilha.widget(0)
                self.pilha.removeWidget(x)
                x.deleteLater()
        self.pilha.addWidget(w)
        self.pilha.setCurrentWidget(w)
        self.voltar_bt.setVisible(self.pilha.count() > 1)

    def voltar(self):
        if self.pilha.count() <= 1:
            return
        x = self.pilha.currentWidget()
        self.pilha.removeWidget(x)
        x.deleteLater()
        self.pilha.setCurrentIndex(self.pilha.count() - 1)
        self.voltar_bt.setVisible(self.pilha.count() > 1)

    def selecionar(self, chave):
        for i in range(self.nav.count()):
            if self.nav.item(i).data(Qt.UserRole) == chave:
                if self.nav.currentRow() == i:
                    self._nav(self.nav.item(i), None)
                else:
                    self.nav.setCurrentRow(i)
                return

    def _nav(self, it, _anterior):
        if it is None or not self.loja.apps:
            return
        chave = it.data(Qt.UserRole)
        if self.busca.text():
            self.busca.blockSignals(True)
            self.busca.clear()
            self.busca.blockSignals(False)
        construir = {'descobrir': self.pagina_descobrir, 'categorias': self.pagina_categorias,
                     'atualizacoes': self.pagina_atualizacoes, 'instalados': self.pagina_instalados}
        if chave in construir:
            self.ir(construir[chave](), raiz=True)
        else:
            k, nome, _, cats = next(s for s in SECOES if s[0] == chave)
            self.ir(self.pagina_lista(nome, self.loja.secao(cats)), raiz=True)

    def _buscar(self):
        t = self.busca.text().strip()
        if not self.loja.apps:
            return
        if not t:
            if getattr(self.pilha.currentWidget(), 'chave', None) != 'busca':
                return   # a busca já foi trocada por outra página
            self.selecionar(self.nav.currentItem().data(Qt.UserRole) if self.nav.currentItem() else 'descobrir')
            return
        res = self.loja.buscar(t)
        self.nav.blockSignals(True)
        self.nav.clearSelection()
        self.nav.setCurrentRow(-1)
        self.nav.blockSignals(False)
        w = self.pagina_lista(f'Resultados para “{t}”', res) if res else self._aviso(f'Nenhum resultado para “{t}”')
        w.chave = 'busca'
        self.ir(w, raiz=True)

    def _estado_mudou(self):
        n = len([p for p in self.loja.atualizaveis])
        for i in range(self.nav.count()):
            it = self.nav.item(i)
            if it.data(Qt.UserRole) == 'atualizacoes':
                it.setData(Qt.UserRole + 1, n or None)
        w = self.pilha.currentWidget()
        if w is not None and getattr(w, 'chave', None) in ('atualizacoes', 'instalados') and \
                not self.loja.ops.atual and self.pilha.count() == 1:
            self.ir(self.pagina_atualizacoes() if w.chave == 'atualizacoes' else self.pagina_instalados(), raiz=True)

    def _terminou(self, acao, chave, ok, msg):
        if ok:
            return
        if re.search(r'not authori|cancel', msg, re.I):  # o usuário cancelou a senha: sem alarde, como no Mac
            return
        app = self.loja.por_pacote.get(chave)
        nome = app['nome'] if app else ('as atualizações' if chave == '*' else chave)
        verbo = {'instalar': 'instalar', 'remover': 'remover', 'atualizar': 'atualizar'}.get(acao, 'concluir')
        caixa = QMessageBox(QMessageBox.Warning, marca.nome('appstore'), f'Não foi possível {verbo} “{nome}”.', QMessageBox.Ok,
                            self)
        caixa.setInformativeText('Verifique a conexão com a internet e tente de novo.')
        caixa.setDetailedText(msg)
        caixa.open()

    # ---------- construção das páginas ----------
    def _pagina(self, titulo=None, chave=None):
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        corpo = QWidget()
        corpo.setObjectName('corpo')
        v = QVBoxLayout(corpo)
        v.setContentsMargins(32, 4, 32, 32)
        v.setSpacing(14)
        if titulo:
            t = QLabel(titulo)
            t.setObjectName('titulo')
            v.addWidget(t)
        area.setWidget(corpo)
        area.chave = chave
        return area, v

    def _aviso(self, texto):
        area, v = self._pagina()
        v.addStretch()
        l = QLabel(texto)
        l.setObjectName('aviso')
        l.setAlignment(Qt.AlignCenter)
        v.addWidget(l)
        v.addStretch()
        return area

    def _cabecalho(self, v, nome, ver_tudo=None):
        h = QHBoxLayout()
        h.setContentsMargins(0, 14, 0, 0)
        l = QLabel(nome)
        l.setObjectName('secao')
        h.addWidget(l)
        h.addStretch()
        if ver_tudo:
            b = QPushButton('Ver Tudo')
            b.setObjectName('link')
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(ver_tudo)
            h.addWidget(b)
        v.addLayout(h)

    def _grade(self, apps, limite=45):
        caixa = QWidget()
        cv = QVBoxLayout(caixa)
        cv.setContentsMargins(0, 0, 0, 0)
        g = Grade()
        cv.addWidget(g)
        mais = QPushButton('Mostrar mais')
        mais.setObjectName('link')
        mais.setCursor(Qt.PointingHandCursor)
        cv.addWidget(mais, 0, Qt.AlignHCenter)
        estado = {'n': 0}

        def preencher():
            fim = min(len(apps), estado['n'] + limite)
            for a in apps[estado['n']:fim]:
                g.adicionar(Cartao(self.loja, a, self.mostrar_app))
            estado['n'] = fim
            mais.setVisible(fim < len(apps))
        mais.clicked.connect(preencher)
        preencher()
        caixa.grade = g
        return caixa

    def pagina_descobrir(self):
        area, v = self._pagina('Descobrir', 'descobrir')
        h = QHBoxLayout()
        h.setSpacing(20)
        n = 0
        for pac, chamada, cores in DESTAQUES:
            a = self.loja.por_pacote.get(pac)
            if a and n < 2:
                h.addWidget(Destaque(self.loja, a, chamada, cores, self.mostrar_app))
                n += 1
        if n:
            v.addLayout(h)
        essenciais = [self.loja.por_pacote[p] for p in ESSENCIAIS if p in self.loja.por_pacote]
        self._cabecalho(v, 'Apps essenciais')
        v.addWidget(self._grade(essenciais[:12], limite=12))
        for k, nome, _, cats in SECOES:
            titulo = {'criar': 'Para criar', 'trabalhar': 'Para trabalhar', 'jogar': 'Para jogar',
                      'desenvolver': 'Para desenvolver'}[k]
            self._cabecalho(v, titulo, lambda _=False, k=k: self.selecionar(k))
            v.addWidget(self._grade(self.loja.secao(cats)[:6], limite=6))
        v.addStretch()
        return area

    def pagina_lista(self, titulo, apps):
        area, v = self._pagina(titulo)
        if not apps:
            return self._aviso('Nada por aqui ainda')
        v.addWidget(self._grade(apps))
        v.addStretch()
        return area

    def pagina_categorias(self):
        area, v = self._pagina('Categorias', 'categorias')
        g = Grade(largura=240, altura=64, gap_h=16, gap_v=16)
        for k, nome, icone, cats in CATEGORIAS:
            t = QFrame()
            t.setObjectName('tile')
            t.setCursor(Qt.PointingHandCursor)
            h = QHBoxLayout(t)
            h.setContentsMargins(14, 8, 14, 8)
            ic = QLabel()
            ic.setPixmap(QIcon.fromTheme(icone).pixmap(36, 36))
            h.addWidget(ic)
            l = QLabel(nome)
            l.setObjectName('nomeApp')
            h.addWidget(l, 1)
            t.mouseReleaseEvent = lambda e, n=nome, c=cats: self.ir(self.pagina_lista(n, self.loja.secao(c)))
            g.adicionar(t)
        v.addWidget(g)
        v.addStretch()
        return area

    def pagina_instalados(self):
        area, v = self._pagina('Instalados', 'instalados')
        apps = sorted((a for a in self.loja.por_pacote.values() if a['pacote'] in self.loja.instalados),
                      key=lambda a: a['_n'])
        vistos, lista = set(), []
        for a in apps:
            if a['pacote'] not in vistos:
                vistos.add(a['pacote'])
                lista.append(a)
        sub = QLabel(f'{len(lista)} apps instalados pela loja ou pelo sistema')
        sub.setObjectName('cinza')
        v.addWidget(sub)
        v.addWidget(self._grade(lista, limite=60))
        v.addStretch()
        return area

    def pagina_atualizacoes(self):
        area, v = self._pagina(None, 'atualizacoes')
        topo = QHBoxLayout()
        t = QLabel('Atualizações')
        t.setObjectName('titulo')
        topo.addWidget(t)
        topo.addStretch()
        pend = self.loja.atualizaveis
        if pend:
            b = QPushButton('Atualizando…' if self.loja.ops.ocupado('*') else 'Atualizar Tudo')
            b.setObjectName('obterGrande')
            b.setFixedHeight(30)
            b.setMinimumWidth(130)
            b.setEnabled(not self.loja.ops.ocupado('*'))
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda: (self.loja.ops.pedir('atualizar', [], '*'), b.setText('Atualizando…'),
                                       b.setEnabled(False)))
            topo.addWidget(b)
        v.addLayout(topo)
        if not self.loja.atualizacoes_lidas:
            l = QLabel('Procurando atualizações…')
            l.setObjectName('cinza')
            v.addWidget(l)
            v.addStretch()
            return area
        if not pend:
            v.addStretch()
            l = QLabel('Todos os apps estão atualizados')
            l.setObjectName('aviso')
            l.setAlignment(Qt.AlignCenter)
            v.addWidget(l)
            v.addStretch()
            return area
        apps = [self.loja.por_pacote[p] for p in sorted(pend) if p in self.loja.por_pacote]
        sistema = [p for p in sorted(pend) if p not in self.loja.por_pacote]
        if apps:
            self._cabecalho(v, 'Apps')
            v.addWidget(self._grade(apps, limite=60))
        if sistema:
            self._cabecalho(v, 'Atualizações do sistema')
            l = QLabel(f'{len(sistema)} {"pacote" if len(sistema) == 1 else "pacotes"} do sistema: '
                       + ', '.join(sistema[:12]) + ('…' if len(sistema) > 12 else ''))
            l.setObjectName('cinza')
            l.setWordWrap(True)
            v.addWidget(l)
        v.addStretch()
        return area

    def mostrar_app(self, app):
        self.ir(self.pagina_app(app))

    def pagina_app(self, app):
        area, v = self._pagina(None, 'app')
        v.setSpacing(16)
        topo = QHBoxLayout()
        topo.setSpacing(22)
        ic = QLabel()
        ic.setFixedSize(128, 128)
        px = self.loja.icone(app, 128)
        ic.setPixmap(px)
        if app.get('icone_url') and not (app.get('stock') and QIcon.hasThemeIcon(app['stock'])) \
                and not app.get('icone', '').count('128x128'):
            self.loja.imagens.carregar(app['icone_url'], ic, 128, 128, arredondar=0)
        topo.addWidget(ic, 0, Qt.AlignTop)
        tv = QVBoxLayout()
        tv.setSpacing(4)
        n = QLabel(app['nome'])
        n.setObjectName('tituloApp')
        n.setWordWrap(True)
        tv.addWidget(n)
        r = QLabel(app['resumo'])
        r.setObjectName('cinza')
        r.setWordWrap(True)
        tv.addWidget(r)
        if app['dev']:
            d = QLabel(app['dev'])
            d.setObjectName('dev')
            tv.addWidget(d)
        tv.addSpacing(10)
        bh = QHBoxLayout()
        bh.addWidget(BotaoObter(self.loja, app, grande=True))
        bh.addSpacing(12)
        self.bt_remover = QPushButton('Remover…')
        self.bt_remover.setObjectName('perigo')
        self.bt_remover.setCursor(Qt.PointingHandCursor)
        self.bt_remover.clicked.connect(lambda: self.remover(app))
        bh.addWidget(self.bt_remover)
        rem = self.bt_remover

        def vis():
            if not sip.isdeleted(rem):
                rem.setVisible(app['pacote'] in self.loja.instalados and not self.loja.ops.ocupado(app['pacote']))
        vis()
        self.loja.mudou.connect(vis)
        self.loja.ops.mudou.connect(lambda _: vis())
        bh.addStretch()
        tv.addLayout(bh)
        tv.addStretch()
        topo.addLayout(tv, 1)
        v.addLayout(topo)
        v.addWidget(separador())

        info = QHBoxLayout()
        cat = next((nome for k, nome, _, cs in CATEGORIAS if cs.intersection(app['cats'])), 'App')
        licenca = app['licenca'].replace('LicenseRef-proprietary', 'Proprietária')
        for rot, val in [('CATEGORIA', cat), ('DESENVOLVEDOR', app['dev'] or '—'),
                         ('LICENÇA', (licenca[:22] + '…') if len(licenca) > 23 else (licenca or '—')),
                         ('PACOTE', app['pacote'])]:
            b = QVBoxLayout()
            b.setSpacing(2)
            a = QLabel(rot)
            a.setObjectName('rotuloInfo')
            a.setAlignment(Qt.AlignCenter)
            c = QLabel(val)
            c.setObjectName('valorInfo')
            c.setAlignment(Qt.AlignCenter)
            c.setToolTip(app['licenca'] if rot == 'LICENÇA' else val)
            b.addWidget(a)
            b.addWidget(c)
            info.addLayout(b, 1)
        v.addLayout(info)
        v.addWidget(separador())

        if app['capturas']:
            l = QLabel('Pré-visualização')
            l.setObjectName('secao')
            v.addWidget(l)
            fita = QScrollArea()
            fita.setFrameShape(QFrame.NoFrame)
            fita.setWidgetResizable(True)
            fita.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            fita.setFixedHeight(300)
            dentro = QWidget()
            dentro.setObjectName('corpo')
            fh = QHBoxLayout(dentro)
            fh.setContentsMargins(0, 0, 0, 0)
            fh.setSpacing(16)
            for u in app['capturas']:
                c = QLabel('Carregando…')
                c.setObjectName('cinza')
                c.setAlignment(Qt.AlignCenter)
                c.setFixedSize(450, 282)
                fh.addWidget(c)
                self.loja.imagens.carregar(u, c, 450, 282)
            fh.addStretch()
            fita.setWidget(dentro)
            v.addWidget(fita)

        if app['desc']:
            d = QLabel(app['desc'])
            d.setTextFormat(Qt.RichText)
            d.setWordWrap(True)
            d.setTextInteractionFlags(Qt.TextBrowserInteraction)
            d.setOpenExternalLinks(True)
            v.addWidget(d)
        if app['site']:
            s = QPushButton('Site do desenvolvedor  ›')
            s.setObjectName('link')
            s.setCursor(Qt.PointingHandCursor)
            s.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(app['site'])))
            v.addWidget(s, 0, Qt.AlignLeft)
        v.addStretch()
        return area

    def remover(self, app):
        p = app['pacote']
        lista = simular_remocao(p)
        if PROTEGIDOS.intersection(lista) or len(lista) > 15:
            QMessageBox.information(self, marca.nome('appstore'), f'“{app["nome"]}” faz parte do sistema e não pode ser '
                                    + marca.texto('removido {pelo:appstore}.'))
            return
        caixa = QMessageBox(QMessageBox.Question, marca.nome('appstore'), f'Remover “{app["nome"]}”?',
                            QMessageBox.Cancel, self)
        outros = [x for x in lista if x != p]
        caixa.setInformativeText(marca.texto('O app será removido {deste:computador}.') +
                                 (f'\nTambém serão removidos: {", ".join(outros)}.' if outros else ''))
        sim = caixa.addButton('Remover', QMessageBox.DestructiveRole)
        caixa.setDefaultButton(QMessageBox.Cancel)
        if self._confirmar(caixa) is sim:
            self.loja.ops.pedir('remover', [p], p)

    def _confirmar(self, caixa):  # separado para os testes
        caixa.exec()
        return caixa.clickedButton()

    # ---------- carga inicial ----------
    def carregar(self):
        def fim(r):
            if isinstance(r, Exception) or not r:
                self.ir(self._aviso('O catálogo de apps não está disponível.\n'
                                    'Conecte-se à internet e use Loja ▸ Recarregar.'), raiz=True)
                return
            self.loja.definir_apps(r)
            self.loja.recarregar_estado(buscar_atualizacoes=True)
            alvo = self.abrir_id and (self.loja.por_id.get(self.abrir_id) or
                                      self.loja.por_id.get(self.abrir_id + '.desktop') or
                                      self.loja.por_pacote.get(self.abrir_id))
            self.nav.setCurrentRow(0)
            if alvo:
                self.mostrar_app(alvo)
        self.loja.em_segundo_plano(ler_catalogo, fim)


def id_do_argumento(arg):
    """appstream://org.gimp.GIMP, appstream:org.gimp.GIMP ou o próprio id/pacote."""
    if not arg:
        return None
    return re.sub(r'^appstream:(//)?', '', arg).strip('/') or None


def main():
    if '--version' in sys.argv:
        print(f'macbook-loja {__version__}')
        return
    os.environ.setdefault('XDG_CURRENT_DESKTOP', 'KDE')
    os.environ.setdefault('KDE_FULL_SESSION', 'true')
    os.environ.setdefault('KDE_SESSION_VERSION', '5')
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    __import__('importlib.util').util.find_spec('macmenu') and __import__('macmenu').instalar(app)  # menu de texto do Mac
    app.setApplicationName(marca.nome('appstore'))
    app.setApplicationDisplayName(marca.nome('appstore'))
    app.setDesktopFileName('macbook-loja')
    app.setWindowIcon(QIcon.fromTheme('org.kde.discover'))
    loja = Loja()
    j = Janela(loja, id_do_argumento(next((a for a in sys.argv[1:] if not a.startswith('-')), None)))
    j.show()
    QTimer.singleShot(0, j.carregar)
    # Fontes atualizadas em segundo plano (sem senha numa sessão local); depois relê as atualizações
    QTimer.singleShot(1500, lambda: QProcess.startDetached(PKCON, ['refresh']))
    QTimer.singleShot(45000, lambda: loja.recarregar_estado())
    rc = app.exec()
    sair(rc, loja.tarefas)


def sair(rc, tarefas, espera=1.5):
    """Fim do app. Uma Tarefa ainda rodando (catálogo, dpkg, apt) não pode ser destruída: o Qt aborta o processo
    ("QThread: Destroyed while thread is still running", SIGABRT). Espera um pouco; se não acabar, sai direto,
    sem a faxina do Python (o estado do app já foi gravado e o pkcon roda desacoplado)."""
    fim = time.monotonic() + espera
    for t in list(tarefas):
        t.wait(max(0, int((fim - time.monotonic()) * 1000)))
    if any(t.isRunning() for t in tarefas):
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(rc)
    sys.exit(rc)


if __name__ == '__main__':
    main()
