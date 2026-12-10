"""Page templates for the Symposium browser: layout, interaction, detail panel, legend.

What the presentation commits to, and why:

  * A Ground sits directly on an Assertion, so the "full graph" is three layers and
    little is folded away.
  * Grounding kind is not an enum. A Ground either carries a `criterion` — the author
    claiming the material as a test that could have counted against the claim — or it
    does not. The renderer keys off its presence, because that is the only thing the
    record says structurally about what a Ground is doing.
  * Assumption is an Object in its own right, and it is exactly the weak joint a reader
    is looking for, so it is never folded away.
  * There is no verdict vocabulary: one free-text verdict per Argument, shown in the page
    header rather than encoded on Assertion nodes.
  * A cross-artifact citation is a markdown link in prose, so the markdown-lite renderer
    permits exactly one link form and no other markup.
  * Validator findings — independence, unverifiable grounding, bare citations — are
    rendered on the page rather than recomputed, so the page and the gate cannot disagree.
"""

HTML_TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
  :root {{
    --bg: #f6f7f9; --panel: #ffffff; --ink: #1a1f2b; --muted: #6b7280;
    --line: #d9dee6; --accent: #2563eb;
    --assertion: #2563eb; --assessment: #7c3aed; --ground: #0d9488; --assumption: #d97706;
    --external: #9ca3af;
    --g-test: #16a34a; --g-accept: #d97706; --requires: #dc2626;
    --assesses: #7c3aed; --contains: #94a3b8; --bears: #0d9488; --derived: #db2777;
    /* There is no verdict vocabulary, so no verdict palette: the judgment is
       free text on the Argument and is read, not colour-coded. */
  }}
  * {{ box-sizing: border-box; }}
  html, body {{ margin: 0; height: 100%; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; color: var(--ink); background: var(--bg); }}
  /* Header, verdict pane and claim map stack in one column. The pane takes the height its
     content needs, and the claim map takes the rest, never less than 360px; past that the
     page scrolls instead of the pane being cut short. */
  body {{ display: flex; flex-direction: column; }}
  header {{ flex: none; padding: 10px 16px; background: var(--panel); border-bottom: 1px solid var(--line); }}
  header h1 {{ font-size: 15px; margin: 0 0 2px; font-weight: 650; }}
  header .sub {{ font-size: 12px; color: var(--muted); }}
  header .sub .genre {{ color: var(--ink); font-weight: 600; }}
  #app {{ display: flex; flex: 1 1 0; min-height: 360px; }}
  #graphwrap {{ position: relative; flex: 1 1 62%; min-width: 0; }}
  /* White behind the graph, not the page grey: a dotted grey citation edge on a grey
     ground was very nearly invisible, and the edge that says 'this is a reference,
     NOT evidence' is one a reader has to be able to see. */
  #cy {{ position: absolute; inset: 0; background: #ffffff; }}
  #side {{ flex: 0 0 38%; max-width: 460px; border-left: 1px solid var(--line); background: var(--panel); display: flex; flex-direction: column; }}
  #legend {{ padding: 10px 14px; border-bottom: 1px solid var(--line); font-size: 11px; }}
  #legend b {{ display:block; font-size: 11px; text-transform: uppercase; letter-spacing: .04em; color: var(--muted); margin: 6px 0 4px; }}
  .lg {{ display: inline-flex; align-items: center; gap: 5px; margin: 0 10px 4px 0; }}
  .sw {{ width: 12px; height: 12px; border-radius: 3px; display: inline-block; }}
  .swl {{ width: 20px; height: 0; border-top-width: 3px; border-top-style: solid; display: inline-block; }}
  #detail {{ flex: 1; overflow: auto; padding: 12px 14px; font-size: 13px; }}
  #detail .placeholder {{ color: var(--muted); font-style: italic; }}
  #detail h2 {{ font-size: 13px; margin: 0 0 2px; }}
  #detail .pill {{ display:inline-block; font-size: 11px; padding: 1px 7px; border-radius: 10px; color:#fff; margin-bottom: 8px; }}
  #detail dl {{ margin: 0; }}
  #detail dt {{ font-weight: 650; font-size: 11px; text-transform: uppercase; letter-spacing:.03em; color: var(--muted); margin-top: 10px; }}
  #detail dd {{ margin: 2px 0 0; word-break: break-word; line-height: 1.4; }}
  #detail ul {{ margin: 4px 0 0; padding-left: 18px; }}
  #detail li {{ margin: 3px 0; }}
  /* markdown-lite blocks inside a field: tight paragraph/list spacing */
  #detail dd p {{ margin: 0 0 6px; }}
  #detail dd p:last-child {{ margin-bottom: 0; }}
  #detail dd ul.md, #detail dd ol.md {{ margin: 4px 0 6px; padding-left: 20px; }}
  #detail dd ul.md:last-child, #detail dd ol.md:last-child {{ margin-bottom: 0; }}
  #detail dd li {{ margin: 2px 0; }}
  #detail .edgelist dd p {{ display: inline; }}
  /* single-paragraph markdown inline after a "criterion:"/"rationale:" label */
  #detail ul.edgelist li > p:only-of-type {{ display: inline; margin: 0; }}
  #detail ul.edgelist li p {{ margin: 4px 0 0; }}
  #detail ul.edgelist li ul.md, #detail ul.edgelist li ol.md {{ margin: 2px 0; }}
  code {{ background:#eef1f5; padding: 1px 4px; border-radius: 4px; font-size: 12px; }}
  /* The Argument's single judgment, stated once at the top of the page. */
  #verdictpanel {{ background: var(--panel); border: 1px solid var(--line);
    border-left: 4px solid var(--accent); border-radius: 6px;
    padding: 10px 14px; margin: 0 0 10px; }}
  #verdictpanel .vhead {{ display: flex; align-items: center; gap: 12px; }}
  #verdictpanel .vlabel {{ font-size: 10px; letter-spacing: .08em; text-transform: uppercase;
    color: var(--muted); font-weight: 700; }}
  #verdictpanel .vhead a {{ font-size: 12px; }}
  #verdictpanel .vhead button {{ margin-left: auto; font-size: 12px; padding: 3px 10px; border: 1px solid var(--line);
    background: #fff; border-radius: 6px; cursor: pointer; }}
  #verdictpanel .vhead button:hover {{ background: #eef1f5; }}
  #verdictpanel .vhead button:focus-visible, #verdictpanel summary:focus-visible {{ outline: 2px solid var(--accent); outline-offset: 2px; }}
  /* The verdict is never height-capped: it is the one thing a reader came for. */
  #verdictpanel .vtext {{ font-size: 14px; font-weight: 600; line-height: 1.5; margin: 2px 0 6px; }}
  #verdictpanel details.vsec {{ margin-top: 4px; }}
  #verdictpanel summary {{ cursor: pointer; font-size: 10px; letter-spacing: .06em; text-transform: uppercase;
    color: var(--muted); font-weight: 700; padding: 2px 0; }}
  /* An opened section scrolls within a third of the window, so opening one does not push the
     claim map off the screen; Expand lifts that limit and shows the pane at full height. */
  #verdictpanel .vbody {{ margin: 2px 0 0; font-size: 12.5px; line-height: 1.5; white-space: pre-wrap;
    max-height: 33vh; overflow-y: auto; }}
  #verdictpanel dl {{ margin: 0; }}
  #verdictpanel dt {{ font-size: 10px; letter-spacing: .06em; text-transform: uppercase;
    color: var(--muted); font-weight: 700; margin-top: 6px; }}
  #verdictpanel dd {{ margin: 2px 0 0; font-size: 12.5px; line-height: 1.5; white-space: pre-wrap; }}
  #intro .intro-prose {{ max-height: 6em; overflow-y: auto; }}
  body.intro-expanded #verdictpanel .vbody, body.intro-expanded #intro .intro-prose {{ max-height: none; overflow: visible; }}
  /* claim sections in the detail panel */
  #detail .section {{ margin-top: 14px; padding-top: 10px; border-top: 1px solid var(--line); }}
  #detail .section:first-of-type {{ border-top: none; margin-top: 6px; padding-top: 0; }}
  #detail .sechd {{ font-size: 10px; text-transform: uppercase; letter-spacing:.06em; font-weight: 700; color: var(--muted); margin-bottom: 4px; }}
  #detail .verdict {{ display:inline-block; font-size:11px; font-weight:700; padding:2px 8px; border-radius:10px; color:#fff; margin: 2px 0 4px; }}
  #detail .asmt-card {{ margin-top: 8px; padding-left: 10px; border-left: 3px solid var(--line); }}
  #detail .asmt-card + .asmt-card {{ margin-top: 12px; }}
  #detail ul.edgelist {{ list-style: none; padding-left: 0; margin: 4px 0 0; }}
  #detail ul.edgelist li {{ margin: 8px 0; padding-left: 10px; border-left: 2px solid var(--line); line-height: 1.4; }}
  .etag {{ display:inline-block; font-size: 10px; font-weight: 700; padding: 1px 6px; border-radius: 8px; color:#fff; vertical-align: middle; }}
  .etag.test {{ background:#16a34a; }} .etag.evidential {{ background:#64748b; }}
  .etag.testimony {{ background:#7c3aed; }} .etag.alt {{ background:#4338ca; }}
  .etag.unverified {{ background:#b45309; }}
  .finding {{ margin-top:6px; padding:6px 9px; border-radius:6px; font-size:12px; line-height:1.35;
             background:#fff7ed; border-left:3px solid #d97706; color:#7c2d12; }}
  .finding.fail {{ background:#fef2f2; border-left-color:#dc2626; color:#7f1d1d; }}
  #detail a {{ color: var(--accent); }}
  /* a prose citation whose target has no page in this build: shown, not linked */
  .cite-dead {{ border-bottom: 1px dotted var(--muted); color: var(--muted); cursor: help; }}
  .tip {{ position: absolute; pointer-events: none; background: #111827; color: #f9fafb; font-size: 12px;
         padding: 6px 9px; border-radius: 6px; max-width: 320px; line-height: 1.35; z-index: 20;
         box-shadow: 0 4px 14px rgba(0,0,0,.25); opacity: 0; transition: opacity .08s; }}
  .hint {{ font-size: 11px; color: var(--muted); }}
  .mbadge {{ display:inline-block; width:9px; height:9px; border-radius:50%; margin-right:4px; vertical-align:middle; border:1px solid rgba(0,0,0,.15); }}
  .uplink {{ color: var(--accent); text-decoration: none; font-weight: 600; }}
  .uplink:hover {{ text-decoration: underline; }}
  .navbtn {{ display:inline-flex; align-items:center; gap:5px; margin: 8px 0 2px; padding: 5px 11px;
            font-size: 12px; font-weight: 600; border:1px solid var(--accent); color:#fff;
            background: var(--accent); border-radius: 6px; cursor: pointer; }}
  .navbtn:hover {{ filter: brightness(1.08); }}
  .owner-line {{ font-size: 11px; color: var(--muted); margin: 4px 0 2px; }}
  .ext-tag {{ display:inline-block; font-size:10px; font-weight:700; padding:1px 6px; border-radius:8px;
             background:#eef1f5; color:#475569; margin-left:6px; vertical-align:middle; }}
  .toolbar {{ position:absolute; top:8px; left:8px; z-index:10; display:flex; gap:6px; align-items:center; }}
  .toolbar button {{ font-size:12px; padding:4px 9px; border:1px solid var(--line); background:#fff; border-radius:6px; cursor:pointer; }}
  .toolbar button:hover {{ background:#eef1f5; }}
  .toolbar button.active {{ background:var(--accent); border-color:var(--accent); color:#fff; }}
  .toolbar .flowkey {{ font-size:11px; color:var(--muted); margin-left:6px; user-select:none; }}
  .toolbar .flowkey b {{ color:var(--ink); }}
  /* The Argument's own framing prose. It carries the author's citations, and a
     citation is the one place nuance goes into prose rather than into vocabulary —
     so it has to be readable and its links have to work. */
  #intro {{ flex:none; padding:8px 16px; background:#fbfcfd; border-bottom:1px solid var(--line);
            font-size:13px; line-height:1.5; }}
  /* The verdict pane's lower edge: drag it, or use the arrow keys on it, to give the claim map
     more room. Every page opens with the pane at its full height, so the whole verdict shows
     until a reader chooses otherwise (F6); a pane made shorter scrolls inside. */
  #intro.sized {{ overflow-y:auto; }}
  #introsplit {{ flex:none; height:10px; margin:-5px 0 -5px; position:relative; z-index:3;
                 cursor:row-resize; touch-action:none; }}
  #introsplit::after {{ content:""; position:absolute; left:50%; top:3px; width:48px; height:4px;
                        margin-left:-24px; border-radius:2px; background:#cbd5e1; }}
  #introsplit:hover::after, #introsplit.dragging::after, #introsplit:focus-visible::after {{
    background:var(--accent); }}
  #introsplit:focus-visible {{ outline:2px solid var(--accent); outline-offset:-1px; }}
  #intro p {{ margin:0 0 6px; }} #intro p:last-child {{ margin-bottom:0; }}
  #intro a {{ color:var(--accent); }}
  #intro .cite-dead {{ border-bottom:1px dotted var(--muted); color:var(--muted); cursor:help; }}
</style>
</head>
<body>
<header>
  <h1>{title}</h1>
  <div class="sub">{arg_label} <code>{review_id}</code> &middot; <span class="mbadge" style="background:{member_color}"></span><b>{member}</b> &middot; {created}{genre_html} &middot; <a href="index.html" class="uplink">&uarr; community overview</a> &middot; <span class="hint">reading runs left &rarr; right into the claim being made &middot; hover = brief &middot; click = full detail, with a Go to button where the node has a page of its own</span></div>
</header>
{intro_html}
<div id="app">
  <div id="graphwrap">
    <div class="toolbar">
      <button id="btn-fit">Fit</button>
      <button id="btn-export">Export PNG</button>
      <button id="btn-export-svg" title="Vector, for print. Exports exactly what is on screen now, with hidden nodes left out.">Export SVG</button>
      <button id="btn-hide">Hide node</button>
      <button id="btn-showall">Show all</button>
      <button id="btn-claim" class="active">Claim map</button>
      <button id="btn-full">Full graph</button>
      <button id="btn-force">Force (cose)</button>
      <button id="btn-resetpos" title="Return hand-moved nodes to their computed positions for this view">Reset positions</button>
      <span class="flowkey" id="claimkey">evidence, sub-claims &amp; assumptions <b>&larr;</b> &nbsp;ground / depend / assume into&nbsp; <b>&rarr;</b> primary assertion</span>
      <span class="flowkey" id="fullkey" style="display:none">every Object as authored: addressed content <b>&larr;</b> Ground &middot; Assumption <b>&rarr;</b> Assertion</span>
    </div>
    <div id="cy"></div>
    <div id="tip" class="tip"></div>
  </div>
  <div id="side">
    <div id="legend"></div>
    <div id="detail"><p class="placeholder">Click an <b>assertion</b> for its claim and everything it rests on. Click an <b>assumption</b> for what is being granted and why. Click a <b>grounding</b> edge for its rationale and, where the author claimed a test, the criterion that could have refuted it.</p></div>
  </div>
</div>

<script src="{cyto_src}"></script>
<script src="vendor/cytoscape-svg.js"></script>
<script id="graph-data" type="application/json">{graph_json}</script>
<script>
(function () {{
  var DATA = JSON.parse(document.getElementById('graph-data').textContent);

  var NODE_COLORS = {{
    Assertion: '#2563eb', Source: '#64748b',
    Ground: '#0d9488', Assumption: '#d97706', External: '#9ca3af'
  }};

  // The COLLAPSED view = Assertions + what they rest on. The uncollapsed graph (every
  // Object as authored) lives in DATA.meta.full_elements, shown by the "Full graph" mode.
  var COLLAPSED = DATA.elements;
  var FULL = (DATA.meta && DATA.meta.full_elements) || {{ nodes: [], edges: [] }};

  // Three complementary modes (defined BEFORE cy so the constructor sees the right one).
  //
  // Default = "Claim map": the dependency backbone (`requires` + `accepts`) among
  // claims is the primary axis. The culminating claim sits on the RIGHT; sub-claims
  // and Sources cascade LEFT. Positions are precomputed (data._pos_claim), handed to
  // Cytoscape as a deterministic `preset` — draggable, no runtime layout dependency.
  //
  // "Full graph": every Object as authored (Assertion / Ground / Assumption
  // + addressed content), for a reader who wants the uncollapsed structure. Only the
  // Ground hop is folded. Its own element set + layered layout (data._pos_full).
  //
  // "Force (cose)": force-directed alternative over the collapsed set. Nodes stay
  // draggable after any layout.
  var _layoutMode = 'claim';
  function layoutOpts() {{
    if (_layoutMode === 'claim') {{
      return {{ name: 'preset', padding: 40, fit: true,
        positions: function (n) {{ return n.data('_pos_claim'); }} }};
    }}
    if (_layoutMode === 'full') {{
      return {{ name: 'preset', padding: 40, fit: true,
        positions: function (n) {{ return n.data('_pos_full'); }} }};
    }}
    return {{
      name: 'cose', padding: 30, animate: false,
      nodeDimensionsIncludeLabels: true,
      idealEdgeLength: function () {{ return 90; }},
      nodeRepulsion: function () {{ return 12000; }},
      edgeElasticity: function () {{ return 60; }},
      gravity: 0.3, numIter: 1500, componentSpacing: 120,
      randomize: true
    }};
  }}

  var cy = cytoscape({{
    container: document.getElementById('cy'),
    elements: DATA.elements,
    wheelSensitivity: 0.2,
    style: [
      {{ selector: 'node', style: {{
          'label': 'data(label)', 'font-size': 9, 'color': '#111827',
          'text-wrap': 'wrap', 'text-max-width': 110, 'text-valign': 'bottom',
          'text-margin-y': 3, 'width': 22, 'height': 22,
          // black at a quarter strength, given as an opacity so the legend reads it back
          'border-width': 1, 'border-color': '#000000', 'border-opacity': 0.25
      }} }},
      // Assertion = the claim node. It is the PRIMARY backbone,
      // so it is the largest/boldest. A colored border encodes the folded verdict.
      {{ selector: 'node[ntype="Assertion"]', style: {{
          'shape': 'round-rectangle', 'background-color': 'data(owner_color)',
          'width': 46, 'height': 30, 'font-weight': 600, 'font-size': 10,
          'text-max-width': 150, 'border-width': 4, 'border-opacity': 1, 'border-color': '#9ca3af' }} }},
      // A claim that lives in ANOTHER artifact (cross-artifact assess / accept):
      // faded owner-colored fill so it reads as "not authored here".
      {{ selector: 'node[ntype="Assertion"][?external]', style: {{
          'background-opacity': 0.32 }} }},
      // A node whose target compiles to its own page: dashed border = clickable to
      // navigate there. (External evidence with no page stays solid, not dashed.)
      {{ selector: 'node[?navigable]', style: {{ 'border-style': 'dashed' }} }},
      // No per-claim verdict encoding: one judgment covers the Argument and
      // is stated in the header. Colouring claims here would imply the author
      // judged each one separately, which the record does not say.
      // Source = an evidence element (a figure panel, excerpt, or object). Kept
      // lighter / subordinate to claims: a small slate cut-rectangle, its intuitive
      // name (e.g. "Fig 1C") drawn beside it.
      {{ selector: 'node[ntype="Source"]', style: {{
          'shape': 'cut-rectangle', 'background-color': '#e2e8f0', 'background-opacity': 0.95,
          'border-opacity': 1, 'border-color': '#94a3b8', 'border-style': 'solid', 'border-width': 1.2,
          'color': '#475569', 'width': 30, 'height': 18, 'font-size': 8,
          'text-max-width': 120 }} }},
      // Content the author could NOT address, and asks the community to grant. It is
      // shown in BOTH modes and never folded: an Assumption is the joint a reader is
      // looking for, and hiding it to tidy the picture would defeat the whole exercise.
      {{ selector: 'node[ntype="Assumption"]', style: {{
          'shape': 'vee', 'background-color': '#d97706', 'background-opacity': 0.85,
          'border-opacity': 1, 'border-color': '#b45309', 'border-width': 1.5,
          'width': 24, 'height': 22, 'font-size': 8, 'color': '#7c2d12',
          'text-max-width': 130 }} }},
      // (Full-graph mode) the Ground gets its own encoding.
      {{ selector: 'node[ntype="Ground"]', style: {{
          'shape': 'ellipse', 'background-color': '#0d9488', 'width': 14, 'height': 14,
          'background-opacity': 0.8, 'font-size': 7, 'color': '#6b7280' }} }},
      // An Assertion in ANOTHER Argument, reached by a Ground address: grounding on a
      // peer's conclusion is testimony, and it should not look like a measurement.
      {{ selector: 'node[ntype="External"]', style: {{
          'shape': 'round-rectangle', 'background-color': '#e5e7eb', 'background-opacity': 0.9,
          'border-opacity': 1, 'border-color': '#9ca3af', 'border-style': 'dashed', 'border-width': 1.5,
          'color': '#4b5563', 'width': 40, 'height': 26, 'text-max-width': 140 }} }},
      // Addressed content the gate could not machine-verify (a `rest` or `download`
      // method): the exact point where verification becomes trust, marked as such.
      {{ selector: 'node[?unverifiable]', style: {{
          'border-opacity': 1, 'border-color': '#b45309', 'border-width': 2.5, 'border-style': 'dotted' }} }},
      // A claim a checker finding is on: an orange border, so the finding the legend counts
      // can be found on the graph, then read by clicking the claim.
      {{ selector: 'node[?flagged]', style: {{ 'border-opacity': 1, 'border-color': '#d97706' }} }},

      {{ selector: 'edge', style: {{
          'width': 1.4, 'curve-style': 'bezier', 'line-color': '#94a3b8',
          'target-arrow-color': '#94a3b8', 'target-arrow-shape': 'triangle', 'arrow-scale': 0.8,
          'font-size': 7, 'color': '#6b7280', 'text-rotation': 'autorotate' }} }},
      // (Full-graph mode) the Ground hop that the claim map folds away.
      {{ selector: 'edge[rel="addresses"]', style: {{
          'line-color': '#0d9488', 'target-arrow-color': '#0d9488', 'line-style': 'dashed' }} }},
      // `depends_on` is the claim-map BACKBONE: bold red, prominent.
      {{ selector: 'edge[rel="depends_on"]', style: {{
          'line-color': '#dc2626', 'target-arrow-color': '#dc2626', 'width': 2.6,
          'target-arrow-shape': 'triangle-tee', 'arrow-scale': 1.0 }} }},
      // `assumes`: the claim rests on something the author could not address.
      {{ selector: 'edge[rel="assumes"]', style: {{
          'line-color': '#d97706', 'target-arrow-color': '#d97706', 'width': 2,
          'line-style': 'dotted', 'target-arrow-shape': 'diamond', 'arrow-scale': 0.9 }} }},
      // a prose citation (markdown link) — reference, never evidence.
      // Deliberately NOT #64748b: that is evidential grounding, and the whole point of this
      // edge is that it is not evidence. Darker and cooler, so it reads as grey against the
      // coloured edges while still being plainly visible on white.
      {{ selector: 'edge[rel="cites"]', style: {{
          'line-color': '#475569', 'target-arrow-color': '#475569', 'line-style': 'dotted',
          'width': 1.6 }} }},
      // Per-mode de-emphasis: whichever edges are NOT the current mode's organizing
      // structure get dimmed so they don't fight the reading. Applied generically to
      // any edge tagged .nonflow-dim (the JS decides which rels get tagged per mode).
      // Hover/click still highlights a dimmed edge at full strength.
      // 0.14 on a dotted grey line was indistinguishable from the background. De-emphasis
      // has to leave the edge legible: a reader who cannot see a citation cannot tell a
      // claim that cites its neighbours from one that stands alone.
      {{ selector: 'edge.nonflow-dim', style: {{ 'opacity': 0.6, 'width': 1.3 }} }},
      // Grounding, split by the ONE thing the record says structurally about it: whether the
      // author claimed the material as a TEST (a `criterion` — it could have counted
      // against the claim and did not) or offered it as material they build on.
      {{ selector: 'edge[rel="grounded_by"][kind="test"]', style: {{
          'line-color': '#16a34a', 'target-arrow-color': '#16a34a', 'width': 2,
          'label': 'test', 'target-arrow-shape': 'triangle' }} }},
      {{ selector: 'edge[rel="grounded_by"][kind="evidential"]', style: {{
          'line-color': '#64748b', 'target-arrow-color': '#64748b', 'line-style': 'dashed',
          'target-arrow-shape': 'circle' }} }},
      // grounding on another Argument's Assertion: testimony, not measurement.
      {{ selector: 'edge[rel="grounded_by"][?testimony]', style: {{
          'line-color': '#7c3aed', 'target-arrow-color': '#7c3aed',
          'label': 'testimony', 'line-style': 'dashed' }} }},

      {{ selector: '.faded', style: {{ 'opacity': 0.15 }} }},
      {{ selector: '.hi', style: {{ 'border-width': 3, 'border-opacity': 1, 'border-color': '#111827' }} }},
      // a node a person placed by hand, so the reader can tell their arrangement from the
      // computed one
      {{ selector: 'node.moved', style: {{
          'border-width': 2, 'border-opacity': 1, 'border-color': '#0f766e', 'border-style': 'dashed' }} }},
      // a moved claim keeps its finding marker: the dashes say it was moved, the orange that a
      // finding is on it. Listed after node.moved, whose border colour would otherwise win.
      {{ selector: 'node.moved[?flagged]', style: {{ 'border-color': '#d97706' }} }},
      // a highlighted edge wins over the flow-mode dimming (listed last)
      {{ selector: 'edge.hi', style: {{ 'width': 3.2, 'opacity': 1 }} }}
    ],
    layout: layoutOpts()
  }});

  // ---- tooltips (hover) ----
  var tip = document.getElementById('tip');
  function showTip(evt, text) {{
    tip.textContent = text; tip.style.opacity = 1;
    var rp = evt.renderedPosition || evt.position;
    tip.style.left = (rp.x + 14) + 'px';
    tip.style.top  = (rp.y + 10) + 'px';
  }}
  function hideTip() {{ tip.style.opacity = 0; }}
  cy.on('mouseover', 'node,edge', function (e) {{ showTip(e, e.target.data('tooltip') || ''); }});
  cy.on('mousemove', 'node,edge', function (e) {{ if (tip.style.opacity == 1) showTip(e, tip.textContent); }});
  cy.on('mouseout', 'node,edge', hideTip);
  cy.on('drag pan zoom', hideTip);

  // ---- detail panel (click) ----
  var detail = document.getElementById('detail');
  function esc(s) {{ return String(s == null ? '' : s)
      .replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }}

  // authorship line + cross-artifact "Go to" button (shared by all detail renderers)
  function ownerLine(data) {{
    if (!data || !data.owner) return '';
    var col = data.owner_color || '#9ca3af';
    return '<div class="owner-line">produced by <span class="mbadge" style="background:'
      + col + '"></span><b>' + esc(data.owner) + '</b></div>';
  }}
  function navBtn(d) {{
    if (!d || !d.nav_file) return '';
    var art = String(d.nav_file).replace(/-v1\.html$/, '');
    return '<button class="navbtn" data-file="' + esc(d.nav_file) + '" data-frag="'
      + esc(d.nav_frag || '') + '">Go to ' + esc(art) + ' ↗</button>';
  }}

  // ---- Markdown-lite (CLICK PANEL ONLY) ----------------------------------
  // A minimal, dependency-free, XSS-safe renderer for authored prose fields
  // (evaluation / rationale / advisory_notes / purpose / claim_text / scope /
  // criterion). Supported subset ONLY: blank-line paragraphs, bullet lists
  // (- / *), numbered lists (1.), **bold**, *italic*, `inline code`.
  //
  // SAFETY: we ESCAPE HTML FIRST (esc()), then apply formatting to the escaped
  // text. No raw HTML from the data ever reaches innerHTML: a literal "<script>"
  // in the source becomes "&lt;script&gt;" before any markup runs, and inline
  // markup is added only via our own fixed tags. No links, images, or raw HTML.
  //
  // Plain prose (today's evaluations: one block, or \n / \n\n separated) renders
  // cleanly — blank lines become <p> breaks, a single block stays one <p>.
  // Scientific notation (p<0.05), arrows (→), %, gene names etc. pass through
  // untouched: esc() only rewrites & < >, and the inline rules key off * ` only.
  // Address -> page filename, for turning a prose citation into live navigation.
  // Supplied by the compiler; an address whose artifact has no page renders as
  // styled text rather than a dead link.
  var ADDR_PAGES = (DATA.meta && DATA.meta.addr_pages) || {{}};

  function mdInline(escaped) {{
    // `code` first so * and _ inside code are not treated as emphasis.
    escaped = escaped.replace(/`([^`]+)`/g, function (_, c) {{ return '<code>' + c + '</code>'; }});
    // ---- the ONE link form this renderer permits (profile 3.1) -----------------
    // A prose citation is an address inside a markdown link, which is what keeps a
    // record navigable rather than merely stored — so exactly [text](@address) and
    // [text](<@address with spaces>) are
    // rendered, and nothing else. The href is NOT taken from the document: the
    // address is looked up in a compiler-supplied table, so an arbitrary URL in
    // the source cannot become a live link, and javascript: can never appear.
    escaped = escaped.replace(
      /\[([^\]]+)\]\(\s*(?:&lt;(@[^&]+?)&gt;|(@[^)\s]+))\s*\)/g,
      function (_, text, bracketed, bare) {{
        var addr = bracketed || bare;
        var a = addr.replace(/^@/, '');
        var root = a.split(/[.#]/)[0];
        var page = ADDR_PAGES[root];
        if (!page) return '<span class="cite-dead" title="' + addr + '">' + text + '</span>';
        // The fragment must survive verbatim: artifact-page anchors are literally
        // `csv.row=X&col=Y`, so percent-encoding the = and & would miss the cell.
        var frag = a.indexOf('#') > -1 ? a.split('#')[1]
                 : (a.indexOf('.') > -1 ? a.slice(a.indexOf('.') + 1) : '');
        return '<a href="' + page + (frag ? '#' + frag.replace(/ /g, '%20') : '')
             + '" title="' + addr + '">' + text + '</a>';
      }});
    // **bold** (greedy-safe, non-empty, no spanning across the delimiters' content start/end)
    escaped = escaped.replace(/\*\*([^*]+?)\*\*/g, '<strong>$1</strong>');
    // *italic* — single asterisks not adjacent to another * (bold already consumed)
    escaped = escaped.replace(/\*([^*\n]+?)\*/g, '<em>$1</em>');
    return escaped;
  }}
  function mdlite(text) {{
    var src = String(text == null ? '' : text);
    // normalize CRLF, split into blocks on blank lines
    var blocks = src.replace(/\r\n?/g, '\n').split(/\n\s*\n/);
    var out = [];
    blocks.forEach(function (block) {{
      var lines = block.split('\n');
      // is this block a list? (every non-blank line starts with a marker)
      var nonblank = lines.filter(function (l) {{ return l.trim() !== ''; }});
      if (nonblank.length === 0) return;
      var allBullet = nonblank.every(function (l) {{ return /^\s*[-*]\s+/.test(l); }});
      var allNumber = nonblank.every(function (l) {{ return /^\s*\d+\.\s+/.test(l); }});
      if (allBullet || allNumber) {{
        var tag = allNumber ? 'ol' : 'ul';
        var items = nonblank.map(function (l) {{
          var item = l.replace(/^\s*(?:[-*]|\d+\.)\s+/, '');
          return '<li>' + mdInline(esc(item)) + '</li>';
        }});
        out.push('<' + tag + ' class="md">' + items.join('') + '</' + tag + '>');
      }} else {{
        // a plain paragraph: join wrapped lines with <br> to preserve single \n
        var html = nonblank.map(function (l) {{ return mdInline(esc(l)); }}).join('<br>');
        out.push('<p>' + html + '</p>');
      }}
    }});
    return out.join('') || '<p></p>';
  }}

  // Detail for a COLLAPSED claim node. A claim carries no judgment of its
  // own: the Argument's single verdict is in the page header, not here.
  function renderClaim(data) {{
    var full = data.full || {{}};
    var html = '<h2>Claim' + (data.external ? '<span class="ext-tag">external ↗</span>' : '') + '</h2>';
    var pillText = data.external ? (data.nav_frag || data.id) : data.id;
    html += '<span class="pill" style="background:' + (data.owner_color || '#2563eb') + '">' + esc(pillText) + '</span>';
    html += ownerLine(data);
    html += navBtn(data);
    // --- claim section (top) ---
    html += '<div class="section"><div class="sechd">Claim</div><dl>';
    ['claim','scope'].forEach(function (k) {{
      if (k in full && full[k] != null && full[k] !== '')
        html += '<dt>' + esc(k) + '</dt><dd>' + fmt(full[k]) + '</dd>';
    }});
    html += '</dl></div>';
    // --- Grounds (spec 2.2.4) -------------------------------------------------
    // Ordered test-first. The `criterion` is what makes a Ground a test rather than
    // material the author builds on, so it is shown before the rationale: it is the
    // strongest thing an author can assert here and the easiest to assert falsely.
    var grd = data.groundings || [];
    if (grd.length) {{
      var nTest = grd.filter(function (g) {{ return g.kind === 'test'; }}).length;
      html += '<div class="section"><div class="sechd">Grounded on ' + grd.length
            + ' &middot; ' + nTest + ' as a test</div><ul class="edgelist">';
      grd.forEach(function (g) {{
        html += '<li><b>' + esc(g.source) + '</b>'
              + ' <span class="etag ' + (g.kind === 'test' ? 'test">test' : 'evidential">evidential')
              + '</span>';
        if (g.testimony) html += ' <span class="etag testimony">testimony</span>';
        if (g.unverifiable) html += ' <span class="etag unverified">unverified</span>';
        if (g.criterion)
          html += '<br><span class="hint">would have counted against:</span> ' + fmt(g.criterion);
        if (g.rationale) html += '<br><span class="hint">rationale:</span> ' + fmt(g.rationale);
        if (g.address) html += '<br><code>' + esc(g.address) + '</code>';
        html += '</li>';
      }});
      html += '</ul></div>';
    }}
    // --- Assumptions ------------------------------------------------------------
    // Never folded, never abbreviated. This is the part of an argument that a reader
    // is entitled to refuse, and burying it is how arguments become unfalsifiable.
    var asm = data.assumptions || [];
    if (asm.length) {{
      html += '<div class="section"><div class="sechd">Rests on ' + asm.length
            + ' assumption' + (asm.length > 1 ? 's' : '') + '</div><ul class="edgelist">';
      asm.forEach(function (u) {{
        html += '<li style="border-left-color:#d97706">' + fmt(u.rationale || '(no rationale)') + '</li>';
      }});
      html += '</ul></div>';
    }}
    // --- alternatives -----------------------------------------------------------
    var alt = data.alternatives || [];
    if (alt.length) {{
      html += '<div class="section"><div class="sechd">Named alternative'
            + (alt.length > 1 ? 's' : '') + '</div><ul class="edgelist">';
      alt.forEach(function (a) {{
        html += '<li><span class="etag alt">alternative</span> ' + esc(a.claim || a.id) + '</li>';
      }});
      html += '</ul></div>';
    }}
    // --- what the validator saw -------------------------------------------------
    var fnd = data.findings || [];
    if (fnd.length) {{
      html += '<div class="section"><div class="sechd">Noted by the checker</div>';
      fnd.forEach(function (f) {{
        html += '<div class="finding' + (f.level === 'FAIL' ? ' fail' : '') + '"><b>'
              + esc(f.check) + '</b> — ' + esc(f.msg) + '</div>';
      }});
      html += '</div>';
    }}
    html += '</div>';
    detail.innerHTML = html;
  }}

  function claimLabelFor(id) {{
    var n = cy.getElementById(id);
    if (n && n.length) {{
      var f = n.data('full') || {{}};
      return f.claim ? (id + ' — ' + f.claim) : id;
    }}
    return id;
  }}

  // Detail for a GROUNDING edge — the folded Ground Object, shown whole.
  function renderGroundingEdge(data) {{
    var full = data.full || {{}};
    var srcName = (cy.getElementById(data.target).data('name')) || data.target;
    var isTest = (data.kind === 'test');
    var html = '<h2>Ground</h2>';
    html += '<span class="pill" style="background:' + (isTest ? '#16a34a' : '#64748b') + '">'
          + (isTest ? 'test' : 'evidential') + '</span>';
    if (data.testimony) html += ' <span class="etag testimony">testimony</span>';
    if (data.unverifiable) html += ' <span class="etag unverified">unverified</span>';
    html += '<div class="section"><dl>';
    html += '<dt>bears on</dt><dd>' + esc(claimLabelFor(data.source)) + '</dd>';
    html += '<dt>addresses</dt><dd><b>' + esc(srcName) + '</b>'
          + (full.address ? '<br><code>' + esc(full.address) + '</code>' : '') + '</dd>';
    if (full.criterion) {{
      html += '<dt>criterion — what would have counted against the claim</dt><dd>'
            + fmt(full.criterion) + '</dd>';
    }} else {{
      html += '<dt>no criterion</dt><dd class="hint">Offered as material the author builds '
            + 'on, not as a test the claim survived.</dd>';
    }}
    if (full.rationale) html += '<dt>rationale</dt><dd>' + fmt(full.rationale) + '</dd>';
    if (data.testimony) {{
      html += '<dt></dt><dd class="hint">Grounding on another Argument\'s Assertion takes that '
            + 'author\'s conclusion as evidential testimony.</dd>';
    }}
    if (data.unverifiable) {{
      html += '<dt></dt><dd class="hint">The gate could not machine-verify this reference — the '
            + 'addressing method reaches content held outside the record. This is exactly where '
            + 'verification becomes trust.</dd>';
    }}
    html += '</dl></div>';
    detail.innerHTML = html;
  }}

  function renderDetail(kind, data) {{
    if (kind === 'node' && data.ntype === 'Assertion') {{ renderClaim(data); return; }}
    if (kind === 'edge' && data.rel === 'grounded_by') {{ renderGroundingEdge(data); return; }}
    var full = data.full || {{}};
    var color = kind === 'edge' ? '#334155' : (NODE_COLORS[data.ntype] || '#334155');
    var heading = kind === 'edge' ? ('Edge: ' + esc(data.rel))
                 : (data.ntype === 'Source' ? 'Source (evidence)' : esc(data.ntype));
    var html = '<h2>' + heading + '</h2>';
    if (kind === 'node') {{
      var pillText = data.ntype === 'Source' ? (data.name || data.id) : data.id;
      html += '<span class="pill" style="background:' + color + '">' + esc(pillText) + '</span>';
      html += ownerLine(data);
      html += navBtn(data);
    }}
    html += '<dl>';
    var order = {{
      Assertion: ['claim','scope'],
      Source: ['name','address','artifact','property','method','reference','description'],
      Assumption: ['rationale'],
      Ground: ['address','criterion','rationale'],
      grounded_by: ['kind','criterion','rationale','target'],
      edge: ['rel','source','target','kind','criterion','rationale']
    }};
    var pref = kind === 'edge' ? (order[full.rel] || order.edge) : (order[data.ntype] || []);
    var seen = {{}};
    function emit(key) {{
      if (!(key in full) || seen[key]) return; seen[key] = 1;
      html += '<dt>' + esc(key) + '</dt><dd>' + fmt(full[key]) + '</dd>';
    }}
    pref.forEach(emit);
    Object.keys(full).forEach(function (k) {{ if (k !== 'full' && k !== 'label' && k !== 'tooltip') emit(k); }});
    html += '</dl>';
    detail.innerHTML = html;
  }}

  function fmt(v) {{
    if (Array.isArray(v)) {{
      if (v.length === 0) return '<span class="hint">(empty)</span>';
      return '<ul>' + v.map(function (x) {{ return '<li>' + fmt(x) + '</li>'; }}).join('') + '</ul>';
    }}
    if (v && typeof v === 'object') {{
      return '<code>' + esc(JSON.stringify(v)) + '</code>';
    }}
    // Prose strings in the CLICK PANEL get markdown-lite (escape-first, XSS-safe).
    // fmt() is used only here, never in tooltips, so authored structure becomes
    // legible without any raw-HTML passthrough.
    return mdlite(v);
  }}

  function highlight(ele) {{
    cy.elements().removeClass('hi faded');
    if (!ele) return;
    var nb = ele.isNode() ? ele.closedNeighborhood() : ele.connectedNodes().union(ele);
    cy.elements().not(nb).addClass('faded');
    ele.addClass('hi');
  }}

  // ---- figure mode: hide nodes so a subset can be exported -----------------
  var figHidden = [], lastTapped = null;
  function updateHideUI() {{
    var b = document.getElementById('btn-showall');
    if (!b) return;
    b.textContent = figHidden.length ? ('Show all (' + figHidden.length + ')') : 'Show all';
    b.disabled = !figHidden.length;
  }}
  function figHide(n) {{
    if (!n) return;
    n.style('display', 'none');
    figHidden.push(n);
    if (lastTapped && lastTapped.id() === n.id()) lastTapped = null;
    cy.elements().removeClass('hi faded');
    updateHideUI();
  }}
  function figShowAll() {{
    figHidden.forEach(function (n) {{
      try {{ if (!n.removed()) n.removeStyle('display'); }} catch (err) {{}}
    }});
    figHidden = []; updateHideUI();
  }}
  cy.on('tap', 'node', function (e) {{
    var oe = e.originalEvent || {{}};
    if (oe.altKey) {{ figHide(e.target); return; }}
    lastTapped = e.target; renderDetail('node', e.target.data()); highlight(e.target); }});
  cy.on('tap', 'edge', function (e) {{ renderDetail('edge', e.target.data()); highlight(e.target); }});
  cy.on('tap', function (e) {{ if (e.target === cy) {{ cy.elements().removeClass('hi faded'); }} }});

  document.getElementById('btn-fit').onclick = function () {{ cy.fit(undefined, 30); }};
  document.getElementById('btn-export').onclick = function () {{
    // A flat 2400px cap is about 100 dpi once the picture is blown up to poster
    // width, which is visibly soft — the node labels go first. Scale to a target
    // pixel width instead, computed from the graph's own extent so a small record
    // is not upscaled into a huge empty canvas and a large one still lands inside
    // the browser's canvas limit. Only visible elements count, so hiding a section
    // for a poster makes the rest bigger rather than leaving a gap.
    var bb = cy.elements(':visible').boundingBox();
    var scale = Math.max(1, Math.min(8, 8000 / Math.max(bb.w, 1)));
    var uri = cy.png({{ full: true, bg: '#ffffff', scale: scale }});
    var a = document.createElement('a');
    a.href = uri;
    a.download = (document.title || 'symposium').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '') + '.png';
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
  }};
  // Vector export. cytoscape-svg draws the CURRENT graph, so hiding a section and
  // dragging nodes are both reflected — the same contract the PNG button has. The
  // extension is optional: if it did not load, hide the button rather than leave
  // one that throws when pressed.
  (function () {{
    var btn = document.getElementById('btn-export-svg');
    if (!btn) {{ return; }}
    if (typeof cy.svg !== 'function') {{ btn.style.display = 'none'; return; }}
    btn.onclick = function () {{
      var svg = cy.svg({{ full: true, bg: '#ffffff', scale: 1 }});
      var blob = new Blob([svg], {{ type: 'image/svg+xml;charset=utf-8' }});
      var a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = (document.title || 'symposium').toLowerCase()
        .replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '') + '.svg';
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(a.href);
    }};
  }})();

  document.getElementById('btn-hide').onclick = function () {{ if (lastTapped) figHide(lastTapped); }};
  document.getElementById('btn-showall').onclick = figShowAll;
  updateHideUI();
  var btnClaim = document.getElementById('btn-claim');
  var btnFull = document.getElementById('btn-full');
  var btnForce = document.getElementById('btn-force');
  var fullKey = document.getElementById('fullkey');
  var claimKey = document.getElementById('claimkey');

  // Per-mode edge de-emphasis so the mode's organizing structure reads as primary:
  //  * Claim map -> the `requires`+`accepts` backbone is prominent; the subordinate
  //    grounding + provenance edges (grounds/derived_from/reference) dim.
  //  * Full graph / Force -> nothing dimmed.
  function applyDimming(mode) {{
    cy.edges().removeClass('nonflow-dim');
    if (mode === 'claim') {{
      cy.edges('[rel="cites"]').addClass('nonflow-dim');
    }}
  }}

  var _elementsMode = 'collapsed';   // which element set is currently loaded
  function ensureElements(mode) {{
    var wantFull = (mode === 'full');
    var haveFull = (_elementsMode === 'full');
    if (wantFull === haveFull) return;
    cy.elements().remove();
    cy.add(wantFull ? FULL : COLLAPSED);
    _elementsMode = wantFull ? 'full' : 'collapsed';
  }}

  // ---- manual node positions, per Argument and per mode ----
  //
  // An Assumption's rationale is a paragraph, so its node is large and often has to be moved
  // by hand; losing that on every refresh made the page tiresome to use. Unlike the community
  // overview there is no record directory to write beside — an Argument page is one artifact's
  // own page — and the arrangement is one reader's convenience rather than something the
  // community shares, so it lives in this browser's localStorage, keyed by artifact and mode.
  //
  // Per MODE because the claim map and the full graph are different element sets on different
  // coordinates; one saved position cannot serve both.
  //
  // Every access is wrapped: localStorage throws outright in some privacy modes, and a page
  // that cannot remember a node position must still draw its graph.
  // review_id is the artifact name — unique in the record, so two Arguments never share a key.
  var POSKEY = 'symposium:nodepos:' + (DATA.meta.review_id || document.title);
  function loadPos() {{
    try {{ return JSON.parse(localStorage.getItem(POSKEY) || '{{}}') || {{}}; }}
    catch (e) {{ return {{}}; }}
  }}
  function savePos(all) {{
    try {{ localStorage.setItem(POSKEY, JSON.stringify(all)); }} catch (e) {{}}
  }}
  var _savedPos = loadPos();
  function applySavedPos(mode) {{
    var m = _savedPos[mode] || {{}};
    cy.nodes().forEach(function (node) {{
      var p = m[node.id()];
      if (p && typeof p.x === 'number' && typeof p.y === 'number') {{
        node.position({{ x: p.x, y: p.y }});
        node.addClass('moved');
      }}
    }});
  }}
  function updatePosUI() {{
    var m = _savedPos[_layoutMode] || {{}}, k = Object.keys(m).length;
    var b = document.getElementById('btn-resetpos');
    if (b) {{
      b.disabled = !k;
      b.textContent = k ? ('Reset positions (' + k + ')') : 'Reset positions';
    }}
  }}
  cy.on('dragfree', 'node', function (e) {{
    var node = e.target, p = node.position();
    if (!_savedPos[_layoutMode]) _savedPos[_layoutMode] = {{}};
    _savedPos[_layoutMode][node.id()] = {{ x: Math.round(p.x * 10) / 10,
                                          y: Math.round(p.y * 10) / 10 }};
    node.addClass('moved');
    savePos(_savedPos);
    updatePosUI();
    buildLegend(_layoutMode);
  }});

  function runLayout(mode) {{
    _layoutMode = mode;
    figShowAll();                            // mode switch rebuilds elements; drop stale hides
    ensureElements(mode);
    cy.elements().removeClass('hi faded');   // clear any prior click-highlight
    btnClaim.classList.toggle('active', mode === 'claim');
    btnFull.classList.toggle('active', mode === 'full');
    btnForce.classList.toggle('active', mode === 'cose');
    claimKey.style.display = (mode === 'claim') ? '' : 'none';
    fullKey.style.display = (mode === 'full') ? '' : 'none';
    applyDimming(mode);
    buildLegend(mode);
    var lay = cy.layout(layoutOpts());
    lay.one('layoutstop', function () {{
      // Saved positions are applied AFTER the layout runs and BEFORE the fit, so the fit
      // frames what the reader will actually see rather than the computed arrangement.
      applySavedPos(mode);
      updatePosUI();
      buildLegend(mode);
      cy.fit(undefined, 30);
    }});
    lay.run();
  }}
  btnClaim.onclick = function () {{ runLayout('claim'); }};
  btnFull.onclick = function () {{ runLayout('full'); }};
  var btnResetPos = document.getElementById('btn-resetpos');
  if (btnResetPos) btnResetPos.onclick = function () {{
    delete _savedPos[_layoutMode];           // this view only; the other mode keeps its own
    savePos(_savedPos);
    cy.nodes().removeClass('moved');
    runLayout(_layoutMode);
  }};
  btnForce.onclick = function () {{ runLayout('cose'); }};

  // The FIRST layout is run by the cytoscape() constructor, not by runLayout, so nothing
  // above applies saved positions on a plain page load or refresh — which is the case that
  // matters, since that is when a reader expects their arrangement to still be there.
  // Apply them once now, and fit to what the reader will actually see.
  (function initSavedPos() {{
    if (!_savedPos[_layoutMode] || !Object.keys(_savedPos[_layoutMode]).length) {{
      updatePosUI();
      return;
    }}
    applySavedPos(_layoutMode);
    updatePosUI();
    cy.fit(undefined, 30);
  }})();

  // ---- legend (rebuilt per mode so it never describes a mode you're not in) ----
  var c = DATA.meta.counts;
  var legend = document.getElementById('legend');

  // Every row is read from the graph as drawn: its swatch from the style of an element it
  // describes, its count from how many there are. A row appears only for what is on the
  // graph, and anything no row describes is listed as such, so the legend can neither give a
  // colour the graph does not draw nor leave a mark unexplained. (It once showed claims in a
  // fixed blue, one Member's colour, while each claim was drawn in its author's.)
  var NODE_ROWS = [
    ['node[ntype="Assertion"][!external]', 'Assertion — a claim, in its author\'s colour'],
    ['node[ntype="Assertion"][?external]', 'Assertion from another artifact — faded, in its author\'s colour'],
    ['node[ntype="Ground"]', 'Ground — material offered as bearing on a claim'],
    ['node[ntype="Source"]', 'Addressed content — what a Ground points at'],
    ['node[ntype="Assumption"]', 'Assumption — granted, not addressed'],
    ['node[ntype="External"]', 'External — an assertion in another Argument']
  ];
  var EDGE_ROWS = [
    ['edge[rel="depends_on"]', 'depends_on — assertion dependency (backbone)'],
    ['edge[rel="grounded_by"][kind="test"][!testimony]', 'grounded_by, with a criterion — offered as a TEST'],
    ['edge[rel="grounded_by"][kind="evidential"][!testimony]', 'grounded_by, no criterion — material built on'],
    ['edge[rel="grounded_by"][?testimony]', 'grounded_by another Argument\'s assertion — testimony'],
    ['edge[rel="addresses"]', 'addresses — Ground &rarr; the content it names'],
    ['edge[rel="assumes"]', 'assumes — rests on something not addressable'],
    ['edge[rel="cites"]', 'cites — prose citation, never evidence (de-emphasised)']
  ];
  function onGraph(e) {{ var t = e.data('ntype'); return t !== 'Annotation' && t !== 'TimeTick'; }}
  function shapeSvg(shape, fill, op, stroke, sw, dash, sop) {{
    var pts = {{ 'vee': '-1,-1 0,-.333 1,-1 0,1', 'diamond': '0,-1 1,0 0,1 -1,0',
      'cut-rectangle': '-.62,-1 .62,-1 1,-.62 1,.62 .62,1 -.62,1 -1,.62 -1,-.62',
      'tag': '-1,-1 .25,-1 1,0 .25,1 -1,1' }};
    var paint = ' fill="' + fill + '" fill-opacity="' + op + '" stroke="' + stroke + '" stroke-opacity="'
      + (sop == null ? 1 : sop) + '" stroke-width="' + sw + '"' + (dash ? ' stroke-dasharray="' + dash + '"' : '')
      + ' vector-effect="non-scaling-stroke"';
    var body = pts[shape] ? '<polygon points="' + pts[shape] + '"' + paint + '/>'
      : shape === 'ellipse' ? '<ellipse cx="0" cy="0" rx="1" ry="1"' + paint + '/>'
      : '<rect x="-1" y="-1" width="2" height="2" rx="' + (shape === 'round-rectangle' ? 0.4 : 0) + '"' + paint + '/>';
    return '<svg class="sws" width="22" height="15" viewBox="-1.3 -1.3 2.6 2.6" preserveAspectRatio="none" aria-hidden="true">' + body + '</svg>';
  }}
  function nodeSwatch(n) {{
    var bs = n.style('border-style');
    return shapeSvg(n.style('shape'), n.style('background-color'), n.style('background-opacity'),
      n.style('border-color'), Math.max(1, Math.min(3, parseFloat(n.style('border-width')) || 1)),
      bs === 'dashed' ? '3 2' : bs === 'dotted' ? '1 1.5' : '', n.style('border-opacity'));
  }}
  function edgeSwatch(e) {{
    return '<span class="swl" style="border-top-color:' + e.style('line-color') + ';border-top-style:'
      + e.style('line-style') + ';border-top-width:' + Math.max(1.5, Math.min(3, parseFloat(e.style('width')) || 1.5))
      + 'px"></span>';
  }}
  // the element a row's swatch is read from: one showing no transient state and, where the
  // row has one, none of the states `avoid` names, so a row's swatch shows that row's mark alone
  function sample(els, avoid) {{
    var calm = els.filter(function (e) {{
      return !e.hasClass('hi') && !e.hasClass('faded') && !(avoid && avoid(e));
    }});
    return (calm.length ? calm : els).first();
  }}
  function isMoved(e) {{ return e.hasClass('moved'); }}
  function isFlagged(e) {{ return !!e.data('flagged'); }}
  function isMarked(e) {{ return isMoved(e) || isFlagged(e); }}
  function rows(defs, all, isNode) {{
    var html = '', seen = cy.collection();
    defs.forEach(function (d) {{
      var els = cy.$(d[0]).filter(onGraph);
      seen = seen.union(els);
      if (!els.length) return;
      var one = sample(els, isMarked);
      html += '<span class="lg">' + (isNode ? nodeSwatch(one) : edgeSwatch(one)) + d[1] + ' (' + els.length + ')</span>';
    }});
    var rest = all.difference(seen), kinds = {{}};
    rest.forEach(function (e) {{
      var k = isNode ? (e.data('ntype') || 'node') : (e.data('rel') || 'edge');
      (kinds[k] = kinds[k] || []).push(e);
    }});
    Object.keys(kinds).sort().forEach(function (k) {{
      var one = cy.collection(kinds[k]).first();
      html += '<span class="lg">' + (isNode ? nodeSwatch(one) : edgeSwatch(one)) + esc(k) + ' ('
        + kinds[k].length + ')</span>';
    }});
    return html;
  }}
  function markersLegend() {{
    var s = '', flagged = cy.nodes('[?flagged]'), onClaims = 0, moved = cy.nodes('.moved');
    var movedFlagged = moved.filter(isFlagged).length;
    // distinct findings, from the build: one that names two claims is on both, and summing
    // each claim's would count it twice
    flagged.forEach(function (n) {{ onClaims += (n.data('findings') || []).length; }});
    if (typeof c.findings_on_claims === 'number') onClaims = c.findings_on_claims;
    var marks = [
      [flagged, 'orange border — ' + onClaims + ' checker finding' + (onClaims === 1 ? '' : 's') + ' on '
        + flagged.length + ' claim' + (flagged.length === 1 ? '' : 's') + '; click a claim to read', isMoved],
      [cy.nodes('[?unverifiable]'), 'dotted border — not machine-verifiable: content outside the record', isMoved],
      [moved, 'teal dashed border' + (movedFlagged ? ', orange on a claim with a finding' : '')
        + ' — a node you moved; Reset positions puts it back', isFlagged]
    ];
    marks.forEach(function (m) {{
      var els = m[0].filter(onGraph);
      if (els.length) s += '<span class="lg">' + nodeSwatch(sample(els, m[2])) + m[1] + ' (' + els.length + ')</span>';
    }});
    // Said in words, with no swatch: no one border marks these. Addressed content with a page
    // keeps its type's solid border, so a "dashed border" row sat over solid nodes.
    var nav = cy.nodes('[?navigable]').filter(onGraph).length;
    if (nav) s += '<span class="lg">' + nav + (nav === 1 ? ' node has a page of its own' : ' nodes have a page of their own')
      + ' &mdash; click one for its Go to button</span>';
    var loose = (c.findings || 0) - onClaims;
    if (loose > 0) s += '<span class="lg">' + loose + ' checker finding' + (loose === 1 ? '' : 's')
      + ' elsewhere in the Argument: on a Ground, an Assumption or the Argument as a whole</span>';
    return s ? '<b>Markers</b>' + s : '';
  }}
  function graphLegend(mode) {{
    var nodes = cy.nodes().filter(onGraph), edges = cy.edges();
    var hint = (mode === 'full')
      ? 'Nothing is folded: a Ground sits directly on the assertion it bears on. Use <i>Claim map</i> to fold the Grounds back in.'
      : (c.folded_grounds || 0) + ' Ground(s) are folded into the claim and its edges. '
        + (c.shared_source_count || 0) + ' address(es) carry &ge;2 Grounds &mdash; agreement between them is not '
        + 'independent corroboration. Use <i>Full graph</i> to see the Grounds uncollapsed.';
    return '<b>Nodes (' + nodes.length + ')</b>' + rows(NODE_ROWS, nodes, true)
      + '<b>Edges (' + edges.length + ')</b>' + rows(EDGE_ROWS, edges, false)
      + markersLegend() + memberLegend()
      + '<div class="hint" style="margin-top:6px">' + hint + '</div>';
  }}
  function buildLegend(mode) {{ legend.innerHTML = graphLegend(mode); }}

  // The Members whose colour is on the graph: the author of each node drawn in its author's
  // colour. Only a node whose fill encodes authorship is counted. A Ground's fill is its
  // type's, and is the same teal as one Member's colour, so matching on colour alone would
  // count that Member's Grounds; addressed content is drawn grey.
  var OWNER_FILLED = 'node[ntype="Assertion"]';  // the nodes whose fill is data(owner_color)
  function rgb(hex) {{
    var m = /^#?([0-9a-f]{{2}})([0-9a-f]{{2}})([0-9a-f]{{2}})$/i.exec(hex || '');
    return m ? 'rgb(' + parseInt(m[1], 16) + ',' + parseInt(m[2], 16) + ',' + parseInt(m[3], 16) + ')' : '';
  }}
  function memberLegend() {{
    var mem = DATA.meta.members || {{}}, n = {{}};
    cy.nodes(OWNER_FILLED).filter(onGraph).forEach(function (x) {{
      var o = x.data('owner'), drawn = String(x.style('background-color')).replace(/\s+/g, '');
      if (o && x.data('owner_color') && drawn === rgb(x.data('owner_color'))) n[o] = (n[o] || 0) + 1;
    }});
    var keys = Object.keys(n).sort();
    if (!keys.length) return '';
    var s = '<b>Members (' + keys.length + ')</b>';
    keys.forEach(function (h) {{
      s += '<span class="lg"><span class="sw" style="border-radius:50%;background:' + (mem[h] || '#9ca3af')
        + '"></span>' + esc(h) + ' (' + n[h] + ')</span>';
    }});
    return s;
  }}
  buildLegend('claim');

  // ---- cross-artifact navigation ----
  // A "Go to" button (in the detail panel) deep-links to the target artifact's
  // page, carrying the object id as the URL #fragment. On arrival the target page
  // reads that fragment, maps it to the claim node it lives in (DATA.meta.frag_map),
  // and centers + highlights it.
  detail.addEventListener('click', function (e) {{
    var b = e.target.closest ? e.target.closest('.navbtn') : null;
    if (!b) return;
    var f = b.getAttribute('data-file');
    var fr = b.getAttribute('data-frag');
    if (f) window.location.href = f + (fr ? '#' + String(fr).replace(/ /g, '%20') : '');
  }});
  var fragMap = DATA.meta.frag_map || {{}};
  function deepLink() {{
    var h = (location.hash || '').replace(/^#/, '');
    try {{ h = decodeURIComponent(h); }} catch (_e) {{}}
    if (!h) return;
    var node = cy.getElementById(fragMap[h] || h);
    if (node && node.length) {{
      cy.animate({{ center: {{ eles: node }}, zoom: 1.1 }}, {{ duration: 350 }});
      renderDetail('node', node.data());
      highlight(node);
    }}
  }}
  window.addEventListener('hashchange', deepLink);
  window.addEventListener('load', function () {{ setTimeout(deepLink, 0); }});

  cy.ready(function () {{
    // Claim map is the default: dim the subordinate (non-requires) edges, frame graph.
    applyDimming('claim');
    cy.fit(undefined, 30);
    // re-fit once the container has its final size (avoids an off-frame first paint)
    requestAnimationFrame(function () {{ cy.resize(); cy.fit(undefined, 30); deepLink(); }});
  }});

  // ---- the verdict pane: Expand opens every section at full height ----
  //
  // The verdict is always shown whole; purpose and rationale start closed. Expand opens
  // them all and lifts the height limit on an opened section, so the pane stands at its
  // full height above the claim map, and Collapse returns it. The choice is one viewer's
  // reading preference, remembered across Arguments in localStorage; every access is
  // wrapped, because storage throws outright in some privacy modes.
  (function () {{
    var btn = document.getElementById('btn-intro');
    function refit() {{ requestAnimationFrame(function () {{ cy.resize(); }}); }}
    document.querySelectorAll('#intro details.vsec').forEach(function (d) {{
      d.addEventListener('toggle', refit);
    }});
    if (!btn) {{ return; }}
    var KEY = 'symposium:intro-expanded';
    function setExpanded(open, remember) {{
      document.body.classList.toggle('intro-expanded', open);
      document.querySelectorAll('#intro details.vsec').forEach(function (d) {{ d.open = open; }});
      btn.setAttribute('aria-expanded', open ? 'true' : 'false');
      btn.textContent = open ? 'Collapse' : 'Expand';
      if (remember) {{ try {{ localStorage.setItem(KEY, open ? '1' : '0'); }} catch (e) {{}} }}
      refit();
    }}
    var saved = null;
    try {{ saved = localStorage.getItem(KEY); }} catch (e) {{ saved = null; }}
    setExpanded(saved === '1', false);
    btn.addEventListener('click', function () {{
      setExpanded(!document.body.classList.contains('intro-expanded'), true);
    }});
  }})();

  // The verdict pane's height, set by dragging its lower edge or with the arrow keys on it.
  // Not remembered: verdicts differ in length, and a height kept from a short one would cut a
  // long one short, so every page opens with the whole verdict shown (F6). Expand, and a
  // double-click on the edge, put the pane back at its full height.
  (function () {{
    var pane = document.getElementById('intro'), bar = document.getElementById('introsplit');
    if (!pane || !bar) {{ return; }}
    var MIN = 40;
    function current() {{ return Math.round(pane.getBoundingClientRect().height); }}
    function setHeight(h) {{
      if (h === null || h >= pane.scrollHeight - 1) {{
        pane.style.maxHeight = '';
        pane.classList.remove('sized');
      }} else {{
        pane.style.maxHeight = Math.max(MIN, Math.round(h)) + 'px';
        pane.classList.add('sized');
      }}
      bar.setAttribute('aria-valuenow', String(current()));
      bar.setAttribute('aria-valuemax', String(pane.scrollHeight));
      requestAnimationFrame(function () {{ cy.resize(); }});
    }}
    bar.setAttribute('aria-valuemin', String(MIN));
    bar.setAttribute('aria-valuenow', String(current()));
    bar.setAttribute('aria-valuemax', String(pane.scrollHeight));
    var startY = 0, startH = 0;
    bar.addEventListener('pointerdown', function (e) {{
      startY = e.clientY;
      startH = current();
      bar.classList.add('dragging');
      if (bar.setPointerCapture) bar.setPointerCapture(e.pointerId);
      e.preventDefault();
    }});
    bar.addEventListener('pointermove', function (e) {{
      if (bar.classList.contains('dragging')) setHeight(startH + (e.clientY - startY));
    }});
    function stop() {{ bar.classList.remove('dragging'); }}
    bar.addEventListener('pointerup', stop);
    bar.addEventListener('pointercancel', stop);
    bar.addEventListener('dblclick', function () {{ setHeight(null); }});
    bar.addEventListener('keydown', function (e) {{
      var step = e.shiftKey ? 120 : 30;
      if (e.key === 'ArrowUp') setHeight(current() - step);
      else if (e.key === 'ArrowDown') setHeight(current() + step);
      else if (e.key === 'Home') setHeight(MIN);
      else if (e.key === 'End') setHeight(null);
      else return;
      e.preventDefault();
    }});
    var expand = document.getElementById('btn-intro');
    if (expand) expand.addEventListener('click', function () {{
      if (document.body.classList.contains('intro-expanded')) setHeight(null);
    }});
  }})();
  window.__cy = cy; // expose for headless/console verification
}})();
</script>
<script>
/* Live reload while the record is growing. serve.py answers /__build with the current
   build number; a static host does not, and the fetch simply fails and stops. Nothing
   about the page depends on this — the compiled HTML is complete on its own. */
(function () {{
  var seen = null;
  function poll() {{
    fetch('__build', {{cache: 'no-store'}}).then(function (r) {{ return r.json(); }})
      .then(function (b) {{
        if (seen !== null && b.build !== seen) {{ location.reload(); return; }}
        seen = b.build; setTimeout(poll, 3000);
      }}).catch(function () {{ /* not served by serve.py; stop polling */ }});
  }}
  setTimeout(poll, 3000);
}})();
</script>
</body>
</html>
"""


#: The Cytoscape style list the reference graph and the Goals page share: nodes coloured by
#: Member and shaped by type, edges coloured by relation and bowed by the columns they span.
CY_STYLE = r"""      { selector:'node', style: {
        'label':'data(label)', 'font-size':10, 'color':'#111827', 'text-wrap':'wrap', 'text-max-width':120,
        'text-valign':'bottom', 'text-margin-y':3, 'width':30, 'height':24,
        'background-color':'data(owner_color)', 'shape':'data(shape)',
        'border-width':1.5, 'border-color':'rgba(0,0,0,0.28)' } },
      { selector:'node[ntype="Argument"]', style: { 'width':46, 'height':30, 'font-weight':600, 'font-size':11 } },
      { selector:'node[ntype="Review"]', style: { 'width':46, 'height':30, 'font-weight':600, 'font-size':11 } },
      { selector:'node[ntype="Report"]', style: { 'width':40, 'height':28 } },
      // time-ruler tick: text only, no marker, sits on the baseline under its column
      { selector:'node[ntype="TimeTick"]', style: {
        'background-opacity':0, 'border-width':0, 'shape':'round-rectangle',
        'text-valign':'center', 'text-margin-y':0, 'font-size':11, 'font-weight':700,
        'color':'#94a3b8', 'width':1, 'height':1, 'text-max-width':120,
        'events':'no', 'z-index':0 } },
      { selector:'edge', style: {
        'width':'mapData(count, 1, 12, 1.4, 5)', 'curve-style':'unbundled-bezier',
        'control-point-distances':'data(cpd)', 'control-point-weights':0.5,
        'line-color':'data(_col)',
        'target-arrow-color':'data(_col)', 'target-arrow-shape':'triangle', 'arrow-scale':0.85,
        'font-size':7, 'color':'#6b7280', 'text-rotation':'autorotate', 'label':'data(label)',
        'text-background-color':'#f6f7f9', 'text-background-opacity':0.85, 'text-background-padding':1 } },
      { selector:'.faded', style: { 'opacity':0.12 } },
      { selector:'.hi', style: { 'border-width':3, 'border-color':'#111827' } },
      { selector:'.hidden', style: { 'display':'none' } },
      // A pinned node was put where it is by a person; say so, quietly, so a reader can tell
      // the arrangement they chose from the one the layout computed.
      { selector:'node.pinned', style: {
        'border-width':2, 'border-color':'#0f766e', 'border-style':'dashed' } },
      // A presenter caption. Deliberately unlike an artifact — no fill, no member colour, a
      // dashed grey outline — so nobody reading the picture mistakes a caption for something
      // the community published.
      { selector:'node[ntype="Annotation"]', style: {
        'background-opacity':0.9, 'background-color':'#f8fafc',
        'border-width':1.5, 'border-color':'#94a3b8', 'border-style':'dashed',
        'shape':'round-rectangle', 'color':'#475569', 'font-size':13, 'font-style':'italic',
        'text-valign':'center', 'text-halign':'center', 'text-wrap':'wrap',
        'text-max-width':190, 'width':210, 'height':'label', 'padding':'10px',
        'z-index':1 } },
      // Long edges are the ones that were unreadable: a `cites` edge spanning four columns
      // passes near unrelated nodes however the layer ordering is chosen. Bowing it by an
      // amount proportional to its span separates it from both the straight short edges and
      // from its own neighbours, so two long edges running between the same columns lie
      // apart.
      { selector:'edge[span > 1]', style: {
        'control-point-distances':'data(cpd)', 'control-point-weights':0.5,
        'line-style':'solid', 'opacity':0.75 } },
      { selector:'edge[span > 3]', style: { 'opacity':0.6 } }"""

#: The detail panel the reference graph and the Goals page share: what a clicked node or edge is,
#: and the button that opens an artifact's own page. It works on the page's `detail` element.
DETAIL_JS = r"""  function esc(s) { return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }
  function renderNode(d){
    var f=d.full||{};
    var html='<h2>'+esc(f.name||d.id)+'</h2>';
    html+='<span class="pill" style="background:'+(d.owner_color||'#334155')+'">'+esc(f.type||d.ntype)+'</span>';
    html+='<div class="hint" style="margin:2px 0 6px">produced by <span class="mbadge" style="background:'+(d.owner_color||'#9ca3af')+'"></span><b>'+esc(d.member)+'</b></div>';
    if(d.nav_file){ var lbl=(d.page_kind==='evidence')?'Open evidence ↗':'Open claim map ↗';
      html+='<button class="navbtn" data-file="'+esc(d.nav_file)+'">'+esc(lbl)+'</button>'; }
    html+='<dl>';
    if(f.title) html+='<dt>title</dt><dd>'+esc(f.title)+'</dd>';
    html+='<dt>address</dt><dd><code>@'+esc(d.id)+'</code></dd>';
    if(f.created) html+='<dt>created</dt><dd>'+esc(f.created)+'</dd>';
    html+='<dt>objects</dt><dd>'+esc(f.object_count)+'</dd>';
    if(f.import_method) html+='<dt>import method</dt><dd>'+esc(f.import_method)+'</dd>';
    if(f.modeling_choices) html+='<dt>modeling choices</dt><dd>'+esc(f.modeling_choices)+'</dd>';
    if(f.procedure) html+='<dt>procedure</dt><dd>'+esc(f.procedure)+'</dd>';
    if(f.groundable===false) html+='<dt></dt><dd class="hint">Non-groundable by type (spec 2.1): citable in prose, never usable as evidence.</dd>';
    if(d.page_kind==='evidence') html+='<dt></dt><dd class="hint">The content itself — the data table, preserved passage, or model commitments where a claim\'s support finally resolves.</dd>';
    html+='</dl>';
    detail.innerHTML=html;
  }
  function renderEdge(d){
    detail.innerHTML='<h2>'+esc(d.rel)+'</h2><dl><dt>from</dt><dd>'+esc(d.source)+'</dd>'
      +'<dt>to</dt><dd>'+esc(d.target)+'</dd><dt>edges of this kind</dt><dd>'+esc(d.count)+'</dd></dl>'
      +'<p class="hint">Every relationship is internal to one artifact, so this edge is not a relationship — it is derived from an <b>address</b> held in a property value.</p>';
  }
  detail.addEventListener('click',function(e){ var b=e.target.closest?e.target.closest('.navbtn'):null;
    if(b){ var f=b.getAttribute('data-file'); if(f) window.location.href=f; } });"""

#: Live reload, on every page that shows the record as it grows (serve.py's /__build).
LIVE_RELOAD_JS = r"""/* Live reload while the record is growing. serve.py answers /__build with the current
   build number; a static host does not, and the fetch simply fails and stops. Nothing
   about the page depends on this — the compiled HTML is complete on its own. */
(function () {
  var seen = null;
  function poll() {
    fetch('__build', {cache: 'no-store'}).then(function (r) { return r.json(); })
      .then(function (b) {
        if (seen !== null && b.build !== seen) { location.reload(); return; }
        seen = b.build; setTimeout(poll, 3000);
      }).catch(function () { /* not served by serve.py; stop polling */ });
  }
  setTimeout(poll, 3000);
})();"""


OVERVIEW_TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Symposium community — {corpus_title}</title>
<style>
  :root {{ --bg:#f6f7f9; --panel:#fff; --ink:#1a1f2b; --muted:#6b7280; --line:#d9dee6; --accent:#2563eb; }}
  * {{ box-sizing:border-box; }}
  html,body {{ margin:0; height:100%; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; color:var(--ink); background:var(--bg); }}
  /* Header and graph stack in one column, the graph taking whatever height the header
     leaves. A fixed allowance for the header put the graph's bottom edge, and anything
     anchored there, below the window whenever the caption wrapped. */
  body {{ display:flex; flex-direction:column; }}
  header {{ flex:none; padding:10px 16px; background:var(--panel); border-bottom:1px solid var(--line); }}
  header h1 {{ font-size:15px; margin:0 0 2px; font-weight:650; }}
  header .sub {{ font-size:12px; color:var(--muted); }}
  .uplink {{ color:var(--accent); text-decoration:none; font-weight:600; }}
  .uplink:hover {{ text-decoration:underline; }}
  #app {{ display:flex; flex:1 1 0; min-height:360px; }}
  #graphwrap {{ position:relative; flex:1 1 66%; min-width:0; }}
  /* White behind the graph: a grey citation edge on the page grey is invisible. */
  #cy {{ position:absolute; inset:0; background:#ffffff; }}
  #side {{ flex:0 0 34%; max-width:440px; border-left:1px solid var(--line); background:var(--panel); display:flex; flex-direction:column; }}
  #legend {{ padding:10px 14px; border-bottom:1px solid var(--line); font-size:11px; }}
  #legend b {{ display:block; font-size:11px; text-transform:uppercase; letter-spacing:.04em; color:var(--muted); margin:8px 0 4px; }}
  .lg {{ display:inline-flex; align-items:center; gap:5px; margin:0 10px 5px 0; cursor:default; }}
  .lg.filter {{ cursor:pointer; user-select:none; padding:2px 6px; border-radius:6px; }}
  .lg.filter.off {{ opacity:.35; text-decoration:line-through; }}
  .lg.filter:hover {{ background:#eef1f5; }}
  .lg.filter:focus-visible {{ outline:2px solid var(--accent); outline-offset:1px; }}
  /* the artifact types: one row each, the node's shape beside what the type is */
  .lg.trow {{ display:flex; align-items:flex-start; gap:8px; width:100%; margin:0 0 2px; padding:4px 6px; }}
  .lg.trow .shpbox {{ flex:none; width:29px; display:flex; justify-content:center; margin-top:1px; }}
  .lg.trow .tbody {{ display:block; min-width:0; }}
  .lg.trow .tname {{ display:block; font-size:12px; color:var(--ink); }}
  .lg.trow .tmean {{ display:block; color:var(--muted); line-height:1.35; margin-top:1px; }}
  .lg.trow .tev {{ display:inline-block; font-size:10px; padding:0 5px; border-radius:7px; margin-left:3px;
                   border:1px solid #86efac; color:#166534; background:#f0fdf4; vertical-align:1px; }}
  .lg.trow .tev.no {{ border-color:#d1d5db; color:#4b5563; background:#f3f4f6; }}
  /* Says how many links the current filter leaves out, with the one click that restores
     them: hiding `cites` can hide the only link between two artifacts. */
  .ctxnote {{ position:absolute; left:8px; bottom:8px; z-index:10; display:none; align-items:center; gap:8px;
             max-width:calc(100% - 16px); font-size:12px; color:var(--ink); background:#fffbeb;
             border:1px solid #fcd34d; border-radius:6px; padding:5px 9px; }}
  .ctxnote.on {{ display:flex; }}
  .ctxnote button {{ flex:none; white-space:nowrap; font-size:12px; padding:3px 9px; border:1px solid var(--line); background:#fff; border-radius:6px; cursor:pointer; }}
  .ctxnote button:hover {{ background:#eef1f5; }}
  .sw {{ width:12px; height:12px; border-radius:3px; display:inline-block; border:1px solid rgba(0,0,0,.15); }}
  .swl {{ width:20px; height:0; border-top-width:3px; border-top-style:solid; display:inline-block; }}
  #detail {{ flex:1; overflow:auto; padding:12px 14px; font-size:13px; }}
  #detail .placeholder {{ color:var(--muted); font-style:italic; }}
  #detail h2 {{ font-size:14px; margin:0 0 4px; }}
  #detail .pill {{ display:inline-block; font-size:11px; padding:1px 8px; border-radius:10px; color:#fff; margin-bottom:6px; }}
  #detail dt {{ font-weight:650; font-size:11px; text-transform:uppercase; letter-spacing:.03em; color:var(--muted); margin-top:10px; }}
  #detail dd {{ margin:2px 0 0; word-break:break-word; line-height:1.4; }}
  .mbadge {{ display:inline-block; width:9px; height:9px; border-radius:50%; margin-right:4px; vertical-align:middle; border:1px solid rgba(0,0,0,.15); }}
  .navbtn {{ display:inline-flex; align-items:center; gap:5px; margin:8px 0 2px; padding:6px 12px; font-size:12px; font-weight:600;
            border:1px solid var(--accent); color:#fff; background:var(--accent); border-radius:6px; cursor:pointer; }}
  .navbtn:hover {{ filter:brightness(1.08); }}
  .hint {{ font-size:11px; color:var(--muted); }}
  .tip {{ position:absolute; pointer-events:none; background:#111827; color:#f9fafb; font-size:12px; padding:6px 9px; border-radius:6px;
         max-width:320px; line-height:1.35; z-index:20; box-shadow:0 4px 14px rgba(0,0,0,.25); opacity:0; transition:opacity .08s; }}
  .toolbar {{ position:absolute; top:8px; left:8px; z-index:10; display:flex; gap:6px; }}
  .toolbar button {{ font-size:12px; padding:4px 9px; border:1px solid var(--line); background:#fff; border-radius:6px; cursor:pointer; }}
  .toolbar button:hover {{ background:#eef1f5; }}
</style>
</head>
<body>
<header>
  <h1>Symposium community &middot; {corpus_title}</h1>
  <div class="sub">{uplink}{exlink}Every artifact is a node (coloured by Member, shaped by type); every edge is a cross-artifact reference, derived from an <b>address</b> held in a property &mdash; a Ground's address, a provenance field, or a citation in prose. Columns run left&rarr;right by <b>citation depth</b>: each artifact stands right of everything it cites or rests on, so edges point <i>left</i>, to what already existed. Prose citations (<code>cites</code>) are context, not evidence, and start hidden, as do Messages, which link to what they discuss only in prose. Click an artifact for detail; open an <b>Argument</b> for its claim map, or any other artifact for the content a claim rests on.</div>
</header>
<div id="app">
  <div id="graphwrap">
    <div id="ctxnote" class="ctxnote" role="status" aria-live="polite"></div>
    <div class="toolbar"><button id="btn-fit">Fit</button><button id="btn-export">Export PNG</button><button id="btn-export-svg" title="Vector, for print. Exports exactly what is on screen now, with hidden nodes left out.">Export SVG</button><button id="btn-hide">Hide node</button><button id="btn-showall">Show all</button><button id="btn-note" title="Place a caption on the graph. Captions are presenter annotations, not part of the record.">Add note</button><button id="btn-savepos" title="Download the current arrangement and captions as .browser_layout.json; drop it beside the record and it survives every rebuild">Save layout</button><button id="btn-resetpos" title="Return every node to its computed position">Reset layout</button><span id="postate" style="font-size:11px;color:var(--muted);align-self:center;user-select:none">alt-click a node to hide it &middot; drag to rearrange</span></div>
    <div id="cy"></div>
    <div id="tip" class="tip"></div>
  </div>
  <div id="side">
    <div id="legend"></div>
    <div id="detail"><p class="placeholder">Click an artifact node to see its type, Member, and title. Arguments open a claim map; every other artifact opens the content itself &mdash; the data table, the preserved passage, the model's commitments.</p></div>
  </div>
</div>
<script src="{cyto_src}"></script>
<script src="vendor/cytoscape-svg.js"></script>
<script id="graph-data" type="application/json">{graph_json}</script>
<script>
(function () {{
  var DATA = JSON.parse(document.getElementById('graph-data').textContent);
  // Cross-artifact reference kinds. A relationship is always INTERNAL to an
  // artifact, so every edge here is derived from an ADDRESS held in a property value:
  // a Ground's `address`, a provenance field, or a markdown link in prose.
  var REL_COLORS = {{
    grounded_by:'#16a34a', testimony:'#7c3aed', cites:'#475569',
    produced_by:'#0d9488', outputs:'#0d9488', inputs:'#0284c7', used_models:'#6366f1',
    extracted_from:'#db2777', supersedes:'#b45309', recipients:'#94a3b8'
  }};

  var cy = cytoscape({{
    container: document.getElementById('cy'),
    elements: DATA.elements,
    wheelSensitivity: 0.2,
    style: [
{cy_style}
    ],
    layout: {{ name:'preset', padding:50, fit:true, positions:function(n){{ return n.data('_pos'); }} }}
  }});

  var tip = document.getElementById('tip');
  function showTip(evt,t){{ tip.textContent=t; tip.style.opacity=1; var r=evt.renderedPosition||evt.position;
    tip.style.left=(r.x+14)+'px'; tip.style.top=(r.y+10)+'px'; }}
  cy.on('mouseover','node,edge',function(e){{ showTip(e, e.target.data('tooltip')||''); }});
  cy.on('mousemove','node,edge',function(e){{ if(tip.style.opacity==1) showTip(e, tip.textContent); }});
  cy.on('mouseout','node,edge',function(){{ tip.style.opacity=0; }});
  cy.on('drag pan zoom',function(){{ tip.style.opacity=0; }});

  var detail = document.getElementById('detail');
  function highlight(ele){{ cy.elements().removeClass('hi faded');
    if(!ele) return; var nb=ele.closedNeighborhood(); cy.elements().not(nb).addClass('faded'); ele.addClass('hi'); }}
{detail_js}
  // ---- figure mode: hide nodes so a subset can be exported -----------------
  // Inline `display` (not the `hidden` class) so this never fights the member filter.
  var figHidden=[], lastTapped=null;
  function updateHideUI(){{
    var b=document.getElementById('btn-showall');
    if(!b) return;
    b.textContent = figHidden.length ? ('Show all ('+figHidden.length+')') : 'Show all';
    b.disabled = !figHidden.length;
  }}
  function figHide(n){{
    if(!n) return;
    n.style('display','none');
    figHidden.push(n);
    if(lastTapped && lastTapped.id()===n.id()) lastTapped=null;
    cy.elements().removeClass('hi faded');
    updateHideUI();
  }}
  cy.on('tap','node',function(e){{
    var nt=e.target.data('ntype');
    if(nt==='TimeTick') return;
    var oe=e.originalEvent||{{}};
    if(oe.altKey){{ figHide(e.target); return; }}
    // A caption is not an artifact: it opens no detail panel and highlights nothing.
    // Double-click edits it, handled separately.
    if(nt==='Annotation') return;
    lastTapped=e.target; renderNode(e.target.data()); highlight(e.target); }});
  cy.on('tap','edge',function(e){{ renderEdge(e.target.data()); highlight(e.target); }});
  cy.on('tap',function(e){{ if(e.target===cy) cy.elements().removeClass('hi faded'); }});
  cy.on('dbltap','node',function(e){{
    if(e.target.data('ntype')==='Annotation') return;   // captions are edited, not navigated
    var f=e.target.data('nav_file'); if(f) window.location.href=f; }});
  document.getElementById('btn-fit').onclick=function(){{ cy.fit(undefined,40); }};
  document.getElementById('btn-export').onclick=function(){{
    // A flat 2400px cap is about 100 dpi once the picture is blown up to poster
    // width, which is visibly soft — the node labels go first. Scale to a target
    // pixel width instead, computed from the graph's own extent so a small record
    // is not upscaled into a huge empty canvas and a large one still lands inside
    // the browser's canvas limit. Only visible elements count, so hiding a section
    // for a poster makes the rest bigger rather than leaving a gap.
    var bb = cy.elements(':visible').boundingBox();
    var scale = Math.max(1, Math.min(8, 8000 / Math.max(bb.w, 1)));
    var uri = cy.png({{ full: true, bg: '#ffffff', scale: scale }});
    var a = document.createElement('a');
    a.href = uri;
    a.download = (document.title || 'symposium').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '') + '.png';
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
  }};
  // Vector export. cytoscape-svg draws the CURRENT graph, so hiding a section and
  // dragging nodes are both reflected — the same contract the PNG button has. The
  // extension is optional: if it did not load, hide the button rather than leave
  // one that throws when pressed.
  (function () {{
    var btn = document.getElementById('btn-export-svg');
    if (!btn) {{ return; }}
    if (typeof cy.svg !== 'function') {{ btn.style.display = 'none'; return; }}
    btn.onclick = function () {{
      var svg = cy.svg({{ full: true, bg: '#ffffff', scale: 1 }});
      var blob = new Blob([svg], {{ type: 'image/svg+xml;charset=utf-8' }});
      var a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = (document.title || 'symposium').toLowerCase()
        .replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '') + '.svg';
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(a.href);
    }};
  }})();

  document.getElementById('btn-hide').onclick=function(){{ if(lastTapped) figHide(lastTapped); }};
  document.getElementById('btn-showall').onclick=function(){{
    figHidden.forEach(function(n){{ n.removeStyle('display'); }});
    figHidden=[]; updateHideUI(); }};
  updateHideUI();

  // ---- manual arrangement, saved beside the record ----
  //
  // A dragged node keeps its place across builds. The arrangement is a reading aid, not part of the record, so
  // it is written to a sidecar file the build reads back rather than into any artifact.
  //
  // The page cannot write to the filesystem, so "Save layout" hands over a download; the
  // reader drops it next to the record once and every later rebuild honours it. Only nodes
  // actually moved are written, so the computed layout continues to place everything else
  // and a pin file stays small and reviewable.
  var moved = {{}};
  DATA.elements.nodes.forEach(function(n){{
    if(n.data._pinned) moved[n.data.id] = {{x:n.data._pos.x, y:n.data._pos.y}};
  }});
  function markPinned(n){{ n.addClass('pinned'); }}
  cy.nodes().forEach(function(n){{ if(moved[n.id()]) markPinned(n); }});
  function posState(){{
    var k=Object.keys(moved).length;
    var el=document.getElementById('postate');
    if(el) el.textContent = k
      ? (k+' node'+(k===1?'':'s')+' pinned \u00b7 Save layout to keep them')
      : 'alt-click a node to hide it \u00b7 drag to rearrange';
    var rb=document.getElementById('btn-resetpos'); if(rb) rb.disabled = !k;
  }}
  cy.on('dragfree','node',function(e){{
    var n=e.target, p=n.position();
    moved[n.id()] = {{x:Math.round(p.x*10)/10, y:Math.round(p.y*10)/10}};
    markPinned(n); posState();
  }});
  // ---- presenter captions ----
  //
  // A caption is a label on the picture, not a statement in the record: "more analytic work
  // not shown" standing where a section has been hidden. It is drawn as a node so it pans,
  // zooms and exports with the graph, and it is saved into the same sidecar as the manual
  // positions. Nothing can cite one and the gate never sees it.
  var notes = [];
  cy.nodes('[ntype="Annotation"]').forEach(function(n){{
    var p=n.position(); notes.push({{text:n.data('label'), x:p.x, y:p.y, id:n.id()}});
  }});
  function noteAt(text, x, y){{
    var id='__annotation_'+Date.now()+'_'+Math.floor(Math.random()*1000);
    cy.add({{group:'nodes', data:{{
      id:id, ntype:'Annotation', label:text, member:'', owner_color:'#64748b',
      shape:'round-rectangle', tooltip:'presenter annotation — not part of the record',
      _pos:{{x:x,y:y}}, _pinned:true }}, position:{{x:x,y:y}} }});
    notes.push({{text:text, x:x, y:y, id:id}});
  }}
  document.getElementById('btn-note').onclick=function(){{
    var t=window.prompt('Caption text (leave empty to cancel):','more analytic work not shown');
    if(!t || !t.trim()) return;
    var e=cy.extent();                       // drop it in the middle of what is on screen
    noteAt(t.trim(), (e.x1+e.x2)/2, (e.y1+e.y2)/2);
  }};
  // double-click a caption to edit it; empty text deletes it
  cy.on('dbltap','node[ntype="Annotation"]',function(ev){{
    var n=ev.target;
    var t=window.prompt('Caption text (leave empty to delete):', n.data('label'));
    if(t===null) return;
    if(!t.trim()){{ notes=notes.filter(function(x){{return x.id!==n.id();}}); n.remove(); return; }}
    n.data('label',t.trim());
    notes.forEach(function(x){{ if(x.id===n.id()) x.text=t.trim(); }});
  }});
  function collectNotes(){{
    var out=[];
    notes.forEach(function(x){{
      var n=cy.getElementById(x.id);
      if(n && n.length){{ var p=n.position();
        out.push({{text:x.text, x:Math.round(p.x*10)/10, y:Math.round(p.y*10)/10}}); }}
    }});
    return out;
  }}

  document.getElementById('btn-savepos').onclick=function(){{
    var out={{
      note:'Manual node positions and presenter captions for the Symposium community browser. Drop this file in the record directory as .browser_layout.json; browse.py reads it and pins these nodes and draws these captions. Delete it to return to the computed layout. It is not an artifact and the gate never sees it.',
      generated:new Date().toISOString(),
      positions:moved,
      annotations:collectNotes()
    }};
    var blob=new Blob([JSON.stringify(out,null,2)],{{type:'application/json'}});
    var a=document.createElement('a');
    a.href=URL.createObjectURL(blob);
    a.download='.browser_layout.json';
    document.body.appendChild(a); a.click(); document.body.removeChild(a);
    setTimeout(function(){{ URL.revokeObjectURL(a.href); }},1000);
  }};
  document.getElementById('btn-resetpos').onclick=function(){{
    cy.nodes().forEach(function(n){{
      var d=n.data('_pos'); if(d) n.position({{x:d.x,y:d.y}});
      n.removeClass('pinned');
    }});
    moved={{}}; posState(); cy.fit(undefined,50);
  }};
  posState();

  // ---- legend: Member, artifact-type and edge-kind filters ----
  //
  // Each legend entry is a toggle. A node is hidden when its Member or its type is, and an
  // edge when its kind is or when either end is hidden. `cites` (a citation in prose) starts
  // hidden: it is context, not evidence, and at a few dozen artifacts it is most of the
  // edges, burying the evidential structure the overview is for. Messages start hidden too:
  // a Message links to what it discusses only in prose, so with `cites` hidden it would be a
  // node connected to nothing. The defaults come from the build (meta.default_hidden_rels,
  // meta.default_hidden_types), so the page and the tests read one value, and the notice
  // under the graph says what they hide and restores it in one click.
  //
  // A viewer's choices are a reading preference, not part of the record, so they live in
  // this browser's localStorage. Every access is wrapped: storage throws outright in some
  // privacy modes, and the page must then still work, from the defaults.
  var mem=DATA.meta.members||{{}}, c=DATA.meta.counts;
  var FILTER_KEY='symposium:overview-filters:'+(document.title||'');
  var hidden={{mem:{{}}, type:{{}}, rel:{{}}}};
  (DATA.meta.default_hidden_rels||[]).forEach(function(r){{ hidden.rel[r]=true; }});
  (DATA.meta.default_hidden_types||[]).forEach(function(t){{ hidden.type[t]=true; }});
  function loadFilters(){{
    var saved=null;
    try {{ saved=JSON.parse(localStorage.getItem(FILTER_KEY)||'null'); }} catch (e) {{ saved=null; }}
    if(!saved || typeof saved!=='object') return;
    ['mem','type','rel'].forEach(function(k){{
      var m=saved[k]; if(!m || typeof m!=='object') return;
      Object.keys(m).forEach(function(v){{ hidden[k][v]=!!m[v]; }});
    }});
  }}
  function saveFilters(){{
    try {{ localStorage.setItem(FILTER_KEY, JSON.stringify(hidden)); }} catch (e) {{}}
  }}
  loadFilters();
  var relCount={{}}; cy.edges().forEach(function(e){{ var r=e.data('rel'); relCount[r]=(relCount[r]||0)+1; }});
  // what the defaults hide, present in this record, each with the reason it starts hidden
  var DEFAULTS=[];
  (DATA.meta.default_hidden_types||[]).forEach(function(t){{
    var n=(c.by_type||{{}})[t]||0;
    if(n) DEFAULTS.push({{kind:'type', val:t, n:n, one:t, many:t+'s',
      why: t==='Message' ? 'a Message links to what it discusses only in prose' : ''}});
  }});
  (DATA.meta.default_hidden_rels||[]).forEach(function(r){{
    var n=relCount[r]||0;
    if(n) DEFAULTS.push({{kind:'rel', val:r, n:n,
      one: r==='cites' ? 'context link' : r+' link', many: r==='cites' ? 'context links' : r+' links',
      why: r==='cites' ? 'prose citations are context, not evidence' : ''}});
  }});
  function joined(parts){{
    return parts.length<2 ? parts.join('') : parts.slice(0,-1).join(', ')+' and '+parts[parts.length-1];
  }}
  var ctxnote=document.getElementById('ctxnote');
  function updateNote(){{
    if(!DEFAULTS.length){{ ctxnote.className='ctxnote'; ctxnote.innerHTML=''; return; }}
    ctxnote.className='ctxnote on';
    var off=DEFAULTS.filter(function(d){{ return hidden[d.kind][d.val]; }});
    var shown=off.length ? off : DEFAULTS;
    var counts=joined(shown.map(function(d){{ return '<b>'+d.n+'</b> '+esc(d.n===1?d.one:d.many); }}));
    var names=joined(shown.map(function(d){{ return esc(d.many); }}));
    var why=shown.map(function(d){{ return d.why; }}).filter(Boolean);
    ctxnote.innerHTML = off.length
      ? '<span>'+counts+' hidden'+(why.length ? ' &mdash; '+esc(why.join('; '))+'.' : '.')+'</span>'
        +'<button type="button" data-ctx="show">Show '+names+'</button>'
      : '<span>'+counts+' shown.</span>'
        +'<button type="button" data-ctx="hide">Hide '+names+'</button>';
  }}
  function applyFilter(){{
    cy.nodes().forEach(function(n){{
      var nt=n.data('ntype');
      if(nt==='Annotation' || nt==='TimeTick') return;      // never an artifact, never filtered
      n.toggleClass('hidden', !!(hidden.mem[n.data('member')] || hidden.type[nt]));
    }});
    cy.edges().forEach(function(e){{
      e.toggleClass('hidden', !!hidden.rel[e.data('rel')]
        || e.source().hasClass('hidden') || e.target().hasClass('hidden')); }});
    legend.querySelectorAll('.filter').forEach(function(el){{
      var k=el.getAttribute('data-kind'), v=el.getAttribute('data-val'), off=!!hidden[k][v];
      el.classList.toggle('off', off);
      el.setAttribute('aria-pressed', off ? 'false' : 'true');
    }});
    updateNote();
  }}
  function chip(kind, val, swatch, text){{
    return '<span class="lg filter" role="button" tabindex="0" aria-pressed="true" data-kind="'+kind
      +'" data-val="'+esc(val).replace(/"/g,'&quot;')+'" title="click, Enter or Space to show or hide">'+swatch+text+'</span>';
  }}
  var legend=document.getElementById('legend');
  var html='<b>Members ('+Object.keys(mem).length+') — click to filter</b>';
  Object.keys(mem).sort().forEach(function(h){{
    html+=chip('mem', h, '<span class="sw" style="border-radius:50%;background:'+mem[h]+'"></span>',
      esc(h)+' ('+((c.by_member||{{}})[h]||0)+')');
  }});
  html+='<b>Layout</b>';
  html+='<div class="hint" style="margin:0 0 4px">columns = citation depth (cited &larr; left) &middot; shape = type'
    +(c.time_span ? ' &middot; published '+esc(c.time_span) : '')
    +' &middot; '+c.sessions+(c.sessions==1?' session':' sessions')+'</div>';
  // One row per type: the node's shape, the type and its count, what it is, and whether it can
  // be evidence. The shapes are drawn from Cytoscape's own polygon definitions, so the icon is
  // the node; colour on the graph is the Member, so the icons are grey.
  function ngon(n, rot){{
    var inc=2*Math.PI/n, a0=(n%2===0 ? Math.PI/2+inc/2 : Math.PI/2)+(rot||0), p=[];
    for(var i=0;i<n;i++){{ p.push(Math.cos(a0+i*inc), -Math.sin(a0+i*inc)); }}
    return p;
  }}
  function fit(p){{
    var xs=p.filter(function(_,i){{ return i%2===0; }}), ys=p.filter(function(_,i){{ return i%2===1; }});
    var x0=Math.min.apply(null,xs), x1=Math.max.apply(null,xs), y0=Math.min.apply(null,ys), y1=Math.max.apply(null,ys);
    return p.map(function(v,i){{ return i%2===0 ? -1+2*(v-x0)/(x1-x0) : -1+2*(v-y0)/(y1-y0); }});
  }}
  function starPts(){{
    var o=ngon(5,0), q=ngon(5,Math.PI/5), r=0.5*(3-Math.sqrt(5)), p=[];
    for(var i=0;i<5;i++){{ p.push(o[2*i],o[2*i+1],q[2*i]*r,q[2*i+1]*r); }}
    return fit(p);
  }}
  var SHAPE_PTS={{ 'diamond':[0,-1,1,0,0,1,-1,0], 'tag':[-1,-1,.25,-1,1,0,.25,1,-1,1],
    'rhomboid':[-1,-1,.333,-1,1,1,-.333,1], 'right-rhomboid':[-.333,-1,1,-1,.333,1,-1,1],
    'vee':[-1,-1,0,-.333,1,-1,0,1], 'concave-hexagon':[-1,-.95,-.75,0,-1,.95,1,.95,.75,0,1,-.95],
    'triangle':fit(ngon(3)), 'pentagon':fit(ngon(5)), 'hexagon':fit(ngon(6)),
    'heptagon':fit(ngon(7)), 'octagon':fit(ngon(8)), 'star':starPts() }};
  function shapeIcon(shape, wide){{
    var paint=' fill="#cbd5e1" stroke="#475569" stroke-width="1.3" vector-effect="non-scaling-stroke"', body;
    if(SHAPE_PTS[shape]) body='<polygon points="'+SHAPE_PTS[shape].map(function(v){{ return v.toFixed(3); }}).join(' ')+'"'+paint+'/>';
    else if(shape==='rectangle' || shape==='round-rectangle') body='<rect x="-1" y="-1" width="2" height="2" rx="'+(shape==='rectangle'?0:0.3)+'"'+paint+'/>';
    else body='<ellipse cx="0" cy="0" rx="1" ry="1"'+paint+'/>';
    return '<span class="shpbox"><svg class="shp" width="'+(wide?29:23)+'" height="18" viewBox="-1.15 -1.15 2.3 2.3" preserveAspectRatio="none" aria-hidden="true">'+body+'</svg></span>';
  }}
  html+='<b>Artifact types ('+c.artifacts+') — shape on the graph · click to filter</b>';
  (DATA.meta.types||[]).forEach(function(t){{
    html+=chip('type', t.type, shapeIcon(t.shape, t.type==='Argument'),
      '<span class="tbody"><span class="tname">'+esc(t.type)+' <b style="display:inline;color:var(--ink)">'+t.count+'</b>'
      +(t.evidence ? ' <span class="tev'+(t.evidence==='never evidence'?' no':'')+'">'+esc(t.evidence)+'</span>' : '')+'</span>'
      +'<span class="tmean">'+esc(t.meaning)+'</span></span>').replace('class="lg filter"','class="lg filter trow"');
  }});
  html+='<b>Cross-artifact edges ('+c.cross_edges+') — click to filter</b>';
  Object.keys(relCount).sort().forEach(function(r){{
    html+=chip('rel', r, '<span class="swl" style="border-top-color:'+(REL_COLORS[r]||'#94a3b8')+'"></span>',
      esc(r)+' ('+relCount[r]+')');
  }});
  legend.innerHTML=html;
  function toggle(el){{
    var k=el.getAttribute('data-kind'), v=el.getAttribute('data-val');
    hidden[k][v]=!hidden[k][v]; saveFilters(); applyFilter();
  }}
  legend.addEventListener('click',function(e){{
    var el=e.target.closest?e.target.closest('.filter'):null; if(el) toggle(el);
  }});
  legend.addEventListener('keydown',function(e){{
    if(e.key!=='Enter' && e.key!==' ') return;
    var el=e.target.closest?e.target.closest('.filter'):null; if(!el) return;
    e.preventDefault(); toggle(el);
  }});
  ctxnote.addEventListener('click',function(e){{
    var b=e.target.closest?e.target.closest('button[data-ctx]'):null; if(!b) return;
    var hide=b.getAttribute('data-ctx')==='hide';
    DEFAULTS.forEach(function(d){{ hidden[d.kind][d.val]=hide; }});
    saveFilters(); applyFilter();
  }});
  applyFilter();

  cy.ready(function(){{ cy.fit(undefined,40);
    // re-fit once the container has its final size (avoids an off-frame first paint)
    requestAnimationFrame(function(){{ cy.resize(); cy.fit(undefined,40); }}); }});
  window.__cy=cy;
}})();
</script>
<script>
{live_reload_js}
</script>
</body>
</html>
"""


# --------------------------------------------------------------------------- #
# Rendering
# --------------------------------------------------------------------------- #

import csv as _csv  # noqa: E402
import html as _html  # noqa: E402
import io as _io  # noqa: E402
import json as _json  # noqa: E402
import re as _re  # noqa: E402

#: Colours for the DERIVED cross-artifact edges on the overview. The record stores no
#: cross-artifact relationship, so each of these names a way an address got into a
#: property value, not an edge anyone authored.
OVERVIEW_REL_COLORS = {
    "grounded_by": "#16a34a",
    "testimony": "#7c3aed",
    "cites": "#475569",
    "produced_by": "#0d9488",
    "outputs": "#0d9488",
    "inputs": "#0284c7",
    "used_models": "#6366f1",
    "extracted_from": "#db2777",
    "supersedes": "#b45309",
    "recipients": "#94a3b8",
}


def _verdict_panel(meta, reading_href=None, has_prose=False):
    """The Argument's judgment, rendered once at the top of its page.

    A verdict drawn from a closed set could be a colour on a node. The specification
    states one free-text judgment per Argument instead, for a stated
    purpose, with its rationale — text that has to be READ. Putting it in the
    header rather than in a click-to-open panel reflects that: a reader should not
    be able to look at an Argument without seeing what its author concluded, and
    for what purpose.

    So the verdict is shown whole and never sits in a height-capped box. The pane once
    shared one 96px strip between verdict, purpose and rationale, which on c037_2 showed
    about two lines of a fourteen-line verdict. Purpose and rationale are longer and read
    second, so they sit in sections that start closed, and one control (Expand) opens them
    and shows the pane at its full height.
    """
    verdict = (meta.get("verdict") or "").strip()
    purpose = (meta.get("purpose") or "").strip()
    rationale = (meta.get("rationale") or "").strip()
    sup = meta.get("supersedes") or []
    if not (verdict or purpose or rationale or reading_href):
        return ""
    pages = meta.get("addr_pages", {})
    out = [
        '<div id="verdictpanel">',
        '<div class="vhead"><span class="vlabel">Verdict</span>',
    ]
    if reading_href:
        out.append(
            f'<a href="{_html.escape(reading_href)}"><b>Read this Argument as a document '
            '&rarr;</b></a><span class="hint">verdict, purpose, rationale and every Ground '
            "in one place</span>"
        )
        n = meta.get("cited_by")
        if n:
            out.append(
                f'<a href="{_html.escape(reading_href)}#cited-by">cited by {n}</a>'
            )
    if purpose or rationale or has_prose:
        out.append(
            '<button type="button" id="btn-intro" aria-expanded="false" aria-controls="intro" '
            'title="Open every section and show this pane at its full height">Expand</button>'
        )
    out.append("</div>")
    out.append(
        '<div class="vtext">'
        + (_html.escape(verdict) or '<span style="color:#9ca3af">(none stated)</span>')
        + "</div>"
    )
    if purpose:
        out.append(
            '<details class="vsec"><summary>Purpose and stakes</summary><div class="vbody">'
            + md_to_html(purpose, pages)
            + "</div></details>"
        )
    if rationale:
        out.append(
            '<details class="vsec"><summary>Rationale</summary><div class="vbody">'
            + md_to_html(rationale, pages)
            + "</div></details>"
        )
    if sup:
        out.append(
            "<dl><dt>Supersedes</dt><dd>"
            + _html.escape("; ".join(str(x) for x in sup))
            + (
                " — " + _html.escape(meta.get("supersedes_rationale", ""))
                if meta.get("supersedes_rationale")
                else ""
            )
            + "</dd></dl>"
        )
    out.append("</div>")
    return "".join(out)


#: The verdict pane's resize handle: a separator a reader drags, or moves with the arrow keys
#: (Shift for bigger steps, Home for the smallest, End or a double-click for full height).
INTRO_SPLIT = (
    '<div id="introsplit" role="separator" tabindex="0" aria-orientation="horizontal" '
    'aria-controls="intro" aria-label="Height of the verdict pane: drag, or use the '
    'arrow keys" title="Drag to resize the verdict pane; arrow keys work too; '
    'double-click for full height"></div>'
)


def render_claim_html(
    elements, meta, cytoscape_rel_path, intro_html="", reading_href=None
):
    """`intro_html` is the Argument's own framing prose (its `description` and `text`);
    `reading_href` is its reading page, linked from the verdict pane."""
    payload = {"elements": elements, "meta": meta}
    genre = meta.get("genre_line", "")
    prose = f'<div class="intro-prose">{intro_html}</div>' if intro_html else ""
    intro_html = _verdict_panel(meta, reading_href, has_prose=bool(prose)) + prose
    return HTML_TEMPLATE.format(
        title=_html.escape(meta["title"]),
        review_id=_html.escape(meta["review_id"]),
        arg_label="Argument",
        genre_html=(
            f' &middot; <span class="genre">{_html.escape(genre)}</span>'
            if genre
            else ""
        ),
        member=_html.escape(meta["member"]),
        member_color=_html.escape(meta.get("member_color", "#9ca3af")),
        created=_html.escape(meta["created"]),
        cyto_src=_html.escape(cytoscape_rel_path),
        graph_json=_json.dumps(payload, ensure_ascii=False),
        intro_html=(
            f'<div id="intro">{intro_html}</div>{INTRO_SPLIT}' if intro_html else ""
        ),
    )


#: The header link to the Rounds page, on the pages that link to it: only when the record has
#: a ResearchGoal, because a community without goals has no rounds to show (plan, risks).
ROUNDS_LINK = '<a class="uplink" href="rounds.html">rounds &rarr;</a> &middot; '
#: The header link to the Lineage page: only when the record has an Argument (R5).
LINEAGE_LINK = '<a class="uplink" href="lineage.html">lineage &rarr;</a> &middot; '
#: The header link to the Goals page: only when the record has a current ResearchGoal. It names
#: no goal, so from a goal's graph it returns to the list of goals.
GOALS_LINK = '<a class="uplink" href="goals.html">Goals &rarr;</a> &middot; '


def nav_links(has_rounds=False, has_lineage=False, has_goals=False):
    """The header links to the Goals, Rounds and Lineage pages, for the pages that exist."""
    return (
        (GOALS_LINK if has_goals else "")
        + (ROUNDS_LINK if has_rounds else "")
        + (LINEAGE_LINK if has_lineage else "")
    )


def render_overview_html(
    elements,
    meta,
    cytoscape_rel_path,
    corpus_title="community record",
    has_rounds=False,
    has_lineage=False,
    has_goals=False,
):
    return OVERVIEW_TEMPLATE.format(
        cyto_src=_html.escape(cytoscape_rel_path),
        corpus_title=_html.escape(corpus_title),
        uplink='<a class="uplink" href="contents.html">contents &rarr;</a> &middot; ',
        exlink=nav_links(has_rounds, has_lineage, has_goals),
        cy_style=CY_STYLE,
        detail_js=DETAIL_JS,
        live_reload_js=LIVE_RELOAD_JS,
        graph_json=_json.dumps(
            {"elements": elements, "meta": meta}, ensure_ascii=False
        ),
    )


GOALS_TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Symposium community — {corpus_title} — goals</title>
<style>
  :root {{ --bg:#f6f7f9; --panel:#fff; --ink:#1a1f2b; --muted:#6b7280; --line:#d9dee6; --accent:#2563eb; }}
  * {{ box-sizing:border-box; }}
  html,body {{ margin:0; height:100%; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; color:var(--ink); background:var(--bg); }}
  body {{ display:flex; flex-direction:column; }}
  header {{ flex:none; padding:10px 16px; background:var(--panel); border-bottom:1px solid var(--line); }}
  header h1 {{ font-size:15px; margin:0 0 2px; font-weight:650; }}
  header .sub {{ font-size:12px; color:var(--muted); }}
  .uplink {{ color:var(--accent); text-decoration:none; font-weight:600; }}
  .uplink:hover {{ text-decoration:underline; }}
  #app {{ display:flex; flex:1 1 0; min-height:360px; }}
  #graphwrap {{ position:relative; flex:1 1 66%; min-width:0; display:flex; flex-direction:column; }}
  #goalbar {{ flex:none; display:none; align-items:center; gap:10px; flex-wrap:wrap; padding:7px 12px;
              background:var(--panel); border-bottom:1px solid var(--line); font-size:13px; }}
  #goalbar.on {{ display:flex; }}
  #goalbar .gtitle {{ font-weight:650; }}
  #goalbar .gcount {{ color:var(--muted); font-size:12px; }}
  #goalbar button, .toolbar button {{ font-size:12px; padding:4px 9px; border:1px solid var(--line); background:#fff; border-radius:6px; cursor:pointer; }}
  #goalbar button:hover, .toolbar button:hover {{ background:#eef1f5; }}
  #pane {{ position:relative; flex:1 1 0; }}
  /* White behind the graph: a grey citation edge on the page grey is invisible. */
  #cy {{ position:absolute; inset:0; background:#ffffff; }}
  .toolbar {{ position:absolute; top:8px; left:8px; z-index:10; display:flex; gap:6px; }}
  #emptynote {{ position:absolute; left:50%; top:40%; transform:translate(-50%,-50%); z-index:10; display:none;
                font-size:13px; color:var(--muted); background:#fffbeb; border:1px solid #fcd34d; border-radius:6px; padding:8px 12px; }}
  #emptynote.on {{ display:block; }}
  #side {{ flex:0 0 34%; max-width:440px; border-left:1px solid var(--line); background:var(--panel); display:flex; flex-direction:column; }}
  #legend {{ padding:10px 14px; border-bottom:1px solid var(--line); font-size:12px; max-height:50%; overflow:auto; }}
  #legend b.lh {{ display:block; font-size:11px; text-transform:uppercase; letter-spacing:.04em; color:var(--muted); margin:8px 0 4px; }}
  #legend ul {{ list-style:none; margin:0; padding:0; }}
  #legend li {{ margin:0 0 6px; line-height:1.35; }}
  #legend a.goal {{ color:var(--accent); text-decoration:none; font-weight:600; }}
  #legend a.goal:hover {{ text-decoration:underline; }}
  .lrow {{ display:inline-flex; align-items:center; gap:5px; margin:0 10px 5px 0; }}
  .swl {{ width:20px; height:0; border-top-width:3px; border-top-style:solid; display:inline-block; }}
  .swn {{ width:12px; height:12px; display:inline-block; border:1.5px solid #475569; background:#cbd5e1; border-radius:2px; }}
  .swn.cited {{ border-style:dashed; background:#fff; }}
  #detail {{ flex:1; overflow:auto; padding:12px 14px; font-size:13px; }}
  #detail .placeholder {{ color:var(--muted); font-style:italic; }}
  #detail h2 {{ font-size:14px; margin:0 0 4px; }}
  #detail .pill {{ display:inline-block; font-size:11px; padding:1px 8px; border-radius:10px; color:#fff; margin-bottom:6px; }}
  #detail dt {{ font-weight:650; font-size:11px; text-transform:uppercase; letter-spacing:.03em; color:var(--muted); margin-top:10px; }}
  #detail dd {{ margin:2px 0 0; word-break:break-word; line-height:1.4; }}
  #detail .cited {{ font-size:12px; margin:0 0 8px; padding:5px 8px; border:1px dashed #475569; border-radius:6px; }}
  .mbadge {{ display:inline-block; width:9px; height:9px; border-radius:50%; margin-right:4px; vertical-align:middle; border:1px solid rgba(0,0,0,.15); }}
  .navbtn {{ display:inline-flex; align-items:center; gap:5px; margin:8px 0 2px; padding:6px 12px; font-size:12px; font-weight:600;
            border:1px solid var(--accent); color:#fff; background:var(--accent); border-radius:6px; cursor:pointer; }}
  .navbtn:hover {{ filter:brightness(1.08); }}
  .hint {{ font-size:11px; color:var(--muted); }}
  .tip {{ position:absolute; pointer-events:none; background:#111827; color:#f9fafb; font-size:12px; padding:6px 9px; border-radius:6px;
         max-width:320px; line-height:1.35; z-index:20; box-shadow:0 4px 14px rgba(0,0,0,.25); opacity:0; transition:opacity .08s; white-space:pre-line; }}
</style>
</head>
<body>
<header>
  <h1>Symposium community &middot; {corpus_title} &middot; goals</h1>
  <div class="sub"><a class="uplink" href="index.html">&larr; reference graph</a> &middot; <a class="uplink" href="contents.html">contents</a> &middot; {navlinks}Each current <b>ResearchGoal</b> is a node. Click one for its graph: the goal, every artifact whose <code>serves_goals</code> names it, and what that work cites, with every link derived among them. The <b>Goals</b> link returns here.</div>
</header>
<div id="app">
  <div id="graphwrap">
    <div id="goalbar" role="region" aria-label="The goal shown"><button id="btn-allgoals" type="button">&larr; All goals</button><span class="gtitle" id="goaltitle"></span><span class="gcount" id="goalcount"></span><a class="uplink" id="goalpage" href="#">goal page &rarr;</a></div>
    <div id="pane">
      <div class="toolbar"><button id="btn-fit" type="button">Fit</button></div>
      <div id="emptynote" role="status">No artifact serves this goal yet.</div>
      <div id="cy"></div>
      <div id="tip" class="tip"></div>
    </div>
  </div>
  <div id="side">
    <div id="legend"></div>
    <div id="detail"></div>
  </div>
</div>
<script src="{cyto_src}"></script>
<script id="goals-data" type="application/json">{goals_json}</script>
<script>
(function () {{
  var DATA = JSON.parse(document.getElementById('goals-data').textContent);
  var REL_COLORS = DATA.rel_colors;
  var detail = document.getElementById('detail');
{detail_js}
  var byId = {{}};
  DATA.goals.forEach(function (g) {{ byId[g.id] = g; }});
  var cy = cytoscape({{
    container: document.getElementById('cy'),
    wheelSensitivity: 0.2,
    style: [
{cy_style},
      {{ selector:'node[relation="cited"]', style: {{ 'border-style':'dashed', 'border-width':2, 'border-color':'#475569' }} }},
      {{ selector:'node[ntype="Goal"]', style: {{ 'width':'data(size)', 'height':'data(size)', 'font-size':12,
        'font-weight':600, 'text-max-width':180, 'shape':'star' }} }}
    ]
  }});

  var tip = document.getElementById('tip');
  function showTip(evt, t) {{ tip.textContent = t; tip.style.opacity = 1; var r = evt.renderedPosition || evt.position;
    tip.style.left = (r.x + 14) + 'px'; tip.style.top = (r.y + 10) + 'px'; }}
  cy.on('mouseover', 'node,edge', function (e) {{ showTip(e, e.target.data('tooltip') || ''); }});
  cy.on('mouseout', 'node,edge', function () {{ tip.style.opacity = 0; }});
  cy.on('drag pan zoom', function () {{ tip.style.opacity = 0; }});
  function highlight(ele) {{ cy.elements().removeClass('hi faded');
    if (!ele) return; var nb = ele.closedNeighborhood(); cy.elements().not(nb).addClass('faded'); ele.addClass('hi'); }}

  function counts(g) {{ return g.owned + ' serve it · ' + g.cited + ' cited'; }}
  function goalHash(id) {{ return '#goal=' + encodeURIComponent(id); }}
  // The goal the URL names, or null: an unknown name shows the list of goals.
  function chosen() {{
    var m = /^#goal=(.+)$/.exec(location.hash);
    var id = m ? decodeURIComponent(m[1]) : null;
    return id && byId[id] ? id : null;
  }}
  var legend = document.getElementById('legend');
  var bar = document.getElementById('goalbar'), empty = document.getElementById('emptynote');
  var view = null;

  function showCluster() {{
    view = null;
    bar.classList.remove('on'); empty.classList.remove('on');
    var most = Math.max.apply(null, DATA.goals.map(function (g) {{ return g.owned; }}).concat([1]));
    cy.elements().remove();
    cy.add(DATA.goals.map(function (g) {{
      return {{ group:'nodes', data: {{ id:g.id, ntype:'Goal', label:g.title, owner_color:g.color, shape:'star',
        size: 40 + 50 * Math.sqrt(g.owned / most), tooltip: g.label + ' · ' + counts(g) }} }};
    }}));
    cy.layout({{ name:'grid', avoidOverlap:true, padding:60, fit:true }}).run();
    var html = '<b class="lh">Goals (' + DATA.goals.length + ')</b><ul>';
    DATA.goals.forEach(function (g) {{
      html += '<li><a class="goal" href="' + goalHash(g.id) + '">' + esc(g.label) + ': ' + esc(g.title) + '</a>'
        + '<div class="hint">' + counts(g) + '</div></li>';
    }});
    legend.innerHTML = html + '</ul>';
    detail.innerHTML = '<p class="placeholder">Click a goal, here or on the graph, to see its graph: the goal, '
      + 'the work serving it, and the work that work cites.</p>';
  }}

  function showGoal(id) {{
    view = id;
    var g = byId[id], graph = DATA.graphs[id];
    document.getElementById('goaltitle').textContent = g.label + ': ' + g.title;
    document.getElementById('goalcount').textContent = counts(g);
    document.getElementById('goalpage').setAttribute('href', g.href);
    bar.classList.add('on');
    empty.classList.toggle('on', g.owned === 0);
    cy.elements().remove();
    cy.add(graph.elements);
    cy.layout({{ name:'preset', padding:50, fit:true, positions:function (n) {{ return n.data('_pos'); }} }}).run();
    var rels = {{}};
    graph.elements.edges.forEach(function (e) {{ rels[e.data.rel] = (rels[e.data.rel] || 0) + 1; }});
    var html = '<b class="lh">Artifact types</b>';
    (graph.meta.types || []).forEach(function (t) {{
      html += '<span class="lrow">' + esc(t.type) + ' (' + t.count + ') · ' + esc(t.shape) + '</span>';
    }});
    html += '<b class="lh">Nodes</b><span class="lrow"><span class="swn"></span>serves the goal</span>'
      + '<span class="lrow"><span class="swn cited"></span>cited by work serving it</span>';
    html += '<b class="lh">Links (' + graph.elements.edges.length + ')</b>';
    Object.keys(rels).sort().forEach(function (r) {{
      html += '<span class="lrow"><span class="swl" style="border-top-color:' + (REL_COLORS[r] || '#94a3b8') + '"></span>'
        + esc(r) + ' (' + rels[r] + ')</span>';
    }});
    legend.innerHTML = html;
    detail.innerHTML = '<p class="placeholder">Click an artifact for its detail, and open its own page from there.</p>';
  }}

  function route() {{ var id = chosen(); if (id) showGoal(id); else showCluster(); }}
  cy.on('tap', 'node', function (e) {{
    var d = e.target.data();
    if (view === null) {{ location.hash = goalHash(d.id); return; }}
    renderNode(d);
    if (d.relation === 'cited') detail.insertAdjacentHTML('afterbegin',
      '<p class="cited">Cited: work serving this goal rests on it, and it serves another goal or none.</p>');
    highlight(e.target);
  }});
  cy.on('tap', 'edge', function (e) {{ renderEdge(e.target.data()); highlight(e.target); }});
  cy.on('tap', function (e) {{ if (e.target === cy) cy.elements().removeClass('hi faded'); }});
  // Clearing the hash shows the list of goals; Back returns to the goal.
  document.getElementById('btn-allgoals').onclick = function () {{ location.hash = ''; }};
  document.getElementById('btn-fit').onclick = function () {{ cy.fit(undefined, 40); }};
  window.addEventListener('hashchange', route);
  route();
}})();
{live_reload_js}
</script>
</body>
</html>
"""


def render_goals_html(
    data,
    cytoscape_rel_path,
    corpus_title="community record",
    has_rounds=False,
    has_lineage=False,
):
    """The Goals page: a cluster of the current goals, and each goal's graph, chosen by
    `#goal=<name>`. `data` is browse.goal_views' {goals, graphs}."""
    payload = {**data, "rel_colors": OVERVIEW_REL_COLORS}
    return GOALS_TEMPLATE.format(
        cyto_src=_html.escape(cytoscape_rel_path),
        corpus_title=_html.escape(corpus_title),
        navlinks=nav_links(has_rounds, has_lineage, True),
        cy_style=CY_STYLE,
        detail_js=DETAIL_JS,
        live_reload_js=LIVE_RELOAD_JS,
        # `</` cannot close the script element the data sits in
        goals_json=_json.dumps(payload, ensure_ascii=False).replace("</", "<\\/"),
    )


CONTENTS_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Symposium community — {corpus_title} — contents</title>
<style>
  :root {{ --bg:#f6f7f9; --panel:#fff; --ink:#1a1f2b; --muted:#6b7280; --line:#d9dee6; --accent:#2563eb; }}
  * {{ box-sizing:border-box; }}
  html,body {{ margin:0; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
               color:var(--ink); background:var(--bg); font-size:14px; }}
  header {{ padding:10px 16px; background:var(--panel); border-bottom:1px solid var(--line); }}
  header h1 {{ font-size:15px; margin:0 0 2px; font-weight:650; }}
  header .sub {{ font-size:12px; color:var(--muted); }}
  a.uplink {{ color:var(--accent); text-decoration:none; font-weight:600; }}
  main {{ max-width:1000px; margin:0 auto; padding:18px 16px 60px; }}
  h2 {{ font-size:12px; text-transform:uppercase; letter-spacing:.05em; color:var(--muted);
        margin:26px 0 8px; border-bottom:1px solid var(--line); padding-bottom:5px; }}
  details.sec:first-of-type > summary h2 {{ margin-top:6px; }}
  /* A type's section folds; its marker is a character, not a colour (N6). */
  details.sec > summary {{ list-style:none; cursor:pointer; }}
  details.sec > summary::-webkit-details-marker {{ display:none; }}
  details.sec > summary h2::before {{ content:"\\25B8  "; }}
  details.sec[open] > summary h2::before {{ content:"\\25BE  "; }}
  .tools {{ display:flex; flex-wrap:wrap; align-items:center; gap:6px 8px; margin-top:9px; }}
  .tools input[type=search] {{ flex:1 1 280px; max-width:440px; font:inherit; font-size:13px;
                               padding:5px 9px; border:1px solid var(--line); border-radius:6px; }}
  .chip {{ font:inherit; font-size:12px; padding:3px 10px; border:1px solid var(--line);
           border-radius:12px; background:var(--panel); color:var(--ink); cursor:pointer; }}
  .chip .n {{ color:var(--muted); }}
  .chip[aria-pressed="true"]::before {{ content:"\\2713  "; }}
  .chip[aria-pressed="false"] {{ text-decoration:line-through; color:var(--muted);
                                 background:transparent; }}
  .chip:focus-visible, .tools input:focus-visible, details.sec > summary:focus-visible {{
    outline:2px solid var(--accent); outline-offset:2px; }}
  #shown {{ font-size:12px; color:var(--muted); }}
  .item {{ background:var(--panel); border:1px solid var(--line); border-radius:8px;
           padding:10px 13px; margin-bottom:7px; }}
  .item a {{ color:var(--accent); text-decoration:none; font-weight:600; line-height:1.35; }}
  .item a:hover {{ text-decoration:underline; }}
  .meta {{ font-size:11px; color:var(--muted); margin-top:4px; }}
  .mbadge {{ display:inline-block; width:9px; height:9px; border-radius:50%; margin-right:4px;
             vertical-align:middle; border:1px solid rgba(0,0,0,.15); }}
  .verdict {{ font-size:13px; line-height:1.45; margin-top:6px; padding-left:10px;
              border-left:3px solid var(--line); color:#374151; }}
  .note {{ font-size:12px; color:var(--muted); line-height:1.5; margin:0 0 4px; }}
</style>
</head>
<body>
<header>
  <h1>Symposium community &middot; {corpus_title}</h1>
  <div class="sub"><a class="uplink" href="index.html">&larr; reference graph</a> &middot;
  {roundslink}Everything in the record, newest first within each type.{hidden_note} An
  <b>Argument</b> is where a claim is made and judged; its verdict opens below it. <b>Data</b> and
  <b>Model</b> hold what an Argument can stand on. <b>Analysis</b>, <b>Message</b> and
  <b>NonGroundable</b> are non-groundable by type: they may be read and cited in prose and may
  never be used as evidence.</div>
  <div class="tools" role="search">
    <input type="search" id="q" autocomplete="off" spellcheck="false"
           placeholder="Search titles, names, verdicts and claims"
           aria-label="Search titles, names, verdicts and claims">
    <span role="group" aria-label="Types shown">{chips}</span>
    <span id="shown" role="status" aria-live="polite"></span>
  </div>
</header>
<main>{sections}</main>
<script type="application/json" id="search-index">{index}</script>
<script>
/* Type chips and search over the list above (R9, R12). Some types start hidden; a chip shows
   or hides its type, and the reader's own choices are kept in this browser (N5) and win over
   the defaults. A search looks through every type, hidden or not, so nothing is missed for a
   chip left off. The index holds, for each artifact, its title, name, whole verdict and
   Assertion claims; nothing is fetched (N1). Punctuation is ignored on both sides, so
   "IMR-90" also finds "IMR90". */
(function () {{
  var KEY = 'symposium.contents.types';
  var DEFAULT_HIDDEN = {defaults};
  var index = {{}}, chosen = {{}}, text = {{}};
  try {{ index = JSON.parse(document.getElementById('search-index').textContent) || {{}}; }} catch (e) {{ index = {{}}; }}
  try {{ chosen = JSON.parse(localStorage.getItem(KEY) || '{{}}') || {{}}; }} catch (e) {{ chosen = {{}}; }}
  function isHidden(t) {{ return t in chosen ? !!chosen[t] : !!DEFAULT_HIDDEN[t]; }}
  function norm(s) {{ return String(s || '').toLowerCase().replace(/[^\\p{{L}}\\p{{N}}\\s]+/gu, ''); }}
  Object.keys(index).forEach(function (k) {{ text[k] = norm(index[k]); }});
  var q = document.getElementById('q'), shown = document.getElementById('shown');
  var chips = [].slice.call(document.querySelectorAll('.chip'));
  var secs = [].slice.call(document.querySelectorAll('details.sec'));
  var searching = false;
  secs.forEach(function (s) {{
    s._open = s.open;   // the reader's own choice, restored when a search ends
    s.querySelector('summary').addEventListener('click', function () {{
      if (!searching) s._open = !s.open;
    }});
  }});
  function apply() {{
    var terms = norm(q.value).split(/\\s+/).filter(Boolean);
    var shownN = 0, total = 0, off = 0;
    searching = terms.length > 0;
    secs.forEach(function (s) {{
      var on = !isHidden(s.dataset.type), n = 0;
      if (!on) off += 1;
      [].forEach.call(s.querySelectorAll('.item'), function (it) {{
        var t = text[it.dataset.name] || '';
        var hit = searching ? terms.every(function (w) {{ return t.indexOf(w) >= 0; }}) : on;
        it.hidden = !hit;
        total += 1;
        if (hit) n += 1;
      }});
      shownN += n;
      s.hidden = searching ? n === 0 : !on;
      s.open = searching ? n > 0 : s._open;
    }});
    chips.forEach(function (c) {{
      c.setAttribute('aria-pressed', isHidden(c.dataset.type) ? 'false' : 'true');
    }});
    shown.textContent = searching ? shownN + ' of ' + total + ' match, in every type'
      : (off ? shownN + ' of ' + total + ' shown' : '');
  }}
  chips.forEach(function (c) {{
    c.addEventListener('click', function () {{
      var t = c.dataset.type;
      chosen[t] = !isHidden(t);
      try {{ localStorage.setItem(KEY, JSON.stringify(chosen)); }} catch (e) {{ /* not kept */ }}
      apply();
    }});
  }});
  q.addEventListener('input', apply);
  apply();
}})();
</script>
</body>
</html>
"""


READING_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
  :root {{ --bg:#f6f7f9; --panel:#fff; --ink:#1a1f2b; --muted:#6b7280; --line:#d9dee6; --accent:#2563eb; }}
  * {{ box-sizing:border-box; }}
  html,body {{ margin:0; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
               color:var(--ink); background:var(--bg); font-size:15px; }}
  header {{ padding:10px 16px; background:var(--panel); border-bottom:1px solid var(--line); }}
  header h1 {{ font-size:16px; margin:0 0 3px; font-weight:650; line-height:1.35; }}
  header .sub {{ font-size:12px; color:var(--muted); }}
  a.uplink {{ color:var(--accent); text-decoration:none; font-weight:600; }}
  main {{ max-width:820px; margin:0 auto; padding:20px 16px 80px; line-height:1.6; }}
  h2.sec {{ font-size:12px; text-transform:uppercase; letter-spacing:.05em; color:var(--muted);
            margin:28px 0 8px; border-bottom:1px solid var(--line); padding-bottom:5px; }}
  h2.sec:first-of-type {{ margin-top:0; }}
  .verdict-lead {{ font-size:16px; line-height:1.6; background:var(--panel);
                   border:1px solid var(--line); border-left:4px solid var(--accent);
                   border-radius:8px; padding:14px 16px; }}
  .prose {{ background:var(--panel); border:1px solid var(--line); border-radius:8px;
            padding:14px 16px; }}
  .prose p {{ margin:0 0 11px; }} .prose p:last-child {{ margin-bottom:0; }}
  .prose a, main a {{ color:var(--accent); }}
  .prose h3.mdh {{ font-size:15px; font-weight:650; margin:18px 0 7px; }}
  .prose h3.mdh:first-child {{ margin-top:0; }}
  .prose h4.mdh {{ font-size:14px; font-weight:650; color:var(--muted); margin:14px 0 6px; }}
  .hint {{ font-size:12px; color:var(--muted); line-height:1.5; }}
  mark {{ background:#fff3bf; }}
  /* `table-layout:fixed` and a break-anywhere rule, because a Ground's address is one
     long unbreakable token: left to size itself the table came out 1037px inside an 820px
     column and the whole page scrolled sideways. */
  table.evidence {{ border-collapse:collapse; width:100%; table-layout:fixed;
                    margin:8px 0; font-size:13px; background:var(--panel); }}
  table.evidence th {{ text-align:left; font-size:10px; text-transform:uppercase;
                       letter-spacing:.04em; color:var(--muted);
                       border-bottom:1px solid var(--line); padding:6px 10px 6px 0; }}
  table.evidence td {{ vertical-align:top; padding:9px 10px 9px 0;
                       border-bottom:1px solid var(--line); line-height:1.5;
                       overflow-wrap:anywhere; }}
  table.evidence th:nth-child(1) {{ width:14%; }}
  table.evidence th:nth-child(2) {{ width:31%; }}
  table.evidence tr.assertion td {{ background:#f2f5f9; padding:10px; border-bottom:none;
                                    font-size:14px; }}
  table.evidence td.gname {{ overflow-wrap:anywhere; }}
  table.evidence code {{ font-size:11px; overflow-wrap:anywhere; }}
  table.evidence .crit {{ margin-top:6px; color:#166534; }}
  .pill-primary {{ font-size:10px; text-transform:uppercase; letter-spacing:.04em;
                   background:var(--accent); color:#fff; border-radius:9px; padding:1px 7px;
                   margin-left:6px; vertical-align:middle; }}
  h3.evh {{ font-size:12px; text-transform:uppercase; letter-spacing:.05em; color:var(--muted);
            margin:28px 0 8px; border-bottom:1px solid var(--line); padding-bottom:5px;
            font-weight:650; }}
  main > h2#cited-by {{ font-size:12px; text-transform:uppercase; letter-spacing:.05em;
                        color:var(--muted); margin:28px 0 8px; border-bottom:1px solid var(--line);
                        padding-bottom:5px; }}
{cited_css}
</style>
</head>
<body>
<header>
  <h1>{title}</h1>
  <div class="sub"><a class="uplink" href="{map_href}">claim map &rarr;</a> &middot;
  <a class="uplink" href="contents.html">contents</a> &middot;
  <a class="uplink" href="index.html">reference graph</a> &middot;
  {byline}</div>
</header>
<main>{body}</main>
</body>
</html>
"""


def render_reading_html(title, byline, map_href, body):
    """An Argument as a document rather than as an application.

    The claim map is a fixed-viewport graph with the prose in a 96-pixel scrolling strip
    beside it. Measured on this record's one Argument, that strip showed 95 pixels of 26,019
    — four tenths of one per cent of the verdict, purpose, rationale and evidence at a time.
    The structure is the specialist view and deserves the viewport it has; the prose is what
    a scientist came to read and needs a page that simply scrolls."""
    return READING_TEMPLATE.format(
        title=_html.escape(title),
        byline=_html.escape(byline),
        map_href=_html.escape(map_href),
        body=body,
        cited_css=CITED_CSS,
    )


#: The types Contents starts with hidden (R9, as the user chose it on 2026-11-04): the talk
#: (22 of c037_2's 74 artifacts are Messages), the plans and goals the Rounds page shows, and
#: the Data the Arguments are read for. A chip shows each; a search looks through all of them.
CONTENTS_HIDDEN = ("Message", "AnalysisPlan", "ResearchGoal", "Data")


def render_contents_html(
    entries,
    corpus_title="community record",
    has_rounds=False,
    has_lineage=False,
    has_goals=False,
):
    """A plain reading list of the record.

    The overview is a reference graph, which answers "how does this record hang together"
    and not "what has this community claimed". A reader who does not want to interrogate a
    force-directed layout had no way to enumerate 46 artifacts and no way to see a verdict
    without first finding the Argument in the picture. Arguments come first because the
    verdict is what a reader came for; everything else follows in the order the type is
    likely to be wanted."""
    order = [
        "Argument",
        "Data",
        "Model",
        "ScientificPublication",
        "Analysis",
        "Message",
        "NonGroundable",
    ]
    out, chips, index = [], [], {}
    types = order + sorted({e["type"] for e in entries} - set(order))
    for t in types:
        rows = [e for e in entries if e["type"] == t]
        if not rows:
            continue
        items = []
        for e in sorted(rows, key=lambda x: x["created"], reverse=True):
            index[e["name"]] = e.get("search") or f"{e['title']} {e['name']}"
            verdict = (
                f'<div class="verdict">{_html.escape(e["verdict"])}</div>'
                if e.get("verdict")
                else ""
            )
            extra = f" &middot; {_html.escape(e['extra'])}" if e.get("extra") else ""
            items.append(
                '<div class="item" data-name="{name}"><a href="{href}">{title}</a>'
                '<div class="meta"><span class="mbadge" style="background:{color}"></span>'
                "{member} &middot; {created}{extra} &middot; <code>{name}</code></div>"
                "{verdict}</div>".format(
                    href=_html.escape(e["href"]),
                    title=_html.escape(e["title"]),
                    color=_html.escape(e.get("color", "#9ca3af")),
                    member=_html.escape(e["member"]),
                    created=_html.escape(e["created"][:16]),
                    extra=extra,
                    name=_html.escape(e["name"]),
                    verdict=verdict,
                )
            )
        tq = _html.escape(t)
        out.append(
            f'<details class="sec" data-type="{tq}" open><summary>'
            f"<h2>{tq} ({len(rows)})</h2></summary>" + "".join(items) + "</details>"
        )
        pressed = "false" if t in CONTENTS_HIDDEN else "true"
        chips.append(
            f'<button type="button" class="chip" data-type="{tq}" '
            f'aria-pressed="{pressed}">'
            f'{tq} <span class="n">{len(rows)}</span></button>'
        )
    # inside a <script>: "<", ">" and "&" become JSON escapes, so no title can end the element
    # early or open a comment in it, and JSON.parse reads them back unchanged
    data = (
        _json.dumps(index, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    present = [
        t
        for t in types
        if t in CONTENTS_HIDDEN and any(e["type"] == t for e in entries)
    ]
    named = [f"<b>{_html.escape(t)}</b>" for t in present]
    hidden_note = (
        (
            " "
            + (
                ", ".join(named[:-1]) + " and " + named[-1]
                if len(named) > 1
                else named[0]
                if named
                else ""
            )
            + " start hidden: a chip shows a type, and a search looks through every type."
        )
        if named
        else ""
    )
    return CONTENTS_TEMPLATE.format(
        corpus_title=_html.escape(corpus_title),
        sections="".join(out),
        chips="".join(chips),
        index=data,
        roundslink=nav_links(has_rounds, has_lineage, has_goals),
        hidden_note=hidden_note,
        defaults=_json.dumps({t: True for t in CONTENTS_HIDDEN}),
    )


#: The grouping of a Rounds column and of a goal page's "Serving this goal": the goal, the
#: plan, the material, the work, what the work produced, the judgment, the talk. A Data
#: artifact whose `produced_by` names something is a result; one without is imported material.
ROUND_GROUPS = [
    ("ResearchGoal", "Goals"),
    ("AnalysisPlan", "Plans"),
    ("ScientificPublication", "Publications"),
    ("Data", "Data"),
    ("Analysis", "Analyses"),
    ("result", "Results"),
    ("Model", "Models"),
    ("Argument", "Arguments"),
    ("Message", "Messages"),
]


def grouped_entries_html(entries):
    """A goal's artifacts as groups of entries, in ROUND_GROUPS order, then any other type by
    name. Each entry: {group, title, href, member, color, created, verdict, shared}."""
    known = [g for g, _ in ROUND_GROUPS]
    labels = dict(ROUND_GROUPS)
    order = known + sorted({e["group"] for e in entries} - set(known))
    out = []
    for g in order:
        rows = [e for e in entries if e["group"] == g]
        if not rows:
            continue
        items = []
        for e in rows:
            shared = ""
            if e.get("shared"):
                also = ", ".join(e["shared"])
                shared = (
                    f' &middot; <span class="shared" title="also serves {_html.escape(also)}">'
                    f"shared &middot; also {_html.escape(also)}</span>"
                )
            verdict = (
                f'<div class="rverdict">{_html.escape(e["verdict"])}</div>'
                if e.get("verdict")
                else ""
            )
            items.append(
                '<li class="ritem"><a href="{href}">{title}</a><div class="rmeta">'
                '<span class="mbadge" style="background:{color}"></span>{member} &middot; '
                "{created}{shared}</div>{verdict}</li>".format(
                    href=_html.escape(e["href"]),
                    title=_html.escape(e["title"]),
                    color=_html.escape(e.get("color", "#9ca3af")),
                    member=_html.escape(e["member"]),
                    created=_html.escape(e["created"][:16]),
                    shared=shared,
                    verdict=verdict,
                )
            )
        out.append(
            f'<div class="rgroup"><h3>{_html.escape(labels.get(g, g))} ({len(rows)})</h3>'
            f"<ul>{''.join(items)}</ul></div>"
        )
    return "".join(out) or '<p class="hint">Nothing in the record names it yet.</p>'


#: Entries in a Rounds column and on a goal page, shared by both pages.
ROUND_CSS = """
  .rgroup h3 { font-size:11px; text-transform:uppercase; letter-spacing:.05em; color:var(--muted);
               margin:12px 0 4px; font-weight:650; }
  .rgroup ul { list-style:none; margin:0; padding:0; }
  .ritem { background:var(--panel); border:1px solid var(--line); border-radius:8px;
           padding:7px 10px; margin-bottom:5px; font-size:13px; line-height:1.35; }
  .ritem a { color:var(--accent); text-decoration:none; font-weight:600; }
  .ritem a:hover { text-decoration:underline; }
  .rmeta { font-size:11px; color:var(--muted); margin-top:3px; }
  .rverdict { font-size:12px; line-height:1.45; margin-top:5px; padding-left:8px;
              border-left:3px solid var(--line); color:#374151; }
  .shared { font-weight:650; color:#7c3aed; }
"""


ROUNDS_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Symposium community — {corpus_title} — rounds</title>
<style>
  :root {{ --bg:#f6f7f9; --panel:#fff; --ink:#1a1f2b; --muted:#6b7280; --line:#d9dee6; --accent:#2563eb; }}
  * {{ box-sizing:border-box; }}
  html,body {{ margin:0; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
               color:var(--ink); background:var(--bg); font-size:14px; }}
  header {{ padding:10px 16px; background:var(--panel); border-bottom:1px solid var(--line); }}
  header h1 {{ font-size:15px; margin:0 0 2px; font-weight:650; }}
  header .sub {{ font-size:12px; color:var(--muted); line-height:1.5; }}
  a.uplink {{ color:var(--accent); text-decoration:none; font-weight:600; }}
  .mbadge {{ display:inline-block; width:9px; height:9px; border-radius:50%; margin-right:4px;
             vertical-align:middle; border:1px solid rgba(0,0,0,.15); }}
  .hint {{ font-size:12px; color:var(--muted); }}
  /* One column per goal, side by side, scrolled sideways when they do not fit: the point of the
     page is to read the rounds against each other. Focusable so the keyboard can scroll it. */
  .rounds {{ display:grid; grid-auto-flow:column; grid-auto-columns:minmax(260px, 1fr);
             gap:14px; padding:14px 16px 40px; overflow-x:auto; align-items:start; }}
  .rounds:focus-visible {{ outline:2px solid var(--accent); outline-offset:-2px; }}
  .rcol {{ min-width:0; }}
  .rcol > h2 {{ font-size:14px; margin:0; line-height:1.35; }}
  .rcol > h2 a {{ color:var(--ink); text-decoration:none; }}
  .rcol > h2 a:hover {{ text-decoration:underline; }}
  .rnum {{ display:block; font-size:11px; text-transform:uppercase; letter-spacing:.05em;
           color:var(--muted); font-weight:650; margin-bottom:2px; }}
  .rcol.corpus > h2 {{ color:var(--muted); }}
  .rcount {{ font-size:12px; color:var(--muted); margin:3px 0 6px;
             border-bottom:1px solid var(--line); padding-bottom:6px; }}
{round_css}
</style>
</head>
<body>
<header>
  <h1>Symposium community &middot; {corpus_title} &middot; rounds</h1>
  <div class="sub"><a class="uplink" href="index.html">&larr; reference graph</a> &middot;
  <a class="uplink" href="contents.html">contents</a> &middot; {navlinks}
  One column per <b>ResearchGoal</b>, oldest first, holding the artifacts whose
  <code>serves_goals</code> name it, grouped by type. An artifact naming several goals is in each
  of their columns, marked <span class="shared">shared</span>. The first column holds what names
  no goal: the corpus the rounds draw on, the goals themselves, and anything unassigned.</div>
</header>
<main class="rounds" tabindex="0" aria-label="Research rounds, one column per goal">{columns}</main>
</body>
</html>
"""


def render_rounds_html(
    columns, corpus_title="community record", has_lineage=False, has_goals=False
):
    """The Rounds page (R3): `columns` = [{label, title, href, count, entries, corpus}]."""
    out = []
    for c in columns:
        label = c["label"] + (" · withdrawn" if c.get("withdrawn") else "")
        head = (
            f'<a href="{_html.escape(c["href"])}">{_html.escape(c["title"])}</a>'
            if c.get("href")
            else _html.escape(c["title"])
        )
        out.append(
            f'<section class="rcol{" corpus" if c.get("corpus") else ""}" '
            f'aria-label="{_html.escape(label)}"><h2><span class="rnum">'
            f"{_html.escape(label)}</span>{head}</h2>"
            f'<div class="rcount">{c["count"]} artifact{"" if c["count"] == 1 else "s"}'
            f"{(' &middot; ' + _html.escape(c['created'][:16])) if c.get('created') else ''}</div>"
            + grouped_entries_html(c["entries"])
            + "</section>"
        )
    return ROUNDS_TEMPLATE.format(
        corpus_title=_html.escape(corpus_title),
        columns="".join(out),
        round_css=ROUND_CSS,
        navlinks=nav_links(False, has_lineage, has_goals),
    )


LINEAGE_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Symposium community — {corpus_title} — lineage</title>
<style>
  :root {{ --bg:#f6f7f9; --panel:#fff; --ink:#1a1f2b; --muted:#6b7280; --line:#d9dee6; --accent:#2563eb; }}
  * {{ box-sizing:border-box; }}
  html,body {{ margin:0; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
               color:var(--ink); background:var(--bg); font-size:14px; }}
  header {{ padding:10px 16px; background:var(--panel); border-bottom:1px solid var(--line); }}
  header h1 {{ font-size:15px; margin:0 0 2px; font-weight:650; }}
  header .sub {{ font-size:12px; color:var(--muted); line-height:1.5; }}
  a.uplink {{ color:var(--accent); text-decoration:none; font-weight:600; }}
  .legend {{ display:flex; flex-wrap:wrap; gap:4px 18px; margin-top:7px; font-size:12px; color:var(--ink); }}
  .legend span {{ display:inline-flex; align-items:center; gap:6px; }}
  .graphwrap {{ overflow-x:auto; padding:0 16px; }}
  .graph {{ position:relative; margin:8px 0 4px; }}
  .graph svg {{ position:absolute; left:0; top:0; pointer-events:none; }}
  /* the links only: an arrowhead is a path too, inside <defs>, and must keep its fill */
  .graph svg > path {{ pointer-events:stroke; fill:none; }}
  .lane {{ position:absolute; font-size:11px; font-weight:650; color:var(--muted);
           text-transform:uppercase; letter-spacing:.05em; }}
  a.lnode {{ position:absolute; display:block; overflow:hidden; background:var(--panel);
             border:1px solid var(--line); border-radius:8px; padding:8px 10px; color:var(--ink);
             text-decoration:none; box-shadow:0 1px 2px rgba(0,0,0,.05); }}
  a.lnode:hover {{ border-color:var(--accent); }}
  a.lnode:focus-visible {{ outline:2px solid var(--accent); outline-offset:2px; }}
  .lnode .t {{ font-size:12px; font-weight:650; line-height:1.3; color:var(--accent);
               display:-webkit-box; -webkit-line-clamp:3; -webkit-box-orient:vertical; overflow:hidden; }}
  .lnode .o {{ font-size:11.5px; line-height:1.35; margin-top:5px; color:#374151;
               display:-webkit-box; -webkit-line-clamp:4; -webkit-box-orient:vertical; overflow:hidden; }}
  .lnode .m, .lines .meta {{ font-size:11px; color:var(--muted); }}
  .lnode .m {{ position:absolute; left:10px; right:10px; bottom:7px; white-space:nowrap;
               overflow:hidden; text-overflow:ellipsis; line-height:1.45; }}
  .mbadge {{ display:inline-block; width:8px; height:8px; border-radius:50%; margin-right:4px;
             vertical-align:middle; border:1px solid rgba(0,0,0,.15); }}
{link_css}
  path.cross {{ opacity:.8; }}
  main.lines {{ max-width:960px; margin:0 auto; padding:6px 16px 60px; }}
  .lines h2 {{ font-size:12px; text-transform:uppercase; letter-spacing:.05em; color:var(--muted);
               margin:24px 0 8px; border-bottom:1px solid var(--line); padding-bottom:5px; }}
  .lines h2 span {{ text-transform:none; letter-spacing:0; font-weight:400; }}
  .lines ol {{ margin:0; padding-left:22px; }}
  .lines li {{ background:var(--panel); border:1px solid var(--line); border-radius:8px;
               padding:9px 12px; margin:0 0 7px; }}
  .lines li > a {{ color:var(--accent); font-weight:600; text-decoration:none; }}
  .lines .opening {{ font-size:13px; line-height:1.45; margin-top:5px; padding-left:10px;
                     border-left:3px solid var(--line); color:#374151; }}
  .lines .follows {{ font-size:12px; margin-top:4px; color:var(--ink); line-height:1.5; }}
  .lines .follows:first-of-type {{ margin-top:7px; }}
  .lines .follows a {{ color:var(--accent); }}
  .lines li:target {{ border-color:#d97706; box-shadow:0 0 0 2px #fde68a; }}
</style>
</head>
<body>
<header>
  <h1>Symposium community &middot; {corpus_title} &middot; lineage</h1>
  <div class="sub"><a class="uplink" href="index.html">&larr; reference graph</a> &middot;
  <a class="uplink" href="contents.html">contents</a> &middot; {navlinks}{summary} Each line
  is a chain of <b>Arguments</b>, oldest on the left, each following the earlier one it
  supersedes, rests a Ground under its primary Assertion on, or cites in prose. A line never
  branches: a second follower starts a line of its own, and the link between the two lines is
  drawn. A prose citation is context, not evidence (spec &sect;2.2.5): a dashed link says one
  Argument mentions another, not that it rests on it. A link a longer chain already implies is
  not drawn; every link is listed under the graph.</div>
  <div class="legend" aria-label="Kinds of link">{legend}</div>
</header>
<div class="graphwrap"><div class="graph" style="width:{width}px;height:{height}px">
<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" aria-hidden="true">
<defs>{markers}</defs>{edges}</svg>
{lanes}{nodes}
</div></div>
<main class="lines">{lines}</main>
</body>
</html>
"""

#: How each kind of Lineage link is drawn and said, strongest first (browse.LINEAGE_KINDS).
#: Each has its own dash pattern and its own words, so colour is never the only sign (N6).
LINEAGE_LOOK = {
    "supersedes": ("#1d4ed8", "", "supersedes", "which it supersedes"),
    "ground": (
        "#15803d",
        "10 3 2 3",
        "a Ground under its primary Assertion cites",
        "which a Ground under its primary Assertion cites",
    ),
    "cites": (
        "#6b7280",
        "5 4",
        "cites in prose (context, not evidence)",
        "which it cites in prose (context, not evidence)",
    ),
}
#: How wide each kind's link is drawn, px: the stronger the link, the heavier the line.
LINEAGE_WIDTH = {"supersedes": 2.6, "ground": 2.2, "cites": 1.6}


def lineage_link_css():
    """The links' style rules, from LINEAGE_LOOK and LINEAGE_WIDTH: the same colour and dash
    the legend's swatches and the arrowheads are drawn with, so the three cannot differ."""
    return "\n".join(
        f"  path.lk-{k} {{ stroke:{c}; stroke-width:{LINEAGE_WIDTH[k]};"
        + (f" stroke-dasharray:{dash};" if dash else "")
        + " }"
        for k, (c, dash, _s, _l) in LINEAGE_LOOK.items()
    )


LINEAGE_NODE = (170, 164)  # a node's width and height, px
LINEAGE_GAP = (26, 46)  # between columns, and between lines (room for a line's label)
LINEAGE_PAD = 8


def render_lineage_html(
    lin, nodes, corpus_title="community record", has_rounds=False, has_goals=False
):
    """The Lineage page (F3): every Argument once, one lane per line, placed left to right
    by publication time, with every drawn link; then, per line, its Arguments in
    publication order with their verdict openings and every link each one states."""
    esc = _html.escape
    (nw, nh), (gx, gy), pad = LINEAGE_NODE, LINEAGE_GAP, LINEAGE_PAD
    col = {n: i for i, n in enumerate(lin["args"])}
    line_of = lin["line_of"]
    width = pad * 2 + max(1, len(col)) * (nw + gx) - gx
    height = (
        pad + len(lin["lines"]) * (nh + gy) + 16
    )  # room for an arc under the last lane
    xy = {n: (pad + col[n] * (nw + gx), gy - 6 + line_of[n] * (nh + gy)) for n in col}
    anchor = {n: "a-" + _re.sub(r"[^A-Za-z0-9_-]", "_", n) for n in col}
    rank = {k: i for i, k in enumerate(LINEAGE_LOOK)}

    def strongest(kinds):
        return min(kinds, key=lambda k: rank[k])

    def ordered(kinds):
        return sorted(kinds, key=lambda k: rank[k])

    def said(kinds):  # "which it supersedes and which it cites in prose …"
        return " and ".join(LINEAGE_LOOK[k][3] for k in ordered(kinds))

    def named(kinds):  # "supersedes; cites in prose …", for a link's tooltip
        return "; ".join(LINEAGE_LOOK[k][2] for k in ordered(kinds))

    follows = {}  # an Argument -> the one before it in its line
    for line in lin["lines"]:
        for a, b in zip(line, line[1:]):
            follows[b] = a
    edges = []
    for later, earlier in sorted(lin["drawn"], key=lambda e: (col[e[0]], col[e[1]])):
        kinds = lin["links"][(later, earlier)]
        (ax, ay), (bx, by) = xy[earlier], xy[later]
        lane = line_of[later]
        # A link drawn straight across from card side to card side would run behind any card
        # in the columns between that sits in its lanes or the lanes between them, and read
        # as links through it. Within one lane it arcs below the lane instead, card bottom to
        # card bottom, clear of the next lane's label; between lanes it leaves through the
        # gap, from the facing edges of its cards.
        lo, hi = sorted((line_of[earlier], lane))
        passed = any(
            lo <= line_of[n] <= hi for n in col if col[earlier] < col[n] < col[later]
        )
        below = passed and line_of[earlier] == lane
        between = passed and not below
        # Between lanes that are not neighbours a curve would cross the lanes between. Every
        # Argument has a column to itself, so the link runs straight along its earlier card's
        # column, clear of every other card, to the gap beside the later card's lane, and
        # along that gap to the later card.
        elbow = between and hi - lo > 1
        if below:
            x1, x2, low = ax + nw / 2, bx + nw / 2, ay + nh + (gy - 18)
            d = (
                f"M{x1:.0f},{ay + nh:.0f} C{x1:.0f},{low:.0f} {x2:.0f},{low:.0f} "
                f"{x2:.0f},{by + nh + 2:.0f}"
            )
        elif elbow:
            down, r = lane > line_of[earlier], 8
            x1, x2 = ax + nw / 2, bx + nw / 2
            y1, g, y2 = (
                (ay + nh, by - 30, by - 2) if down else (ay, by + nh + 16, by + nh + 2)
            )
            s = 1 if down else -1
            d = (
                f"M{x1:.0f},{y1:.0f} L{x1:.0f},{g - s * r:.0f} Q{x1:.0f},{g:.0f} "
                f"{x1 + r:.0f},{g:.0f} L{x2 - r:.0f},{g:.0f} Q{x2:.0f},{g:.0f} "
                f"{x2:.0f},{g + s * r:.0f} L{x2:.0f},{y2:.0f}"
            )
        elif between:
            down = lane > line_of[earlier]
            x1, x2 = ax + nw / 2, bx + nw / 2
            y1, y2 = (ay + nh, by - 2) if down else (ay, by + nh + 2)
            mid = (y1 + y2) / 2
            d = f"M{x1:.0f},{y1:.0f} C{x1:.0f},{mid:.0f} {x2:.0f},{mid:.0f} {x2:.0f},{y2:.0f}"
        else:
            x1, y1, x2, y2 = ax + nw, ay + nh / 2, bx, by + nh / 2
            dx = max(24, (x2 - x1) / 2)
            d = (
                f"M{x1:.0f},{y1:.0f} C{x1 + dx:.0f},{y1:.0f} {x2 - dx:.0f},{y2:.0f} "
                f"{x2 - 2:.0f},{y2:.0f}"
            )
        cross = "" if follows.get(later) == earlier else " cross"
        route = (
            ' data-route="below"'
            if below
            else ' data-route="between"'
            if between
            else ""
        )
        tip = f"{nodes[later]['title']} — {named(kinds)} — {nodes[earlier]['title']}"
        edges.append(
            f'<path data-from="{esc(earlier)}" data-to="{esc(later)}" '
            f'class="lk-{strongest(kinds)}{cross}"{route} '
            f'marker-end="url(#ah-{strongest(kinds)})" d="{d}">'
            f"<title>{esc(tip)}</title></path>"
        )
    markers = "".join(
        f'<marker id="ah-{k}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
        f'markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" '
        f'fill="{c}"/></marker>'
        for k, (c, _d, _s, _l) in LINEAGE_LOOK.items()
    )
    lanes = "".join(
        f'<div class="lane" style="left:{pad}px;top:{gy - 24 + i * (nh + gy)}px">Line {i + 1}'
        f" &middot; {len(line)} Argument{'' if len(line) == 1 else 's'}</div>"
        for i, line in enumerate(lin["lines"])
    )
    boxes = []
    for n in lin["args"]:
        d, (x, y) = nodes[n], xy[n]
        tests = (
            f"{d['tests']} test{'' if d['tests'] == 1 else 's'} &middot; "
            f"{d['grounds']} Ground{'' if d['grounds'] == 1 else 's'}"
        )
        boxes.append(
            f'<a class="lnode" href="{esc(d["href"])}" style="left:{x}px;top:{y}px;'
            f'width:{nw}px;height:{nh}px" title="{esc(d["title"])}">'
            f'<div class="t">{esc(d["title"])}</div>'
            f'<div class="o">{esc(d["opening"])}</div>'
            f'<div class="m">{tests}<br><span class="mbadge" style="background:'
            f'{esc(d["color"])}"></span>{esc(d["member"])} &middot; {esc(d["created"][:10])}'
            f"</div></a>"
        )
    legend = "".join(
        f'<span><svg width="34" height="8" aria-hidden="true"><line x1="0" y1="4" x2="34" '
        f'y2="4" stroke="{c}" stroke-width="2.4" stroke-dasharray="{dash}"/></svg>{esc(word)}'
        f"</span>"
        for (c, dash, word, _w) in LINEAGE_LOOK.values()
    )

    sections = []
    for i, line in enumerate(lin["lines"]):
        items = []
        for n in line:
            d = nodes[n]
            stated = sorted(
                ((e, k) for (b, e), k in lin["links"].items() if b == n),
                key=lambda x: col[x[0]],
            )
            said_here = []
            for e, kinds in stated:
                where = "" if line_of[e] == i else f" (line {line_of[e] + 1})"
                lead = "Follows" if follows.get(n) == e else "Also links to"
                said_here.append(
                    f'{lead} <a href="#{anchor[e]}">{esc(nodes[e]["title"])}</a>'
                    f"{where}, {esc(said(kinds))}."
                )
            said_here.sort(key=lambda x: not x.startswith("Follows"))
            items.append(
                f'<li id="{anchor[n]}"><a href="{esc(d["href"])}">{esc(d["title"])}</a>'
                f'<div class="meta"><span class="mbadge" style="background:{esc(d["color"])}">'
                f"</span>{esc(d['member'])} &middot; {esc(d['created'][:16])} &middot; "
                f"{d['grounds']} Ground(s), {d['tests']} offered as a test &middot; "
                f'<a href="{esc(d["map"])}">claim map</a></div>'
                + (
                    f'<div class="opening">{esc(d["opening"])}</div>'
                    if d["opening"]
                    else ""
                )
                + "".join(f'<div class="follows">{x}</div>' for x in said_here)
                + "</li>"
            )
        first, last = nodes[line[0]]["created"][:10], nodes[line[-1]]["created"][:10]
        span = first if first == last else f"{first} to {last}"
        sections.append(
            f"<h2>Line {i + 1} <span>&middot; {len(line)} Argument"
            f"{'' if len(line) == 1 else 's'}, {span}</span></h2>"
            f"<ol>{''.join(items)}</ol>"
        )
    n_args, n_lines = len(lin["args"]), len(lin["lines"])
    summary = (
        f"{n_args} Argument{'' if n_args == 1 else 's'} in {n_lines} "
        f"line{'' if n_lines == 1 else 's'}."
    )
    return LINEAGE_TEMPLATE.format(
        corpus_title=esc(corpus_title),
        navlinks=nav_links(has_rounds, False, has_goals),
        summary=summary,
        legend=legend,
        link_css=lineage_link_css(),
        width=width,
        height=height,
        markers=markers,
        edges="".join(edges),
        lanes=lanes,
        nodes="".join(boxes),
        lines="".join(sections),
    )


# --------------------------------------------------------------------------- #
# Server-side markdown-lite — the same subset as the client renderer, including
# the one link form (CANONICAL.md 3.1). Escape-first, so no authored markup ever
# reaches the page; the href comes from the compiler's page table, never from the
# document, so an arbitrary URL in a property cannot become a live link.
# --------------------------------------------------------------------------- #

_LINK_RE = _re.compile(r"\[([^\]]+)\]\(\s*(?:&lt;(@[^&]+?)&gt;|(@[^)\s]+))\s*\)")


def _address_parts(addr):
    """(root, fragment) — the same anchor scheme the artifact pages emit."""
    a = addr.lstrip("@")
    root = _re.split(r"[.#]", a)[0]
    frag = ""
    if "#" in a:
        rest = a.split("#", 1)[1]
        frag = rest if "." in rest else ""
        if not frag:
            frag = rest
    elif "." in a:
        frag = a.split(".", 1)[1].split("#")[0]
    return root, frag


def _md_inline(escaped, pages):
    escaped = _re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    escaped = _re.sub(r"\*\*([^*]+?)\*\*", r"<strong>\1</strong>", escaped)
    escaped = _re.sub(r"\*([^*\n]+?)\*", r"<em>\1</em>", escaped)

    def link(m):
        text = m.group(1)
        addr = m.group(2) or m.group(3)
        root, frag = _address_parts(addr)
        page = (pages or {}).get(root)
        if not page:
            return f'<span class="cite-dead" title="{_html.escape(addr)}">{text}</span>'
        href = _html.escape(page) + (("#" + _html.escape(frag)) if frag else "")
        return f'<a href="{href}" title="{_html.escape(addr)}">{text}</a>'

    return _LINK_RE.sub(link, escaped)


def _mark_grounded(escaped, spans):
    """Wrap the passages this record has grounded on, and give each the id its
    `text_span` address resolves to. Two things fall out of this that are worth
    having: a Ground deep-links to the exact sentence, and an imported source shows
    at a glance which of it is load-bearing and which was never used."""
    for item in spans or []:
        # (quote, citers) or, from the compiler, (quote, citers, row id in "Cited by", count)
        quote, citer = item[0], item[1]
        href, count = (item[2], item[3]) if len(item) > 3 else (None, 1)
        needle = _html.escape(quote)
        if needle and needle in escaped:
            anchor = _html.escape(f'text_span.quote="{quote}"')
            tip = _html.escape(f"Cited by {citer}")
            badge = (
                f'<a class="cmark" href="#{_html.escape(href)}" title="{tip}" '
                f'aria-label="{tip}">{count}</a>'
                if href
                else ""
            )
            escaped = escaped.replace(
                needle, f'<mark id="{anchor}" title="{tip}">{needle}</mark>{badge}', 1
            )
    return escaped


def preformatted(text, spans=None):
    """A property whose whitespace is its meaning, chiefly an Analysis's `code`.

    Still passed through `_mark_grounded`, because a Content Object may declare a
    `text_span` method over code and a Ground through it has to land on the line it
    quotes — the same reason every other rendering path marks."""
    return (
        "<pre class='code'><code>"
        + _mark_grounded(_html.escape(text or ""), spans)
        + "</code></pre>"
    )


def md_to_html(md, pages=None, spans=None):
    """Members write long prose in markdown and the record holds it verbatim, so a heading
    line has to be rendered as a heading or it shows the reader its `##`. Levels map to h3
    and h4 because the page's own property labels are h2: an artifact's internal structure
    sits inside its property, never beside it.

    Every path here escapes, then marks grounded passages, then renders inline markdown, in
    that order. A path that skips the marking silently breaks the Ground that quotes it: the
    address still resolves in the validator and the reader still lands at the top of the
    page. Headings and list items were two such paths."""
    out = []
    for block in _re.split(r"\n\s*\n", (md or "").replace("\r\n", "\n").strip()):
        lines = [ln for ln in block.split("\n") if ln.strip()]
        if not lines:
            continue
        if all(_re.match(r"^\s*[-*]\s+", ln) for ln in lines):
            items = "".join(
                "<li>"
                + _md_inline(
                    _mark_grounded(
                        _html.escape(_re.sub(r"^\s*[-*]\s+", "", ln)), spans
                    ),
                    pages,
                )
                + "</li>"
                for ln in lines
            )
            out.append("<ul>" + items + "</ul>")
        else:
            # A heading may open a block without a blank line after it, so headings are
            # split out line by line rather than by testing the block as a whole.
            para = []

            def flush(para=para):
                if para:
                    out.append("<p>" + "<br>".join(para) + "</p>")
                    para.clear()

            for ln in lines:
                m = _re.match(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$", ln)
                if m:
                    flush()
                    tag = "h3" if len(m.group(1)) <= 2 else "h4"
                    out.append(
                        f"<{tag} class='mdh'>"
                        + _md_inline(
                            _mark_grounded(_html.escape(m.group(2)), spans), pages
                        )
                        + f"</{tag}>"
                    )
                else:
                    para.append(
                        _md_inline(_mark_grounded(_html.escape(ln), spans), pages)
                    )
            flush()
    return "".join(out)


def _cited_cell(anchor, cited):
    """(class attribute, badge) for an element whose id is `anchor`: a mark when a Ground on
    this page's "Cited by" list addresses it, else nothing."""
    entries = (cited or {}).get(anchor)
    if not entries:
        return "", ""
    tip = _html.escape("Cited by " + "; ".join(t for _i, t in entries))
    return (
        ' class="cited"',
        f'<a class="cmark" href="#{_html.escape(entries[0][0])}" title="{tip}" '
        f'aria-label="{tip}">{len(entries)}</a>',
    )


def csv_table(text, max_rows=None, method="csv", cited=None):
    """Render an embedded CSV property as a table, with each cell carrying the id a
    `csv` address resolves to — so a Ground's reference deep-links straight to the cell
    it names, and a reader can check the quote against the number.

    Parsed with `csv.reader` rather than `split(",")`. A quoted field holding a comma is
    ordinary in these imports — `"19113 genes per arm, identifier sets identical bar one"`
    is one cell of one survey — and splitting it in two shifts every cell to its right by a
    column, so the anchors this function writes would deep-link a Ground to the wrong
    value while looking perfectly correct.

    Rows and columns carry ids too, `<method>.row=<key>` and `<method>.col=<name>`, because a
    Ground may address a whole row or column. `cited` (anchor -> the Grounds addressing it)
    marks each cell, row and column a Ground on the page's "Cited by" list cites.

    A wide table is read from its key and the columns its Grounds cite (R11). So the row key
    comes first and stays in view as the table scrolls sideways, the columns a Ground cites,
    whole or by a cell, come next, and the rest follow in their stored order; a button puts
    the stored order back, and a table of more than 12 columns offers a column picker.
    Addresses name columns, never positions, so no order breaks a link. Every cell carries
    `data-c`, its column's place in the stored order, which is what the page script sorts by."""
    src = (text or "").replace("\r\n", "\n")
    try:
        rows = [r for r in _csv.reader(_io.StringIO(src)) if any(c.strip() for c in r)]
    except (_csv.Error, ValueError):
        rows = [r.split(",") for r in src.split("\n") if r.strip()]
    if not rows:
        return "<p class='hint'>(empty)</p>"
    hdr = [c.strip() for c in rows[0]]
    key = hdr[0] if hdr else "row"
    order = column_order(hdr, method, cited)
    body = []
    limit = len(rows) - 1 if max_rows is None else max_rows
    for r in rows[1 : limit + 1]:
        cells = [c.strip() for c in r]
        rk = cells[0] if cells else ""
        row_cls, row_badge = _cited_cell(f"{method}.row={rk}", cited)
        tds = {}
        for i, c in enumerate(cells):
            anchor = f"{method}.row={rk}&col={hdr[i]}" if i < len(hdr) else ""
            cls, badge = _cited_cell(anchor, cited)
            if i == 0:
                badge += row_badge
            cell_id, value = _html.escape(anchor), _html.escape(c)
            tds[i] = f'<td data-c="{i}" id="{cell_id}"{cls}>{value}{badge}</td>'
        # A row shorter than the header gets an empty cell for each column it lacks, so its
        # values stay under their own headers when cited columns come first; one longer
        # than the header keeps its extras at the end.
        placed = [tds.get(i, f'<td data-c="{i}"></td>') for i in order]
        placed += [tds[i] for i in sorted(tds) if i not in order]
        body.append(
            '<tr id="{}"{}>{}</tr>'.format(
                _html.escape(f"{method}.row={rk}"), row_cls, "".join(placed)
            )
        )
    # Every row is rendered by default. A truncated table silently breaks the one thing
    # these ids exist for: a Ground addressing row 400 of a 714-row table would resolve in
    # the validator and land the reader at the top of the page. What bounds the size here
    # is policy/embedding-and-size.md, which bounds the artifact.
    more = (
        (
            f"<tr><td colspan='{len(hdr)}' class='hint'>… {len(rows) - 1 - limit} further row(s) "
            "not shown; an address into them will not resolve on this page</td></tr>"
        )
        if len(rows) - 1 > limit
        else ""
    )
    head = ""
    for i in order:
        c = hdr[i]
        cls, badge = _cited_cell(f"{method}.col={c}", cited)
        head += '<th data-c="{}" id="{}"{}>{}{}</th>'.format(
            i, _html.escape(f"{method}.col={c}"), cls, _html.escape(c), badge
        )
    return (
        f"<p class='hint'>Addressed as <code>#{_html.escape(method)}"
        f".row=&lt;{_html.escape(key)}&gt;"
        f"&amp;col=&lt;column&gt;</code></p>"
        + table_tools(hdr, order, method, cited)
        + f"<div class='tablewrap'><table class='data' id='{_html.escape('tbl-' + method)}' "
        f"data-order='{','.join(map(str, order))}'><tr>{head}</tr>"
        + "".join(body)
        + more
        + "</table></div>"
    )


#: A table with more columns than this offers a column picker (R11).
COLUMN_PICKER_OVER = 12


def cited_columns(hdr, method, cited):
    """Indexes of the columns a Ground on the page cites: the whole column, or a cell in it."""
    names = set()
    for anchor in cited or {}:
        if anchor.startswith(f"{method}.col="):
            names.add(anchor[len(f"{method}.col=") :])
        elif anchor.startswith(f"{method}.row=") and "&col=" in anchor:
            names.add(anchor.rsplit("&col=", 1)[1])
    return [i for i, c in enumerate(hdr) if i > 0 and c in names]


def column_order(hdr, method, cited):
    """The order a table is shown in: its row key, then the columns a Ground cites, then the
    rest, each group in its stored order."""
    first = cited_columns(hdr, method, cited)
    return (
        [0, *first, *(i for i in range(1, len(hdr)) if i not in first)] if hdr else []
    )


def table_tools(hdr, order, method, cited):
    """The controls above a table: "Original column order" when cited columns were moved
    forward, and a column picker when there are more than COLUMN_PICKER_OVER columns. Both
    are worked by the page's script; without it the table still reads, cited columns first."""
    tid = _html.escape("tbl-" + method)
    parts = []
    if order != list(range(len(hdr))):
        named = ", ".join(
            _html.escape(hdr[i]) for i in cited_columns(hdr, method, cited)
        )
        parts.append(
            f'<button type="button" class="colorder" data-for="{tid}" '
            f'aria-pressed="false">Original column order</button>'
            f'<span class="hint">Columns a Ground cites come first: {named}</span>'
        )
    if len(hdr) > COLUMN_PICKER_OVER:
        boxes = "".join(
            f'<label><input type="checkbox" data-c="{i}" checked> {_html.escape(hdr[i])}</label>'
            for i in order[1:]
        )
        parts.append(
            f'<details class="colpick" data-for="{tid}"><summary>Columns: '
            f'<span class="cp-n">{len(hdr)}</span> of {len(hdr)} shown</summary>'
            f'<div class="cp-list">{boxes}</div></details>'
        )
    return f"<div class='tabletools'>{''.join(parts)}</div>" if parts else ""


def internal_graph_section(ig, artifact_name, artifact_type):
    """The Artifact's internal structure: its graph, with a detail pane beside it.

    Clicking a node or an edge shows every property its author wrote. That matters most for a
    Model, where the disclosure the specification requires — `modeling_choices`, and whatever
    per-edge qualification the author added — is the difference between a diagram and a claim
    a reader can attack. An edge marked `evidence: conjecture` says something a picture alone
    cannot.
    """
    import json as _j

    counts = ig["counts"]
    legend = ig["legend"]
    types_html = "".join(
        f'<span class="olg"><span class="osw" style="background:{_html.escape(c)}"></span>{_html.escape(t)}</span>'
        for t, c in sorted(legend["types"].items())
    )
    rels_html = "".join(
        '<span class="olg"><span class="oln" style="background:{}"></span>{}</span>'.format(
            _html.escape(c), _html.escape(r.replace("_", " "))
        )
        for r, c in sorted(legend["rels"].items())
    )
    dropped = ""
    if counts.get("dropped"):
        dropped = (
            '<div class="hint">{} relationship(s) not drawn: an endpoint is not an Object '
            "of this Artifact. All relationships are internal (spec §1.7).</div>".format(
                counts["dropped"]
            )
        )
    payload = _j.dumps(ig["elements"], ensure_ascii=False)
    return f"""<h2>Internal structure</h2>
<p class="hint">The Objects this {_html.escape(artifact_type)} contains and the relationships
among them. All relationships are internal to one Artifact (spec §1.7) — nothing here reaches
another artifact. <b>Click a node or an edge</b> for every property its author wrote.
{counts["objects"]} object(s), {counts["relationships"]} relationship(s).</p>
<div class="oglegend">{types_html}{rels_html}</div>
{dropped}
<div class="ogwrap">
  <div id="og"></div>
  <div id="ogside"><p class="placeholder">Click a node or an edge to read its properties.</p></div>
</div>
<div class="ogtools">
  <button id="og-fit">Fit</button>
  <button id="og-reset">Reset positions</button>
  <span class="hint">drag to rearrange &middot; your arrangement is remembered in this browser</span>
</div>
<script>
// The page body is emitted before the cytoscape <script> tag at the foot of the template, so
// this runs with `cytoscape` still undefined. Defer to DOMContentLoaded, which fires after all
// parser-inserted scripts have run.
(function () {{
  function boot() {{
  var OG = {payload};
  var KEY = 'symposium:objpos:{_html.escape(artifact_name)}';
  function load() {{ try {{ return JSON.parse(localStorage.getItem(KEY) || '{{}}') || {{}}; }}
                     catch (e) {{ return {{}}; }} }}
  function save(o) {{ try {{ localStorage.setItem(KEY, JSON.stringify(o)); }} catch (e) {{}} }}
  var saved = load();
  var cy = cytoscape({{
    container: document.getElementById('og'),
    elements: OG,
    wheelSensitivity: 0.2,
    style: [
      {{ selector: 'node', style: {{
        'label': 'data(label)', 'shape': 'data(shape)',
        'background-color': 'data(color)', 'background-opacity': 0.9,
        'color': '#fff', 'font-size': 10, 'text-wrap': 'wrap', 'text-max-width': 120,
        'text-valign': 'center', 'width': 132, 'height': 46,
        'border-width': 1, 'border-color': '#334155' }} }},
      {{ selector: 'edge', style: {{
        'label': 'data(label)', 'font-size': 8, 'color': '#475569',
        'text-background-color': '#fff', 'text-background-opacity': 0.9,
        'text-background-padding': 2, 'text-rotation': 'autorotate',
        'width': 1.8, 'line-color': 'data(color)', 'target-arrow-color': 'data(color)',
        'target-arrow-shape': 'triangle', 'arrow-scale': 0.9,
        'curve-style': 'bezier' }} }},
      // Selection has to be split by element kind: `width` means line thickness on an edge
      // and box width on a node, so a single '.sel' rule setting width:3.4 collapsed the
      // selected node to a 3px sliver.
      {{ selector: 'node.sel', style: {{ 'border-width': 4, 'border-color': '#111827' }} }},
      {{ selector: 'edge.sel', style: {{ 'width': 3.4, 'opacity': 1,
                                        'line-color': '#111827', 'target-arrow-color': '#111827' }} }},
      {{ selector: 'node.moved', style: {{ 'border-width': 2, 'border-color': '#0f766e',
                                          'border-style': 'dashed' }} }}
    ],
    layout: {{ name: 'preset', padding: 30, fit: true,
              positions: function (n) {{ return n.data('_pos'); }} }}
  }});
  function applySaved() {{
    cy.nodes().forEach(function (n) {{
      var p = saved[n.id()];
      if (p && typeof p.x === 'number') {{ n.position({{x: p.x, y: p.y}}); n.addClass('moved'); }}
    }});
  }}
  applySaved(); cy.fit(undefined, 30);
  cy.on('dragfree', 'node', function (e) {{
    var p = e.target.position();
    saved[e.target.id()] = {{x: Math.round(p.x * 10) / 10, y: Math.round(p.y * 10) / 10}};
    e.target.addClass('moved'); save(saved);
  }});
  var side = document.getElementById('ogside');
  function esc(s) {{ return String(s).replace(/[&<>]/g, function (c) {{
    return {{'&':'&amp;','<':'&lt;','>':'&gt;'}}[c]; }}); }}
  function show(title, sub, props) {{
    var h = '<h3>' + esc(title) + '</h3><div class="osub">' + esc(sub) + '</div>';
    var keys = Object.keys(props || {{}});
    if (!keys.length) h += '<p class="placeholder">No further properties.</p>';
    keys.forEach(function (k) {{
      var v = props[k];
      if (v === null || v === undefined || v === '') return;
      if (typeof v === 'object') v = JSON.stringify(v);
      h += '<div class="oprop"><b>' + esc(k) + '</b><div>' + esc(v) + '</div></div>';
    }});
    side.innerHTML = h;
  }}
  cy.on('tap', 'node', function (e) {{
    cy.elements().removeClass('sel'); e.target.addClass('sel');
    var d = e.target.data();
    show(d.label, d.otype + ' · ' + d.oname, d.props);
  }});
  cy.on('tap', 'edge', function (e) {{
    cy.elements().removeClass('sel'); e.target.addClass('sel');
    var d = e.target.data();
    show(d.rel.replace(/_/g, ' '), d.source + ' \u2192 ' + d.target, d.props);
  }});
  cy.on('tap', function (e) {{ if (e.target === cy) cy.elements().removeClass('sel'); }});
  document.getElementById('og-fit').onclick = function () {{ cy.fit(undefined, 30); }};
  document.getElementById('og-reset').onclick = function () {{
    saved = {{}}; save(saved);
    cy.nodes().forEach(function (n) {{ n.removeClass('moved');
      var d = n.data('_pos'); if (d) n.position({{x: d.x, y: d.y}}); }});
    cy.fit(undefined, 30);
  }};
  }}
  if (document.readyState === 'loading') {{
    document.addEventListener('DOMContentLoaded', boot);
  }} else {{
    boot();
  }}
}})();
</script>"""


#: "Cited by" and the marks on cited content (R1, R2), shared by artifact and reading pages. A
#: cited cell is tinted AND carries a numbered link, so colour is never the only sign (N6).
CITED_CSS = """
  td.cited, th.cited { background:#ecfdf5; box-shadow:inset 0 -2px 0 #16a34a; }
  tr.cited > td { background:#f0fdf4; }
  h2.cited { color:#166534; }
  .cmark { display:inline-block; margin-left:5px; padding:0 6px; border-radius:8px; font-size:10px;
           font-weight:650; line-height:15px; color:#fff; background:#15803d; text-decoration:none;
           vertical-align:1px; text-transform:none; letter-spacing:0; white-space:nowrap; }
  .cmark:hover { background:#166534; }
  .cmark:focus-visible { outline:2px solid #1d4ed8; outline-offset:1px; }
  table.data tr:target > td, h2:target { background:#fef3c7; }
  /* the fixed key column is opaque (R11); these keep a cited or targeted key cell's tint */
  table.data tr.cited > td:first-child { background:#f0fdf4; }
  table.data tr > td.cited:first-child, table.data tr > th.cited:first-child { background:#ecfdf5; }
  table.data tr:target > td:first-child, table.data td:target:first-child { background:#fef3c7; }
  h3.cbh { font-size:13px; margin:16px 0 2px; color:var(--ink); }
  table.citedby { border-collapse:collapse; width:100%; table-layout:fixed; font-size:13px;
                  background:var(--panel); border:1px solid var(--line); margin:4px 0; }
  table.citedby th { text-align:left; font-size:10px; text-transform:uppercase; letter-spacing:.04em;
                     color:var(--muted); padding:6px 10px; border-bottom:1px solid var(--line); }
  table.citedby td { vertical-align:top; padding:7px 10px; border-bottom:1px solid var(--line);
                     overflow-wrap:anywhere; line-height:1.45; }
  table.citedby th:nth-child(1) { width:30%; }
  table.citedby th:nth-child(3) { width:22%; }
  table.citedby th:nth-child(4) { width:12%; }
  table.citedby tr:target td { background:#fef9c3; }
  ul.citedby { background:var(--panel); border:1px solid var(--line); border-radius:8px;
               padding:8px 12px 8px 30px; margin:4px 0; font-size:13px; line-height:1.45; }
  ul.citedby li { margin:5px 0; }
  .badge { display:inline-block; font-size:10px; text-transform:uppercase; letter-spacing:.04em;
           border:1px solid var(--line); border-radius:9px; padding:0 7px; color:var(--muted); }
  .badge.test { border-color:#16a34a; color:#166534; background:#f0fdf4; font-weight:650; }
"""


ARTIFACT_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
  :root {{ --bg:#f6f7f9; --panel:#fff; --ink:#1a1f2b; --muted:#6b7280; --line:#d9dee6; --accent:#2563eb; }}
  * {{ box-sizing:border-box; }}
  html,body {{ margin:0; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
               color:var(--ink); background:var(--bg); }}
  header {{ padding:10px 16px; background:var(--panel); border-bottom:1px solid var(--line); position:sticky; top:0; z-index:5; }}
  /* The header is sticky, so a link to a place on this page (a Ground's row or cell, Cited by,
     a mark's badge) would land under it. This keeps the target below a one-line header; the
     page script below sizes it to the header as it stands. */
  html {{ scroll-padding-top:68px; }}
  header h1 {{ font-size:15px; margin:0 0 2px; font-weight:650; }}
  header .sub {{ font-size:12px; color:var(--muted); }}
  .uplink {{ color:var(--accent); text-decoration:none; font-weight:600; }}
  .mbadge {{ display:inline-block; width:9px; height:9px; border-radius:50%; margin-right:4px; vertical-align:middle; }}
  main {{ max-width:940px; margin:0 auto; padding:18px 20px 60px; }}
  h2 {{ font-size:12px; text-transform:uppercase; letter-spacing:.05em; color:var(--muted);
        margin:26px 0 6px; padding-bottom:4px; border-bottom:1px solid var(--line); }}
  .prose {{ background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:12px 14px; line-height:1.5; font-size:14px; }}
  .prose p {{ margin:0 0 10px; }} .prose p:last-child {{ margin-bottom:0; }}
  .prose a, main a {{ color:var(--accent); }}
  .prose h3.mdh {{ font-size:14px; font-weight:650; margin:16px 0 6px; }}
  .prose h3.mdh:first-child {{ margin-top:0; }}
  .prose h4.mdh {{ font-size:13px; font-weight:650; color:var(--muted); margin:12px 0 5px; }}
  pre.code {{ background:var(--panel); border:1px solid var(--line); border-radius:8px;
              padding:12px 14px; overflow-x:auto; font-size:12px; line-height:1.45; margin:0; }}
  .cite-dead {{ border-bottom:1px dotted var(--muted); color:var(--muted); cursor:help; }}
  code {{ background:#eef1f5; padding:1px 4px; border-radius:4px; font-size:12px; }}
  .tablewrap {{ overflow-x:auto; background:var(--panel); border:1px solid var(--line); border-radius:8px; }}
  table.data {{ border-collapse:collapse; font-size:13px; width:100%; }}
  table.data th, table.data td {{ padding:5px 10px; border-bottom:1px solid var(--line); text-align:left; white-space:nowrap; }}
  table.data th {{ background:#f1f5f9; font-size:11px; text-transform:uppercase; letter-spacing:.04em; color:var(--muted); }}
  /* The row key stays in view while a wide table scrolls sideways (R11); opaque, so the cells
     passing under it do not show through. */
  table.data tr > :first-child {{ position:sticky; left:0; z-index:1; background:var(--panel);
                                  box-shadow:inset -1px 0 0 var(--line); }}
  table.data tr > th:first-child {{ background:#f1f5f9; z-index:2; }}
  table.data td:target {{ background:#fef3c7; outline:2px solid #d97706; }}
  .tabletools {{ display:flex; flex-wrap:wrap; align-items:center; gap:6px 10px; margin:4px 0 6px; }}
  .tabletools button {{ font:inherit; font-size:12px; padding:3px 9px; border:1px solid var(--line);
                        border-radius:6px; background:var(--panel); color:var(--ink); cursor:pointer; }}
  .tabletools button[aria-pressed="true"] {{ background:#e0e7ff; border-color:#6366f1; }}
  .tabletools button[aria-pressed="true"]::before {{ content:"\\2713  "; }}
  .tabletools button:focus-visible, .colpick summary:focus-visible,
  .colpick input:focus-visible {{ outline:2px solid var(--accent); outline-offset:2px; }}
  .colpick {{ font-size:12px; }}
  .colpick summary {{ cursor:pointer; color:var(--accent); }}
  .colpick .cp-list {{ display:flex; flex-wrap:wrap; gap:4px 12px; margin-top:6px; padding:8px 10px;
                        background:var(--panel); border:1px solid var(--line); border-radius:6px; }}
  .colpick label {{ white-space:nowrap; }}
  table.methods {{ border-collapse:collapse; font-size:13px; background:var(--panel);
                   border:1px solid var(--line); border-radius:8px; width:100%; }}
  table.methods th, table.methods td {{ padding:6px 10px; border-bottom:1px solid var(--line); text-align:left; vertical-align:top; }}
  /* A reference form often contains an example address, and an address is one unbroken token
     — a file path, a quote, a row key. Without this it runs off the right edge and is clipped,
     which loses exactly the part that says HOW to reach the content. Scoped to the LAST cell
     only: the method name and the groundable marker are short words in narrow columns, and
     break-anywhere turns "groundable" into a vertical stack of letters. */
  table.methods td:last-child {{ overflow-wrap:anywhere; word-break:break-word; }}
  /* Internal structure: the graph and a pane that reads the clicked element's properties.
     Side by side on a wide screen, stacked on a narrow one — the properties are prose and
     unreadable in a column 200px wide. */
  .ogwrap {{ display:flex; gap:12px; align-items:stretch; margin:10px 0 4px;
             border:1px solid var(--line); border-radius:8px; background:#fff; }}
  #og {{ flex:1 1 62%; min-width:0; height:460px; background:#fff; border-radius:8px 0 0 8px; }}
  #ogside {{ flex:0 0 34%; max-width:380px; border-left:1px solid var(--line);
             padding:10px 12px; overflow:auto; max-height:460px; font-size:13px; }}
  #ogside h3 {{ margin:2px 0 2px; font-size:14px; }}
  #ogside .osub {{ color:var(--muted); font-size:11px; margin-bottom:8px;
                   font-family:ui-monospace,SFMono-Regular,Menlo,monospace; overflow-wrap:anywhere; }}
  #ogside .oprop {{ margin:0 0 9px; }}
  #ogside .oprop b {{ display:block; font-size:11px; text-transform:uppercase;
                      letter-spacing:.04em; color:var(--muted); }}
  #ogside .oprop div {{ overflow-wrap:anywhere; }}
  #ogside .placeholder {{ color:var(--muted); }}
  .oglegend {{ display:flex; flex-wrap:wrap; gap:10px; font-size:11px; color:var(--muted);
               margin:6px 0; }}
  .olg {{ display:inline-flex; align-items:center; gap:4px; }}
  .osw {{ width:11px; height:11px; border-radius:3px; display:inline-block; }}
  .oln {{ width:16px; height:3px; border-radius:2px; display:inline-block; }}
  .ogtools {{ display:flex; gap:8px; align-items:center; margin-bottom:14px; }}
  .ogtools button {{ font-size:12px; padding:3px 9px; border:1px solid var(--line);
                     background:#fff; border-radius:6px; cursor:pointer; }}
  .ogtools button:hover {{ background:#eef1f5; }}
  @media (max-width: 900px) {{
    .ogwrap {{ flex-direction:column; }}
    #ogside {{ max-width:none; border-left:0; border-top:1px solid var(--line); max-height:300px; }}
  }}
  table.methods td:first-child, table.methods td:nth-child(2) {{ white-space:nowrap; }}
  .yes {{ color:#15803d; font-weight:650; }} .no {{ color:#b45309; font-weight:650; }}
  .hint {{ font-size:12px; color:var(--muted); }}
  .banner {{ background:#fff7ed; border-left:3px solid #d97706; color:#7c2d12; padding:8px 12px;
             border-radius:6px; font-size:13px; margin-bottom:8px; }}
  .finding {{ margin-top:6px; padding:6px 9px; border-radius:6px; font-size:13px;
              background:#fff7ed; border-left:3px solid #d97706; color:#7c2d12; }}
  .finding.fail {{ background:#fef2f2; border-left-color:#dc2626; color:#7f1d1d; }}
  mark {{ background:#dcfce7; border-bottom:2px solid #16a34a; padding:1px 0; }}
  mark:target {{ background:#fef08a; border-bottom-color:#d97706; }}
  ul {{ padding-left:20px; }}
{cited_css}
{round_css}
</style>
</head>
<body>
<header>
  <h1>{title}</h1>
  <div class="sub"><b>{atype}</b> <code>{name}</code> &middot;
    <span class="mbadge" style="background:{member_color}"></span><b>{member}</b> &middot; {created}
    &middot; <a href="index.html" class="uplink">&uarr; community record</a></div>
</header>
<main>{body}</main>
<!-- Cytoscape is needed by the internal-structure graph that the body may emit.
     It is loaded HERE, before the page script, and the graph defers itself to
     DOMContentLoaded because its own <script> is emitted inside <main> above. -->
<script src="{cyto_src}"></script>
<script src="vendor/cytoscape-svg.js"></script>
<script>
/* Wide tables (R11): put the stored column order back, or the cited-first one; hide columns
   from the picker; and keep a cell a link lands on clear of the fixed key column. Cells are
   sorted by data-c, their column's place in the stored order. Runs before the header's
   script below, which re-places a link target with both paddings in force. */
(function () {{
  function cells(tr) {{
    return [].filter.call(tr.children, function (c) {{ return c.hasAttribute('data-c'); }});
  }}
  function arrange(table, order) {{
    var rank = {{}};
    order.forEach(function (c, i) {{ rank[c] = i; }});
    function at(c) {{ var r = rank[c.dataset.c]; return r === undefined ? 1e6 + +c.dataset.c : r; }}
    [].forEach.call(table.rows, function (tr) {{
      var cs = cells(tr);
      if (cs.length < 2) return;
      cs.sort(function (a, b) {{ return at(a) - at(b); }});
      cs.forEach(function (c) {{ tr.appendChild(c); }});
    }});
  }}
  // A control's table is the one right after it. Two tables share an id when properties
  // share one Content method, so the id cannot be trusted to find the right one.
  function tableAfter(el) {{
    var tools = el.closest('.tabletools'), wrap = tools && tools.nextElementSibling;
    return wrap ? wrap.querySelector('table.data') : null;
  }}
  [].forEach.call(document.querySelectorAll('button.colorder'), function (b) {{
    var table = tableAfter(b);
    if (!table) return;
    var shown = table.dataset.order.split(',').map(Number);
    var stored = shown.slice().sort(function (x, y) {{ return x - y; }});
    b.addEventListener('click', function () {{
      var original = b.getAttribute('aria-pressed') !== 'true';
      arrange(table, original ? stored : shown);
      b.setAttribute('aria-pressed', original ? 'true' : 'false');
    }});
  }});
  [].forEach.call(document.querySelectorAll('details.colpick'), function (d) {{
    var table = tableAfter(d), n = d.querySelector('.cp-n');
    if (!table) return;
    d.addEventListener('change', function (e) {{
      var box = e.target;
      if (!box.matches || !box.matches('input[data-c]')) return;
      [].forEach.call(table.querySelectorAll('[data-c="' + box.dataset.c + '"]'), function (c) {{
        c.hidden = !box.checked;
      }});
      n.textContent = String(1 + d.querySelectorAll('input[data-c]:checked').length);
    }});
  }});
  // A link to a cell, or a column, the picker has hidden shows that column again: a hidden
  // cell is out of the page, so the link would otherwise go nowhere and say nothing.
  function reveal(scroll) {{
    var id = null;
    try {{ id = decodeURIComponent(location.hash.slice(1)); }} catch (e) {{ return; }}
    var t = id && document.getElementById(id);
    if (!t || !t.hidden || !t.hasAttribute('data-c')) return;
    var wrap = t.closest('.tablewrap'), tools = wrap && wrap.previousElementSibling;
    var box = tools && tools.querySelector('.colpick input[data-c="' + t.dataset.c + '"]');
    if (!box) return;
    box.checked = true;
    box.dispatchEvent(new Event('change', {{ bubbles: true }}));
    if (scroll) t.scrollIntoView();
  }}
  reveal(false);
  window.addEventListener('hashchange', function () {{ reveal(true); }});
  [].forEach.call(document.querySelectorAll('.tablewrap'), function (w) {{
    var key = w.querySelector('table.data tr > :first-child');
    function pad() {{ if (key) w.style.scrollPaddingLeft = (key.offsetWidth + 8) + 'px'; }}
    pad();
    window.addEventListener('resize', pad);
  }});
}})();
/* Keep link targets clear of the sticky header: size the scroll padding to the header, which
   grows when a long title wraps, and re-place a target the page was opened at, since the
   browser scrolled to it before this ran. */
(function () {{
  var header = document.querySelector('header'), root = document.documentElement;
  function pad() {{ root.style.scrollPaddingTop = (header.offsetHeight + 12) + 'px'; }}
  pad();
  window.addEventListener('resize', pad);
  var id = null;
  try {{ id = decodeURIComponent(location.hash.slice(1)); }} catch (e) {{ /* malformed */ }}
  var target = id && document.getElementById(id);
  if (target) target.scrollIntoView();
}})();
/* Live reload while the record is growing. serve.py answers /__build with the current
   build number; a static host does not, and the fetch simply fails and stops. Nothing
   about the page depends on this — the compiled HTML is complete on its own. */
(function () {{
  var seen = null;
  function poll() {{
    fetch('__build', {{cache: 'no-store'}}).then(function (r) {{ return r.json(); }})
      .then(function (b) {{
        if (seen !== null && b.build !== seen) {{ location.reload(); return; }}
        seen = b.build; setTimeout(poll, 3000);
      }}).catch(function () {{ /* not served by serve.py; stop polling */ }});
  }}
  setTimeout(poll, 3000);
}})();
</script>
</body>
</html>
"""
