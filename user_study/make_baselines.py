"""Draw the "what you would get today" side of the blind test (run in WSL):

    python3 make_baselines.py OUT_DIR

block   TerosHDL's schematic viewer, reproduced step by step: Yosys `read_verilog -sv <files>;
        hierarchy -top <top>; proc; write_json`, then netlistsvg 1.0.2 (the copy bundled with TerosHDL)
        with TerosHDL's normalizeNetlist, drawn twice:
          block_teros  TerosHDL's own render config, which expands every submodule down to gates
          block_top    netlistsvg's own default: the top module only, submodules as boxes (used in the study)
        The VCD check: every sample drawn in our diagram must equal the VCD value just before that edge.
timing  GTKWave 3.3.116 opened on the very VCD our timing diagram was drawn from, with the same
        signals in the same order and the same cycle window, printed by GTKWave's own
        File > Print To File (PDF), then rasterised with pdftoppm.

Writes OUT_DIR/block_teros/ and OUT_DIR/block_top/<design>.svg, OUT_DIR/timing/<timing id>.png and OUT_DIR/baselines.json
(tool versions, exact commands, inputs and their sha256).
"""
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HOME = Path.home()
OUT = Path(sys.argv[1]).resolve()
REPO = HOME / "rtl2d-demo/repo"
DATA = REPO / "layers/l1_extract/data"
YOSYS = HOME / "rtl2d-demo/tools/oss-cad-suite/bin/yosys"
NODE = REPO / "runs/.tools/x3/node/bin/node"
TEROS = HOME / "rtl2d-demo/tools/teroshdl"
GTKWAVE = "/usr/bin/gtkwave"
# the gallery drew its timing diagrams from these two runs (x4p and x4flat images)
TIMING_RUNS = [REPO / "runs/x4_fsm_timing/gallery_patched", REPO / "runs/x4_fsm_timing/gallery"]

BLOCK = ["picorv32_picosoc", "dark_darksocv", "serv_serv_rf_top", "serv_serv_alu", "dark_darkriscv",
         "biriscv_riscv_core", "picorv32_spimemio", "wb2axip_axidma", "wb2axip_axivfifo"]
TIMING_IDS = ["wb2axip_axidouble.s_axi_ar.first-fire", "wb2axip_axi2axilite.s_axi_ar.first-fire",
              "wb2axip_aximrd2wbsp.s_axi_ar.first-fire", "wb2axip_axil2apb.s_axi_ar.first-fire",
              "wb2axip_wbxclk.fifo.first-fire", "wb2axip_axis2mm.s_axis_t.back-to-back",
              "wb2axip_axidma.s_axil_aw.first-fire", "wb2axip_axivfifo.m_axi_ar.first-fire"]


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode:
        raise RuntimeError(f"{cmd[0]} failed ({r.returncode}):\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}")
    return r


def manifest():
    by = {}
    for f in glob.glob(str(DATA / "corpus/*.json")):
        try:
            L = json.load(open(f))
        except Exception:
            continue
        for e in (L if isinstance(L, list) else []):
            if isinstance(e, dict) and "name" in e and "files" in e:
                by.setdefault(e["name"], e)
    core = DATA / "rtl/biriscv/src/core"
    by.setdefault("biriscv_riscv_core", {"name": "biriscv_riscv_core", "top": "riscv_core",
                                         "files": [f"biriscv/src/core/{p.name}" for p in sorted(core.glob("*.v"))],
                                         "include_dirs": ["biriscv/src/core"]})
    return by


def resolve(rel):
    for base in (DATA / "rtl", DATA / "corpus", DATA):
        if (base / rel).exists():
            return base / rel
    raise FileNotFoundError(rel)


RENDER_JS = r"""
const fs = require("fs"), path = require("path");
const teros = process.argv[2], src = process.argv[3], dst = process.argv[4], mode = process.argv[5], top = process.argv[6];
const netlistsvg = require(path.join(teros, "node_modules", "netlistsvg"));
const skin = fs.readFileSync(path.join(teros, "node_modules", "netlistsvg", "lib", "default.svg"));
const netlist = JSON.parse(fs.readFileSync(src, "utf8"));
for (const m in netlist.modules) {               // TerosHDL colibri/yosys/utils.ts normalizeNetlist
  const cells = netlist.modules[m].cells;
  for (const c in cells) {
    if (cells[c].port_directions === undefined) {
      cells[c].port_directions = {};
      for (const p in cells[c].connections) cells[c].port_directions[p] = "input";
    }
  }
}
// "teros": TerosHDL getSvgFromJson config, every submodule expanded down to gates.
// "top": netlistsvg's own default (hierarchy off), drawing only the top module with submodules as boxes.
const config = mode === "teros"
  ? { hierarchy: { enable: "all", expandLevel: 0, expandModules: { types: [], ids: [] }, colour: ["#e9e9e9"] }, top: { enable: false, module: "" } }
  : { hierarchy: { enable: "off", expandLevel: 0, expandModules: { types: [], ids: [] }, colour: ["#e9e9e9"] }, top: { enable: true, module: top } };
netlistsvg.render(skin, netlist, undefined, undefined, config).then((svg) => fs.writeFileSync(dst, svg))
  .catch((e) => { console.error(e); process.exit(1); });
"""


def block(by, rec):
    work = OUT / "work"
    work.mkdir(parents=True, exist_ok=True)
    js = work / "render.js"
    js.write_text(RENDER_JS)
    for d in BLOCK:
        e = by[d]
        files = [resolve(f) for f in e["files"]]
        if d == "picorv32_picosoc":   # picosoc.v refuses to be read after picorv32.v (its own `error guard)
            files.sort(key=lambda f: f.name == "picorv32.v")
        inc = " ".join(f"-I{resolve(i)}" for i in e.get("include_dirs", []))
        # run where the sources live, as an editor would: $readmemh paths are relative to it
        reads = "; ".join(f'read_verilog -sv {inc} "{f}"'.replace("  ", " ") for f in files)
        script = f"{reads}; hierarchy -top {e['top']}; proc; write_json {work / (d + '.json')}; stat"
        cwd = files[0].parent
        if d.startswith("dark_"):   # darkram.v reads ../src/darksocv.mem, which the corpus copy lacks;
            cwd = work / "darkmem" / "rtl"   # a one-word image changes no structure
            cwd.mkdir(parents=True, exist_ok=True)
            (cwd.parent / "src").mkdir(exist_ok=True)
            (cwd.parent / "src" / "darksocv.mem").write_text("00000013\n")
        try:
            run([str(YOSYS), "-q", "-p", script], cwd=cwd, timeout=600)
        except RuntimeError:
            run([str(YOSYS), "-p", script], cwd=cwd, timeout=600)   # 0.71 can segfault with -q
        r = {"top": e["top"], "files": [str(f) for f in files], "yosys_script": script,
             "inputs_sha256": {str(f): sha(f) for f in files}}
        for mode in ("teros", "top"):
            out = OUT / f"block_{mode}" / f"{d}.svg"
            out.parent.mkdir(parents=True, exist_ok=True)
            res = {}
            for stack in ([], ["--stack-size=60000"]):   # default stack first, as in the VS Code extension host
                try:
                    run([str(NODE), *stack, str(js), str(TEROS), str(work / (d + ".json")), str(out), mode, e["top"]], timeout=900)
                    res.update(svg=str(out), svg_sha256=sha(out), bytes=out.stat().st_size, node_stack=" ".join(stack) or "default")
                    m = re.search(r'<svg[^>]*width="([0-9.]+)"[^>]*height="([0-9.]+)"', out.read_text(errors="ignore")[:2000])
                    if m:
                        res["size_px"] = [round(float(m.group(1))), round(float(m.group(2)))]
                    break
                except RuntimeError as ex:
                    res.setdefault("errors", []).append(f"{' '.join(stack) or 'default stack'}: {str(ex).splitlines()[-1][:160]}")
            r[mode] = res
            print("block", mode, d, res.get("node_stack"), res.get("size_px"), res.get("errors", ""))
        rec["block"][d] = r


def replay(vcd, tj):
    """Every sample drawn in our diagram must equal the VCD value of tb.dut.<signal> at that time."""
    want = {ln["signal"] for dom in tj["domains"] for ln in dom["lanes"]}
    ids, changes, scope, t = {}, {}, [], 0
    with open(vcd) as f:
        for line in f:
            w = line.split()
            if not w:
                continue
            if w[0] == "$scope":
                scope.append(w[2])
            elif w[0] == "$upscope":
                scope.pop()
            elif w[0] == "$var" and scope == ["tb", "dut"] and w[4] in want:
                ids.setdefault(w[3], w[4])
            elif w[0].startswith("#"):
                t = int(w[0][1:])
            elif w[0][0] in "01xzXZ" and len(w) == 1 and w[0][1:] in ids:
                changes.setdefault(ids[w[0][1:]], []).append((t, w[0][0]))
            elif w[0][0] in "bB" and len(w) == 2 and w[1] in ids:
                changes.setdefault(ids[w[1]], []).append((t, w[0][1:]))
    n = bad = 0
    for dom in tj["domains"]:
        for ln in dom["lanes"]:
            ch = changes.get(ln["signal"], [])
            for s in ln.get("values", []):
                cur = None
                for tt, v in ch:
                    if tt >= s["t"]:   # drawn value = sample just before the edge
                        break
                    cur = v
                n += 1
                try:
                    same = cur is not None and int(cur, 2) == int(s["v"], 16)
                except ValueError:
                    same = str(cur).lower() == str(s["v"]).lower()
                bad += not same
    assert n and not bad, f"{vcd}: {bad} of {n} drawn samples differ from the VCD"
    return n


def timing(rec):
    work = OUT / "work"
    for tid in TIMING_IDS:
        design = tid.split(".")[0]
        base = next(b / "designs" / design for b in TIMING_RUNS if (b / "designs" / design / "timing" / f"{tid}.json").exists())
        tj = json.load(open(base / "timing" / f"{tid}.json"))
        vcd = base / "sim/wave.vcd"
        checked = replay(vcd, tj)   # the VCD header carries a date, so check the values, not the hash
        # same signals, same order, same window as our diagram
        sigs = []
        for dom in tj["domains"]:
            sigs.append(dom["clock"])
            sigs += [ln["signal"] for ln in dom["lanes"]]
        t0, t1 = min(w["t0"] for w in tj["windows"]), max(w["t1"] for w in tj["windows"])
        top = "tb"
        tcl = work / f"{tid}.tcl"
        pdf = work / f"{tid}.pdf"
        lines = [f'set names [list {" ".join("{" + top + ".dut." + s + "}" for s in dict.fromkeys(sigs))}]',
                 "foreach n $names { gtkwave::addSignalsFromList [list $n] }",
                 "gtkwave::/Edit/UnHighlight_All",
                 f"gtkwave::setZoomRangeTimes {t0} {t1}",
                 f'gtkwave::/File/Print_To_File PDF {{Letter (8.5" x 11")}} Minimal {{{pdf}}}',
                 "gtkwave::/File/Quit"]
        tcl.write_text("\n".join(lines) + "\n")
        env = dict(os.environ)
        run([GTKWAVE, "-S", str(tcl), str(vcd)], cwd=work, timeout=180, env=env)
        png = OUT / "timing" / f"{tid}.png"
        png.parent.mkdir(parents=True, exist_ok=True)
        run(["pdftoppm", "-png", "-r", "110", "-singlefile", str(pdf), str(png.with_suffix(""))], timeout=120)
        rec["timing"][tid] = {"vcd": str(vcd), "vcd_sha256": sha(vcd), "samples_checked": checked, "signals": list(dict.fromkeys(sigs)),
                              "window_ps": [t0, t1], "tcl": tcl.read_text(), "png": str(png), "png_sha256": sha(png)}
        print("timing", tid, png.stat().st_size, "bytes")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    rec = {"tools": {"yosys": run([str(YOSYS), "-V"]).stdout.strip(),
                     "netlistsvg": json.load(open(TEROS / "node_modules/netlistsvg/package.json"))["version"],
                     "node": run([str(NODE), "-v"]).stdout.strip(),
                     "gtkwave": run([GTKWAVE, "--version"]).stdout.splitlines()[0]},
           "block": {}, "timing": {}}
    what = sys.argv[2:] or ["block", "timing"]
    if "block" in what:
        block(manifest(), rec)
    if "timing" in what:
        timing(rec)
    old = OUT / "baselines.json"
    if old.exists():
        prev = json.load(open(old))
        for k in ("block", "timing"):
            prev[k].update(rec[k])
        prev["tools"] = rec["tools"]
        rec = prev
    old.write_text(json.dumps(rec, indent=1))
