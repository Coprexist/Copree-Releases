"""把主仓根的 branding.json 渲染成安装器与构建脚本要用的形态。

唯一来源是主仓的 branding.json（产品名、图标主图、发布资产名）。这里只做渲染与校验：

- 生成 <dest>/brand.nsh —— NSIS 的 define，installer.nsi 全文只认这些变量
- 校验 app / installer 两个图标集的 .ico 真的存在：换图标时忘了重跑
  scripts/make_app_icons.py，就会在这里炸掉，而不是打出一个没图标的安装包

用法（组装阶段调用）：python scripts/render_brand.py <主仓检出目录>
"""
import json
import sys
from pathlib import Path

# Windows 的控制台代码页是 cp1252/cp936，直接 print 中文会 UnicodeEncodeError——
# 在 CI 里表现为「脚本跑一半 traceback」，看起来像逻辑坏了。统一把标准流转成 UTF-8。
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

DEST = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()


def _fail(message: str) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(1)


def _icon_path(branding: dict, name: str) -> Path:
    spec = (branding.get("icons") or {}).get(name)
    if not spec:
        _fail("branding.json 里没有 %s 图标集" % name)
    master = DEST / spec["master"]
    stem = spec.get("stem") or master.stem.replace("-512", "")
    icon = master.parent / (stem + ".ico")
    if not icon.is_file():
        _fail("缺少 %s 图标：%s（先跑 scripts/make_app_icons.py）"
              % (name, icon.relative_to(DEST)))
    return icon


def main() -> None:
    branding_file = DEST / "branding.json"
    if not branding_file.is_file():
        _fail("缺少 %s：品牌是打包的必需品，不能没有" % branding_file)
    branding = json.loads(branding_file.read_text(encoding="utf-8"))

    product = branding["product"]
    installer_icon = _icon_path(branding, "installer")
    app_icon = _icon_path(branding, "app")
    assets = branding.get("assets") or {}

    def win(rel: Path) -> str:
        return str(rel).replace("/", chr(92))

    lines = [
        "; 由 scripts/render_brand.py 从主仓 branding.json 生成，不要手改",
        '!define BRAND_PRODUCT "%s"' % product,
        '!define BRAND_LABEL "%s"' % branding["product_label"],
        '!define BRAND_TAGLINE "%s"' % branding.get("product_tagline", branding["product_label"]),
        '!define BRAND_EXE "%s.exe"' % product,
        '!define BRAND_ASSET_WIN "%s"' % assets.get("windows", product + "-Installer.exe"),
        '!define BRAND_ICON_APP "%s"' % win(app_icon.relative_to(DEST)),
        '!define BRAND_ICON_INSTALLER "%s"' % win(installer_icon.relative_to(DEST)),
        "",
    ]
    out = DEST / "brand.nsh"
    # 写 UTF-8 with BOM：makensis 对被 include 的脚本同样靠 BOM 判编码。少了 BOM，
    # brand.nsh 里的产品标签会在安装界面上变成乱码——和 installer.nsi 是同一个坑。
    out.write_text(chr(10).join(lines), encoding="utf-8-sig")
    print("brand.nsh 已生成：%s（产品 %s，安装器图标 %s）" % (out.name, product, installer_icon.name))


if __name__ == "__main__":
    main()
