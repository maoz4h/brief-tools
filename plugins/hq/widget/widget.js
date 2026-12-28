// The open-questions strip on an Android Home screen (hq's option "Phone widget"). HQ sends it data.json.
const M = Modifier;
const K = { ground: ColorProvider("#121214", "#121214"), ink: ColorProvider("#FFFFFF", "#FFFFFF"), soft: ColorProvider("#BDBDBE", "#BDBDBE"), box: ColorProvider("#232326", "#232326"), accent: ColorProvider("#F4CE23", "#F4CE23") }; // the desktop strip's black and yellow
const edge = ctx => (ctx.width < 150 || ctx.height < 130 ? 16 : 20);
const say = (text, size, weight, color, m = M, more) => Text(String(text), m, { fontSize: size, fontWeight: weight, color, letterSpacing: 0, maxLines: 1, overflow: TextOverflow.Ellipsis, ...(more?.maxLines > 1 && size < 20 ? { lineHeight: size * 1.3 } : {}), ...more });
const DAY = 86400000;

const text = v => (typeof v === "string" ? v.trim() : "");
const HOUR = 3600000, OLD = 12 * 3600000;
const sayOld = ms => { const d = Math.floor(ms / DAY); return ms < OLD ? "" : d < 1 ? "12h+ old" : d === 1 ? "1 day old" : d + " days old"; };
const LINK = "https://github.com/";
// A question in Hebrew or Arabic reads from the right: most of its letters are such.
const isRtl = t => (t.match(/[\u0590-\u06FF]/g) ?? []).length > (t.match(/[A-Za-z]/g) ?? []).length;
const turn = (t, node) => (isRtl(t) ? CompositionLocalProvider(LocalLayoutDirection.provides(LayoutDirection.Rtl), node) : node);

// How many lines a text takes when its words wrap at so many letters.
const wraps = (t, most) => { let n = 1, at = 0; for (const w of t.split(" ")) { if (at && at + 1 + w.length > most) { n++; at = 0; } at += (at ? 1 : 0) + w.length; while (at > most) { n++; at -= most; } } return n; };

widget = {
  initialState: { at: 0, items: [], open: "", line: "" }, refreshMinutes: 60,
  // HQ publishes data.json when the list of open questions changes. Each level is tested and cut.
  async load(ctx) {
    const d = storage.get("data", null), at = d && typeof d.at === "string" ? Date.parse(d.at) : NaN;
    ctx.state.at = isNaN(at) ? 0 : at;
    ctx.state.line = d ? text(d.line).slice(0, 90) : ""; // the funny line of an empty list, the same as on the desktop
    ctx.state.items = (d && Array.isArray(d.items) ? d.items : []).filter(x => x && text(x.q)).slice(0, 30)
      .map((x, i) => ({ id: "q" + i, q: text(x.q), since: text(x.since), note: text(x.note), url: text(x.url).startsWith(LINK) ? text(x.url) : null }));
  },
  // As on the desktop, a tap on a question shows all of it, and a second tap closes it. A merge question opens its pull request.
  actions: { show(ctx, a) { ctx.state.open = ctx.state.open === a.q ? "" : a.q; } },
  // Ages count whole clock hours, so they all change together on the hour. A list that HQ has not confirmed for 12 hours says so.
  // The phone takes 400 KB of pictures ahead in all, so a longer list gets fewer of them.
  timeline(ctx) { const a = ctx.state.at, h = Math.floor(ctx.now / HOUR), d = Math.max(0, Math.floor((ctx.now - a) / DAY)); return [...Array.from({ length: Math.max(3, Math.min(18, Math.floor(80 / Math.max(1, ctx.state.items.length)))) }, (_, i) => (h + i + 1) * HOUR), ...(a ? [a + OLD, ...[1, 2, 3].map(i => a + (d + i) * DAY)].filter(at => at > ctx.now) : [])].sort((x, y) => x - y).map(at => ({ at, state: {} })); },
  // The desktop strip's layout: one line on top, then "1. question · 13 h" at the start and its answers at the end.
  render(ctx) {
    const W = ctx.width, H = ctx.height, E = edge(ctx), s = ctx.state, n = s.items.length, fs = ctx.fontScale, room = W - 2 * E, low = H < 190, flat = H < 160;
    const old = s.at ? sayOld(ctx.now - s.at) : "", side = room >= 250 && !flat;
    const title = !s.at ? "Soon" : !n ? "All clear" : room >= 175 * fs ? n + " waiting on you" : n + " waiting", hz = room >= 175 ? 17 : 15;
    const inTop = old && room >= 240, head = Column(M.fillMaxWidth().padding({ start: E, end: E, top: flat ? 12 : E, bottom: low ? 4 : 8 }),
      Row(M.fillMaxWidth(), { verticalAlignment: Alignment.CenterVertically, horizontalArrangement: Arrangement.spacedBy(6) }, room >= 130 ? Icon("timer", M.size(20), { tint: K.accent }) : null,
        say(title, hz, FontWeight.Bold, K.ink, M.weight(1)), inTop ? say(old, 13, FontWeight.SemiBold, K.accent) : null), old && !inTop ? say(old, 13, FontWeight.SemiBold, K.accent) : null);
    // The two marks keep "8 h" in this order inside a Hebrew line.
    const age = x => { const t = Date.parse(x.since); if (isNaN(t)) return ""; const h = Math.max(0, Math.floor(ctx.now / HOUR) - Math.floor(t / HOUR)); return "\u00A0·\u00A0\u2066" + (h < 1 ? "new" : h < 24 ? h + "\u00A0h" : Math.floor(h / 24) + "\u00A0d") + "\u2069"; };
    const isOpen = x => !x.url && s.open === x.q, line = (i, x) => (isRtl(x.q) ? "\u200F" : "\u200E") + (i + 1) + ". " + x.q + age(x), HINT = "Answer in the Brief chat";
    const HEAD = (flat ? 12 : E) + (low ? 4 : 8) + 24 * fs + (old && !inTop ? 18 * fs : 0) + 8, listH = H - HEAD, sum = a => a.reduce((x, y) => x + y, 0);
    // Answers stand beside a question only when both fit on one line. Else they go on their own line under it, and the question gets the whole width.
    const measure = z => {
      const lh = z * 1.35 * fs, noteW = x => Math.round(x.note.length * 0.56 * z * fs) + 4, beside = x => side && x.note !== "" && noteW(x) <= room * 0.42 && !isOpen(x) && line(s.items.indexOf(x), x).length * 0.57 * z * fs + noteW(x) + 12 <= room;
      const ansW = Math.max(0, ...s.items.filter(beside).map(noteW)), noteLines = x => Math.min(3, Math.ceil(noteW(x) / (room * 0.92))), tw = x => room - (beside(x) ? ansW + 12 : 0);
      const need = x => wraps(line(s.items.indexOf(x), x), Math.max(4, Math.floor(tw(x) / (0.57 * z * fs))));
      // The question comes first: its answers show under it only where all of it fits as well.
      const under = x => { const h = lh * noteLines(x) + 4; return x.note && !beside(x) && (side || !low) && 20 + lh * need(x) + h <= listH ? h : 0; };
      const hint = x => { const h = 4 + lh * Math.ceil(HINT.length * 0.57 * z * fs / tw(x)); return isOpen(x) && !low && 20 + lh * need(x) + h <= listH ? h : 0; }, extra = x => hint(x) || under(x);
      const lines = x => Math.min(12, Math.max(1, Math.floor((listH - 20 - extra(x)) / lh)), need(x));
      const ph = s.items.map(x => Math.max(34, 12 + extra(x) + lh * lines(x))); // no row lower than a finger needs
      let k = 0, used = 0; while (k < n && used + ph[k] <= listH) used += ph[k++];
      return { z, beside, ansW, under, hint, ph, k, all: sum(ph) };
    };
    const sizes = side && H >= 280 ? [17, 15, 13] : low ? [13, 11, 10] : [13, 12], all = sizes.map(measure), m = all.find(x => x.k >= n) ?? all.reduce((a, b) => (b.k > a.k ? b : a)), { z, beside, ansW, under, hint } = m;
    // The rows stand together at the top, with a little air. The room that is left goes under the last row in view, so a list that scrolls ends on a whole row.
    const k = Math.max(1, m.k), left = Math.max(0, listH - 8 - sum(m.ph.slice(0, k))), air = n ? Math.min(12, left / k) : 0, ph = m.ph.map((h, i) => h + air + (i === k - 1 && k < n ? left - air * k : 0));
    const share = k >= n ? Math.max(1, listH - 8, sum(ph)) : Math.max(1, sum(ph.slice(0, k)));
    const row = (i, x) => turn(x.q, Row(M.fillMaxWidth().fillParentMaxHeight(Math.min(1, ph[i] / share)).clickable(x.url ? openUrl(x.url) : action("show", { q: x.q })), { verticalAlignment: Alignment.Top, horizontalArrangement: Arrangement.spacedBy(12) },
      Column(M.weight(1).padding({ top: 6 }), { verticalArrangement: Arrangement.spacedBy(4) }, say(line(i, x), z, FontWeight.Medium, K.ink, M, { maxLines: 12 }), hint(x) ? say(HINT, z, FontWeight.Normal, K.accent, M, { maxLines: 3 }) : under(x) ? say(x.note, z, FontWeight.Normal, K.soft, M, { maxLines: 3 }) : null),
      beside(x) ? say(x.note, z, FontWeight.Normal, K.soft, M.padding({ top: 6 }).width(ansW), { textAlign: TextAlign.End }) : null));
    // The funny line shows whole or not at all: first the icon gives way, then a short line stands in.
    const need = Math.ceil(s.line.length * 0.6 * 15 * fs / (room - 24)) + 1, low2 = flat ? 12 : E, pad = flat ? 2 : 8, free = H - HEAD - low2 - 2 * pad, lineH = 15 * 1.35 * fs, joke = s.at && s.line && need * lineH <= free ? s.line : "", icon = (joke ? need * lineH : 18 * fs) + (flat ? 28 : 44) <= free;
    const list = n ? LazyColumn(M.weight(1).fillMaxWidth().padding({ horizontal: E }).padding({ bottom: 8 }), itemsIndexed(s.items, { key: (i, x) => x.id }, row))
      : Column(M.weight(1).fillMaxWidth().padding({ horizontal: E, bottom: low2 }).background(K.box, RoundedCornerShape(16)).padding({ horizontal: 8, vertical: pad }), { verticalArrangement: Arrangement.Center, horizontalAlignment: Alignment.CenterHorizontally },
        icon ? Icon("checkCircleFilled", M.size(flat ? 24 : 40), { tint: K.accent }) : null, icon ? Spacer(M.height(4)) : null, say(joke || (s.at ? "Nothing waits" : "List on its way"), joke ? 15 : 13, FontWeight.Normal, K.soft, M, { maxLines: joke ? need : 2, textAlign: TextAlign.Center }));
    return Surface({ color: K.ground, contentColor: K.ink }, Column(M.fillMaxSize(), head, list));
  },
};
