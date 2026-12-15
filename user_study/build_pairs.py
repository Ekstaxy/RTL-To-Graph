"""Build the user-study material (run in WSL with a Python that has Pillow):

    python build_pairs.py GALLERY_DIR X5_OUT X5_DIR BENCH.json BASELINE_DIR SITE_DIR [X7_DIR]

With X7_DIR (docs/x7_paper_blocks output, every SVG there passed the roundtrip and geometry
checks), our block diagrams are the x7 drawings instead of the gallery's e3 ones.

Writes SITE_DIR/img/... and SITE_DIR/pairs.json. Two kinds of item:

mode "blind"  same design, two unlabeled pictures, A/B sides randomised by the page.
              The other side is what an engineer gets today from an open-source tool:
  block   Yosys + netlistsvg top-level schematic (the toolchain behind TerosHDL's schematic viewer,
          drawn with netlistsvg's own default so submodules stay boxes), from make_baselines.py
  timing  GTKWave's own print of the very VCD our diagram was drawn from: same signals, same window
  fsm     the transitions another tool extracts, redrawn with the same Graphviz code and labels as ours,
          so only the content differs

mode "rate"   labelled: the project author's own figure next to ours; the respondent rates whether ours
              would be enough if the author's figure did not exist. Shown only after the blind test.
"""
import html
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageOps

GAL, X5OUT, X5DIR, BENCH, BASE, SITE = (Path(a) for a in sys.argv[1:7])
X7 = Path(sys.argv[7]) if len(sys.argv) > 7 else None
sys.path.insert(0, str(X5DIR))
import post  # noqa: E402  (post.dot draws a certificate)

IMG = SITE / "img"
for k in ("block", "timing", "fsm", "rate"):   # empty the folders (Windows may hold the folder itself)
    for f in (IMG / k).glob("*") if (IMG / k).exists() else []:
        f.unlink()
src = (GAL / "index.html").read_text(encoding="utf-8")
base = json.loads((BASE / "baselines.json").read_text())
pairs = []
TXT = lambda s: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()  # noqa: E731

cards = {}
for m in re.finditer(r'<article class="card" id="([^"]+)" data-kind="([^"]+)" data-verdict="[^"]+">(.*?)</article>', src, re.S):
    cid, kind, body = m.groups()
    imgs = re.findall(r'<img[^>]+src="([^"]+)"', body)
    official = [i for i in imgs if "/official/" in i or "/offsvg/" in i]
    ours = [i for i in imgs if i not in official]
    srcline = re.search(r"來源[：:]\s*(.*?)(?:<|$)", TXT(body))
    cards[cid] = {"kind": kind, "official": official, "ours": ours, "title": TXT(re.search(r"<h3[^>]*>(.*?)</h3>", body, re.S).group(1)),
                  "license": (re.search(r"授權\s*([A-Za-z0-9.\-]+)", TXT(body)) or [None, None])[1],
                  "repo": (re.search(r"([A-Za-z0-9_-]+/[A-Za-z0-9_.-]+)", srcline.group(1)) or [None, None])[1] if srcline else None}


BLOCK_RUNS = Path.home() / "rtl2d-demo/repo/runs/gallery_block"


def best_block(c):
    """Our block diagram: the e3 engine with the fewest crossings, by the run's own block.json."""
    design = c["ours"][0].split("/")[2]
    engs = json.loads((BLOCK_RUNS / design / "block.json").read_text())["engines"]
    cand = [i for i in c["ours"] if "/e3." in i]
    best = min(cand, key=lambda i: engs.get(i.split("e3.")[1][:-4], {}).get("cross", 1e9)) if cand else c["ours"][0]
    return design, best


def ours_timing(path, out):
    """Our diagram without its machine-made title and footer (run id, simulator version), which would
    give the side away; lanes, values, arrows and their legend stay untouched."""
    s = (GAL / path).read_text(encoding="utf-8")
    n0 = s.count("<text")
    s = re.sub(r"<text\b[^>]*>(?:(?!</text>).)*?(?:first-fire|back-to-back|first-stall|stimulus:)(?:(?!</text>).)*?</text>", "", s, flags=re.S)
    assert n0 - s.count("<text") == 2, f"{path}: expected to drop a title and a footer"
    out.write_text(s, encoding="utf-8")


def crop_png(src_png, out):
    """GTKWave prints on a full page: keep the wave panel, drop the empty rows under the last signal."""
    im = Image.open(src_png).convert("L")
    dark = im.point(lambda v: 255 if v < 200 else 0)
    x0, y0, x1, y1 = dark.getbbox()
    row = lambda y: im.crop((x0, y, x1, y + 1)).tobytes()  # noqa: E731
    blank = row(y1 - 4)                     # a row of the empty panel: frame and column borders only
    last = y1 - 4
    while last > y0 and sum(abs(a - b) for a, b in zip(row(last), blank)) < 400:
        last -= 1
    box = (max(0, x0 - 6), max(0, y0 - 6), min(im.width, x1 + 6), min(im.height, last + 12))
    ImageOps.expand(Image.open(src_png).convert("RGB").crop(box), border=0).save(out, optimize=True)


# ---- blind: block vs the Yosys + netlistsvg schematic ----------------------------------------------
BLOCK_BLIND = ["picosoc", "darksocv", "serv_rf_top", "biriscv"]
for cid in BLOCK_BLIND:
    c = cards[cid]
    design, ours = best_block(c)
    b = base["block"][design]["top"]
    a, o = IMG / "block" / f"{cid}_schematic.svg", IMG / "block" / f"{cid}_ours.svg"
    a.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(b["svg"], a)
    if X7:
        shutil.copyfile(X7 / f"{design}.svg", o)   # x7 draws no run-name footer
    else:
        s = (GAL / ours).read_text(encoding="utf-8")   # drop the grey run-name footer ("<design>   <engine>")
        s2 = re.sub(r'<text\b[^>]*fill="#888">' + re.escape(design) + r'\s+[a-z]+</text>', "", s)
        assert s2 != s, f"{ours}: run-name footer not found"
        o.write_text(s2, encoding="utf-8")
    pairs.append({"id": f"b_{cid}", "mode": "blind", "kind": "block", "title": c["title"], "theirs": f"img/block/{a.name}",
                  "ours": f"img/block/{o.name}", "theirs_label": "Yosys + netlistsvg 頂層電路圖",
                  "theirs_note": "TerosHDL 電路圖檢視器用的同一套工具，子模組收成方塊；TerosHDL 預設設定會把子模組展開到邏輯閘",
                  "theirs_size_px": b.get("size_px")})

# ---- blind: timing vs GTKWave on the same VCD --------------------------------------------------------
TIMING_CARDS = ["t_axidouble", "t_axi2axil", "t_aximrd2wbsp", "t_axil2apb", "t_wbxclk", "t_axis2mm", "t_axidma", "t_axivfifo"]
for cid in TIMING_CARDS:
    c = cards[cid]
    ours = c["ours"][0]
    tid = Path(ours).stem
    g = base["timing"][tid]
    a, o = IMG / "timing" / f"{cid}_gtkwave.png", IMG / "timing" / f"{cid}_ours.svg"
    a.parent.mkdir(parents=True, exist_ok=True)
    crop_png(g["png"], a)
    ours_timing(ours, o)
    pairs.append({"id": cid, "mode": "blind", "kind": "timing", "title": c["title"], "theirs": f"img/timing/{a.name}",
                  "ours": f"img/timing/{o.name}", "theirs_label": "GTKWave 3.3.116 的列印輸出",
                  "theirs_note": "同一份模擬波形、同樣的訊號與時間範圍", "samples_checked": g["samples_checked"]})

# ---- blind: fsm, another tool's edges vs ours, drawn the same way -------------------------------------
bench = {r["id"]: r for r in json.loads(BENCH.read_text())["rows"]}
FSM = [  # (certificate dir, other tool, title, what the design is)
    ("picorv32/picorv32.cpu_state", "teroshdl", "picorv32 的 CPU 主狀態機",
     "RISC-V 處理器 picorv32 的指令執行流程：取指、讀暫存器、執行、存取記憶體、例外處理。"),
    ("wb2axip_axisgfsm/axisgfsm.sgstate", "teroshdl", "axisgfsm 的 scatter-gather 狀態機",
     "wb2axip 的 DMA 描述表讀取器：讀來源位址、目的位址、長度，再交給 DMA 執行。用的是預設參數，位址寬度 30 位元。"),
    ("picorv32_simpleuart/simpleuart.recv_state", "pyverilog", "simpleuart 的接收狀態機",
     "PicoSoC 的 UART 接收端。RTL 裡狀態就是數字：0 等起始位元、1 確認起始位元、2 到 9 收 8 個資料位元、10 停止位元。"),
    ("picorv32_spimemio/spimemio.state", "yosys", "spimemio 的主狀態機",
     "PicoSoC 的 SPI flash 控制器：送讀取指令與位址，再連續讀資料。RTL 裡狀態就是數字 0 到 12。"),
]
TOOL = {"yosys": "依 Yosys 0.33 FSM 抽取的轉移重畫", "teroshdl": "依 TerosHDL 8.0.5 狀態機檢視器抽出的轉移重畫",
        "pyverilog": "依 Pyverilog 1.3.0 抽出的轉移重畫"}
UPSTREAM = {"picorv32": "https://github.com/YosysHQ/picorv32/blob/main/picorv32.v",
            "wb2axip_axisgfsm": "https://github.com/ZipCPU/wb2axip/blob/master/rtl/axisgfsm.v",
            "picorv32_simpleuart": "https://github.com/YosysHQ/picorv32/blob/main/picosoc/simpleuart.v",
            "picorv32_spimemio": "https://github.com/YosysHQ/picorv32/blob/main/picosoc/spimemio.v"}
NOTE = {"wb2axip_axisgfsm": "SRCHALF、DSTHALF 只在位址寬度超過 30 位元時才會用到；原作者在 axisgfsm.v 第 913、914 行的形式驗證斷言也寫明預設參數下不會進入。"}


X8 = Path.home() / "rtl2d-demo/x8/src1"   # docs/x8_fsm_fold: fold "return to start" arrows, with its check
if X8.exists():
    sys.path.insert(0, str(X8))
    import fold  # noqa: E402
else:
    fold = None


def draw(states, edges, entry, names, out):
    """Both sides of an FSM pair go through this same function, so they are drawn alike. With x8 the
    returns to the start state are folded by the same rule on both sides (the legend makes no claim
    of verification here: one side is another tool's output), and the drawing is checked back
    against the edge set it was given."""
    cert = {"states": [{"value": v, "status": "witnessed", "entry": v in entry} for v in sorted(states)],
            "edges": [{"src": a, "dst": b, "status": "witnessed"} for a, b in sorted(edges)], "completeness": {}}
    out.parent.mkdir(parents=True, exist_ok=True)
    if fold:
        svg, _hub, _folded = fold.render(cert["states"], cert["edges"], set(entry), names, legend_verified=False)
        bad = fold.check(svg, cert["states"], cert["edges"], names)
        assert not bad, f"{out.name}: fold check failed: {bad[:3]}"
        out.write_text(svg, encoding="utf-8")
        return
    g, _ = post.dot(cert, names, {})
    subprocess.run(["dot", "-Tsvg", "-o", str(out)], input=g, text=True, check=True)


for rel, tool, title, about in FSM:
    d = X5OUT / rel
    cert = json.loads((d / "cert.json").read_text())
    nj = d / "names.json"
    names = {int(k): v for k, v in (json.loads(nj.read_text()).get("verified") or {}).items()} if nj.exists() else {}
    names = {k: re.sub(r"^(cpu_state_|STATE_|SG_)", "", v) for k, v in names.items()}  # shorter labels, the same on both sides
    ours = {(e["src"], e["dst"]) for e in cert["edges"] if e["src"] != e["dst"]}
    entry = {s["value"] for s in cert["states"] if s.get("entry")}
    sc = bench[cert["id"]]["tools"][tool]
    other = (ours | {tuple(p) for p in sc.get("extra_edges", [])}) - {tuple(p) for p in sc.get("missed_edges", [])}
    extra_states = set(sc.get("unreachable_states", []))
    other = {p for p in other if p[0] != p[1]}
    cid = rel.split("/")[1].replace("@", "_")
    a, b = IMG / "fsm" / f"{cid}_other.svg", IMG / "fsm" / f"{cid}_ours.svg"
    draw({x for p in other for x in p} | extra_states | entry, other, entry, names, a)
    draw({s["value"] for s in cert["states"]}, ours, entry, names, b)
    pairs.append({"id": f"f_{cid}", "mode": "blind", "kind": "fsm", "title": title, "about": about, "theirs": f"img/fsm/{a.name}",
                  "ours": f"img/fsm/{b.name}", "theirs_label": TOOL[tool], "rtl": UPSTREAM.get(rel.split("/")[0]),
                  "note": NOTE.get(rel.split("/")[0]), "named": bool(names),
                  "facts": {"extra": len(other - ours), "missed": len(ours - other), "ours_edges": len(ours),
                            "unreachable_states_drawn": len(extra_states)}})

# ---- rate: the author's own figure next to ours, labelled ------------------------------------------
RATE = ["picosoc", "darksocv", "serv_alu", "biriscv", "t_axidouble", "t_axis2mm"]
for cid in RATE:
    c = cards[cid]
    kind = c["kind"]
    if kind == "block":
        design, ours = best_block(c)
        o = IMG / "rate" / f"{cid}_ours.svg"
        o.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(X7 / f"{design}.svg" if X7 else GAL / ours, o)
    else:
        o = IMG / "rate" / f"{cid}_ours.svg"
        o.parent.mkdir(parents=True, exist_ok=True)
        ours_timing(c["ours"][0], o)
    a = IMG / "rate" / f"{cid}_author{Path(c['official'][0]).suffix}"
    shutil.copyfile(GAL / c["official"][0], a)
    pairs.append({"id": f"r_{cid}", "mode": "rate", "kind": kind, "title": c["title"], "theirs": f"img/rate/{a.name}",
                  "ours": f"img/rate/{o.name}", "theirs_label": f"{c['repo'] or '原專案'} 作者的圖", "license": c["license"]})

(SITE / "pairs.json").write_text(json.dumps(pairs, ensure_ascii=False, indent=1), encoding="utf-8")
print(len(pairs), "items:", {f"{m}/{k}": sum(p["mode"] == m and p["kind"] == k for p in pairs)
                             for m in ("blind", "rate") for k in ("block", "timing", "fsm")})
for p in pairs:
    print(p["mode"], p["id"], "|", p["title"][:24], "|", p["theirs_label"][:34], "|", p.get("facts", ""))
