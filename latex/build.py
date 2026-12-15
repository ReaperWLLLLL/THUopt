"""从同一份正文生成合订本和按学年独立编号的试题、解答。"""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

SRC = Path(__file__).resolve().parent
BOOK = "最优化复习资料 2026.pdf"
SECTION = re.compile(
    r"^\\beginpaper\{([qs])\}\{(\w+)\}\{([^{}]+)\}\{([^{}]+)\}\{([^{}]+)\}"
    r".*?^\\finish\b", re.M | re.S
)

# 单册只保留页码与卷名，去掉合订本的目录和跨卷链接。
HEADERS = r"""
\fancyhead[L]{{\normalfont\fontsize{8.8}{12}\selectfont\yr\enspace\ttl}}
\fancyhead[R]{{\normalfont\fontsize{8.8}{12}\selectfont 第\,\thepage\,页}}
\fancypagestyle{first}{\fancyhf{}
  \fancyhead[L]{{\normalfont\fontsize{8.8}{12}\selectfont 最优化方法}}
  \fancyhead[R]{{\normalfont\fontsize{8.8}{12}\selectfont 第\,\thepage\,页}}}
"""


def compile_pdf(tex, dest):
    with tempfile.TemporaryDirectory() as tmp:
        job = Path(tmp) / "exam.tex"
        job.write_text(tex, encoding="utf-8")
        for _ in range(2):
            result = subprocess.run(
                ["xelatex", "-no-shell-escape", "-interaction=nonstopmode",
                 "-halt-on-error", "-output-directory=" + tmp, str(job)],
                cwd=SRC, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                encoding="utf-8", errors="replace"
            )
            if result.returncode:
                raise RuntimeError(f"{dest.name}\n{result.stdout[-2200:]}")
        log = job.with_suffix(".log").read_text(encoding="utf-8", errors="replace")
        for line in log.splitlines():
            if re.search(r"Overfull|Underfull|Warning:|Missing character", line):
                print(dest.name, line)
        dest.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(job.with_suffix(".pdf"), dest)
        print(dest.name, flush=True)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=SRC.parent, help="输出目录，默认为仓库根目录")
    parser.add_argument("--only", choices=["book", "split"], help="仅生成合订本或分册")
    args = parser.parse_args()
    template = (SRC / "exam.tex").read_text(encoding="utf-8")
    body = (SRC / "assembled.tex").read_text(encoding="utf-8")
    if args.only != "split":
        # 合订本需编译两轮以解析目录页码。
        compile_pdf(template, args.output / BOOK)
    if args.only == "book":
        return
    parts = list(SECTION.finditer(body))
    if not parts or len(parts) != body.count(r"\beginpaper") or template.count(r"\input{assembled}") != 1:
        raise ValueError("请检查各册的起止标记及主文件的正文入口。")
    tasks = {}
    for part in parts:
        kind, _, year, edition, title = part.groups()
        question = kind == "q"
        folder, label = ("原卷", "试题") if question else ("解答", "解答")
        if question and edition == "回忆版":
            label += "（回忆版）"
        name = year.replace("–", "-") + "-" + label + ".pdf"
        path = args.output / folder / name
        if path in tasks:
            raise ValueError(f"分册文件名重复：{name}")
        info = r"\hypersetup{pdftitle={最优化方法 " + year + " " + title + "},pdfsubject={" + edition + "}}"
        single = template.replace(r"\input{assembled}", HEADERS + info + "\n" + part.group())
        tasks[path] = single
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = [pool.submit(compile_pdf, tex, path) for path, tex in tasks.items()]
        for job in jobs:
            job.result()


if __name__ == "__main__":
    main()
