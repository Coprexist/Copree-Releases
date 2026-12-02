"""安装器与打包入口的守卫 —— 这几类坏过不止一次，而且肉眼看不出来。

管四件事：

1. installer.nsi 必须带 UTF-8 BOM。makensis 靠 BOM 判定脚本编码，少了它中文按系统
   ANSI 代码页解析：安装向导第一屏显示成乱码，桌面快捷方式变成「Copree å¯åŠ¨å™¨」。
   0.4.x 与 1.0.0-preview.1 都栽在这里，所以做成闸而不是靠记得。
2. 品牌名不许写死在 nsi 里。唯一来源是主仓 branding.json → brand.nsh（render_brand.py
   渲染）。除了回落块里的 !define BRAND_*，任何一行出现产品名或标签就算失败——改名时
   漏一处就是两套名字。
3. MUI 的文案 define 必须在对应 PAGE 宏之前。MUI 在插入那一刻读取这些 define，
   写在后面等于没写（欢迎页会静默显示语言文件里的默认文案，看着像"自定义没生效"）。
4. brand.nsh 引用的图标必须真的存在，ProductName 等版本信息要跟着品牌走。

用法（staging 之后，工作目录是打包仓根）：
    python scripts/check_installer.py source
"""
import codecs
import json
import os
import sys

# Windows 的控制台代码页是 cp1252/cp936，直接 print 中文会 UnicodeEncodeError——
# 在 CI 里表现为「脚本跑一半 traceback」，看起来像逻辑坏了。统一把标准流转成 UTF-8。
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
from pathlib import Path

DEST = Path(sys.argv[1] if len(sys.argv) > 1 else "source").resolve()
NSI = DEST / "installer.nsi"
BRAND_NSH = DEST / "brand.nsh"


def _fail(message: str) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(1)


def _branding() -> dict:
    path = DEST / "branding.json"
    if not path.is_file():
        _fail("缺少 branding.json：安装器的名字与图标都由它渲染")
    return json.loads(path.read_text(encoding="utf-8"))


def check_bom(text: bytes) -> list:
    if not text.startswith(codecs.BOM_UTF8):
        return [
            "installer.nsi 缺少 UTF-8 BOM：makensis 会按 ANSI 读脚本，"
            "安装向导与桌面快捷方式的中文全变乱码（见该文件头部说明）"
        ]
    return []


def check_brand_literals(lines: list, product: str, label: str) -> list:
    errors = []
    for lineno, line in enumerate(lines, 1):
        stripped = line.strip()
        if not stripped or stripped.startswith(";"):
            continue
        if stripped.startswith("!define BRAND_"):
            continue  # 回落块：没有 brand.nsh 时的默认值
        for needle in {product, label}:
            if needle and needle in stripped:
                errors.append(
                    "installer.nsi 第 %d 行写死了品牌名「%s」：改成 ${BRAND_*} 变量，"
                    "否则改名时会被漏掉" % (lineno, needle)
                )
    return errors


def check_mui_order(lines: list) -> list:
    def first_index(token: str) -> int:
        for i, line in enumerate(lines):
            if token in line:
                return i
        return -1

    errors = []
    pairs = (
        ("MUI_WELCOMEPAGE_TITLE", "MUI_PAGE_WELCOME"),
        ("MUI_FINISHPAGE_RUN_TEXT", "MUI_PAGE_FINISH"),
    )
    for define_token, page_token in pairs:
        define_at = first_index(define_token)
        page_at = first_index(page_token)
        if define_at >= 0 and page_at >= 0 and define_at > page_at:
            errors.append(
                "%s 写在 %s 之后：MUI 在插入页面那一刻就读这些 define，写在后面等于没写"
                % (define_token, page_token)
            )
    return errors


def check_brand_nsh() -> list:
    if not BRAND_NSH.is_file():
        return ["缺少 brand.nsh：stage.sh 应调用 scripts/render_brand.py 生成"]
    errors = []
    if not BRAND_NSH.read_bytes().startswith(codecs.BOM_UTF8):
        errors.append(
            "brand.nsh 缺少 UTF-8 BOM：它含中文（产品标签），makensis 会按 ANSI 读，"
            "安装界面与快捷方式的名字又会变乱码"
        )
    for line in BRAND_NSH.read_text(encoding="utf-8").splitlines():
        if "BRAND_ICON_" not in line:
            continue
        rel = line.split('"')[1]
        icon = DEST / rel.replace("\\", "/")
        if not icon.is_file():
            errors.append("brand.nsh 引用的图标不存在：%s（先跑 scripts/make_app_icons.py）" % rel)
    return errors


def main() -> int:
    if not NSI.is_file():
        _fail("找不到 %s" % NSI)
    branding = _branding()
    product = branding["product"]
    label = branding["product_label"]

    raw = NSI.read_bytes()
    lines = raw.decode("utf-8-sig").splitlines()

    errors = []
    errors += check_bom(raw)
    errors += check_brand_literals(lines, product, label)
    errors += check_mui_order(lines)
    errors += check_brand_nsh()

    if errors:
        print("安装器检查未通过：")
        for err in errors:
            print("  ✘", err)
            if os.environ.get("GITHUB_ACTIONS") == "true":
                # 构建日志在 Azure blob 上，网络受限时读不到；注解是唯一稳定的观测通道。
                print("::error::" + err)
        return 1
    print("安装器检查通过：BOM 在、品牌全走 brand.nsh、MUI 文案顺序正确、图标齐")
    return 0


if __name__ == "__main__":
    sys.exit(main())
