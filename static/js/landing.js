/* Landing page: the quest board, the streak demo, the level planner, scroll reveal and the nav highlight.
   Everything here is a client-side illustration; nothing is sent to the server. */
(function () {
  "use strict";
  var TITLES = ["Novice", "Apprentice", "Adventurer", "Challenger", "Veteran", "Expert", "Master", "Champion", "Legend", "Mythic"];
  function need(n) { return 50 * n * (n - 1); }                 // BR-19: total XP needed to reach level n
  function levelFor(xp) { var n = 1; while (need(n + 1) <= xp) n++; return n; }
  function title(n) { return TITLES[Math.min(n, TITLES.length) - 1]; }
  function dayLabel(n) { return n + (n === 1 ? " day" : " days"); }

  /* ---- quest board ---- */
  var board = document.getElementById("board");
  if (board) {
    var BASE = 250;                                             // the sample player starts 150 XP into level 2
    var cards = board.querySelectorAll(".q-card");
    var note = document.getElementById("board-note");
    var badge = document.getElementById("board-level");
    var lastLevel = levelFor(BASE);
    function renderBoard(msg, pop) {
      var xp = BASE;
      cards.forEach(function (c) { if (c.classList.contains("is-done")) xp += Number(c.dataset.xp); });
      var lvl = levelFor(xp), span = need(lvl + 1) - need(lvl), into = xp - need(lvl), pct = Math.round(into / span * 100);
      badge.textContent = lvl;
      document.getElementById("board-title").textContent = "Level " + lvl + " · " + title(lvl);
      document.getElementById("board-fill").style.width = pct + "%";
      document.getElementById("board-bar").setAttribute("aria-valuenow", pct);
      document.getElementById("board-xp").textContent = into + " / " + span + " XP";
      note.textContent = msg; note.classList.toggle("pop", !!pop);
      return lvl;
    }
    cards.forEach(function (card) {
      var btn = card.querySelector("button");
      btn.addEventListener("click", function () {
        var done = !card.classList.contains("is-done");
        card.classList.toggle("is-done", done);
        btn.textContent = done ? "Undo" : "Complete";
        btn.classList.toggle("btn-xp", !done);
        btn.classList.toggle("btn-ghost", done);
        var before = lastLevel;
        var lvl = renderBoard(done ? "+" + card.dataset.xp + " XP for " + card.dataset.name + "." : "Undone. The XP is taken back.", false);
        if (lvl > before) {
          renderBoard("Level up! You reached level " + lvl + ": " + title(lvl) + ".", true);
          badge.classList.remove("pop-anim"); void badge.offsetWidth; badge.classList.add("pop-anim");
        }
        lastLevel = lvl;
      });
    });
  }

  /* ---- streak demo ---- */
  var streakRule = document.getElementById("streak-rule");
  if (streakRule) {
    var days = streakRule.querySelectorAll(".dot-day");
    var out = document.getElementById("streak-out");
    function renderStreak() {
      var best = 0, run = 0, bestEnd = -1;
      days.forEach(function (d, i) {
        if (d.getAttribute("aria-pressed") === "true") { run++; if (run > best) { best = run; bestEnd = i; } } else { run = 0; }
      });
      days.forEach(function (d, i) { d.classList.toggle("best", best > 1 && i > bestEnd - best && i <= bestEnd); });
      var done = 0; days.forEach(function (d) { if (d.getAttribute("aria-pressed") === "true") done++; });
      out.innerHTML = "Best run this week: <strong>" + dayLabel(best) + "</strong>. " +
        (done === 7 ? "A perfect week." : done === 0 ? "Tap a day to start a run." : "A missed day ends the run; the next completion starts a new one.");
    }
    days.forEach(function (d) {
      d.addEventListener("click", function () { d.setAttribute("aria-pressed", String(d.getAttribute("aria-pressed") !== "true")); renderStreak(); });
    });
    renderStreak();
  }

  /* ---- level planner ---- */
  var pl = document.getElementById("pl");
  if (pl) {
    var perHabit = 20, count = 2;
    var range = document.getElementById("pl-count"), rangeOut = document.getElementById("pl-count-out");
    var stairs = document.getElementById("stairs"), summary = document.getElementById("pl-summary");
    function daysTo(n, perDay) { return Math.ceil(need(n) / perDay); }
    function renderPlanner() {
      var perDay = perHabit * count, top = daysTo(8, perDay), html = "";
      rangeOut.textContent = count + (count === 1 ? " habit" : " habits");
      for (var n = 2; n <= 8; n++) {
        var d = daysTo(n, perDay), h = Math.max(26, Math.round(d / top * 100));
        html += '<li style="--h:' + h + '%"><span class="stair-lvl">Lv ' + n + '</span><b>' + d + '</b><small>' + (d === 1 ? "day" : "days") + "</small></li>";
      }
      stairs.innerHTML = html;
      summary.innerHTML = "At <strong>" + perDay + " XP a day</strong> you reach level 2 in about " + dayLabel(daysTo(2, perDay)) +
        " and level 5 in about " + dayLabel(daysTo(5, perDay)) + ".";
    }
    pl.querySelectorAll(".seg button").forEach(function (b) {
      b.addEventListener("click", function () {
        perHabit = Number(b.dataset.xp);
        pl.querySelectorAll(".seg button").forEach(function (o) { o.setAttribute("aria-pressed", String(o === b)); });
        renderPlanner();
      });
    });
    range.addEventListener("input", function () { count = Number(range.value); renderPlanner(); });
    renderPlanner();
  }

  /* ---- reveal blocks as they scroll into view ---- */
  var reveals = document.querySelectorAll(".reveal");
  if ("IntersectionObserver" in window) {
    var seen = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) { if (en.isIntersecting) { en.target.classList.add("in"); seen.unobserve(en.target); } });
    }, { rootMargin: "0px 0px -12% 0px", threshold: 0.08 });
    reveals.forEach(function (el) { seen.observe(el); });
  } else {
    reveals.forEach(function (el) { el.classList.add("in"); });
  }

  /* ---- highlight the nav item for the section you are in ---- */
  var links = document.querySelectorAll("#site-nav [data-spy]");
  var sections = [];
  links.forEach(function (a) { var el = document.getElementById(a.dataset.spy); if (el) sections.push(el); });
  if (links.length && sections.length) {
    var lockUntil = 0, ticking = false;
    function setActive(key) {
      links.forEach(function (a) {
        var on = a.dataset.spy === key;
        a.classList.toggle("is-active", on);
        if (on) a.setAttribute("aria-current", "true"); else a.removeAttribute("aria-current");
      });
    }
    function currentSection() {
      var bar = document.querySelector(".topbar");
      var line = (bar ? bar.offsetHeight : 0) + window.innerHeight * 0.22;   // the section whose top has passed this line
      var key = sections[0].id;
      sections.forEach(function (el) { if (el.getBoundingClientRect().top <= line) key = el.id; });
      if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4) key = sections[sections.length - 1].id;
      return key;
    }
    function update() { ticking = false; if (Date.now() >= lockUntil) setActive(currentSection()); }
    function onScroll() { if (!ticking) { ticking = true; requestAnimationFrame(update); } }
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    links.forEach(function (a) {                                            // clicking a link highlights it straight away
      a.addEventListener("click", function () { setActive(a.dataset.spy); lockUntil = Date.now() + 800; setTimeout(onScroll, 850); });
    });
    update();
  }
})();
