#!/usr/bin/env bash
# 把打包入口与 GUI 源码放进主仓库的检出目录（$1）。
#
# 三个平台共用这一份清单：以前每个 job 各写一份 cp 列表，漏拷一个文件不会让构建失败，
# 只会在用户机器上变成 ModuleNotFoundError——v0.4.1 的 exe / dmg / tar.gz 全是这么废掉的
# （run_packaged.py 里 from gui import CopreeGUI，而 gui.py 从来没被拷进去）。
set -euo pipefail

dest=${1:?用法: scripts/stage.sh <目标目录>}
here=$(cd "$(dirname "$0")/.." && pwd)

# installer.nsi 的编码（UTF-8 with BOM）由 Windows job 的 scripts/check_installer.py 守着：
# 反正是它读那份脚本，BOM 错了第一个红。这里不再重复检查——stage.sh 三平台共用，而 BOM
# 只影响 Windows 上的 makensis；再说跨平台传绝对路径给 python 在 Windows 上会被当成
# /d/... 这种 MSYS 路径而打不开，索性把这件事放到读文件的那一侧。
cp "$here"/run_packaged.py \
   "$here"/backend_smoke.py \
   "$here"/server_core.py \
   "$here"/api_prefix.py \
   "$here"/gui.py \
   "$here"/Copree.spec \
   "$here"/installer.nsi \
   "$here"/LICENSE.txt \
   "$dest"/
cp -r "$here"/gui_app "$dest"/

# 品牌是数据：主仓根的 branding.json 是唯一来源，这里渲染成 brand.nsh 给 installer.nsi 用。
# 图标没重新生成、branding.json 缺字段都会在这里直接失败，而不是打出一个没图标/名字不对的包。
python "$here"/scripts/render_brand.py "$dest"

# 品牌图标由主图 frontend/public/brand/coprexist-icon-512.png 派生出各档 PNG、ICO、ICNS。
# 产物随仓库提交；改图的人在本地跑 scripts/make_app_icons.py 并把派生结果一起提交。
#
# 构建机不装 cairosvg：矢量母图渲染要 cairo，Windows 上还得有 GTK 的 DLL，三平台各装一套
# 并不划算。所以这里只补「缺」——产物齐全就跳过，缺了才渲染。缺产物意味着有人换了主图
# 却没提交派生结果，那本来就该在构建时红，而不是打出一个图标对不上的包。
icon_missing=$(python - "$dest" <<'PY'
import json
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root / "scripts"))
import make_app_icons as icons  # 只借它的尺寸表与图标集解析；import 不触发渲染

branding = json.loads((root / "branding.json").read_text(encoding="utf-8"))
missing = []
for spec in icons._icon_sets(branding).values():
    master = root / spec["master"]
    out_dir = master.parent
    stem = spec.get("stem") or master.stem.replace("-512", "")
    targets = spec.get("targets") or ["png", "ico", "icns"]
    want = []
    if "png" in targets:
        want += [out_dir / f"{stem}-{size}.png" for size in icons.PNG_SIZES]
    if "ico" in targets:
        want.append(out_dir / f"{stem}.ico")
    if "icns" in targets:
        want.append(out_dir / f"{stem}.icns")
    missing += [p.name for p in want if not p.is_file()]
print(" ".join(missing))
PY
)
if [ -n "$icon_missing" ]; then
  echo "图标产物缺失（${icon_missing}），重新渲染" >&2
  python "$dest/scripts/make_app_icons.py"
else
  echo "图标产物齐全，跳过渲染（构建机无 cairosvg）"
fi

# 版本号的唯一来源是 tag：源码里的 app_version 与 tag 不一致就直接失败。
# 否则会打出「版本号写着 A、内容却是 B」的包——0.4.14 曾因此重建过一次。
if [ -n "${TAG:-}" ]; then
  tag_version=${TAG#v}
  source_version=$(sed -n 's/^    app_version: str = "\([^"]*\)"/\1/p' "$dest/backend/app/config.py")
  if [ "$tag_version" != "$source_version" ]; then
    echo "tag ${TAG} 与源码版本 ${source_version:-未取到} 不一致：先改 backend/app/config.py" >&2
    exit 1
  fi
  echo "version ok: ${source_version}"
  # 三平台产物都带 version.txt：frozen 后启动器从 _MEIPASS/version.txt 取版本。
  # Windows 的安装器另外需要 version.nsh，由 build.yml 的 Launcher version 步骤生成。
  echo "${tag_version}" > "$dest/version.txt"
fi

# 只检查模块能否解析，不真的 import：GUI 依赖 tkinter，构建机上未必装了
cd "$dest"
python - <<'PY'
import importlib.util
import sys

missing = [m for m in ("gui", "gui_app", "server_core", "api_prefix")
           if importlib.util.find_spec(m) is None]
if missing:
    sys.exit(f"staging 不完整，缺少模块：{missing}")
print("staging ok: gui, gui_app, server_core, api_prefix")
PY
