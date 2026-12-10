"""Build the page for the hand labels that calibrate the verifier.

The page shows one take and the checklist items that can block a release; each item is answered with
met / not met / cannot tell. Verdicts, trajectories and method names are not shown. The takes are ones whose
verdicts the person labelling has not seen: the second and third take of the original prompt, and the output of the judge
loop. Videos are copied under random names; the key stays outside the page.

Usage: python scripts/label_page.py --shots DB-11 DB-22 ... [--out docs/pages/label_a] [--seed 5]
Then open <out>/index.html, answer every take, and press the export button.
Scoring: python scripts/label_score.py <exported file>"""
from __future__ import annotations

import argparse
import json
import random
import shutil
from pathlib import Path

from auditloop.config import ROOT, RUNS, prompt_rows
from auditloop.schemas import Checklist

PAGE = """<!doctype html><html lang="zh"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>逐项打标</title><style>
:root{--bg:#fbfaf7;--fg:#1f2328;--muted:#5f6670;--line:#dcdad3;--panel:#fff;--accent:#2f5d9e;--ok:#1a7f37;--bad:#b42318}
@media (prefers-color-scheme:dark){:root{--bg:#15171b;--fg:#e6e6e3;--muted:#9aa0a8;--line:#30343b;--panel:#23272e;--accent:#8ab4ff;--ok:#4ade80;--bad:#f87171}}
body{margin:0;padding:20px 16px;background:var(--bg);color:var(--fg);font:15px/1.5 -apple-system,Segoe UI,Helvetica,Arial,sans-serif}
main{max-width:1100px;margin:0 auto}h1{font-size:20px;margin:0 0 6px}.muted{color:var(--muted);font-size:13px}
.wrap{display:grid;grid-template-columns:minmax(260px,360px) 1fr;gap:18px;align-items:start}@media (max-width:760px){.wrap{grid-template-columns:1fr}}
video{width:100%;max-height:78vh;background:#000;border-radius:8px;position:sticky;top:12px}
.script{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:10px 12px;margin:10px 0;font-family:ui-monospace,Menlo,monospace;font-size:13px;white-space:pre-wrap}
.item{display:flex;gap:10px;align-items:center;justify-content:space-between;border-bottom:1px solid var(--line);padding:8px 0}.item p{margin:0;font-size:14px}
.item div{display:flex;gap:6px;flex:0 0 auto}button{font:inherit;padding:6px 12px;border-radius:8px;border:1px solid var(--line);background:var(--panel);color:var(--fg);cursor:pointer}
button.on[data-v="pass"]{background:var(--ok);color:#fff;border-color:var(--ok)}button.on[data-v="fail"]{background:var(--bad);color:#fff;border-color:var(--bad)}button.on[data-v="unsure"]{background:var(--muted);color:#fff}
.nav{display:flex;justify-content:space-between;align-items:center;margin-top:14px}textarea{width:100%;box-sizing:border-box;min-height:44px;font:inherit;border-radius:8px;border:1px solid var(--line);background:var(--panel);color:var(--fg);padding:6px;margin-top:10px}
</style></head><body><main>
<h1>这条视频满足下面每一项要求吗？</h1>
<p class="muted">每条视频都是按下面的剧本生成的。请只根据你看到和听到的来判断，一项一项答：满足、不满足、看不出来。可以反复播放。
最后一栏可以写下列表里没有、但你认为会影响成片的问题。答案保存在这个浏览器里，全部答完后点“导出答案”。</p>
<p class="muted" id="count"></p>
<div class="wrap"><div><video id="v" controls loop playsinline></video></div>
<div><div class="script" id="script"></div><div id="items"></div>
<textarea id="note" placeholder="可选：列表之外的问题，或者你对这条视频的整体看法"></textarea>
<p><label><input type="checkbox" id="usable"> 这条视频可以直接用在成片里</label></p>
<div class="nav"><button id="prev">上一条</button><button id="export">导出答案</button><button id="next">下一条</button></div></div></div>
<script>
const TAKES = __TAKES__, KEY = "label-answers-__SEED__";
let answers = {}; try { answers = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) {}
let i = Math.max(0, TAKES.findIndex(t => !done(t)));
const $ = id => document.getElementById(id), save = () => { try { localStorage.setItem(KEY, JSON.stringify(answers)); } catch (e) {} };
function done(t) { const a = answers[t.id]; return a && t.items.every(x => a.items && a.items[x.id]); }
function show() {
  const t = TAKES[i], a = answers[t.id] || (answers[t.id] = { items: {} });
  $("count").textContent = `第 ${i + 1} 条，共 ${TAKES.length} 条；已答完 ${TAKES.filter(done).length} 条`;
  $("script").textContent = t.script; if ($("v").dataset.src !== t.video) { $("v").src = t.video; $("v").dataset.src = t.video; }
  $("note").value = a.note || ""; $("usable").checked = !!a.usable;
  $("items").innerHTML = t.items.map(x => `<div class="item"><p>${x.text.replace(/</g, "&lt;")}</p><div>` +
    [["pass", "满足"], ["fail", "不满足"], ["unsure", "看不出来"]].map(([v, l]) => `<button data-id="${x.id}" data-v="${v}" class="${a.items[x.id] === v ? "on" : ""}">${l}</button>`).join("") + `</div></div>`).join("");
  document.querySelectorAll("#items button").forEach(b => b.onclick = () => { a.items[b.dataset.id] = b.dataset.v; save(); show(); });
}
function move(d) { i = Math.min(TAKES.length - 1, Math.max(0, i + d)); show(); window.scrollTo(0, 0); }
$("note").oninput = e => { answers[TAKES[i].id].note = e.target.value; save(); };
$("usable").onchange = e => { answers[TAKES[i].id].usable = e.target.checked; save(); };
$("prev").onclick = () => move(-1); $("next").onclick = () => move(1);
$("export").onclick = () => { const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(answers, null, 1)], { type: "application/json" })); a.download = "label_answers.json"; a.click(); };
show();
</script></main></body></html>"""


def takes_of(shot_id: str) -> list[tuple[str, Path, Path]]:
    """(source name, video, sheet) for the takes of a shot whose verdicts have not been looked at."""
    found = []
    for k in (1, 2):
        d = RUNS / "pool_e1" / shot_id / f"s{k}"
        if (d / "sheet.json").exists():
            found.append((f"pool_s{k}", d / "take.mp4", d / "sheet.json"))
    d = RUNS / "judge" / shot_id / "panel"
    if (d / "sheet.json").exists():
        found.append(("judge_output", d / "take.mp4", d / "sheet.json"))
    return found


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", nargs="+", required=True)
    ap.add_argument("--out", type=Path, default=ROOT / "docs/pages/label_a")
    ap.add_argument("--seed", type=int, default=5)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    videos = a.out / "videos"
    if videos.exists():
        shutil.rmtree(videos)
    videos.mkdir(parents=True)
    rows = prompt_rows()
    takes, key = [], {}
    for sid in a.shots:
        checklist = Checklist.model_validate_json((RUNS / "e1" / sid / "checklist.json").read_text())
        items = [{"id": i.id, "text": i.text} for i in checklist.items if i.priority in ("critical", "major")]  # the items that can block
        for name, video, sheet in takes_of(sid):
            take_id = f"{rng.getrandbits(40):010x}"
            shutil.copyfile(video, videos / f"{take_id}.mp4")
            takes.append({"id": take_id, "script": rows[sid]["prompt"].split("\n")[1], "video": f"videos/{take_id}.mp4", "items": items})
            key[take_id] = {"shot_id": sid, "source": name, "sheet": str(sheet)}
    rng.shuffle(takes)
    (a.out / "index.html").write_text(PAGE.replace("__TAKES__", json.dumps(takes)).replace("__SEED__", str(a.seed)))
    key_path = RUNS / "labels" / f"key_{a.out.name}.json"
    key_path.parent.mkdir(parents=True, exist_ok=True)
    key_path.write_text(json.dumps(key, indent=1))
    print(f"{len(takes)} takes, {sum(len(t['items']) for t in takes)} item judgments; page {a.out / 'index.html'}; key {key_path}")


if __name__ == "__main__":
    main()
