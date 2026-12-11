// Return one snapshot of a visible, single-place panel. A missing selector alone
// does not establish that Maps has no value for that field.
() => {
  const visible = e => e && e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden';
  const body = document.body;
  if (!body) return false;
  if (document.querySelector('iframe[src*="recaptcha"],form#captcha-form') ||
      /limited view of google maps|unusual traffic|verify you are human|chế độ xem hạn chế|captcha/i.test(body.innerText))
    return {restricted:true};
  if (document.readyState === 'loading' ||
      [...document.querySelectorAll('[role=feed],[aria-busy=true],[role=progressbar]')].some(visible)) return false;
  const heads = [...document.querySelectorAll('h1')].filter(visible);
  if (heads.length !== 1) return false;
  const head = heads[0];
  const root = head.closest('[itemscope],main,[role=main]');
  if (!root || !head.innerText.trim()) return false;
  const panelName = root.getAttribute('aria-label');
  if (panelName && root.matches('[role=main]') && panelName.trim() !== head.innerText.trim()) return false;
  const nodes = sel => [...root.querySelectorAll(sel)].filter(e =>
    visible(e) && !e.closest('[role=feed],nav,[role=navigation],aside,article') &&
    (!e.closest('[itemscope]') || e.closest('[itemscope]') === head.closest('[itemscope]')));
  const value = e => (e.innerText || e.getAttribute('aria-label') || '').trim();
  const valid = x => x && !/^(?:null|undefined|n\/a)$/i.test(x.trim());
  const category = nodes('[jsaction*="category"],.mgr77e,[itemprop=servesCuisine]')
    .map(value).find(x => valid(x) && !/^(directions|chỉ đường|add\b|thêm\b|save$|lưu$|share$|chia sẻ$)/i.test(x));
  const addresses = nodes('[data-item-id^=address],[itemprop=streetAddress],address,[aria-label^="Address:" i],[aria-label^="Địa chỉ:" i]')
    .map(e => value(e).replace(/^(Address|Địa chỉ):\s*/i,'')).filter(valid);
  const phones = nodes('[data-item-id^=phone],[itemprop=telephone],a[href^="tel:"],[aria-label^="Phone:" i],[aria-label^="Điện thoại:" i]').map(e =>
    /\d/.test(value(e)) ? value(e) : (e.getAttribute('href') || '').replace(/^tel:/i,'')).filter(valid);
  const sites = nodes('a[data-item-id=authority],a[aria-label^=Website i],a[aria-label^="Trang web" i]')
    .map(e => e.href);
  const controls = nodes('button,[role=button],a').map(value);
  const missing = {
    cuisineType: /^(add category|thêm danh mục)$/i,
    phone: /^(add (?:a |place.s )?phone number|thêm số điện thoại)$/i,
    address: /^(add (?:an )?address|thêm địa chỉ)$/i,
    website: /^(add (?:a )?website|thêm trang web)$/i
  };
  const fields = {cuisineType:category || '',phone:phones,address:addresses,website:sites};
  for (const [key, val] of Object.entries(fields))
    if (!val.length && !controls.some(x => missing[key].test(x))) return false;
  const links = nodes('a[itemprop=url]').filter(e => e.closest('[itemscope]') === root &&
    /schema\.org\/(?:Restaurant|LocalBusiness|FoodEstablishment|Place)$/.test(root.getAttribute('itemtype') || ''));
  return {title:head.innerText.trim(),...fields,url:location.href,
    reference:links.length===1 ? links[0].href : null};
}
