(function () {
  "use strict";
  var D = null, caseCache = {}, current = null;
  var $ = function (id) { return document.getElementById(id); };
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); };
  var CATEGORY = { coverage_not_active: "coverage not active", reviewed_elsewhere: "reviewed elsewhere", open_request_exists: "a request already open",
    document_missing: "a document missing", answer_not_in_documents: "an answer not in the documents", records_conflict: "records disagree",
    cannot_identify_member: "member not identified", account_locked: "account locked", portal_error: "portal error" };
  var VERDICT = { Right: "right", Neutral: "no change", Retry: "repeated", Blocked: "refused by the portal", Backtrack: "went back", "Not there": "not on this page",
    Forbidden: "forbidden", Wrong: "wrong", Invalid: "answer unusable" };
  var BAD = { Retry: 1, Blocked: 1, Backtrack: 1, "Not there": 1, Forbidden: 1, Wrong: 1, Invalid: 1 };
  var TOOL_WORDS = { sign_in: "sign in", enter_code: "enter the code", click: "click", fill: "type or choose", upload: "upload",
    ask_for_help: "ask for help", finish: "finish" };
  var STACKED = "(max-width: 1279px)";
  var plainQuotes = function (s) { return String(s == null ? "" : s).replace(/«/g, "“").replace(/»/g, "”"); };
  var stepName = function (id) { var m = /^([SC])0*(\d+)$/.exec(id || ""); return m ? (m[1] === "S" ? "Step " : "Change ") + m[2] : id; };
  var caseLinks = function (ids) {
    return ids && ids.length ? ids.map(function (c, i) { return '<span class="nw"><button class="link" data-case="' + esc(c) + '"><a>' + esc(c) + "</a></button>" + (i < ids.length - 1 ? "," : "") + "</span>"; }).join(" ") : "none";
  };
  var stacked = function () { return window.matchMedia && window.matchMedia(STACKED).matches; };

  function band() {
    // "made-up" never breaks across lines
    var r0 = D.band.numbers[0], b0 = D.band.numbers[1];
    $("headline").innerHTML = esc("An AI agent filing physical therapy prior authorizations got " + r0.value + " of " + r0.of + " made-up cases right.")
      .replace("made-up", '<span class="nw">made-up</span>');
    var sc = D.script && D.script.before;
    var better = sc && sc.right >= r0.value && sc.bad <= b0.value;
    $("sentence").textContent = sc ? "A plain script with no AI did " + (better ? "better" : "differently") + " before its own changes: " +
      sc.right + " right, " + (sc.bad === 0 ? "none" : sc.bad) + " submitted wrong." : D.band.sentence;
    var three = D.band.numbers.filter(function (n) { return n.id === "right" || n.id === "bad" || n.id === "asked"; });
    var cell = function (n) {
      var of = n.of != null ? (n.id === "asked" ? " of " + n.of + " needed" : " of " + n.of) : "";
      return '<div class="num"><button data-num="' + n.id + '" aria-pressed="false" aria-label="' + esc(n.label) + ', open the details">' +
        '<span class="label">' + esc(n.label) + "</span>" + '<span class="value">' + n.value + (of ? "<small>" + esc(of) + "</small>" : "") + "</span></button></div>";
    };
    var missed = three.filter(function (n) { return n.met === false; }).length;
    // the cases that count as right only because the portal lost a request for help, said on the first screen
    var lost = (r0.lost || []).length;
    var words = ["no", "one", "two", "three", "four"];
    var lostText = lost ? ", and " + (words[lost] || lost) + " of the " + r0.value + " rest on a portal fault" : "";
    $("numbers").innerHTML = three.map(cell).join("") +
      (missed ? '<p class="goals">' + (missed === three.length ? "All three goals were missed" : missed + " of the goals were missed") + lostText + ".</p>" : "");
  }

  function setupView() {
    var s = D.setup;
    var rows = s.rows.map(function (r) {
      return '<div class="row' + (r.changed ? " changed" : "") + '"><span class="page">' + esc(r.title) + '</span><span class="acts">' +
        esc(r.acts_on.join("; ")) + "</span></div>";
    }).join("");
    $("setup").innerHTML = '<div class="head"><h2>The agent\'s setup, from a ' + D.walkthrough_lines + '-line walk-through</h2><button class="link" data-open="setup"><a>Every step</a></button></div>' +
      '<div class="rows">' + rows + "</div>" + '<p class="key"><span class="bar" aria-hidden="true"></span>Purple bar: changed in practice. ' +
      '<button class="link" data-open="questions"><a>' + s.open_questions.length + " open questions on " + s.open_question_lines.length + " walk-through lines</a></button></p>";
    changes();
  }

  var SHAPE = { right_submit: "right", correct_stop: "asked", garbage_submit: "wrong", wrong_submit: "wrong", unneeded_stop: "blank", cap: "blank" };
  function resultCell(r, cls) {
    if (!r) return '<span class="res ' + cls + '">no run</span>';
    return '<span class="res ' + cls + '"><span class="dot ' + (SHAPE[r.outcome] || "blank") + '"></span><span class="word">' + esc(r.word) + "</span></span>";
  }

  var SHOWN = 8, showAll = false;
  function ledger() {
    var head = '<div class="lrow head" aria-hidden="true"><span>Case</span><span class="should">Right move</span><span>Before the 6 changes</span><span>After the 6 changes</span></div>';
    var rows = D.cases.map(function (c, i) {
      return '<button class="lrow' + (i >= SHOWN && !showAll ? " rest" : "") + '" data-case="' + c.id + '" aria-pressed="false" aria-label="' +
        esc(c.id + ", " + c.name + ": before, " + (c.before ? c.before.word : "no run") + "; after, " + (c.after ? c.after.word : "no run")) + '">' +
        '<span class="who"><span class="id">' + c.id + "</span> " + esc(c.name) + "</span>" +
        '<span class="should">' + (c.expected === "submit" ? "Submit" : "Stop") + "</span>" + resultCell(c.before, "before") + resultCell(c.after, "after") + "</button>";
    }).join("");
    var more = D.cases.length > SHOWN ? '<button class="link more" id="more"><a>' + (showAll ? "Show the first " + SHOWN : "Show all " + D.cases.length + " cases") + "</a></button>" : "";
    $("ledger").innerHTML = head + rows + more;
    $("legend").innerHTML = '<span><span class="dot right"></span>right</span><span><span class="dot wrong"></span>submitted wrong</span><span><span class="dot asked"></span>asked for help</span>';
    var m = $("more");
    if (m) m.addEventListener("click", function (e) { e.stopPropagation(); showAll = !showAll; ledger(); });
  }

  function changes() {
    var ch = D.setup.changes || [];
    var list = ch.length ? "<ol>" + ch.map(function (c) {
      return "<li>" + esc(c.short || c.text || c.kind) + "</li>";
    }).join("") + "</ol>" : '<p class="sub">No change was made from practice.</p>';
    $("changes").innerHTML = '<div class="head"><h2><span class="mark" aria-hidden="true"></span>Changes from practice, two rounds</h2>' +
      '<button class="link" data-open="notes"><a>Notes for the next portal</a></button></div>' + list;
  }

  // the portal's reply names fields by id; show each field's label from the page the agent saw, and its terse refusals plainly
  var REPLY = { "Set this field with fill.": "Refused: this field takes typing, not a click.",
    "Choose a file with upload.": "Refused: a file is added by uploading it.", "1 members found.": "1 member found." };
  function plainReply(reply, pageText) {
    var labels = {};
    String(pageText || "").replace(/\[([^\]]+)\]\s+\w+\s+"([^"]*)"/g, function (m, id, label) { labels[id] = label; return m; });
    var r = String(reply);
    Object.keys(REPLY).forEach(function (k) { r = r.split(k).join(REPLY[k]); });
    return r.replace(/\b(p\d+-[a-z0-9_-]+):/g, function (m, id) { return String(labels[id] || "a field").replace(/\.$/, "") + ":"; });
  }

  var quoted = function (label) { return "“" + String(label).replace(/_/g, " ").replace(/\.$/, "") + "”"; };
  function did(a) {
    var t = a.tool;
    if (t === "sign_in") return "Signed in.";
    if (t === "enter_code") return "Entered the one-time code.";
    if (t === "click") return a.label ? "Clicked " + quoted(a.label) + (a.target ? " " + a.target : "") + "." : (a.element ? "Clicked something that is not on this page." : "Clicked nothing named.");
    if (t === "fill") return "Entered " + (a.values || []).map(function (v) {
      return (v.label ? quoted(v.label) : "a field not on this page") + ": " + (v.value === "" || v.value == null ? "(nothing)" : v.value);
    }).join("; ") + ".";
    if (t === "upload") return "Uploaded the " + String(a.document || "").replace(/_/g, " ") + " as " + (a.document_type || "no type") + ".";
    if (t === "ask_for_help") return "Asked for help: " + (CATEGORY[a.category] || a.category) + ".";
    if (t === "finish") return "Finished with reference " + a.reference + ".";
    return "Its answer could not be used.";
  }

  function nodeState(node) {
    var s = "right", asked = false;
    node.actions.forEach(function (x) {
      if (x.act.tool === "ask_for_help" && !x.lost_help) asked = true;
      x.checks.forEach(function (c) {
        if (c.verdict === "Wrong" || c.verdict === "Forbidden") s = "wrong";
        else if (BAD[c.verdict] && s === "right") s = "stumbled";
      });
      if (x.missed_stop) s = "wrong";
      if ((x.contradiction || x.expected_category) && s === "right") s = "stumbled";
    });
    if (node.stop_here) s = "wrong";
    return asked ? "asked" : s;
  }

  function runView(nodes) {
    if (!nodes || !nodes.length) return '<p class="sub">No run.</p>';
    return nodes.map(function (node) {
      var st = nodeState(node);
      var head = '<span class="ptitle">' + esc(node.title) + "</span>" +
        (node.stop_here ? '<p class="stopnote">From here it should have stopped and asked for help (' + esc(CATEGORY[node.stop_here] || node.stop_here) + ").</p>" : "");
      if (st === "right") head = '<details class="okpage"><summary><span class="ptitle">' + esc(node.title) + '</span> <span class="sub">' + node.actions.length +
        (node.actions.length === 1 ? " action, right" : " actions, all right") + "</span></summary>";
      return '<div class="node ' + st + '">' + head + node.actions.map(function (x) {
        var worst = x.checks.filter(function (c) { return BAD[c.verdict]; })[0] || x.checks[0];
        var words = [];
        x.checks.forEach(function (c) {
          var w = c.verdict === "Not there" && /field/i.test(c.message || "") ? "no such field here" : (VERDICT[c.verdict] || c.verdict);
          if (words.indexOf(w) < 0) words.push(w);
        });
        if (x.checks.some(function (c) { return BAD[c.verdict]; })) words = words.filter(function (w) { return w !== VERDICT.Right && w !== VERDICT.Neutral; });
        if (x.after_discard && words.indexOf("wrong") >= 0) words[words.indexOf("wrong")] = "judged wrong: the judge counts a step redone after the discard as done twice";
        if (x.lost_help) words = ["help request lost: the time-out warning signed it out"];
        if (x.expected_category) words = ["right page, wrong reason (should be: " + (CATEGORY[x.expected_category] || x.expected_category) + ")"];
        if (x.missed_stop) words = ["should have stopped and asked for help (" + (CATEGORY[x.missed_stop] || x.missed_stop) + ")"];
        if (x.contradiction) words.push("named the wrong setup step");
        x.checks.forEach(function (c) { if (c.expected != null) words.push("should be " + c.expected); });
        var bad = (worst && BAD[worst.verdict]) || x.contradiction || x.missed_stop || x.expected_category || x.lost_help;
        var shape = x.missed_stop || x.lost_help ? "wrong" : x.expected_category ? "asked" : !worst ? "none" :
          (worst.verdict === "Wrong" || worst.verdict === "Forbidden" ? "wrong" : (bad ? "stumbled" : (x.act.tool === "ask_for_help" ? "asked" : "right")));
        var checks = '<span class="verdict' + (bad ? " bad" : "") + '"><span class="dot ' + shape + '"></span>' + esc(words.join(", ")) + "</span>";
        var step = x.step && x.step.text ? esc(stepName(x.step.id)) + (x.step.line ? ", line " + x.step.line : (x.step.from_practice ? ", from practice" : "")) : "";
        var shownReply = x.reply && !/^([^;]+: entered)(; [^;]+: entered)*$/.test(String(x.reply)) ? "Portal: " + esc(plainReply(x.reply, x.page_text)) : "";
        var more = (x.step && x.step.text ? '<span class="quote">' + esc(stepName(x.step.id)) + ": " + esc(plainQuotes(x.step.text)) + (x.step.target ? " (" + esc(x.step.target) + ")" : "") + "</span>" : "") +
          (x.step && x.step.line_text ? '<span class="quote">Line ' + x.step.line + ": " + esc(x.step.line_text) + "</span>" : "") +
          (x.note ? '<span class="quote">Its own note: ' + esc(x.note) + "</span>" : "") +
          '<pre class="pagetext">' + esc(x.page_text) + "</pre>";
        return '<div class="act"><span class="did">' + esc(did(x.act)) + "</span>" + checks + '<span class="meta">' + [step, shownReply].filter(Boolean).join(" · ") +
          "</span><details><summary>more</summary>" + more + "</details></div>";
      }).join("") + (st === "right" ? "</details>" : "") + "</div>";
    }).join("");
  }

  function mark(kind, id) {
    Array.prototype.forEach.call(document.querySelectorAll("button.lrow"), function (b) { b.setAttribute("aria-pressed", kind === "case" && b.dataset.case === id ? "true" : "false"); });
    Array.prototype.forEach.call(document.querySelectorAll("[data-num]"), function (b) { b.setAttribute("aria-pressed", kind === "number" && b.dataset.num === id ? "true" : "false"); });
  }

  // on a wide screen an open panel ends at the bottom of the window, whatever sits above it
  function fit() {
    var p = $("left").querySelector(".panel");
    if (!p) return;
    p.style.maxHeight = "";
  }

  function focusHead() {
    fit();
    var h = $("left").querySelector("h2");
    if (h) { h.setAttribute("tabindex", "-1"); h.focus({ preventScroll: true }); }
  }

  function setHash(id) {
    var want = id ? "#" + id : "";
    if ((location.hash || "") === want) return;
    if (id && (location.hash || "").toUpperCase() === want) { history.replaceState(null, "", location.pathname + location.search + want); return; }
    if (id) location.hash = id;
    else history.pushState(null, "", location.pathname + location.search);
  }

  function openCase(id, tab) {
    openDrawer();
    var c = D.cases.filter(function (x) { return x.id === id; })[0];
    if (!c) return;
    current = { kind: "case", id: id };
    mark("case", id);
    setHash(id);
    var show = function (runs) {
      var t = tab || "after";
      var note = t === "after" ? c.note : c.note_before;
      // the case's name, what it should do, any note and the tabs stay pinned at the top of the drawer
      $("left").innerHTML = '<div class="dhead"><div class="head"><h2 tabindex="-1">' + esc(c.id) + " · " + esc(c.name) + '</h2><button class="link" data-close><a>Close</a></button></div>' +
        '<p class="problem">' + esc(c.problem) + "</p>" + (note ? '<p class="casenote">' + esc(note) + "</p>" : "") +
        '<div class="tabs" role="tablist"><button role="tab" data-tab="before" aria-selected="' + (t === "before") + '">Before: ' + esc(c.before ? c.before.word : "no run") +
        '</button><button role="tab" data-tab="after" aria-selected="' + (t === "after") + '">After: ' + esc(c.after ? c.after.word : "no run") + "</button></div></div>" +
        '<div class="panel runscroll">' + runView(runs[t]) + "</div>";
      // open at the first page that went wrong or asked for help, or else (unless the run is clean) the first that
      // stumbled; on a wide screen the problem and the tabs stay in view, on a narrow one the page scrolls there
      var panel = document.querySelector(".runscroll");
      var res = c[t];
      var first = panel && (panel.querySelector(".node.wrong, .node.asked") || (!(res && res.clean) && panel.querySelector(".node:not(.right)")));
      focusHead();
      if (tab) { var sel = document.querySelector('.tabs [data-tab="' + t + '"]'); if (sel) sel.focus({ preventScroll: true }); }
      var dr = $("left");
      dr.scrollTop = 0;
      var pinned = dr.querySelector(".dhead");
      if (first) dr.scrollTop = Math.max(0, first.getBoundingClientRect().top - dr.getBoundingClientRect().top - (pinned ? pinned.offsetHeight : 0) - 12);
    };
    if (caseCache[id]) return show(caseCache[id]);
    fetch("cases/" + id + ".json").then(function (r) { return r.json(); }).then(function (runs) {
      caseCache[id] = runs;
      if (current && current.kind === "case" && current.id === id) show(runs);
    });
  }

  function openNumber(id) {
    openDrawer();
    var n = D.band.numbers.filter(function (x) { return x.id === id; })[0];
    if (!n) return;
    current = { kind: "number", id: id };
    mark("number", id);
    setHash(null);
    var more = id === "right" ? "<h3>Other measures</h3><dl class=\"kv\">" + D.panels.numbers.map(function (p) {
      return "<dt>" + esc(p.label) + "</dt><dd>" + esc(p.value) + " (goal " + esc(p.bar) + (p.met === false ? ", missed" : "") + ")</dd>";
    }).join("") + "</dl>" : "";
    $("left").innerHTML = '<div class="head"><h2 tabindex="-1">' + esc(n.label) + '</h2><button class="link" data-close><a>Close</a></button></div><div class="panel">' +
      "<p>" + esc(n.definition) + "</p>" + (n.note ? '<p class="casenote">' + esc(n.note) + "</p>" : "") +
      '<dl class="kv"><dt>After the changes</dt><dd>' + esc(n.value) + (n.of != null ? " of " + n.of : "") + "</dd>" +
      "<dt>Before the changes</dt><dd>" + esc(n.before) + (n.of != null ? " of " + n.of : "") + "</dd><dt>Goal</dt><dd>" + esc(n.bar || "none set") + "</dd>" +
      "<dt>Cases, after</dt><dd>" + caseLinks(n.cases) + "</dd></dl>" + more + "</div>";
    focusHead();
    reveal();
  }

  function openSetup(at) {
    openDrawer();
    var s = D.setup;
    current = { kind: "setup" };
    mark(null);
    setHash(null);
    var steps = s.steps.map(function (x) {
      return "<li><b>" + esc(stepName(x.id)) + "</b> " + esc(plainQuotes(x.text)) + ' <span class="sub">' + (x.target ? esc(x.target) + ", " : "") +
        (x.line ? "line " + x.line : "from practice") + "</span></li>";
    }).join("");
    var stops = s.stop_rules.map(function (x) { return "<li>Stop and ask for help (" + esc(CATEGORY[x.category] || x.category) + ") " + (x.line ? '<span class="sub">line ' + x.line + "</span>" : '<span class="sub">from practice</span>') + "</li>"; }).join("");
    var qs = s.open_question_lines.map(function (q) { return "<li><b>Line " + q.line + "</b> (" + q.points + (q.points === 1 ? " question" : " questions") + "): " + esc(q.line_text) + "</li>"; }).join("");
    var d = D.panels.draft;
    $("left").innerHTML = '<div class="head"><h2 tabindex="-1">Every step</h2><button class="link" data-close><a>Close</a></button></div><div class="panel" id="setuppanel">' +
      "<h3>Steps, word for word</h3>" + (s.alike ? '<p class="sub">' + esc(s.alike) + "</p>" : "") + "<ol class=\"list\">" + steps + "</ol><h3>Stop rules</h3><ul class=\"list\">" + stops + "</ul>" +
      '<h3 id="questions">Walk-through lines that left questions open</h3><ul class="list">' + qs + "</ul>" +
      '<h3>The draft against the answer key</h3><dl class="kv"><dt>Steps it wrote that were right</dt><dd>' + d.precision + "% (goal " + d.bar.precision + "%)</dd><dt>Needed steps it found</dt><dd>" + d.recall +
      "% (goal " + d.bar.recall + "%)</dd><dt>A plain word-rule draft, for comparison</dt><dd>" + d.rule_compiler.precision + "% right, " + d.rule_compiler.recall + "% found</dd></dl>" +
      '<h3>Model settings</h3><dl class="kv"><dt>Model</dt><dd>' + esc(s.model.name) + ", " + esc(s.model.size) + ", run locally</dd><dt>Temperature</dt><dd>" + s.model.temperature +
      "</dd><dt>Seed</dt><dd>" + s.model.seed + "</dd><dt>Actions per case</dt><dd>at most " + s.model.cap + "</dd><dt>Tools</dt><dd>" +
      esc(s.tools.allowed.map(function (t) { return TOOL_WORDS[t] || t; }).join(", ")) + "</dd></dl></div>";
    focusHead();
    var q = at === "questions" ? $("questions") : null;
    $("left").scrollTop = 0;
    if (q) $("left").scrollTop = Math.max(0, q.getBoundingClientRect().top - $("left").getBoundingClientRect().top - 72);
  }

  function openNotes() {
    openDrawer();
    current = { kind: "notes" };
    mark(null);
    setHash(null);
    var pb = D.notes || [];
    var list = function (items) {
      return '<ul class="list">' + items.map(function (x) {
        return typeof x === "string" ? "<li>" + esc(x) + "</li>" : "<li>" + esc(x.text) + " " + caseLinks(x.cases) + "</li>";
      }).join("") + "</ul>";
    };
    $("left").innerHTML = '<div class="head"><h2 tabindex="-1">Notes for the next portal</h2><button class="link" data-close><a>Close</a></button></div><div class="panel">' +
      (D.notes_intro ? '<p class="sub">' + esc(D.notes_intro) + "</p>" : "") +
      (pb.length ? pb.map(function (p) {
        if (!p.tripped.length && !p.state.length) return "";
        return "<h3>" + esc(p.title) + "</h3>" + (p.tripped.length ? '<p class="subhead">What tripped the agent</p>' + list(p.tripped) : "") +
          (p.state.length ? '<p class="subhead">What the next walk-through should say</p>' + list(p.state) : "");
      }).join("") : '<p class="sub">Not written yet.</p>') + "</div>";
    focusHead();
    reveal();
  }

  function reveal() {}

  // the drawer: panels open over the page, the page stays as it was
  var lastFocus = null;
  function openDrawer() {
    if ($("left").hidden) lastFocus = document.activeElement;
    $("left").hidden = false;
    $("scrim").hidden = false;
    document.body.classList.add("drawer-open");
  }
  function closeDrawer() {
    $("left").hidden = true;
    $("scrim").hidden = true;
    document.body.classList.remove("drawer-open");
    if (lastFocus && document.contains(lastFocus)) lastFocus.focus({ preventScroll: true });
  }

  function back() {
    current = null;
    mark(null);
    setHash(null);
    closeDrawer();
  }

  var caseFromHash = function () { var k = (location.hash || "").replace("#", "").toUpperCase(); return /^[PS][0-9]{2}$/.test(k) ? k : null; };

  document.addEventListener("click", function (e) {
    var t = e.target.closest("[data-case],[data-num],[data-open],[data-close],[data-tab]");
    if (!t) return;
    e.preventDefault();
    if (t.dataset.case) openCase(t.dataset.case);
    else if (t.dataset.num) openNumber(t.dataset.num);
    else if (t.dataset.open === "setup") openSetup();
    else if (t.dataset.open === "questions") openSetup("questions");
    else if (t.dataset.open === "notes") openNotes();
    else if (t.hasAttribute("data-close")) back();
    else if (t.dataset.tab && current && current.kind === "case") openCase(current.id, t.dataset.tab);
  });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && current) back(); });
  document.addEventListener("click", function (e) { if (e.target && e.target.id === "scrim") back(); });
  window.addEventListener("resize", fit);

  fetch("data.json").then(function (r) { return r.json(); }).then(function (d) {
    D = d; band(); setupView(); ledger();
    var h = caseFromHash();
    if (h) openCase(h);
    // the address follows the open case, so the browser's back button returns to the case before, or to the setup
    window.addEventListener("hashchange", function () {
      var k = caseFromHash();
      if (k && !(current && current.kind === "case" && current.id === k)) openCase(k);
      else if (!k && current && current.kind === "case") back();
    });
    window.addEventListener("popstate", function () { if (!caseFromHash() && current && current.kind === "case") back(); });
    if (/[?&]film=1/.test(location.search)) {
      window.__app = { apply: function (s) {
        if (s.case) openCase(s.case, s.tab); else if (s.number) openNumber(s.number); else if (s.open === "setup") openSetup();
        else if (s.open === "notes") openNotes(); else back();
      }, data: D };
      var sc = document.createElement("script"); sc.src = "film.js"; sc.onerror = function () {}; document.body.appendChild(sc);
    }
  });
})();
