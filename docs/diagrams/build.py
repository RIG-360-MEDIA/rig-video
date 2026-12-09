"""Builds the two pipeline diagrams with Graphviz: swimlane flowchart + mind map."""
import re, subprocess

FONT = "Helvetica"
def q(t): return t.replace('"', '\\"').replace("\n", "\\n")
# ---------- 1. Cross-functional (swimlane) flowchart ----------
COLW, LANEH, HEADW = 175, 118, 150
LANES = [("Editor", "human, daytime"), ("trijya-7", "site + job loop"), ("trijya-3", "writer + voice"),
         ("trijya-7 + trijya-8", "footage + clip check"), ("trijya-7 GPU", "render, 00:00–07:00"), ("Outside", "DB · YouTube")]
BLUE, TEAL, GREEN, NAVY = "#1d6fd1", "#16b5b0", "#6fcf5a", "#0f4a8a"
# id: (lane, col, label, kind)
N = {
 "start":  (1, 0, "00:00\nSelection starts", "start"),
 "db":     (5, 0, "RIG news DB\n(read-only)", "db"),
 "pick":   (1, 1, "Pick 10 hard-news\nstories + 10 reserves", "proc"),
 "run":    (1, 2, "08:00 daily run\n10 VO-only stories", "proc"),
 "write":  (2, 3, "Write the script\nGemma 4 26B", "proc"),
 "voice":  (2, 4, "Voice every line\nChatterbox, 3 takes", "proc"),
 "search": (3, 4, "Find footage\nper beat (captions)", "proc"),
 "yts":    (5, 4, "YouTube search\n+ download via WARP", "data"),
 "check":  (3, 5, "Check clips,\nbuild the edit\nQwen3-VL + SigLIP", "proc"),
 "dec":    (1, 6, "Event\nfilmed?", "dec"),
 "switch": (1, 7, "Switch to\nAnchor + VO 16:9", "proc"),
 "vis":    (0, 7, "Check footage\non Visuals page\n→ Continue", "doc"),
 "queue":  (1, 8, "Render queue\nwaits for 00:00", "proc"),
 "r9":     (4, 9, "9:16 video: reframe,\nFoley sound, captions", "proc"),
 "fit":    (2, 9, "Time-fit voice\n(anchor only)", "proc"),
 "ranc":   (4, 10, "Anchor lip-sync (H3)\n+ TV graphics", "proc"),
 "up":     (1, 11, "Upload unlisted\n4 MB resumable", "proc"),
 "ytw":    (5, 11, "YouTube\n\"Awaiting approval\"", "data"),
 "auto":   (1, 12, "Anchor-only: auto-\npost after 60 min", "proc"),
 "decide": (0, 12, "Post, Remake\nor Discard?", "dec"),
 "pub":    (5, 13, "Public on YouTube\n+ DNL Video Bulletin", "end"),
 "gone":   (0, 13, "Discarded", "end"),
}
E = [("start","pick"),("db","pick","stories"),("pick","run"),("run","write"),("write","voice"),("write","search"),
     ("search","yts"),("search","check"),("voice","check"),("check","dec"),("dec","vis","Yes"),("dec","switch","No"),
     ("switch","write","redo 1–4"),("vis","queue"),("queue","r9","VO 9:16"),("queue","fit","Anchor"),("fit","ranc"),
     ("r9","up"),("ranc","up"),("up","ytw"),("up","auto"),("ytw","decide","morning"),("decide","pub","Post"),
     ("decide","gone","Discard"),("decide","vis","Remake"),("auto","pub","")]
def pos(lane, col): return HEADW + COLW*col + COLW/2, (len(LANES)-lane-0.5)*LANEH
STY = {
 "proc":  f'shape=box style="filled" fillcolor="{BLUE}" fontcolor=white',
 "start": f'shape=box style="rounded,filled" fillcolor="{GREEN}" fontcolor="#123d0c"',
 "end":   f'shape=box style="rounded,filled" fillcolor="{GREEN}" fontcolor="#123d0c"',
 "dec":   f'shape=diamond style=filled fillcolor="{TEAL}" fontcolor=white width=1.55 height=1.0',
 "doc":   f'shape=note style=filled fillcolor="{TEAL}" fontcolor=white',
 "data":  f'shape=parallelogram style=filled fillcolor="{NAVY}" fontcolor=white',
 "db":    f'shape=cylinder style=filled fillcolor="{NAVY}" fontcolor=white',
}
d = [f'digraph F {{ graph [splines=ortho outputorder=edgesfirst bgcolor=white pad=0 nodesep=0.3] '
     f'node [fontname="{FONT}" fontsize=11 width=1.95 height=0.72 fixedsize=false penwidth=0 margin="0.08,0.04"] '
     f'edge [color="#2b7bd8" penwidth=1.3 arrowsize=0.7 fontname="{FONT}" fontsize=10 fontcolor="#1d4f8a"]']
for k,(l,c,t,kind) in N.items():
    x,y = pos(l,c); d.append(f'{k} [label="{q(t)}" pos="{x:.0f},{y:.0f}!" {STY[kind]}]')
W0, H0 = HEADW + COLW*14, LANEH*len(LANES)
d.append(f'c0 [shape=point width=0.01 style=invis pos="0,0!"] c1 [shape=point width=0.01 style=invis pos="{W0},{H0}!"]')
for e in E:
    lab = f' xlabel=" {e[2]} "' if len(e)>2 and e[2] else ""
    d.append(f'{e[0]} -> {e[1]} [{lab}{" style=dashed" if e[1] in ("yts",) or e[0]=="auto" or e[0]=="db" else ""}]')
d.append("}")
open("flow.dot","w").write("\n".join(d))
svg = subprocess.run(["neato","-n2","-Tsvg","flow.dot"],capture_output=True,text=True,check=True).stdout
# inject swimlanes behind the graph (graphviz svg: y is flipped, origin bottom-left inside translate)
W, H = HEADW + COLW*14, LANEH*len(LANES)
TITLE = 34
m = re.search(r'<g id="graph0" class="graph" transform="[^"]*translate\(([\d.]+) ([\d.]+)\)">', svg)
tx, ty = float(m.group(1)), float(m.group(2))
bg = [f'<rect x="0" y="{-H-TITLE}" width="{W}" height="{H+TITLE}" fill="white" stroke="{GREEN}" stroke-width="2"/>',
      f'<rect x="0" y="{-H-TITLE}" width="{W}" height="{TITLE}" fill="{GREEN}"/>',
      f'<text x="{W/2}" y="{-H-TITLE+22}" text-anchor="middle" font-family="{FONT}" font-size="16" font-weight="bold" fill="#123d0c">RIG-Video automated pipeline · cross-functional flow</text>']
for i,(a,b) in enumerate(LANES):
    y0 = -H + i*LANEH
    shade = "#f4fbf1" if i%2==0 else "#ffffff"
    bg.append(f'<rect x="0" y="{y0}" width="{W}" height="{LANEH}" fill="{shade}" stroke="{GREEN}" stroke-width="1"/>')
    bg.append(f'<rect x="0" y="{y0}" width="{HEADW-10}" height="{LANEH}" fill="#e3f5dc" stroke="{GREEN}" stroke-width="1"/>')
    bg.append(f'<text x="{(HEADW-10)/2}" y="{y0+LANEH/2-3}" text-anchor="middle" font-family="{FONT}" font-size="13" font-weight="bold" fill="#123d0c">{a}</text>')
    bg.append(f'<text x="{(HEADW-10)/2}" y="{y0+LANEH/2+14}" text-anchor="middle" font-family="{FONT}" font-size="10.5" fill="#3d5f33">{b}</text>')
svg = re.sub(r'<svg width="[^"]*" height="[^"]*"\s+viewBox="[^"]*"',
             f'<svg width="{W+8}pt" height="{H+TITLE+8}pt" viewBox="0 0 {W+8} {H+TITLE+8}"', svg)
svg = re.sub(r'(<g id="graph0"[^>]*>\n<title>F</title>\n)<polygon[^\n]*\n', lambda mm: mm.group(1)+"\n".join(bg)+"\n", svg)
svg = svg.replace(m.group(0), m.group(0).replace(f'translate({m.group(1)} {m.group(2)})', f'translate(4 {H+TITLE+4})'))
open("pipeline-flowchart.svg","w").write(svg)

# ---------- 2. Mind map ----------
ROOT = "RIG-Video\nautomated pipeline"
RIGHT = [
 ("1 · Pick stories  00:00", "#f3a46b", ["RIG news DB, read-only","Hard news only: war, disaster, unrest","≥ 8 outlets covering it","10 picks + 10 reserves","Retried every 30 min"]),
 ("2 · Write the script", "#f6d36b", ["t3 · Gemma 4 26B (Groq backup)","Beats: line + picture + search line","Code checks: length ±10%","Names & numbers from the article","Up to 3 tries"]),
 ("3 · Voice", "#f6d36b", ["t3 · Chatterbox, anchor's cloned voice","3 takes, clearest kept (Whisper)","Numbers written out for speech"]),
 ("4 · Find footage", "#8cc4f0", ["YouTube search per beat","Captions → matching moments","Uploaded ≤ 3 days before event","Downloads via WARP proxy","t8 Qwen3-VL language work"]),
 ("5 · Check clips", "#8cc4f0", ["t7 Qwen3-VL + SigLIP","1–3 shots per beat","Cut on the voice's pauses","Rejects studios, promos, maps","Short beat → news photos"]),
]
LEFT = [
 ("6 · Was it filmed?", "#c8a6ef", ["Yes → VO only, 9:16","No → Anchor + VO, 16:9",">35% on-screen text → switch","Switch re-runs steps 1–4"]),
 ("7 · Editor: Visuals", "#f29a9a", ["Stories arrive pre-edited","Swap / remove shots","Adjust scene sound","Re-voice a line","Continue → render queue"]),
 ("8 · Render 00:00–07:00", "#9fdc8a", ["One at a time, oldest first","9:16: reframe, Foley, captions","16:9: H3 anchor lip-sync","Lip-sync > 2 frames off → hold","TV graphics + outro (anchor)"]),
 ("9 · Publish", "#7fd6cf", ["Upload unlisted, resumable","\"Awaiting approval\" playlist","Editor: Post · Remake · Discard","Anchor-only auto-posts after 60 min","CMS Approve = Post"]),
 ("Machines", "#c9ced6", ["t7 RTX 4090: site, footage, render","t3 RTX 3080 Ti: writer + voice","t8 RTX 4070: vision model","Tailscale private network"]),
]
def dark(hexc, f=0.62):
    r,g,b = (int(hexc[i:i+2],16) for i in (1,3,5)); return "#%02x%02x%02x" % (int(r*f),int(g*f),int(b*f))
m = [f'digraph M {{ graph [rankdir=LR splines=spline nodesep=0.06 ranksep=0.9 bgcolor=white pad=0.3] '
     f'node [fontname="{FONT}" fontsize=11 penwidth=0] edge [arrowhead=none penwidth=1.6]',
     f'root [label="{q(ROOT)}" shape=box style="rounded,filled" fillcolor="#e4e7ec" fontsize=15 fontname="{FONT} Bold" margin="0.25,0.14"]']
def side(items, sfx, left):
    for i,(b,c,leaves) in enumerate(items):
        bid=f"b{sfx}{i}"
        m.append(f'{bid} [label="{q(b)}" shape=box style="rounded,filled" fillcolor="{c}" fontname="{FONT} Bold" fontsize=12 margin="0.15,0.07"]')
        m.append(f'{bid} -> root [color="{dark(c)}" penwidth=2.2 dir=back arrowtail=none]' if left else f'root -> {bid} [color="{dark(c)}" penwidth=2.2]')
        for j,t in enumerate(leaves):
            lid=f"{bid}l{j}"
            m.append(f'{lid} [label="{q(t)}" shape=underline color="{dark(c)}" penwidth=1.2 fontsize=11 height=0.28 margin="0.05,0.02"]')
            m.append(f'{lid} -> {bid} [color="{dark(c)}" dir=back arrowtail=none]' if left else f'{bid} -> {lid} [color="{dark(c)}"]')
side(RIGHT,"r",False); side(LEFT,"l",True)
m.append("}")
open("mind.dot","w").write("\n".join(m))
subprocess.run(["dot","-Tsvg","mind.dot","-o","pipeline-mindmap.svg"],check=True)
for f in ("pipeline-flowchart","pipeline-mindmap"):
    subprocess.run(["rsvg-convert","-z","2",f+".svg","-o",f+".png"]) if subprocess.run(["which","rsvg-convert"],capture_output=True).returncode==0 \
      else subprocess.run(["dot" if f.endswith("mindmap") else "neato"] + (["-n2"] if f.endswith("chart") else []) + ["-Tpng","-Gdpi=150", "mind.dot" if f.endswith("mindmap") else "flow.dot","-o",f+".png"])
