"""Find short reading windows in the public 2026 speech transcript."""
import argparse
from html.parser import HTMLParser
import os
import re
import shutil
import subprocess
import sys
from urllib.request import Request, urlopen


SOURCE = "https://mp.weixin.qq.com/s/zPnaNg6HR-dkfKJKID2XxQ"
CHAPTERS = (
    "伟大的孤儿", "小软件", "意图经济", "暖科技",
    "幸福高地", "100万亿的服务", "Glocal", "商业年轮",
)
BLOCKS = {"br", "div", "li", "p", "section"}


def normalize(text):
    return re.sub(r"\s+", "", text).casefold()


class SpeechParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.chapter = 0
        self.paragraphs = []
        self.pending = []
        self.article_depth = 0
        self.strong_text = None
        self.hidden = False

    def flush(self):
        text = re.sub(r"\s+", " ", "".join(self.pending)).strip()
        if text:
            self.paragraphs.append((self.chapter, text))
        self.pending.clear()

    def handle_starttag(self, tag, attrs):
        if not self.article_depth:
            if tag == "div" and dict(attrs).get("id") == "js_content":
                self.article_depth = 1
            return
        if tag == "div":
            self.article_depth += 1
        if tag in BLOCKS:
            self.flush()
        if tag == "strong":
            self.strong_text = []
        if tag in {"script", "style"}:
            self.hidden = True

    def handle_endtag(self, tag):
        if not self.article_depth:
            return
        if tag in {"script", "style"}:
            self.hidden = False
        if tag == "strong" and self.strong_text is not None:
            title = normalize("".join(self.strong_text))
            if self.chapter < len(CHAPTERS) and title == normalize(CHAPTERS[self.chapter]):
                self.chapter += 1
                self.pending.clear()
            self.strong_text = None
        if tag in BLOCKS:
            self.flush()
        if tag == "div":
            self.article_depth -= 1

    def handle_data(self, data):
        if self.article_depth and not self.hidden:
            self.pending.append(data)
            if self.strong_text is not None:
                self.strong_text.append(data)


def fetch_source():
    powershell = shutil.which("powershell.exe") if os.name == "nt" else None
    if powershell:
        command = (
            "$ErrorActionPreference='Stop'; "
            f"$response=Invoke-WebRequest -UseBasicParsing -Uri '{SOURCE}' -TimeoutSec 15; "
            "$payload=$response.RawContentStream.ToArray(); "
            "[Console]::OpenStandardOutput().Write($payload,0,$payload.Length)"
        )
        return subprocess.run(
            [powershell, "-NoProfile", "-NonInteractive", "-Command", command],
            check=True, capture_output=True, encoding="utf-8", timeout=22,
        ).stdout
    request = Request(SOURCE, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(request, timeout=15) as response:
        return response.read().decode("utf-8-sig")


def reading_window(paragraphs, index):
    chapter, current = paragraphs[index]
    # Include the nearest context for chapters whose explanations span short paragraphs.
    neighbors = paragraphs[max(0, index - 1):index + 2]
    parts = [text[:100] for section, text in neighbors if section == chapter]
    if len(current) > 100:
        return current
    return " / ".join(parts)


def show_matches(paragraphs, keyword, chapter, limit):
    needle = normalize(keyword)
    if not needle:
        return False
    matches = [
        i for i, (section, text) in enumerate(paragraphs)
        if (chapter is None or section == chapter) and needle in normalize(text)
    ]
    if not matches:
        print(f"\n{keyword}：原文未直接命中。可换更短的词，或先查本地问答条目。")
        return False

    print(f"\n{keyword}：{len(matches)} 处")
    for index in matches[:limit]:
        section, _ = paragraphs[index]
        label = f"第 {section:02d} 章 {CHAPTERS[section - 1]}" if section else "开场说明"
        print(f"[S00，{label}，{keyword}] {reading_window(paragraphs, index)[:320]}")
    return True


def main():
    cli = argparse.ArgumentParser(description="查公众号官方逐字稿。只显示少量阅读片段。")
    cli.add_argument("keywords", nargs="+", help="原文可能出现的词。多个词会分别查询。")
    cli.add_argument("--chapter", type=int, choices=range(1, 9), help="限定演讲章节。")
    cli.add_argument("--limit", type=int, choices=range(1, 6), default=3, help="每个词最多显示几处。")
    args = cli.parse_args()
    try:
        parser = SpeechParser()
        parser.feed(fetch_source())
        parser.close()
        if parser.chapter != len(CHAPTERS):
            raise ValueError("官方页面未提供完整的八章正文")
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        print(f"读取官方逐字稿失败（{error}）。请按 references/article.md 查同场转载。", file=sys.stderr)
        return 2

    print(f"刘润 2026 年度演讲官方逐字稿\n{SOURCE}")
    found = [show_matches(parser.paragraphs, word, args.chapter, args.limit) for word in args.keywords]
    return 0 if any(found) else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
