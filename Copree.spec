import sys

from PyInstaller.utils.hooks import collect_data_files, collect_submodules
# -*- mode: python ; coding: utf-8 -*-

block_cipher = None

# 产品名与图标都来自主仓根的 branding.json（唯一来源）。改名字/换图标只动那份 JSON，
# 这里不写死任何名字：app 图标集换了主图或 stem，这里跟着变。
import json
from pathlib import Path

_BRANDING = json.loads(Path('branding.json').read_text(encoding='utf-8'))
_BRAND_NAME = _BRANDING['product']
_APP_ICON_SPEC = _BRANDING['icons']['app']
_APP_ICON_DIR = Path(_APP_ICON_SPEC['master']).parent.as_posix()
_APP_ICON_STEM = _APP_ICON_SPEC.get('stem') or Path(_APP_ICON_SPEC['master']).stem.replace('-512', '')

# 应用图标：Windows 用 .ico、macOS 用 .icns（都由该图标集的主图派生，Linux 的 tar.gz
# 没有图标概念，交给默认）。安装器另有 installer 图标集，互不影响。
if sys.platform.startswith('win'):
    _APP_ICON = _APP_ICON_DIR + '/' + _APP_ICON_STEM + '.ico'
elif sys.platform == 'darwin':
    _APP_ICON = _APP_ICON_DIR + '/' + _APP_ICON_STEM + '.icns'
else:
    _APP_ICON = None

# 随包 Python 运行时：由主仓 scripts/python_runtime.py fetch 产出（CI 在 PyInstaller 之前跑）。
# 桌面端 frozen 之后 sys.executable 指向产品本身，脚本沙箱的 run_script 另需要一份真解释器。
# 目录不存在就跳过——这种情况产物里没有 run_script，但不至于让打包失败（本地打包不跑 fetch）。
#
# 这个目录不能作为 datas 交给 PyInstaller：目录里有 Python 3.12、_tkinter、tcl86t.dll 等
# 二进制，PyInstaller 会把 datas 中的二进制重新归类并做依赖分析，把运行时版本的 Tcl/Tk 与
# 打包解释器的同名库一起写进 _MEIPASS 根目录。根目录的 _tkinter 由打包解释器加载，Tcl 数据
# _tcl_data 也来自打包解释器；运行时 Tcl 覆盖同名库后，启动器在 ctk.CTk() 处报 Tcl 版本冲突。
# 因此 Windows 与 Linux 都在 PyInstaller 完成后把目录原样复制到 _MEIPASS/python。
# macOS 的产物是 .app，注入点为 Contents/Frameworks/python，由 workflow 在 PyInstaller 之后复制。
_runtime_dir = Path('runtime/python')

a = Analysis(
    ['run_packaged.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('backend/app', 'app'),
        ('frontend/dist', 'frontend/dist'),
        ('gui_app', 'gui_app'),
        # 平台文档：read_manual 工具（AI 查用户手册/创建 AI 参考/世界技能参考）从
        # _MEIPASS/docs/guides 读。只带 guides（256K），整份 docs 有 13M 的截图。
        ('docs/guides', 'docs/guides'),
    ] + collect_data_files('customtkinter')
      # tzdata 只有数据文件没有模块逻辑：Windows 上没有系统时区库，
      # zoneinfo 全靠它，漏了就是 ZoneInfoNotFoundError（私信触发回复时直接崩）
      + collect_data_files('tzdata'),

    hiddenimports=[
        'pydantic_settings',
        'sqlalchemy',
        'sqlalchemy.dialects.sqlite',
        'sqlalchemy.dialects.sqlite.aiosqlite',
        'aiosqlite',
        'greenlet',
        'fastapi.middleware.cors',
        'fastapi.staticfiles',
        'passlib.context',
        'passlib.hash.bcrypt',
        'passlib.hash.sha256_crypt',
        'jose',
        'jose.jwt',
        'jose.jws',
        'jose.jwe',
        'httpx',
        'PIL',
        'bcrypt',
        'python_multipart',
        'cryptography.fernet',
        # 桌面壳：入口 run_packaged.py 只 import gui，gui_app 是包内被动态引用的一层，
        # 静态分析看得见 import，但保留显式声明——它一旦漏了，是「界面能起、点开某面板崩」。
        'gui_app',
        'customtkinter',
        # tzdata 只有数据文件没有模块逻辑，静态分析看不见；Windows 上没有系统时区库
        'tzdata',
    ] + collect_submodules('passlib') + collect_submodules('jose'),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'pytest',
        'mypy',
        'hypothesis',
        'IPython',
        'trio',
        'uvloop',
        'winloop',
        'psycopg2',
        'psycopg',
        'asyncpg',
        'pymysql',
        'mysql',
        'oracledb',
        'cx_Oracle',
        'gunicorn',
        'watchfiles',
        'wsproto',
        'werkzeug',
        'python_socks',
        'yaml',
        'passlib.tests',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

# 版本号由 CI 生成（scripts/stage.sh 与 build.yml 的 Launcher version 步骤写入
# source/version.txt）；本地打包没有就跳过，启动器会回落到 config.py 里的 app_version。
import pathlib as _pathlib
if _pathlib.Path('version.txt').exists():
    # datas TOC 是三段 (dest, src, typecode)：写成两段会在 COLLECT 阶段
    # 报 "not enough values to unpack (expected 3, got 2)"。dest 就是包内路径。
    a.datas.append(('version.txt', 'version.txt', 'DATA'))

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=_BRAND_NAME,
    # 图标必须喂给 EXE：快捷方式、任务栏、资源管理器都读 exe 自带图标，
    # 漏掉这一行装完就是白底空白图标（v0.4.16 第二版踩过）。
    icon=_APP_ICON,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name=_BRAND_NAME,
)

# macOS 的产物形态是 .app：COLLECT 只产出一个目录，BUNDLE 才把它包成 .app。发布流程的
# dmg 步骤是 `hdiutil create -srcfolder dist/<产品>.app`，没有这层就无从打包。
# 图标必须喂给 BUNDLE（macOS 的图标在 app 包内，不像 Windows 挂在 exe 上）。
if sys.platform == 'darwin':
    app = BUNDLE(
        coll,
        name=_BRAND_NAME + '.app',
        icon=_APP_ICON,
        bundle_identifier='top.coprexist.' + _BRAND_NAME.lower(),
        info_plist={
            'NSHighResolutionCapable': 'True',
            'LSMinimumSystemVersion': '11.0',
        },
    )

# 随包 Python 运行时在 PyInstaller 完成后原样注入，不经过 Analysis 与 COLLECT：目录里的
# 二进制一旦被分析，就会与打包解释器的 Python、_tkinter、Tcl/Tk 发生同名覆盖（说明见文件
# 上方 _runtime_dir）。落点 _internal/python 与 macOS 的 Contents/Frameworks/python 同构。
if sys.platform != 'darwin' and _runtime_dir.is_dir():
    import shutil

    dist_runtime = Path(DISTPATH) / _BRAND_NAME / '_internal' / 'python'
    if dist_runtime.exists():
        raise SystemExit(f'随包 Python 运行时目标已存在，拒绝覆盖：{dist_runtime}')
    shutil.copytree(_runtime_dir, dist_runtime)
