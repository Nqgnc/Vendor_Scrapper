// Installed before page scripts. Keep transient anchors until the next sample.
(() => {
  const links = new Set();
  const restriction = /limited view(?: of google maps)?|chế độ xem (?:bị )?(?:hạn chế|giới hạn)|unusual traffic|lưu lượng truy cập bất thường|verify (?:that )?you(?:'re| are) human|not a robot|access denied|captcha/i;
  let removedRestriction = null;
  let feedRevision = 0;
  const place = raw => {
    try {
      const u = new URL(raw, location.href);
      return u.origin === 'https://www.google.com' &&
        (/^\/maps\/place\/.+/.test(u.pathname) ||
         (/^\/maps\/?(?:search\/?)?$/.test(u.pathname) &&
          ['cid','ftid','query_place_id','place_id'].some(k => u.searchParams.get(k))));
    } catch { return false; }
  };
  function remember(raw) {
    if (raw && place(raw)) links.add(raw);
  }
  function scan(node) {
    if (node.nodeType !== 1) return;
    if (node.matches('a[href]')) remember(node.getAttribute('href'));
    for (const a of node.querySelectorAll('a[href]')) remember(a.getAttribute('href'));
  }
  new MutationObserver(records => {
    for (const r of records) {
      const el = r.target.nodeType === 1 ? r.target : r.target.parentElement;
      if (el?.closest('[role=feed]') || r.attributeName === 'aria-busy') feedRevision++;
      if (r.type === 'attributes' && r.attributeName === 'href') {
        if (r.target.matches('a')) {
          remember(r.oldValue);
          remember(r.target.getAttribute('href'));
        }
      } else {
        r.addedNodes.forEach(scan);
        r.removedNodes.forEach(node => {
          scan(node);
          if (node.nodeType === 1 && !node.matches('script,style')) {
            removedRestriction ||= node.innerText?.match(restriction)?.[0];
          }
        });
      }
    }
  }).observe(document, {subtree:true, childList:true, attributes:true,
                       characterData:true, attributeFilter:['href','aria-busy'], attributeOldValue:true});
  function visible(el) {
    return el && el.getClientRects().length && getComputedStyle(el).visibility !== 'hidden';
  }
  function visibleOne(sel) {
    return [...document.querySelectorAll(sel)].find(visible);
  }
  function marker(container, pattern) {
    if (!container) return null;
    for (const node of container.querySelectorAll('span,p,div,[role=status],[role=alert]')) {
      if (node.children.length || !visible(node) || node.closest('a,[role=article]')) continue;
      const text = node.innerText.trim();
      if (pattern.test(text)) return text;
    }
    return null;
  }
  window.mapsSample = () => {
    scan(document.documentElement);
    const feed = visibleOne('[role=feed]');
    const body = document.body?.innerText || '';
    const end = /^(?:you(?:(?:'|’)ve| have) reached the end of the list|bạn đã đến cuối danh sách|bạn đã xem hết danh sách)[.!]?$/i;
    const empty = /^(?:no results found|không tìm thấy kết quả)[.!]?$/i;
    const limited = body.match(restriction);

    const box = document.querySelector('#searchboxinput,input[name=q]');
    const title = visibleOne('h1')?.innerText.trim();
    const single = place(location.href) && !!title && !!visibleOne('[data-item-id],button[jsaction*="category"]');
    if (single) remember(location.href);
    const urls = [...links];
    links.clear();
    return {
      urls, url:location.href, echo:box?.value ?? null, feed:!!feed,
      loading:!!visibleOne('[aria-busy=true],[role=progressbar]'),
      feedRevision, restricted:removedRestriction || limited?.[0] || (visibleOne('iframe[src*="recaptcha"],form#captcha-form') ? 'CAPTCHA' : null),
      end:marker(feed,end),
      empty:marker(document.body,empty), single, title,
      top:feed?.scrollTop, height:feed?.scrollHeight, viewport:feed?.clientHeight
    };
  };
  window.mapsScroll = () => {
    const f = visibleOne('[role=feed]');
    if (f) f.scrollBy(0, Math.max(1, f.clientHeight * 0.85));
  };
})();
