// Run on the open Padlet board with javascript_tool, exactly as it is (commands/board.md, step 2).
// It asks the board for its list of posts, the same request the page itself makes. The page draws only the
// posts near the screen, so reading the page misses most of them. No picture is ever fetched.
// Returns total (all posts), posts [[id, last edit]] of the last 60 days, and albums (all Google Photos links).
// The words stay in window.boardPosts, to be read only for the new posts. An error means the board was not read.
await (async () => {
  const ids = new Set(document.documentElement.innerHTML.match(/\bboard_[A-Za-z0-9]{10,}/g));
  if (ids.size !== 1) throw new Error(ids.size ? 'more than one board on this page' : 'no board on this page');
  const id = [...ids][0];
  const all = [];
  for (let next = '', page = 0; ; page++) {
    if (page === 50) throw new Error('too many posts');
    const r = await fetch(`/api/10/wishes?wall_hashid=${id}&page_start=${encodeURIComponent(next)}`);
    if (!r.ok) throw new Error('the board answered ' + r.status);
    const j = await r.json();
    all.push(...j.data.map(x => x.attributes || x));
    next = j.meta.next;
    if (!next) break;
  }
  const shown = all.filter(x => x.published && !x.is_content_hidden);
  if (!shown.length) throw new Error('no posts');
  // Without this, a field Padlet renamed would look like a day with nothing new.
  if (!shown.every(x => x.id && /^\d{4}-\d\d-\d\dT/.test(x.content_updated_at) && 'attachment' in x && 'body' in x
                   && ('headline' in x || 'subject' in x))) throw new Error('the posts have another form');
  window.boardPosts = {};
  const albums = new Set();
  for (const x of shown) {
    const body = new DOMParser().parseFromString(x.body || '', 'text/html');   // inert: nothing in it runs or loads
    const links = [x.attachment, ...[...body.querySelectorAll('a[href]')].map(a => a.href)].filter(Boolean);
    const words = [x.headline, x.subject, body.body.textContent, x.attachment_caption].join(' ');   // typed addresses
    [...links, ...(words.match(/https:\/\/[^\s<>"']+/g) || [])]
      .filter(h => /^https:\/\/photos\.(app\.goo\.gl|google\.com)\//.test(h)).forEach(h => albums.add(h));
    window.boardPosts[x.id] = {title: x.headline || x.subject || '', text: body.body.textContent,
                               caption: x.attachment_caption || '', edited: x.content_updated_at, links};
  }
  const since = new Date(Date.now() - 60 * 864e5).toISOString();   // on the first check, older posts are not news
  return {total: shown.length, albums: [...albums],
          posts: shown.filter(x => x.content_updated_at >= since).map(x => [String(x.id), x.content_updated_at])};
})()
