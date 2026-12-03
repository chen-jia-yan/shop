# 公共工具：文字规范化、编号、读写
import re, json, hashlib, pathlib, unicodedata

VERSION = "0.1.0"

try:
    import pymupdf as fitz
except ImportError:
    import fitz

# 只用于“比较”的规范化；显示和截图一律用原文
_TR = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-",
                     "\u2212": "-", "\u2010": "-", "\u2011": "-", "\u00a0": " ", "\u00ad": None, "\u200b": None,
                     "\ufeff": None})
CASE_RE = re.compile(r"(?i)case[\s_-]*(\d+)")
PAGE_NO = re.compile(r"^(page)?#{1,4}((of|/)#{1,4})?$")
_MON = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
DATE_RE = re.compile(r"^(\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|\d{4}[/.-]\d{1,2}[/.-]\d{1,2}|\d{1,2}" + _MON + r",?\d{4}|"
                     + _MON + r"\d{1,2},?\d{4}|\d{8}|\d{14})$")
ID_RE = re.compile(r"^\d{5,}([_/-]\d+)*$")       # 纯数字编号（保单号、流水号）；版本号这类带字母的不算


def norm(s):
    return unicodedata.normalize("NFKC", s).translate(_TR).lower()


def key(s):
    return re.sub(r"\s+", "", norm(s))


def mask(k):
    return re.sub(r"\d", "#", k)


def data_kind(k):
    """k 是去空格的比较键。日期 / 保单号这类每次生成都会变的值。"""
    k = k.strip(".,;:()")
    if DATE_RE.match(k):
        return "date"
    if ID_RE.match(k):
        return "id"
    return None


def sid(*parts):
    return hashlib.sha1("\x1f".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:10]


def read_json(p, default=None):
    p = pathlib.Path(p)
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


def write_json(p, o):
    p = pathlib.Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(o, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def log(*a):
    print(*a, flush=True)


def clip_words(ws, n=40):
    return " ".join(ws) if len(ws) <= n else " ".join(ws[:n]) + " …"
