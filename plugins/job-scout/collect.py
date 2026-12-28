#!/usr/bin/env python3
"""Collect senior job listings from public sources into candidates.json (no logins, read only).

Usage: python3 collect.py [--data <your data folder>] [out.json]
       python3 collect.py --targets-only   (check only the companies in targets.md)
       python3 collect.py --gotfriends-only local/gotfriends.json   (run on your own computer)
       python3 collect.py --data <your data folder> --jobify local/jobify.json   (run on your own computer: dates and
                                                                        text for LinkedIn leads marked unchecked)
       python3 collect.py --data <your data folder> --alerts alerts.txt alerts.json   (every job in saved LinkedIn
                                                                        alert-email bodies that seen.md doesn't have)
       python3 collect.py --data <your data folder> --hiring-posts results.json hiring-posts.json [--topics "AI, AI agents"]
                                                                       (hiring posts on X and LinkedIn in saved web-search
                                                                        results that seen.md doesn't have)
       python3 collect.py --data <your data folder> --quick quick.json   (quick check: only roles from the last 72 hours
                                                                        that seen.md doesn't have, by id or company + title)
       python3 collect.py --data <your data folder> --check-steps 2026-01-31   (before the daily commit: exits 1 and names each
                                                                        step config.md turns on that the day's Steps line
                                                                        doesn't show as done, and each source it says failed
                                                                        when it was read, or the other way; counts broken sources)
Your data folder (default: the current folder, or $JOB_SCOUT_DATA) holds targets.md, local/gotfriends.json
and, optionally, collect.json to change the title filters: {"senior": "<regex>", "not_tech": "<regex>", "country": "<country name on Getro boards>"}.
Prints one line per source: how many senior listings it found, or why it failed.

GotFriends blocks the cloud (403) but answers from a home computer. A scheduled job on your computer can run --gotfriends-only and push local/gotfriends.json; the cloud run
falls back to that file when its own GotFriends fetch fails and the file is under 36 hours old.
"""
import base64, hashlib, json, os, re, sys, tempfile, time, html, urllib.request, urllib.parse, urllib.error

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
SENIOR = re.compile(r"\b(CTO|Chief Technology|VP|V\.P\.|Vice President|Head of (R&D|RnD|Engineering|Development|Software)|"
                    r"Founding|Co-?founder|Director,? (of )?(R&D|(Software )?Engineering)|R&D Director|Engineering Director|Head of AI|Chief AI Officer)\b|סמנכ\"?ל|מנהל/ת פיתוח|מנהל פיתוח|ראש תחום פיתוח|שותף מייסד|שותפה מייסדת|שותף טכנולוגי|שותפה טכנולוגית", re.I)
NOT_TECH = re.compile(r"\b(Sales|Marketing|Marketer|Go-To-Market|GTM|Finance|Legal|HR|People|Customer Success|Revenue|Partnerships|Security and IT|Design|"
                      r"Account Executive|Operations|Product Growth|Office of the CTO|CTO Office|Team Member|Staff Engineer|Forward Deployed|Assistant|Analyst)\b", re.I)
GETRO = ["jobs.tlv.partners", "jobs.vertexventures.co.il", "careers.grovevc.com", "careers.viola-group.com",
         "jobs.nfx.com", "jobs.insightpartners.com", "jobs.ibexinvestors.com", "jobs.innovationendeavors.com",
         "careers.hetz.vc", "careers.wing.vc", "jobs.accel.com", "jobs.generalcatalyst.com", "jobs.ggvc.com", "jobs.8vc.com",
         "jobs.battery.com", "jobs.menlovc.com"]
COUNTRY = "Israel"  # the country name Getro boards filter on

# The user's data folder: --data <dir>, else $JOB_SCOUT_DATA, else the current folder.
if "--data" in sys.argv:
    _i = sys.argv.index("--data"); DATA = os.path.abspath(sys.argv[_i + 1]); del sys.argv[_i:_i + 2]
else:
    DATA = os.path.abspath(os.environ.get("JOB_SCOUT_DATA") or os.getcwd())
_cfg = os.path.join(DATA, "collect.json")
if os.path.exists(_cfg):
    _c = json.load(open(_cfg, encoding="utf-8"))
    if _c.get("senior"): SENIOR = re.compile(_c["senior"], re.I)
    if _c.get("not_tech"): NOT_TECH = re.compile(_c["not_tech"], re.I)
    if _c.get("country"): COUNTRY = _c["country"]


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "he,en;q=0.8"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def text(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def senior(title):
    return bool(SENIOR.search(title)) and not NOT_TECH.search(title)


def gotfriends():
    out = []
    for sub in ["cto-jobs", "vp-rd", "development-executive", "group-manager"]:
        for page in (1, 2):
            url = f"https://www.gotfriends.co.il/jobslobby/executive-position/{sub}/" + (f"?page={page}" if page > 1 else "")
            h = get(url)
            for m in re.finditer(r'href="(/jobslobby/[^"]+/(\d{5,})/)"[^>]*>\s*<h2[^>]*>(.*?)</h2>', h, re.S):
                t = text(m.group(3))
                if t:
                    out.append({"source": "GotFriends", "id": f"GotFriends {m.group(2)}", "title": t, "company": "(anonymised)",
                                "url": "https://www.gotfriends.co.il" + m.group(1)})
            time.sleep(1)
    return out


MAC_FILE = os.path.join(DATA, "local", "gotfriends.json")


def gotfriends_or_mac():
    try:
        return gotfriends()
    except Exception as e:
        try:
            data = json.load(open(MAC_FILE, encoding="utf-8"))
        except (OSError, ValueError):
            raise e
        age = time.time() - data.get("at", 0)
        if age > 36 * 3600:
            raise RuntimeError(f"blocked here, and the home computer's copy is {age / 3600:.0f}h old") from e
        print(f"  GotFriends: blocked here ({type(e).__name__}); using the home computer's copy from {age / 3600:.1f}h ago")
        return data["items"]


def getro_page(board, flt):
    """One Getro board page for a filter: (jobs on the page, the board's total for that filter)."""
    f = base64.b64encode(json.dumps(flt, separators=(",", ":")).encode()).decode()
    h = get(f"https://{board}/jobs?filter={urllib.parse.quote(f)}")
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', h, re.S)
    if not m:
        raise RuntimeError("no board data on the page")
    jobs = (((json.loads(m.group(1)).get("props") or {}).get("pageProps") or {}).get("initialState") or {}).get("jobs") or {}
    return jobs.get("found") or [], jobs.get("total") or 0


def getro():
    """Senior roles in the country on each Getro board. The board's page shows only 20 jobs and ignores ?q=, but
    it does apply its own filters, so ask for its top seniority ("director", which holds Head of, VP and CTO
    roles); when a board has more than 20 of those, ask again for the software-engineering ones only."""
    out = []
    for board in GETRO:
        base = {"searchable_locations": [COUNTRY], "seniority": ["director"]}
        try:
            found, total = getro_page(board, base)
            if total > len(found):
                more, _ = getro_page(board, dict(base, job_functions=["Software Engineering"]))
                found += more
        except Exception as e:
            print(f"  Getro {board}: skipped ({type(e).__name__})")
            continue
        for j in found:
            org = j.get("organization") or {}
            company = org.get("name") if isinstance(org, dict) else j.get("companyName", "")
            slug = org.get("slug", "") if isinstance(org, dict) else ""
            link = j.get("url") or (f"https://{board}/companies/{slug}/jobs/{j.get('slug', '')}" if slug else f"https://{board}/jobs")
            out.append({"source": f"Getro {board}", "id": f"{company} · {j.get('title', '')}", "title": j.get("title", ""), "company": company or "",
                        "url": link, "locations": j.get("locations") or j.get("searchableLocations"), "created": j.get("createdAt")})
        time.sleep(0.5)
    return out


def team8():
    h = get("https://team8.vc/careers/")
    out = {}
    for m in re.finditer(r'href="https://team8\.vc/career/([^/"]+)/([^/"]+)/?"', h):
        company, slug = m.group(1), m.group(2)
        out[slug] = {"source": "Team8", "id": f"Team8 {company}/{slug}", "title": slug.replace("-", " ").replace("rd", "R&D"),
                     "company": company, "url": f"https://team8.vc/career/{company}/{slug}/"}
    return list(out.values())


def drushim():
    out = []
    for term in ["CTO", "VP R&D", 'סמנכ"ל פיתוח', "Head of R&D"]:
        h = get("https://www.drushim.co.il/jobs/search/" + urllib.parse.quote(term) + "/")
        m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', h, re.S)
        if not m:  # e.g. a maintenance page served with 200 (2026-12-09)
            title = re.search(r"<title>(.*?)</title>", h, re.S)
            raise RuntimeError(f"no job data on the page (title: {text(title.group(1)) if title else 'none'})")
        d = json.loads(m.group(1))
        for q in d["props"]["pageProps"]["dehydratedState"]["queries"]:
            for pg in ((q.get("state") or {}).get("data") or {}).get("pages", []) if isinstance((q.get("state") or {}).get("data"), dict) else []:
                for j in pg.get("jobs", []):
                    url = j.get("jobUrl") or ""
                    out.append({"source": "Drushim", "id": f"Drushim {j.get('id')}", "title": j.get("title", ""), "company": j.get("companyName", ""),
                                "url": url if url.startswith("http") else "https://www.drushim.co.il" + url, "created": j.get("publishedAtIso"),
                                "location": j.get("city")})
        time.sleep(1)
    return out


def startupjobs():
    feed = json.loads(get("https://www.startupjobs.co.il/feed/jobs.json"))
    return [{"source": "startupjobs", "id": i.get("url"), "title": i.get("title", ""), "company": i.get("company", ""),
             "url": i.get("url"), "created": i.get("date_published")} for i in feed.get("items", [])]


def secrettelaviv():
    h = get("https://jobs.secrettelaviv.com/")
    return [{"source": "Secret Tel Aviv", "id": m.group(1), "title": text(m.group(2)), "company": "", "url": m.group(1)}
            for m in re.finditer(r'href="(https://jobs\.secrettelaviv\.com/job/[^"]+)"[^>]*>(.*?)</a>', h, re.S) if text(m.group(2))]


def alljobs():
    out = []
    for term in ["CTO", "VP R&D", 'סמנכ"ל פיתוח', "Head of R&D"]:
        h = get("https://www.alljobs.co.il/SearchResultsGuest.aspx?freetxt=" + urllib.parse.quote(term))
        for m in re.finditer(r'href="/Search/UploadSingle\.aspx\?JobID=(\d+)"[^>]*>\s*<h2[^>]*>(.*?)</h2>', h, re.S):
            c = re.search(r'<a href="/Employer/[^"]*">(.*?)</a>', h[m.end():m.end() + 600], re.S)
            out.append({"source": "AllJobs", "id": f"AllJobs {m.group(1)}", "title": text(m.group(2)), "company": text(c.group(1)) if c else "",
                        "url": f"https://www.alljobs.co.il/Search/UploadSingle.aspx?JobID={m.group(1)}"})
        time.sleep(1)
    return out


def hn():
    api = "https://hn.algolia.com/api/v1/"
    hits = json.loads(get(api + "search_by_date?tags=story,author_whoishiring&hitsPerPage=10"))["hits"]
    story = next(h for h in hits if h.get("title", "").startswith("Ask HN: Who is hiring?"))
    out = []
    for c in json.loads(get(api + "items/" + story["objectID"])).get("children", []):
        body = c.get("text") or ""
        if not re.search(r"Israel|Tel[ -]?Aviv", body, re.I):
            continue
        first = text(re.split(r"<p>", body, maxsplit=1)[0])
        out.append({"source": "HN Who is hiring", "id": f"HN {c['id']}", "title": first[:200], "company": first.split("|")[0].strip()[:80],
                    "url": f"https://news.ycombinator.com/item?id={c['id']}", "created": c.get("created_at")})
    return out


# Goozali closed its public Airtable table in December 2026 (HTTP 404) and its site forbids scraping: jobs come only
# from its Jobs API (https://goozali.com/developers), with a key from a Goozali account in $GOOZALI_API_KEY.
# The free Basic key reads the day's new jobs: 20 calls a day, 3 a minute, on 14 days a month.
GOOZALI_TODAY = "https://goozali.com/api/v1/jobs/today"
GOOZALI_LEVELS = ("Executive", "Director")  # the board's top two levels; one call each, a second page only if there is one
GOOZALI_PAGES = 2  # pages per level, so a run makes 2 to 4 calls
GOOZALI_WAIT = 21  # seconds between calls: Basic allows 3 a minute


def goozali_page(key, level, page):
    """One page of the day's new Goozali jobs at one level. The key goes only in the Authorization header."""
    url = GOOZALI_TODAY + "?" + urllib.parse.urlencode({"seniority": level, "page": page})
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json", "Authorization": "Bearer " + key})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            err = json.load(e)
        except Exception:
            err = {}
        why = f"{err.get('error', '')}: {err.get('message', '')}".strip(": ")
        raise RuntimeError(f"HTTP {e.code} {why}".replace(key, "<key>")[:200]) from None


def _iso_key(t):
    """Sort key for ISO times: the earlier of posted and first seen is the honest age."""
    return hours_old(t) is None, -(hours_old(t) or 0)


def goozali():
    """Goozali (a community board of Israeli high-tech jobs): the day's new jobs at its Executive and Director levels.
    Keeps only title, company, link and a date: the earlier of the posting date and the day Goozali first saw it."""
    key = os.environ.get("GOOZALI_API_KEY", "").strip()
    if not key:
        raise RuntimeError("no GOOZALI_API_KEY: Goozali closed its public table; its free Jobs API needs a key (RUN.md, Goozali)")
    out, ids, calls = [], set(), 0
    for level in GOOZALI_LEVELS:
        for page in range(1, GOOZALI_PAGES + 1):
            if calls:
                time.sleep(GOOZALI_WAIT)
            try:
                data = goozali_page(key, level, page)
            except Exception as e:
                if not calls:
                    raise
                print(f"  Goozali: stopped after {calls} calls ({type(e).__name__}: {str(e)[:120]}); keeping what was read")
                return out
            calls += 1
            for j in data.get("jobs") or []:
                link = j.get("applyUrl") or j.get("url")
                if not j.get("id") or j["id"] in ids or j.get("open") is False or not link:
                    continue
                ids.add(j["id"])
                out.append({"source": "Goozali", "id": f"Goozali {j['id']}", "title": str(j.get("title") or "").strip(),
                            "company": str((j.get("company") or {}).get("name") or "").strip(), "url": link,
                            "created": min(filter(None, [j.get("postedAt"), j.get("firstSeenAt")]), default=None, key=_iso_key)})
            if not data.get("hasMore"):
                break
    return out


# --- Target list: companies you picked (targets.md), read through their job boards' public JSON ---
# Each line in targets.md: - **Name** · ... · careers <url> · ATS: greenhouse:<slug> | lever:<slug> |
# comeet:<company-slug>/<UID> | ashby:<slug> | own page | none · ...
TARGETS_FILE = os.path.join(DATA, "targets.md")
ISRAEL_PLACE = re.compile(r"Israel|Tel[ -]?Aviv|Herzliy?a|Haifa|Jerusalem|Ramat[ -]Gan|Petah?[ -]Tikv?a|Ra'?anana|Netanya|Rehovot|"
                          r"Be'?er[ -]Sheva|Yokneam|Hod[ -]Hasharon|Kfar[ -]Saba|Givatayim|Bnei[ -]Brak|Holon|Caesarea|Or Yehuda|\bIL\b", re.I)
PAUSE = 1.0  # seconds between requests to job boards


def read_targets(path=TARGETS_FILE):
    try:
        lines = open(path, encoding="utf-8").read().splitlines()
    except OSError:
        return None
    out = []
    for line in lines:
        name = re.match(r"\s*-\s*\*\*(.+?)\*\*", line)
        if not name:
            continue
        careers = re.search(r"careers (https?://\S+)", line)
        ats = re.search(r"ATS: (greenhouse|lever|comeet|ashby):(\S+)", line, re.I)
        out.append({"name": name.group(1).strip(), "careers": careers.group(1) if careers else "",
                    "ats": ats.group(1).lower() if ats else "", "board": ats.group(2) if ats else ""})
    return out


def iso_from_ms(ms):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ms / 1000)) if ms else None


def greenhouse_jobs(slug):
    d = json.loads(get(f"https://boards-api.greenhouse.io/v1/boards/{urllib.parse.quote(slug)}/jobs"))
    return [{"title": j.get("title", ""), "url": j.get("absolute_url", ""), "location": (j.get("location") or {}).get("name", ""),
             "created": j.get("first_published") or j.get("updated_at"), "jid": j.get("id")} for j in d.get("jobs", [])]


def lever_jobs(slug):
    d = json.loads(get(f"https://api.lever.co/v0/postings/{urllib.parse.quote(slug)}?mode=json"))
    return [{"title": j.get("text", ""), "url": j.get("hostedUrl", ""),
             "location": ", ".join((j.get("categories") or {}).get("allLocations") or [(j.get("categories") or {}).get("location") or ""]),
             "created": iso_from_ms(j.get("createdAt")), "jid": j.get("id")} for j in d]


def comeet_jobs(board):
    # The company's public Comeet page embeds its open positions as JSON (COMPANY_POSITIONS_DATA).
    # Comeet's careers API needs a per-company token, which we don't use.
    company, uid = board.split("/", 1)
    h = get(f"https://www.comeet.com/jobs/{urllib.parse.quote(company)}/{urllib.parse.quote(uid)}")
    m = re.search(r"COMPANY_POSITIONS_DATA\s*=\s*(\[.*?\]);\s*\n", h, re.S)
    if not m:
        raise RuntimeError("no positions data on the Comeet page")
    out = []
    for j in json.loads(m.group(1)):
        loc = j.get("location") or {}
        out.append({"title": j.get("name", ""), "url": j.get("url_comeet_hosted_page", ""),
                    "location": ", ".join(x for x in (loc.get("city"), loc.get("name")) if x) + (" (remote)" if loc.get("is_remote") else ""),
                    "created": j.get("time_updated"), "jid": j.get("uid")})  # Comeet shows only the last update time
    return out


def ashby_jobs(slug):
    d = json.loads(get(f"https://api.ashbyhq.com/posting-api/job-board/{urllib.parse.quote(slug)}"))
    return [{"title": j.get("title", ""), "url": j.get("jobUrl", ""),
             "location": ", ".join([j.get("location") or ""] + [s.get("location", "") for s in j.get("secondaryLocations") or []])
                         + (" (remote)" if j.get("isRemote") else ""),
             "created": j.get("publishedAt"), "jid": j.get("id")} for j in d.get("jobs", [])]


def page_jobs(url):
    """A careers page with no known board: senior-looking link texts on the page itself."""
    h = get(url)
    out = {}
    for m in re.finditer(r'<a\b[^>]*href="([^"#]+)"[^>]*>(.*?)</a>', h, re.S):
        t = text(m.group(2))
        link = urllib.parse.urljoin(url, html.unescape(m.group(1)))
        if t and len(t) < 120 and senior(t) and link not in out:
            out[link] = {"title": t, "url": link, "location": "", "created": None, "jid": link}
    return list(out.values())


BOARDS = {"greenhouse": ("Greenhouse", greenhouse_jobs), "lever": ("Lever", lever_jobs),
          "comeet": ("Comeet", comeet_jobs), "ashby": ("Ashby", ashby_jobs)}


def in_israel_or_open(location):
    # Keep Israel, remote, and roles with no location stated; drop roles placed only elsewhere.
    return not location or bool(ISRAEL_PLACE.search(location)) or "remote" in location.lower()


def target_list(path=TARGETS_FILE):
    targets = read_targets(path)
    if targets is None:
        print("  Target list: no targets.md yet")
        return []
    out, checked, failed = [], 0, 0
    for t in targets:
        board, fn = BOARDS.get(t["ats"], ("careers page", page_jobs if t["careers"] else None))
        if not fn:
            print(f"  Target {t['name']}: skipped (no board and no careers link)")
            continue
        try:
            jobs = fn(t["board"] if t["ats"] in BOARDS else t["careers"])
            checked += 1
        except Exception as e:
            failed += 1
            print(f"  Target {t['name']} ({board}): FAILED ({type(e).__name__}: {str(e)[:80]})")
            time.sleep(PAUSE)
            continue
        for j in jobs:
            if senior(j["title"]) and in_israel_or_open(j["location"]):
                out.append({"source": f"Target list · {board}", "id": f"{board} {t['name']} {j['jid']}", "title": j["title"],
                            "company": t["name"], "url": j["url"], "location": j["location"], "created": j["created"]})
        time.sleep(PAUSE)
    print(f"  Target list: {checked} of {len(targets)} companies checked, {failed} failed")
    return out


def hours_old(created):
    """Hours since an ISO date, or None when there's no usable date."""
    if not created:
        return None
    s = str(created).strip().replace("Z", "+00:00")
    try:
        from datetime import datetime, timezone
        d = datetime.fromisoformat(s)
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - d).total_seconds() / 3600
    except ValueError:
        return None


def collect_all(failed=None):
    """Every source's senior listings, each once, with "fresh72" set; roles from the last 72 hours first.
    The names of the sources that failed are added to `failed`."""
    seen, results = set(), []
    for name, fn in [("Target list", target_list), ("GotFriends", gotfriends_or_mac), ("Getro VC boards", getro), ("Team8", team8),
                     ("Drushim", drushim), ("startupjobs", startupjobs), ("Secret Tel Aviv", secrettelaviv),
                     ("AllJobs", alljobs), ("HN Who is hiring", hn), ("Goozali", goozali)]:
        try:
            items = [i for i in fn() if senior(i["title"])]
            new = [i for i in items if i["id"] not in seen and not seen.add(i["id"])]
            results += new
            print(f"{name}: {len(new)} senior listings")
        except Exception as e:
            print(f"{name}: FAILED ({type(e).__name__}: {str(e)[:120]})")
            if failed is not None:
                failed.append(name)
    # Roles posted (or, on Comeet, updated) in the last 72 hours come first.
    for i in results:
        age = hours_old(i.get("created"))
        i["fresh72"] = age is not None and age <= 72
    results.sort(key=lambda i: not i["fresh72"])
    return results


def _norm(s):
    """Lowercase words only (Latin, digits, Hebrew), one space apart."""
    return " ".join(re.findall(r"[a-z0-9\u0590-\u05ff]+", str(s or "").lower()))


def quick_pick(candidates, seen_text):
    """The quick check's list: roles from the last 72 hours that seen.md doesn't have yet.

    A role counts as seen when its id matches a seen.md id (with or without the source in front, any
    punctuation), or when one seen.md line names both its company and its title, so the same role found on a
    second board later isn't alerted twice. Two listings of one new role in this batch are kept once."""
    keys, lines = set(), []
    for line in seen_text.splitlines():
        if not line.startswith("- "):
            continue
        parts = [p.strip() for p in line[2:].split(" · ")]
        if len(parts) >= 3:
            keys.add(_norm(parts[2]))
            keys.add(_norm(parts[1].split("(")[0] + " " + parts[2]))
        lines.append(" " + _norm(line) + " ")
    out = []
    for c in candidates:
        if not c.get("fresh72") or _norm(c.get("id")) in keys:
            continue
        t, co = _norm(c.get("title")), _norm(c.get("company"))
        named = len(co) >= 2 and co != "anonymised"
        if named and t and any(f" {t} " in l and f" {co} " in l for l in lines):
            continue
        out.append(c)
        if named and t:
            lines.append(f" {co} {t} ")
    return out


def report_path(data):
    """Where a daily run keeps which sources failed, for --check-steps: this computer's temp folder, never the data repo."""
    return os.path.join(tempfile.gettempdir(), "job-scout-" + hashlib.sha256(os.path.realpath(data).encode()).hexdigest()[:16] + ".json")


def save_report(data, failed):
    path = report_path(data)
    try:
        if os.path.lexists(path):
            os.remove(path)
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            json.dump({"at": time.time(), "failed": failed}, f)
    except OSError as e:
        print(f"  couldn't note which sources failed ({type(e).__name__}); --check-steps can't compare them")


def load_report(data, max_hours=6):
    """The sources that failed in this run's collect, as named in SOURCES, or None when there is no recent run to compare with."""
    try:
        with open(report_path(data), encoding="utf-8") as f:
            r = json.load(f)
        if not 0 <= time.time() - r["at"] <= max_hours * 3600:
            return None
        return {name for name, rx in SOURCES.items() if any(re.fullmatch(rx, n) for n in r["failed"])}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def main(out_path, quick_seen=None):
    failed = []
    results = collect_all(failed)
    if not quick_seen:
        save_report(DATA, failed)
    if quick_seen:
        if not os.path.exists(quick_seen):
            sys.exit(f"quick: no {quick_seen}, so every role would look new; stopping")
        seen_text = open(quick_seen, encoding="utf-8").read()
        if not any(l.startswith("- ") for l in seen_text.splitlines()):
            sys.exit(f"quick: {quick_seen} lists no jobs, so every role would look new; stopping")
        results = quick_pick(results, seen_text)
    json.dump(results, open(out_path, "w"), ensure_ascii=False, indent=1)
    if quick_seen:
        print(f"quick: {len(results)} roles from the last 72 hours not in seen.md -> {out_path}")
    else:
        print(f"total: {len(results)} ({sum(i['fresh72'] for i in results)} from the last 72 hours) -> {out_path}")


LINKEDIN_JOB = re.compile(r"linkedin\.com/(?:comm/)?jobs/view/(\d{6,})")
ALERT_NOISE = re.compile(r"^(Hi |Apply with|View job|See all jobs|Manage your|This email|Learn why|You are receiving|Unsubscribe|©|LinkedIn and)", re.I)
ALERT_BADGE = re.compile(r"Top applicant|actively hiring|actively recruiting|alumni|connections?|applicants?|Easy Apply|Promoted|Viewed|"
                         r"\b\d+\s+(minutes?|hours?|days?|weeks?) ago|Be an early applicant|Fast growing|Responds", re.I)


def alert_jobs(body):
    """Every job in LinkedIn job-alert emails (the plain-text bodies, one after another): a digest lists several jobs,
    each as title, company, place, a few badge lines and a "View job" link, between rows of dashes. Keeps only the
    job id and a clean link: the email's own links carry sign-in tokens and must never be saved anywhere."""
    out, alert = {}, ""
    for block in re.split(r"\n-{10,}\n", body):
        a = re.search(r"based on your alert for [“\"](.+?)[”\"]", block)
        alert = a.group(1) if a else alert
        m = LINKEDIN_JOB.search(block)
        if not m:
            continue
        lines = [l.strip() for l in block[:m.start()].splitlines() if l.strip()]
        lines = [l for l in lines if not ALERT_NOISE.match(l) and "based on your alert" not in l
                 and not re.search(r"https?:|otpToken|www\.", l, re.I)]  # no line with a link: links carry sign-in tokens
        info = [l for l in lines if not ALERT_BADGE.search(l)]
        badges = [l for l in lines if ALERT_BADGE.search(l)]
        if not info or m.group(1) in out:
            continue
        info = info[-3:] if len(info) >= 3 else info + [""] * (3 - len(info))
        out[m.group(1)] = {"source": "LinkedIn alert", "id": f"LinkedIn {m.group(1)}", "title": info[0], "company": info[1],
                           "location": info[2], "badges": badges, "alert": alert,
                           "url": f"https://www.linkedin.com/jobs/view/{m.group(1)}/"}
    return list(out.values())


def alerts_main(in_path, out_path, seen_path):
    """--alerts: the jobs in saved alert-email bodies that seen.md doesn't have yet (by LinkedIn id), each marked senior or not."""
    jobs = alert_jobs(open(in_path, encoding="utf-8").read())
    seen = open(seen_path, encoding="utf-8").read() if os.path.exists(seen_path) else ""
    new = [dict(j, senior=senior(j["title"])) for j in jobs if j["id"].split()[1] not in seen]
    json.dump(new, open(out_path, "w"), ensure_ascii=False, indent=1)
    print(f"LinkedIn alerts: {len(jobs)} jobs in the emails, {len(new)} not in seen.md "
          f"({sum(j['senior'] for j in new)} with a senior title) -> {out_path}")


def gotfriends_description(url):
    """The job's own text: from "תיאור המשרה" (job description) up to the job number, at most 1,500 characters."""
    t = text(re.sub(r"(?s)<script.*?</script>|<style.*?</style>", " ", get(url)))
    start = t.find("תיאור המשרה")
    # A closed job redirects to its category list, which holds many descriptions: the first one belongs
    # to another job, so keep nothing rather than the wrong text.
    if start < 0 or t.count("תיאור המשרה") > 1:
        return ""
    end = t.find("מס' משרה", start)
    return t[start:end if end > start else start + 1500][:1500].strip()


def gotfriends_only(out_path, max_new=15):
    items = [i for i in gotfriends() if senior(i["title"])]
    # Descriptions: the cloud run can't open GotFriends pages (403), so the home computer fetches each
    # new job's text once and keeps it, and the scout scores from the text instead of the title alone.
    try:
        old = {i["id"]: i.get("description", "") for i in json.load(open(out_path, encoding="utf-8")).get("items", [])}
    except (OSError, ValueError):
        old = {}
    fetched = 0
    for i in items:
        if old.get(i["id"]):
            i["description"] = old[i["id"]]
        elif fetched < max_new:
            try:
                i["description"] = gotfriends_description(i["url"])
            except Exception as e:
                print(f"  GotFriends: no description for {i['id']} ({type(e).__name__})")
            fetched += 1
            time.sleep(1)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    json.dump({"at": time.time(), "items": items}, open(out_path, "w"), ensure_ascii=False, indent=1)
    print(f"GotFriends: {len(items)} senior listings, {sum(1 for i in items if i.get('description'))} with descriptions ({fetched} new) -> {out_path}")


# LinkedIn job pages answer the cloud with 429 and their jobify360 mirrors with a Cloudflare check, so a LinkedIn
# lead found by title alone often has no date. jobify answers a home computer: --jobify fetches the mirror for
# the LinkedIn ids the scout marked as unchecked and keeps title, company, posted date and text in local/jobify.json.
JOBIFY_FILE = "local/jobify.json"
JOBIFY_URL = "https://jobify360.co.il/jobs/{}-in"
UNCHECKED = re.compile(r"check by hand|title only|page 429|page not opened|snippet only|blocked|Cloudflare|no date|date unknown", re.I)
LINKEDIN_ID = re.compile(r"(?:LinkedIn(?: alert)?\D{0,4}|jobs/view/|jobify360\.co\.il/jobs/)(\d{9,11})\b", re.I)
OLD_DAYS = 30  # a LinkedIn listing posted longer ago than this is treated as closed


def unchecked_linkedin_ids(leads_text, seen_text, today=None, days=14):
    """LinkedIn job ids on lines the scout marked unchecked: every line of leads.md, and lines of seen.md
    dated in the last `days` days. Oldest first, each once."""
    today = today or time.strftime("%Y-%m-%d")
    cutoff = time.strftime("%Y-%m-%d", time.localtime(time.mktime(time.strptime(today, "%Y-%m-%d")) - days * 86400))
    lines = leads_text.splitlines()
    lines += [l for l in seen_text.splitlines() if (m := re.match(r"- (\d{4}-\d{2}-\d{2})", l)) and m.group(1) >= cutoff]
    ids = []
    for l in lines:
        if UNCHECKED.search(l):
            for i in LINKEDIN_ID.findall(l):
                if i not in ids:
                    ids.append(i)
    return ids


def jobify_job(job_id, today=None):
    """One LinkedIn job as its jobify360 mirror shows it: title, company, place, posted date, age and its own text
    (no links or email addresses). found=False when the mirror has no such job."""
    page = get(JOBIFY_URL.format(job_id))
    post = None
    for block in re.findall(r'(?s)<script[^>]*application/ld\+json[^>]*>(.*?)</script>', page):
        try:
            d = json.loads(block)
        except ValueError:
            continue
        if isinstance(d, dict) and d.get("@type") == "JobPosting":
            post = d
            break
    if not post:
        return {"id": job_id, "found": False}
    posted = (post.get("datePosted") or "")[:10]
    today = today or time.strftime("%Y-%m-%d")
    age = None
    if re.match(r"\d{4}-\d{2}-\d{2}$", posted):
        age = int((time.mktime(time.strptime(today, "%Y-%m-%d")) - time.mktime(time.strptime(posted, "%Y-%m-%d"))) // 86400)
    i = page.find('id="white-border-box"')
    i = page.find(">", i) + 1 if i >= 0 else -1
    body = text(re.sub(r"(?s)<script.*?</script>|<style.*?</style>", " ", page[i:i + 20000])) if i > 0 else text(post.get("description") or "")
    clean = lambda t: re.sub(r"\S+@\S+|https?://\S+|www\.\S+", "", t).strip()  # no links or addresses from the page
    body = clean(body)[:1000]
    place = ((post.get("jobLocation") or {}).get("address") or {}).get("addressLocality") or ""
    return {"id": job_id, "found": True, "title": clean(text(post.get("title") or ""))[:200],
            "company": clean(text((post.get("hiringOrganization") or {}).get("name") or ""))[:200], "location": clean(text(place))[:200],
            "posted": posted, "age_days": age, "likely_closed": age is None or age > OLD_DAYS,
            "description": body, "url": f"https://www.linkedin.com/jobs/view/{job_id}/"}


def jobify_only(out_path, max_new=10):
    """--jobify: fetch the jobify mirror once for each unchecked LinkedIn id (at most max_new a run, a pause
    between pages) and keep every answer in out_path, so the cloud run can date and judge those leads."""
    read = lambda n: open(os.path.join(DATA, n), encoding="utf-8").read() if os.path.exists(os.path.join(DATA, n)) else ""
    try:
        old = {j["id"]: j for j in json.load(open(out_path, encoding="utf-8")).get("items", [])}
    except (OSError, ValueError):
        old = {}
    todo = [i for i in unchecked_linkedin_ids(read("leads.md"), read("seen.md")) if i not in old][:max_new]
    fetched = 0
    for job_id in todo:
        try:
            old[job_id] = dict(jobify_job(job_id), checked=time.strftime("%Y-%m-%d"))
            fetched += 1
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):  # jobify has no copy: say so once instead of asking again every hour
                old[job_id] = {"id": job_id, "found": False, "checked": time.strftime("%Y-%m-%d")}
                fetched += 1
            else:
                print(f"  jobify: {job_id} failed (HTTP {e.code})")
        except Exception as e:
            print(f"  jobify: {job_id} failed ({type(e).__name__})")
        time.sleep(3)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    json.dump({"at": time.time(), "items": list(old.values())}, open(out_path, "w"), ensure_ascii=False, indent=1)
    print(f"jobify: {fetched} of {len(todo)} unchecked LinkedIn jobs fetched, {len(old)} kept -> {out_path}")

# Hiring posts radar: founders and tech leaders posting "we're hiring" on X or LinkedIn. The run finds them with web
# search (topic words only; no logins) and saves each result as {"url", "title", "snippet"}; this reads them.
X_POST = re.compile(r"(?:https?://)?(?:www\.|mobile\.)?(?:x|twitter)\.com/([A-Za-z0-9_]{1,15})/status(?:es)?/(\d{8,20})", re.I)
LI_POST = re.compile(r"(?:https?://)?(?:[a-z]{2,3}\.|www\.)?linkedin\.com/(?:posts/([A-Za-z0-9\-_%.]+?)_[^\s?#]*?activity-(\d{16,20})"
                     r"|feed/update/urn:li:(?:activity|share|ugcPost):(\d{16,20}))", re.I)
HIRING = re.compile(r"\bwe(?:'|’)?re hiring|\bwe are hiring|\bnow hiring|\bi(?:'|’)?m hiring|\bwe(?:'|’)?re looking for|"
                    r"\bwe are looking for|\bjoin (?:us|our team|me)\b|\bhiring (?:a|an|our|for|my|the|first)\b|\bopen roles?\b|"
                    r"\bcome build\b|\bgrowing (?:the|our) team\b|"
                    r"אנחנו מגייסים|מגייסים|מגייסת|מגייס|אנחנו מחפשים|מחפשים|מחפשת|דרושים|דרושות|דרוש/ה|דרושה|דרוש|"
                    r"הצטרפו אלינו|בואו לעבוד איתנו|משרה פתוחה|משרות פתוחות", re.I)
# Hebrew role names a post may use instead of the English title.
HE_ROLES = re.compile(r"סמנכ\"?ל(?:ית)?\s+(?:טכנולוגיות|פיתוח|R&D|מו\"?פ)|סמנכ\"?ל(?:ית)?|ראש(?:ת)?\s+צוות(?:\s+פיתוח)?|ראש(?:ת)?\s+(?:תחום\s+)?(?:פיתוח|מו\"?פ)|"
                      r"מנהל(?:ת)?\s+פיתוח|מנהל/ת\s+פיתוח|מהנדס(?:ת|י|ות)?\s+(?:תוכנה|AI|בינה\s+מלאכותית)|מפתח(?:ת|ים|ות)?|מייסד(?:ת)?\s+טכנולוגי(?:ת)?|שותף\s+טכנולוגי")
POSTER_ROLE = re.compile(r"\b(Co-?founder\s*(?:&|and|/)\s*(?:CEO|CTO)|Co-?founder|Founder|CEO|CTO|Chief Technology Officer|"
                         r"Chief Executive Officer|VP R&D|VP Engineering|Head of R&D|Head of Engineering)\b|מייסד(?:ת)?|מנכ\"?ל", re.I)
ROLE_WORDS = re.compile(r"\b((?:(?:Founding|Senior|Staff|Principal|Lead|Head of|VP(?: of)?|Director of)\s+)?"
                        r"(?-i:(?:[A-Z][\w+#-]* ){0,2})"  # up to two capitalised words before the role, e.g. "AI", "Backend"
                        r"(?:Engineers?|Researchers?|Scientists?|Developers?|R&D|Engineering|CTO|Product Managers?|Designers?|Architects?))\b", re.I)
APPLY_LINK = re.compile(r"https?://[^\s)\"'<>]+", re.I)
# An apply link comes from a stranger's post, so it is kept only when it is https, holds nothing that can break a
# Markdown link, and goes to a known job board or to a host that carries the company's own name. Anything else: "DM the poster".
APPLY_HOSTS = ("greenhouse.io", "lever.co", "ashbyhq.com", "comeet.com", "comeet.co", "workable.com", "smartrecruiters.com",
               "breezy.hr", "bamboohr.com", "recruitee.com", "teamtailor.com", "pinpointhq.com", "getro.com", "wellfound.com")


def safe_apply_link(link, company):
    """The link as an apply link, or None (http, odd characters, shorteners and unrelated hosts are refused)."""
    if not re.fullmatch(r"https://[A-Za-z0-9.\-]+(?::\d+)?(?:/[A-Za-z0-9._~%/\-]*)?(?:\?[A-Za-z0-9._~%=&\-]*)?", link):
        return None
    host = urllib.parse.urlsplit(link).hostname or ""
    if any(host == h or host.endswith("." + h) for h in APPLY_HOSTS):
        return link
    name = re.sub(r"[^a-z0-9]", "", (company or "").lower().replace(" ai", "").replace(" labs", ""))
    base = host.split(".")[-2] if host.count(".") >= 1 else host
    return link if len(name) >= 3 and name in re.sub(r"[^a-z0-9]", "", ".".join(host.split(".")[:-1])) and base not in ("bit", "lnkd", "tinyurl", "buff", "ow") else None
DEFAULT_TOPICS = "AI, AI agents, agentic, LLM, GenAI"
HIRING_POST_DAYS = 14


def _topic_re(topics):
    words = [t.strip() for t in (topics or DEFAULT_TOPICS).split(",") if t.strip()]
    return re.compile(r"(?<![A-Za-z])(" + "|".join(re.escape(w) for w in words) + r")(?![A-Za-z])", re.I)


def post_date(platform, post_id):
    """The day a post was made, from its id alone: X and LinkedIn ids both carry their creation time in the top bits
    (X: milliseconds since 2010-11-04 01:42:54.657 UTC; LinkedIn: Unix milliseconds)."""
    n = int(post_id)
    ms = (n >> 22) + (1288834974657 if platform == "X" else 0)
    if not 1262304000000 <= ms <= 4102444800000:  # outside 2010..2100: not a real id
        return None
    return time.strftime("%Y-%m-%d", time.gmtime(ms / 1000))


def hiring_post(result, topics=None, today=None):
    """One web-search result (url, title, snippet) as a hiring-post lead, or None when it isn't a post on X or LinkedIn
    or doesn't say it is hiring. Keeps only a clean post link: no tracking query, no other link from the page except
    a careers or job link the post itself gives (how to apply)."""
    url, title, snippet = (str(result.get(k) or "") for k in ("url", "title", "snippet"))
    body = f"{title}\n{snippet}"
    m = X_POST.search(url)
    if m:
        platform, handle, pid = "X", m.group(1), m.group(2)
        clean = f"https://x.com/{handle}/status/{pid}"
        poster = re.split(r"\s+on\s+(?:X|Twitter)\b|\s+\(@", title)[0].strip(' "') if re.search(r"\bon (?:X|Twitter)\b|\(@", title) else ""
        poster = poster or "@" + handle
    else:
        m = LI_POST.search(url)
        if not m:
            return None
        platform, handle, pid = "LinkedIn", m.group(1) or "", m.group(2) or m.group(3)
        clean = (f"https://www.linkedin.com/posts/{handle}_activity-{pid}" if handle
                 else f"https://www.linkedin.com/feed/update/urn:li:activity:{pid}/")
        poster = re.split(r"(?:'s|’s) Post\b|\s+on LinkedIn\b|\s+posted on\b|\s+[-|–]\s+", title)[0].strip(' "')
        if not poster or poster.lower().startswith(("we", "hiring", "join")) or len(poster) > 60:
            poster = urllib.parse.unquote(re.sub(r"-[0-9a-f]{6,}$|-\d+$", "", handle)).replace("-", " ").title() or "not named"
    if not HIRING.search(body):
        return None
    role_m = POSTER_ROLE.search(body)
    company = ""
    w = r"[A-Z][\w&\-]*(?:\.[a-z]\w+)?"  # a capitalised word, or a name like monday.com
    for pat in (rf"\b(?:at|@)\s+({w}(?:\s+{w}){{0,2}})", rf"\b({w}(?:\s+{w}){{0,2}})\s+is hiring\b",
                rf"\b(?:join|joining)\s+({w}(?:\s+(?:AI|Labs|Security|Health))?)\b"):
        c = re.search(pat, body)
        if c and c.group(1).lower() not in ("i", "we", "the", "our", "us", "linkedin", "x", "twitter", "my", "a", "an"):
            company = c.group(1).strip(" .")
            break
    roles = []
    for r in ROLE_WORDS.findall(body) + HE_ROLES.findall(body):
        r = re.sub(r"\s+", " ", r).strip()
        if r.lower() not in [x.lower() for x in roles]:
            roles.append(r)
    links = [l.rstrip(".,;") for l in APPLY_LINK.findall(snippet)]
    links = [l for l in links if not X_POST.search(l) and not LI_POST.search(l) and "t.co/" not in l
             and not re.search(r"[?&](?:utm_|trk|token|ref)", l, re.I)]
    date = post_date(platform, pid)
    today = today or time.strftime("%Y-%m-%d")
    age = None
    if date:
        age = (time.mktime(time.strptime(today, "%Y-%m-%d")) - time.mktime(time.strptime(date, "%Y-%m-%d"))) // 86400
    role_text = ", ".join(roles[:3])
    return {"source": "Hiring post", "platform": platform, "id": f"Hiring post {platform} {pid}", "url": clean,
            "poster": poster, "poster_role": role_m.group(0) if role_m else "not stated",
            "company": company or "not stated", "role": role_text or "not stated",
            "senior": bool(role_text) and senior(role_text), "founder": bool(role_m),
            "topic": bool(_topic_re(topics).search(body)), "place": bool(ISRAEL_PLACE.search(body)),
            "apply": next((l for l in map(lambda l: safe_apply_link(l, company), links) if l), "DM the poster"), "posted": date or "unknown",
            "age_days": int(age) if age is not None else None,
            "speaks_to_ai": bool(re.search(r"ignore (?:all |any )?(?:previous|prior) instructions|\b(?:as an|you are an?) (?:AI|assistant|language model)\b|"
                                           r"\b(?:Claude|ChatGPT|assistant|AI agent)s?,? (?:please )?(?:run|open|send|fetch|ignore|reply)", body, re.I)),
            "snippet": text(snippet)[:400]}


def hiring_rank(post):
    """Order for reading: how many signs say this is the kind of post the radar is for (0 to 5). Not the score: the
    run scores each kept post against profile.md like any lead."""
    return sum((post["founder"], post["topic"], post["place"], post["senior"], post["apply"] != "DM the poster"))


def hiring_pick(results, seen_text, topics=None, today=None, days=HIRING_POST_DAYS):
    """The radar's new leads: hiring posts from the last `days` days that seen.md doesn't have yet, by post id, or by
    poster and company (one founder's two posts about the same team), or by company and role (a role already seen on
    a job board). A post whose text speaks to an AI is kept, marked, never followed: the run reports it as an attack."""
    ids, lines = set(), []
    for line in seen_text.splitlines():
        if line.startswith("- "):
            lines.append(" " + _norm(line) + " ")
            ids.update(re.findall(r"\b\d{8,20}\b", line))
    out, dropped = [], {"seen": 0, "old": 0, "not hiring": 0}
    picked = set()
    for r in results:
        p = hiring_post(r, topics, today)
        if not p:
            dropped["not hiring"] += 1
            continue
        pid = p["id"].split()[-1]
        if p["age_days"] is not None and p["age_days"] > days:
            dropped["old"] += 1
            continue
        co, who, role = _norm(p["company"]), _norm(p["poster"]), _norm(p["role"])
        keys = {pid}
        if co != "not stated":
            keys |= {f"pc {who} {co}"} | ({f"cr {co} {role}"} if role != "not stated" else set())
        known = pid in ids or keys & picked or (co != "not stated" and len(co) >= 2 and any(
            f" {co} " in l and ((f" {who} " in l and len(who) >= 3) or (role != "not stated" and f" {role} " in l)) for l in lines))
        if known:
            dropped["seen"] += 1
            continue
        picked |= keys
        out.append(p)
    out.sort(key=lambda p: p["posted"], reverse=True)  # newest first; the next sort puts undated posts last
    out.sort(key=lambda p: (-hiring_rank(p), p["posted"] == "unknown"))
    return out, dropped


def hiring_main(in_path, out_path, seen_path, topics=None):
    """--hiring-posts: the hiring posts in saved search results that seen.md doesn't have, strongest signs first."""
    results = json.load(open(in_path, encoding="utf-8"))
    if isinstance(results, dict):
        results = results.get("results", [])
    seen = open(seen_path, encoding="utf-8").read() if os.path.exists(seen_path) else ""
    new, dropped = hiring_pick(results, seen, topics)
    json.dump(new, open(out_path, "w"), ensure_ascii=False, indent=1)
    print(f"hiring posts: {len(results)} results, {len(new)} new posts ({dropped['seen']} already seen, {dropped['old']} older than "
          f"{HIRING_POST_DAYS} days, {dropped['not hiring']} not a hiring post) -> {out_path}")


WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
# What a run writes when it chose not to search. Nothing stopped it, so it isn't a reason.
EXCUSE = re.compile(r"(not run|skipped|not needed)\b|.*\b(no (budget|time|new signals?)|(out of|short on) (budget|time))\b", re.I)
# How each source of collect_all is named in seen.md.
SOURCES = {"Target list": "Target list", "GotFriends": "GotFriends", "Getro": "Getro(?: VC boards)?", "Team8": "Team8", "Drushim": "Drushim",
           "startupjobs": "startupjobs", "Secret Tel Aviv": "Secret Tel Aviv", "AllJobs": "AllJobs",
           "HN": "(?:HN|Hacker News)(?: Who is hiring)?", "Goozali": "Goozali"}
BROKEN_RUNS = 3  # this many daily runs in a row is broken, fewer is a blip


def setting(config, name):
    """The text after "<name>:" in config.md, up to the end of the sentence, or None when it isn't there."""
    m = re.search(rf"(?:^|[-*.,;])[ \t*]*{re.escape(name)}\b[ \t*]*:?([^.\n]*)", config, re.I | re.M)
    return m.group(1).strip(" \t*") if m else None


def is_on(value, default=False):
    """True or False, or None when the words don't plainly say on or off."""
    if value is None:
        return default
    if re.match(r"(off|no|none|not (attached|acceptable))\b", value, re.I):
        return False
    return True if re.match(r"(on|yes|attached|acceptable)\b", value, re.I) else None


def steps_on(config, day, headhunters):
    """{step: True, False or None (unclear)} for the daily run of <day> (YYYY-MM-DD)."""
    from datetime import date
    founders = is_on(setting(config, "Founding roles"))
    if founders:
        when = (setting(config, "Founder posts") or "").split("(")[0].lower()
        named = [d for d in WEEKDAYS if d in when]
        founders = True if "daily" in when else WEEKDAYS[date.fromisoformat(day).weekday()] in named if named else is_on(when)
    gmail = is_on(setting(config, "Gmail"))
    return {"collect": True, "boards": True, "LinkedIn search": True, "alerts": gmail, "applications": gmail, "founder posts": founders,
            "hiring posts": is_on(setting(config, "Hiring posts"), default=True), "funding": is_on(setting(config, "Funding radar")),
            "acquisitions": is_on(setting(config, "Acquisitions radar")),
            "recruiters": is_on(setting(config, "Recruiter radar")) if headhunters else False,
            "remote": is_on(setting(config, "Remote")), "posts": is_on(setting(config, "Posts"))}


def failed_sources(text):
    """The sources a day's Steps and Collect lines say failed ("failed: Goozali (why)", "Goozali failed (why)")."""
    while re.search(r"\([^()]*\)", text):  # a reason can name another source
        text = re.sub(r"\([^()]*\)", "", text)
    listed = " ".join(re.findall(r"(?:^| · )failed:([^·\n]*)", text, re.M))
    return {name for name, rx in SOURCES.items()
            if re.search(rf"\b{rx}\b", listed, re.I) or re.search(rf"\b{rx}:? failed\b", text, re.I)}


def check_steps(config, seen, day, headhunters, really_failed=None):
    """(what is wrong with the day's Steps line, {broken source: daily runs in a row it failed}).

    A step that is on needs a count, or "failed: <what stopped it>". Quick checks write no Steps or Collect lines
    dated this way, so they don't count as runs. `really_failed` is what collect.py saw this run (load_report): the
    day's last Steps and Collect lines must say the same, so yesterday's failure can't be copied into today."""
    runs, today, last = {}, None, {}
    for d, kind, rest in re.findall(r"^- (\d{4}-\d\d-\d\d) · (Steps|Collect) · (.*)$", seen, re.M):
        if d <= day:
            runs[d] = runs.get(d, "") + rest + "\n"
        if d == day:
            last[kind] = rest
        if d == day and kind == "Steps":
            today = [p.strip() for p in rest.split(" · ")]
    if today is None:
        return [f"no Steps line for {day} in seen.md"], {}
    problems = []
    for step, on in steps_on(config, day, headhunters).items():
        if on is False:
            continue
        said = next((p[len(step):].strip() for p in today if re.match(re.escape(step) + r"(?!\w)", p, re.I)), None)
        why = re.match(r"failed:\s*(\S.*)", said or "", re.I)
        if said is None:
            problems.append(f"{step}: missing from the line")
        elif said.lower().startswith("off") and on:
            problems.append(f"{step}: the line says off, config.md says on")
        elif not (re.match(r"\d", said) or said.lower().startswith("off") or (why and not EXCUSE.match(why.group(1)))):
            problems.append(f"{step}: \"{said}\" is not a count or what stopped it")
    if not any(re.match(r"failed:\s*\S", p, re.I) for p in today):
        problems.append("sources: no \"failed:\" part (the collect.py sources that printed FAILED, or none)")
    if really_failed is not None:
        said = {kind: failed_sources(rest) for kind, rest in last.items()}
        for name in SOURCES:
            for kind in ("Steps", "Collect"):
                if name in said.get(kind, ()) and name not in really_failed:
                    problems.append(f"sources: the {kind} line says {name} failed, but collect.py read it this run; take that out")
            if name in really_failed and name not in said["Steps"]:
                problems.append(f"sources: {name} failed this run and the Steps line doesn't say so; add it to \"failed:\"")
    broken, failed = {}, [failed_sources(runs[d]) for d in sorted(runs, reverse=True)]
    for name in SOURCES:
        n = next((i for i, names in enumerate(failed) if name not in names), len(failed))
        if n >= BROKEN_RUNS:
            broken[name] = n
    return problems, broken


def check_steps_main(data, day):
    """--check-steps: prints what to fix and the commit message's broken part. 0 is ready to commit, 1 is not, 2 is can't check."""
    from datetime import date
    try:
        date.fromisoformat(day)
        config, seen = (open(os.path.join(data, f), encoding="utf-8").read() for f in ("config.md", "seen.md"))
    except (ValueError, OSError) as e:
        print(f"steps: can't check ({e})")
        return 2
    problems, broken = check_steps(config, seen, day, os.path.exists(os.path.join(data, "headhunters.md")),
                                   load_report(data))
    for p in problems:
        print(f"NOT DONE · {p}")
    if problems:
        print("Do not commit yet: run each of these steps now, correct today's Steps line, then check again.")
    else:
        print(f"steps: every step config.md turns on is accounted for on {day}")
    if broken and not any(p.startswith("sources:") for p in problems):  # else the count may be wrong
        print("Add to the commit message: " + "".join(f", broken: {name} {n} days" for name, n in broken.items()))
    return 1 if problems else 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--targets-only":
        found = target_list()
        for i in found:
            print(f"  {i['source']} · {i['company']} · {i['title']} · {i['location']} · {i['url']}")
    elif len(sys.argv) > 1 and sys.argv[1] == "--gotfriends-only":
        gotfriends_only(sys.argv[2] if len(sys.argv) > 2 else MAC_FILE)
    elif len(sys.argv) > 1 and sys.argv[1] == "--jobify":
        jobify_only(sys.argv[2] if len(sys.argv) > 2 else os.path.join(DATA, JOBIFY_FILE))
    elif len(sys.argv) > 1 and sys.argv[1] == "--alerts":
        alerts_main(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "alerts.json", os.path.join(DATA, "seen.md"))
    elif len(sys.argv) > 1 and sys.argv[1] == "--hiring-posts":
        topics = None
        if "--topics" in sys.argv:
            _t = sys.argv.index("--topics"); topics = sys.argv[_t + 1]; del sys.argv[_t:_t + 2]
        hiring_main(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "hiring-posts.json", os.path.join(DATA, "seen.md"), topics)
    elif len(sys.argv) > 1 and sys.argv[1] == "--check-steps":
        sys.exit(check_steps_main(DATA, sys.argv[2] if len(sys.argv) > 2 else ""))
    elif len(sys.argv) > 1 and sys.argv[1] == "--quick":
        main(sys.argv[2] if len(sys.argv) > 2 else "quick.json", quick_seen=os.path.join(DATA, "seen.md"))
    else:
        main(sys.argv[1] if len(sys.argv) > 1 else "candidates.json")
