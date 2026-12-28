// Clicks and types (<type>text, <enter>) through the card-flow widget with a tiny stand-in DOM (no packages needed): node widget_check.js <widget.html>
// Prints one JSON line: what each step showed and the text Send answers put in the chat box.
const fs = require("fs");
const html = fs.readFileSync(process.argv[2], "utf8");
const script = html.split("<script>")[1].split("</script>")[0];
class El {
  constructor(tag) { this.tag = tag; this.kids = []; this.attrs = {}; this.style = {}; this.className = ""; this.on = {}; this._t = ""; }
  set textContent(v) { this.kids = []; this._t = String(v); }
  get textContent() { return this._t + this.kids.map(k => k.textContent).join(""); }
  appendChild(k) { this.kids.push(k); return k; }
  get firstChild() { return this.kids[0] || null; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  addEventListener(e, f) { this.on[e] = f; }
  click() { if (this.on.click) this.on.click(); }
  all(tag) { const out = []; const walk = e => { e.kids.forEach(k => { if (k.tag === tag) out.push(k); walk(k); }); }; walk(this); return out; }
}
const ids = {}; ["mc-p", "mc-back", "mc-skip", "mc-f", "mc-body", "mc-far", "mc-keep"].forEach(i => ids[i] = new El("div"));
global.document = { getElementById: i => ids[i], createElement: t => new El(t) };
// Storage: argv[5] is a JSON file that lasts between runs, or "none" for an app that refuses storage.
const file = process.argv[5] || "none", shop = () => { try { return JSON.parse(fs.readFileSync(file, "utf8")); } catch (e) { return {}; } };
const put = o => fs.writeFileSync(file, JSON.stringify(o));
global.window = { get localStorage() { if (file === "none") throw new Error("SecurityError"); return {
  get length() { return Object.keys(shop()).length; }, key: k => Object.keys(shop())[k] || null,
  getItem: k => (k in shop() ? shop()[k] : null), setItem: (k, v) => { const o = shop(); o[k] = String(v); put(o); },
  removeItem: k => { const o = shop(); delete o[k]; put(o); } }; } };
let sent = null; if (process.argv[4] !== "nosend") global.sendPrompt = t => { sent = t; };
eval(script);
const body = ids["mc-body"], log = [];
const title = () => (body.all("h3")[0] || {}).textContent;
const label = b => b.textContent.replace(/^\u2713 /, "");  // a ticked option starts with a check mark
const button = text => body.all("button").find(b => label(b).startsWith(text));
const step = what => log.push({ what, progress: ids["mc-p"].textContent, title: title(), kept: ids["mc-keep"].textContent, far: ids["mc-far"].style.display !== "none",
  box: (body.all("input")[0] || {}).value, links: body.all("a").map(a => a.getAttribute("href")), text: body.textContent,
  dir: body.firstChild ? body.firstChild.getAttribute("dir") : null,
  rowdirs: body.all("div").filter(d => d.on.click).map(d => d.getAttribute("dir")),
  buttons: body.all("button").map(b => ({ text: b.textContent, pressed: b.getAttribute("aria-pressed"),
    bg: b.style.background || "" })) });
step("start");
const actions = JSON.parse(process.argv[3] || "[]");
for (const a of actions) {
  const box = () => body.all("input")[0];
  if (a === "<back>") ids["mc-back"].click(); else if (a === "<skip>") ids["mc-skip"].click();
  else if (a === "<far>") ids["mc-far"].click();
  else if (a.startsWith("<type>")) { box().value = a.slice(6); box().on.input(); }
  else if (a === "<enter>") box().on.keydown({ key: "Enter", preventDefault() {} });
  else button(a).click();
  step(a);
}
console.log(JSON.stringify({ log, sent }));
