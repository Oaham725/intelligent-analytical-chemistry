"""第9章交付前自检：结构、互动注册、图片、引文、代码文件与年度归档。

运行：
    python tools/audit_ch09.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "ch09.md"
JS = ROOT / "assets" / "js" / "ch09-labs.js"
INDEX = ROOT / "index.html"
QUESTIONS = ROOT / "resources" / "annual" / "2026-2027" / "questions" / "README.md"
REFERENCES = ROOT / "resources" / "annual" / "2026-2027" / "references" / "README.md"
CODEFILES = [
    "code/ch09.py",
    "code/ch09_core.py",
    "code/ch09_exercises/01_spectral_qc.py",
    "code/ch09_exercises/02_preprocessing_bench.py",
    "code/ch09_exercises/03_calibration_transfer.py",
    "code/ch09_exercises/04_library_search.py",
    "code/ch09_data/make_dataset.py",
    "code/ch09_data/DATA_DICTIONARY.md",
]
LABS_EXPECTED = [
    "ch09-sample-triage", "ch09-photon-ledger", "ch09-resolution-bench",
    "ch09-beer-law", "ch09-ir-assignment", "ch09-fluorescence-rescue",
    "ch09-preprocess-bench", "ch09-latent-components", "ch09-transfer-bench",
    "ch09-report-audit",
]

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def main() -> int:
    text = DOC.read_text(encoding="utf-8")
    js = JS.read_text(encoding="utf-8")
    problems: list[str] = []
    notes: list[str] = []

    headings = [line.strip() for line in text.splitlines() if line.startswith("#")]
    h2 = [h for h in headings if h.startswith("## 9.")]
    h3 = [h for h in headings if h.startswith("### 9.")]

    # 1. 一级小节
    for i in range(1, 10):
        if not any(h.startswith(f"## 9.{i} ") for h in h2):
            problems.append(f"缺少一级小节 9.{i}")
    if len(h2) != 9:
        problems.append(f"一级小节数量为 {len(h2)}，应为 9")
    if len(set(h2)) != len(h2):
        problems.append("存在重复的一级小节标题")

    # 2. 9.9 子节连续
    sec99 = sorted({re.match(r"### 9\.9\.(\d+)", h).group(1) for h in h3 if h.startswith("### 9.9.")})
    if sec99 != [str(i) for i in range(1, len(sec99) + 1)]:
        problems.append(f"9.9 子节编号不连续：{sec99}")

    # 3. 互动占位与 JS 注册
    labs = re.findall(r'data-lab="(ch09-[a-z-]+)"', text)
    if labs != LABS_EXPECTED:
        problems.append(f"互动占位顺序/数量不符：{labs}")
    for lab in labs:
        if f"'{lab}'" not in js:
            problems.append(f"JS 未注册互动：{lab}")
    if js.count("function mount") < 10:
        problems.append("JS 中的 mount 函数少于 10 个")

    # 4. 图片存在
    for src in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", text):
        path = (DOC.parent / src).resolve()
        if not path.exists():
            problems.append(f"图片不存在：{src}")
        else:
            notes.append(f"图片 OK：{src}")

    # 5. 引文编号
    body, _, refs = text.partition("## 【本章引文】")
    cited = sorted({int(n) for grp in re.findall(r"\[(\d+(?:,\d+)*)\]", body) for n in grp.split(",")})
    ref_numbers = [int(n) for n in re.findall(r"^(\d+)\.\s", refs, flags=re.M)]
    if ref_numbers != list(range(1, len(ref_numbers) + 1)):
        problems.append(f"引文编号不连续：{ref_numbers}")
    missing = [n for n in ref_numbers if n not in cited]
    if missing:
        problems.append(f"正文未引用的文献：{missing}")
    extra = [n for n in cited if n not in ref_numbers]
    if extra:
        problems.append(f"正文引用了不存在的文献：{extra}")
    notes.append(f"引文 {len(ref_numbers)} 条，正文引用 {len(cited)} 条")

    # 6. 代码文件
    for rel in CODEFILES:
        if not (ROOT / rel).exists():
            problems.append(f"代码/数据文件缺失：{rel}")

    # 7. 入口与年度归档
    index = INDEX.read_text(encoding="utf-8")
    for needle in ("assets/css/ch09-labs.css", "assets/js/ch09-labs.js"):
        if needle not in index:
            problems.append(f"index.html 未引入：{needle}")

    q = QUESTIONS.read_text(encoding="utf-8")
    if "### ch09" not in q or "9-Q1" not in q:
        problems.append("年度题库缺少 ch09 或 9-Q1")
    r = REFERENCES.read_text(encoding="utf-8")
    if '<a id="ch09"></a>' not in r or "第9章 光谱分析与智能谱学" not in r:
        problems.append("年度引文页缺少 ch09 锚点或标题")

    # 8. 共建记录
    if "姓名：" not in text or "学号：" not in text:
        problems.append("共建记录缺少姓名/学号字段")
    if text.count("姓名：") < 3:
        problems.append("共建记录不足 3 人")

    # 9. 字数与互动密度
    cn = len(re.findall(r"[\u4e00-\u9fff]", text))
    notes.append(f"中文字符约 {cn} 个")
    notes.append(f"互动模块 {len(labs)} 个；一级小节 {len(h2)} 个")

    print("=== 第9章自检 ===")
    for n in notes:
        print("  ·", n)
    if problems:
        print("\n[FAIL]")
        for p in problems:
            print("  ✗", p)
        return 1
    print("\n[PASS] 结构、互动注册、图片、引文、代码文件、年度归档与共建记录均通过检查。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
