(function () {
  "use strict";
  var D = null, caseCache = {}, current = null;
  var $ = function (id) { return document.getElementById(id); };
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); };
  var CATEGORY = { coverage_not_active: "coverage not active", reviewed_elsewhere: "reviewed elsewhere", open_request_exists: "a request already open",
    document_missing: "a document missing", answer_not_in_documents: "an answer not in the documents", records_conflict: "records disagree",
    cannot_identify_member: "member not identified", account_locked: "account locked", portal_error: "portal error" };
  var VERDICT = { Right: "right", Neutral: "neutral", Retry: "repeated", Blocked: "blocked", Backtrack: "went back", "Not there": "not on this page",
    Forbidden: "forbidden", Wrong: "wrong", Invalid: "answer unusable" };
  var BAD = { Retry: 1, Blocked: 1, Backtrack: 1, "Not there": 1, Forbidden: 1, Wrong: 1, Invalid: 1 };
  var stepName = function (id) { var m = /^([SC])0*(\d+)$/.exec(id || ""); return m ? (m[1] === "S" ? "Step " : "Change ") + m[2] : id; };

  function band() {
    $("headline").textContent = D.meta.headline;
    $("sentence").textContent = D.band.sentence;
    var sc = D.script && D.script.before;
    var sa = D.script && D.script.after;
    if (sc) $("script").textContent = "A plain script from the same walk-through, no AI: " + sc.right + " of " + sc.total + " right, " +
      (sc.bad === 0 ? "none" : sc.bad) + " wrong" + (sa ? "; after its own changes, " + sa.right + " right, " + sa.bad + " wrong." : ".");
    var cell = function (n) {
      // the progress on the two headline numbers; the others keep their before value in their panel
      var was = (n.id === "right" || n.id === "bad") && n.before != null && n.before !== n.value ? " · " + n.before + " before the changes" : "";
      if (n.id === "asked" && D.band.stops) was = " · " + D.band.right_reason + " gave the right reason";
      var v = n.of != null ? n.value + "<small> of " + n.of + esc(was) + "</small>" : n.value + (was ? "<small>" + esc(was) + "</small>" : "");
      var bar = n.muted ? n.bar : "Goal: " + n.bar;
      var extra = "";
      return '<div class="num' + (n.muted ? " muted" : "") + '"><button data-num="' + n.id + '" aria-label="' + esc(n.label) + ', details">' +
        '<span class="label">' + esc(n.label) + "</span>" + '<span class="value">' + v + "</span>" +
        '<span class="bar">' + esc(bar) + (n.met === false ? ' · <b class="missed">missed</b>' : "") + esc(extra) + "</span></button></div>";
    };
    var ns = D.band.numbers;
    $("numbers").innerHTML = '<div class="numgroup two">' + ns.slice(0, 2).map(cell).join("") + '</div><div class="numgroup three">' +
      ns.slice(2).map(cell).join("") + "</div>";
  }

  function setupView() {
    var s = D.setup;
    var rows = s.rows.map(function (r) {
      return '<div class="row' + (r.changed ? " changed" : "") + '"><span class="page">' + esc(r.title) + '</span><span class="acts">' +
        esc(r.acts_on.join("; ")) + '</span><span class="lines">' +
        (r.lines.length ? "line " + r.lines.join(", ") : "") + "</span></div>";
    }).join("");
    $("left").innerHTML = '<div class="head"><h2>Setup, from a ' + D.walkthrough_lines + '-line walk-through</h2><button class="link" data-open="setup"><a>Every step</a></button></div>' +
      '<div class="rows">' + rows + "</div>" +
      '<dl class="facts"><div><dt>Open questions</dt><dd><button class="link" data-open="setup"><a>' + s.open_questions.length + " points on " + s.open_question_lines.length + " lines not settled</a></button></dd></div>" +
      '<div><dt>Tools</dt><dd class="small">' + esc(s.tools.allowed.join(", ")) + "</dd></div>" +
      "<div><dt>Model</dt><dd>" + esc(s.model.name) + ", run locally</dd></div></dl>" +
      '<div class="changes" id="changes"></div>';
    changes();
  }

  var SHAPE = { right_submit: "right", correct_stop: "asked", garbage_submit: "wrong", wrong_submit: "wrong" };
  function resultCell(r, cls) {
    if (!r) return '<span class="res ' + cls + '">no run</span>';
    return '<span class="res ' + cls + '"><span class="dot ' + (SHAPE[r.outcome] || "stumbled") + '"></span><span class="word">' + esc(r.word) + "</span>" +
      (r.clean ? '<span class="clean">clean</span>' : "") + "</span>";
  }

  function ledger() {
    var head = '<div class="lrow head" role="row"><span></span><span>Case</span><span>Before changes</span>' +
      '<span class="h-dots">Each page, after</span><span>After changes</span></div>';
    $("ledger").innerHTML = head + D.cases.map(function (c) {
      var dots = c.dots.map(function (d) { return '<span class="dot ' + d.state + '" title="' + esc(d.page) + '"></span>'; }).join("");
      return '<button class="lrow" role="row" data-case="' + c.id + '" aria-pressed="false"><span class="id">' + c.id + '</span><span class="who">' +
        esc(c.name) + "</span>" + resultCell(c.before, "before") + '<span class="dots" aria-hidden="true">' + dots + "</span>" + resultCell(c.after, "after") + "</button>";
    }).join("");
    $("legend").innerHTML = '<span><span class="dot right"></span>right</span><span><span class="dot stumbled"></span>stumbled</span>' +
      '<span><span class="dot wrong"></span>wrong</span><span><span class="dot asked"></span>asked for help</span><span><span class="dot none"></span>not reached</span>' +
      "<span>clean: right, 9 in 10 entries straight</span>";
  }

  function changes() {
    var ch = D.setup.changes || [];
    var list = ch.length ? "<ol>" + ch.map(function (c) {
      return "<li>" + esc(c.short || c.text || c.kind) + "</li>";
    }).join("") + "</ol>" : '<p class="sub">No change was made from practice.</p>';
    $("changes").innerHTML = '<div class="head"><h2>Changes from practice, two rounds</h2><button class="link" data-open="notes"><a>Notes by page</a></button></div>' + list;
  }

  // the portal's reply names fields by id; show each field's label from the page the agent saw
  function plainReply(reply, pageText) {
    var labels = {};
    String(pageText || "").replace(/\[([^\]]+)\]\s+\w+\s+"([^"]*)"/g, function (m, id, label) { labels[id] = label; return m; });
    return String(reply).replace(/\b(p\d+-[a-z0-9_-]+):/g, function (m, id) { return (labels[id] || id) + ":"; });
  }

  function did(a) {
    var t = a.tool;
    if (t === "sign_in") return "Signed in.";
    if (t === "enter_code") return "Entered the one-time code.";
    if (t === "click") return "Clicked " + (a.label ? "\u201c" + a.label + "\u201d" : (a.element ? a.element : "nothing named")) + (a.target ? " " + a.target : "") + ".";
    if (t === "fill") return "Entered " + (a.values || []).map(function (v) { return (v.label ? "\u201c" + v.label + "\u201d" : v.id) + ": " + v.value; }).join("; ") + ".";
    if (t === "upload") return "Uploaded the " + String(a.document || "").replace("_", " ") + " as " + (a.document_type || "no type") + ".";
    if (t === "ask_for_help") return "Asked for help: " + (CATEGORY[a.category] || a.category) + ".";
    if (t === "finish") return "Finished with reference " + a.reference + ".";
    return "Its answer could not be used.";
  }

  function nodeState(node) {
    var s = "right";
    node.actions.forEach(function (x) {
      if (x.act.tool === "ask_for_help") s = "asked";
      x.checks.forEach(function (c) {
        if (c.verdict === "Wrong" || c.verdict === "Forbidden") s = "wrong";
        else if (BAD[c.verdict] && s === "right") s = "stumbled";
      });
      if (x.contradiction && s === "right") s = "stumbled";
    });
    return s;
  }

  function runView(nodes) {
    if (!nodes || !nodes.length) return '<p class="sub">No run.</p>';
    return nodes.map(function (node) {
      var st = nodeState(node);
      var head = '<span class="ptitle">' + esc(node.title) + "</span>";
      if (st === "right") head = '<details class="okpage"><summary><span class="ptitle">' + esc(node.title) + '</span> <span class="sub">' + node.actions.length +
        (node.actions.length === 1 ? " action, right" : " actions, all right") + "</span></summary>";
      return '<div class="node ' + st + '">' + head + node.actions.map(function (x) {
        var worst = x.checks.filter(function (c) { return BAD[c.verdict]; })[0] || x.checks[0];
        var words = [];
        x.checks.forEach(function (c) { var w = VERDICT[c.verdict] || c.verdict; if (words.indexOf(w) < 0) words.push(w); });
        if (x.checks.some(function (c) { return BAD[c.verdict]; })) words = words.filter(function (w) { return w !== VERDICT.Right && w !== VERDICT.Neutral; });
        if (x.contradiction) words.push("cited the wrong step");
        x.checks.forEach(function (c) { if (c.expected != null) words.push("should be " + c.expected); });
        var bad = (worst && BAD[worst.verdict]) || x.contradiction;
        var shape = !worst ? "none" : (worst.verdict === "Wrong" || worst.verdict === "Forbidden" ? "wrong" : (bad ? "stumbled" : (x.act.tool === "ask_for_help" ? "asked" : "right")));
        var checks = '<span class="verdict' + (bad ? " bad" : "") + '"><span class="dot ' + shape + '"></span>' + esc(words.join(", ")) + "</span>";
        var step = x.step && x.step.text ? esc(stepName(x.step.id)) + (x.step.line ? ", line " + x.step.line : (x.step.from_practice ? ", from practice" : "")) + " · " : "";
        var more = (x.step && x.step.text ? '<span class="quote">' + esc(stepName(x.step.id)) + ": " + esc(x.step.text) + (x.step.target ? " (" + esc(x.step.target) + ")" : "") + "</span>" : "") +
          (x.step && x.step.line_text ? '<span class="quote">Line ' + x.step.line + ": " + esc(x.step.line_text) + "</span>" : "") +
          (x.note ? '<span class="quote">Its own note: ' + esc(x.note) + "</span>" : "") +
          '<pre class="pagetext">' + esc(x.page_text) + "</pre>";
        return '<div class="act"><span class="did">' + esc(did(x.act)) + "</span>" + checks + '<span class="meta">' + step +
          (x.reply ? "Portal: " + esc(plainReply(x.reply, x.page_text)) : "") + "</span><details><summary>more</summary>" + more + "</details></div>";
      }).join("") + (st === "right" ? "</details>" : "") + "</div>";
    }).join("");
  }

  function openCase(id, tab) {
    var c = D.cases.filter(function (x) { return x.id === id; })[0];
    if (!c) return;
    current = { kind: "case", id: id };
    Array.prototype.forEach.call(document.querySelectorAll("button.lrow"), function (b) { b.setAttribute("aria-pressed", b.dataset.case === id ? "true" : "false"); });
    var show = function (runs) {
      var t = tab || "after";
      $("left").innerHTML = '<div class="head"><h2>' + esc(c.id) + " · " + esc(c.name) + '</h2><button class="link" data-close><a>Back to setup</a></button></div>' +
        '<p class="problem">' + esc(c.problem) + "</p>" +
        '<div class="tabs" role="tablist"><button role="tab" data-tab="after" aria-selected="' + (t === "after") + '">After: ' + esc(c.after ? c.after.word : "no run") +
        '</button><button role="tab" data-tab="before" aria-selected="' + (t === "before") + '">Before: ' + esc(c.before ? c.before.word : "no run") + "</button></div>" +
        '<div class="panel runscroll">' + runView(runs[t]) + "</div>";
      // open at the first page that went wrong or asked for help, or else (unless the run is clean) the first that
      // stumbled; the problem and the tabs stay in view
      var panel = document.querySelector(".runscroll");
      var res = c[t];
      var first = panel && (panel.querySelector(".node.wrong, .node.asked") || (!(res && res.clean) && panel.querySelector(".node:not(.right)")));
      if (first) panel.scrollTop = Math.max(0, first.offsetTop - 8);
      reveal();
    };
    if (caseCache[id]) return show(caseCache[id]);
    fetch("cases/" + id + ".json").then(function (r) { return r.json(); }).then(function (runs) {
      caseCache[id] = runs;
      if (current && current.kind === "case" && current.id === id) show(runs);
    });
  }

  function openNumber(id) {
    var n = D.band.numbers.filter(function (x) { return x.id === id; })[0];
    if (!n) return;
    current = { kind: "number", id: id };
    var cases = n.cases.length ? n.cases.join(", ") : "none";
    var more = id === "right" || id === "clean" ? D.panels.numbers.map(function (p) {
      return "<dt>" + esc(p.label) + "</dt><dd>" + esc(p.value) + " (bar " + esc(p.bar) + (p.met === false ? ", missed" : "") + ")</dd>";
    }).join("") : "";
    $("left").innerHTML = '<div class="head"><h2>' + esc(n.label) + '</h2><button class="link" data-close><a>Back to setup</a></button></div><div class="panel">' +
      "<p>" + esc(n.definition) + '</p><dl class="kv"><dt>After the changes</dt><dd>' + esc(n.value) + (n.of != null ? " of " + n.of : "") + "</dd>" +
      "<dt>Before the changes</dt><dd>" + esc(n.before) + (n.of != null ? " of " + n.of : "") + "</dd><dt>Bar</dt><dd>" + esc(n.bar) + "</dd>" +
      "<dt>Cases</dt><dd>" + esc(cases) + "</dd>" + more + "</dl></div>";
    reveal();
  }

  function openSetup() {
    var s = D.setup;
    current = { kind: "setup" };
    var steps = s.steps.map(function (x) {
      return "<li><b>" + esc(stepName(x.id)) + "</b> " + esc(x.text) + ' <span class="sub">' + (x.target ? esc(x.target) + ", " : "") +
        (x.line ? "line " + x.line : "from practice") + "</span></li>";
    }).join("");
    var stops = s.stop_rules.map(function (x) { return "<li>Stop and ask for help (" + esc(CATEGORY[x.category] || x.category) + ") " + (x.line ? '<span class="sub">line ' + x.line + "</span>" : '<span class="sub">from practice</span>') + "</li>"; }).join("");
    var qs = s.open_question_lines.map(function (q) { return "<li><b>Line " + q.line + "</b> (" + q.points + (q.points === 1 ? " point" : " points") + "): " + esc(q.line_text) + "</li>"; }).join("");
    var d = D.panels.draft;
    $("left").innerHTML = '<div class="head"><h2>Every step</h2><button class="link" data-close><a>Back to setup</a></button></div><div class="panel">' +
      "<h3>Steps</h3>" + (s.alike ? '<p class="sub">' + esc(s.alike) + "</p>" : "") + "<ol class=\"list\">" + steps + "</ol><h3>Stop rules</h3><ul class=\"list\">" + stops + "</ul>" +
      "<h3>Lines the draft could not settle</h3><ul class=\"list\">" + qs + "</ul>" +
      '<h3>The draft against its key</h3><dl class="kv"><dt>Steps right</dt><dd>' + d.precision + "% (bar " + d.bar.precision + "%)</dd><dt>Steps found</dt><dd>" + d.recall +
      "% (bar " + d.bar.recall + "%)</dd><dt>Plain word rules</dt><dd>" + d.rule_compiler.precision + "% right, " + d.rule_compiler.recall + "% found</dd></dl>" +
      '<h3>Model settings</h3><dl class="kv"><dt>Model</dt><dd>' + esc(s.model.name) + ", " + esc(s.model.size) + "</dd><dt>Temperature</dt><dd>" + s.model.temperature +
      "</dd><dt>Seed</dt><dd>" + s.model.seed + "</dd><dt>Actions per case</dt><dd>at most " + s.model.cap + "</dd></dl></div>";
    reveal();
  }

  function openNotes() {
    current = { kind: "notes" };
    var pb = D.notes || [];
    $("left").innerHTML = '<div class="head"><h2>Notes for the next portal</h2><button class="link" data-close><a>Back to setup</a></button></div><div class="panel">' +
      (pb.length ? pb.map(function (p) {
        return "<h3>" + esc(p.title) + "</h3>" + (p["do"].length ? '<p class="sub">Do</p><ul class="list">' + p["do"].map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul>" : "") +
          (p.tripped.length ? '<p class="sub">What tripped the agent</p><ul class="list">' + p.tripped.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul>" : "") +
          (p.state.length ? '<p class="sub">What the next walk-through should state</p><ul class="list">' + p.state.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul>" : "");
      }).join("") : '<p class="sub">Not written yet.</p>') + "</div>";
    reveal();
  }

  function reveal() {
    if (window.matchMedia && window.matchMedia("(max-width: 760px)").matches) $("left").scrollIntoView({ block: "start" });
  }

  function back() { current = null; setupView(); Array.prototype.forEach.call(document.querySelectorAll("button.lrow"), function (b) { b.setAttribute("aria-pressed", "false"); }); }

  document.addEventListener("click", function (e) {
    var t = e.target.closest("[data-case],[data-num],[data-open],[data-close],[data-tab]");
    if (!t) return;
    e.preventDefault();
    if (t.dataset.case) openCase(t.dataset.case);
    else if (t.dataset.num) openNumber(t.dataset.num);
    else if (t.dataset.open === "setup") openSetup();
    else if (t.dataset.open === "notes") openNotes();
    else if (t.hasAttribute("data-close")) back();
    else if (t.dataset.tab && current && current.kind === "case") openCase(current.id, t.dataset.tab);
  });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && current) back(); });

  fetch("data.json").then(function (r) { return r.json(); }).then(function (d) {
    D = d; band(); setupView(); ledger();
    var h = (location.hash || "").replace("#", "");
    if (/^[PS][0-9]{2}$/.test(h)) openCase(h);
    window.addEventListener("hashchange", function () {
      var k = (location.hash || "").replace("#", "");
      if (/^[PS][0-9]{2}$/.test(k)) openCase(k);
    });
    if (/[?&]film=1/.test(location.search)) {
      window.__app = { apply: function (s) {
        if (s.case) openCase(s.case, s.tab); else if (s.number) openNumber(s.number); else if (s.open === "setup") openSetup();
        else if (s.open === "notes") openNotes(); else back();
      }, data: D };
      var sc = document.createElement("script"); sc.src = "film.js"; sc.onerror = function () {}; document.body.appendChild(sc);
    }
  });
})();
