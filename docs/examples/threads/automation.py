"""Read the two main Threads lists without opening a conversation."""


def pantau_pesan(context, inputs):
    pages = context.browser(_SCAN)
    if 'status' in pages:
        return pages
    result = {'status': 'ok'}
    for name, page in pages.items():
        if page['status'] != 'ok':
            result['status'] = 'partial'
            result[name] = page
            continue
        # The first confirmed snapshot of each list is a baseline, including an empty list.
        events = page['events']
        delta = context.process_new([name, *events], lambda fresh: dict(
            baseline=name in fresh, changed=0 if name in fresh else len(fresh)))
        result[name] = dict(status='ok', observed=len(events), **(delta or dict(baseline=False, changed=0)))
    return result


_SCAN = r"""
import hashlib
from site_packages import site_manifests

origin = binding['origin']
manifest = next(m for m in site_manifests(origin) if m['id'] == package)
marker = manifest['controls']['kotak_masuk']['account']

# Read the account, route and rows in the same DOM snapshot. A loading footer
# can sit at the bottom of the scroll area before the next batch arrives.
read = r'''([origin, path, marker, account]) => {
    if (location.origin !== origin || location.pathname !== path) return {status:'route_changed'};
    const visible = n => n.checkVisibility({opacityProperty:true, visibilityProperty:true})
        && !n.closest('[hidden],[aria-hidden=true]');
    const all = q => [...document.querySelectorAll(q)].filter(visible);
    if (all('[role=dialog]').length) return {status:'blocked'};
    const owners = all(marker.selector);
    if (!owners.length) return {status:'loading'};
    if (owners.length !== 1 || owners[0].getAttribute(marker.attribute) !== account)
        return {status:'account_mismatch'};
    const requests = path === '/messages/requests';
    const tab = requests ? '/messages/hidden' : '/messages/requests';
    if (!all('a[href="' + tab + '"]').length) return {status:'loading'};
    const rows = all('a[role=link][href^="/messages/t/"]');
    const busy = all('[aria-busy=true],[role=progressbar]').length > 0;
    if (!rows.length) {
        const empty = requests ? 'Belum ada permintaan pesan' : 'Belum ada pesan';
        const confirmed = !busy && all('span,div').some(e => !e.childElementCount &&
            !e.closest('a,button,[role=button]') && e.textContent.trim() === empty);
        return {status:confirmed ? 'empty' : 'loading'};
    }
    const items = [];
    for (const row of rows) {
        const id = row.getAttribute('href').match(/^\/messages\/t\/(\d+)\/?$/);
        const times = row.querySelectorAll('time[datetime]');
        const stamp = times.length === 1 ? Date.parse(times[0].dateTime) : NaN;
        if (id && Number.isFinite(stamp)) items.push([id[1], stamp]);
    }
    let box = rows[0].parentElement;
    while (box && !['auto','scroll'].includes(getComputedStyle(box).overflowY))
        box = box.parentElement;
    const list = box?.firstElementChild || rows[0].parentElement;
    const end = list.lastElementChild;
    const bottom = !box || box.scrollHeight - box.scrollTop - box.clientHeight <= 1;
    const done = bottom && !busy && end?.matches('div:empty') && !end.clientHeight &&
        rows.every(row => list.contains(row)) && items.length === rows.length;
    if (!bottom) box.scrollBy({top:box.clientHeight * .8, behavior:'instant'});
    return {status:done ? 'end' : 'more', items, count:rows.length,
            incomplete:bottom && !busy && items.length !== rows.length};
}'''

def collect(path):
    args = json.dumps([origin, path, marker, account])
    stop = time.monotonic() + 17
    seen = {}
    previous = None
    empty = False
    stalled = 0
    reloaded = False
    while time.monotonic() < stop:
        page = js('(' + read + ')(' + args + ')')
        status = page['status']
        if empty and status == 'empty' and not seen:
            return dict(status='ok', events=[])
        empty = status == 'empty'
        if status in ('account_mismatch', 'blocked', 'route_changed'):
            return page
        if status in ('more', 'end'):
            current = dict(page['items'])
            # Cached lists sometimes retain links without their timestamps even
            # at the end. Retry the same list once within the original deadline.
            stalled = stalled + 1 if page['incomplete'] and previous == current else 0
            if stalled >= 4 and not reloaded:
                reloaded = True
                goto_url(origin + path)
                seen.clear()
                previous = None
                continue
            if previous and current and previous.keys().isdisjoint(current):
                break
            if any(seen.get(key, stamp) != stamp for key, stamp in current.items()):
                break
            seen.update(current)
            if status == 'end' and previous == current and len(current) == page['count']:
                events = [hashlib.sha256(f'{path}:{key}:{stamp}'.encode()).hexdigest()
                          for key, stamp in seen.items()]
                return dict(status='ok', events=events)
            previous = current
        time.sleep(.35)
    return dict(status='partial', observed=len(seen)) if seen else dict(status='unconfirmed')

def check_lists():
    if not account:
        return dict(status='account_required')
    inbox = collect('/messages')
    if inbox['status'] in ('account_mismatch', 'route_changed', 'blocked'):
        return inbox
    hit = resolve_control(js, package, 'permintaan_pesan', account=account)
    if hit['status'] != 'matched':
        requests = hit
    else:
        click_at_xy(*hit['point'])
        for _ in range(40):
            if js('location.pathname') != '/messages':
                break
            time.sleep(.1)
        requests = collect('/messages/requests')
    if requests['status'] in ('account_mismatch', 'route_changed'):
        return requests
    return dict(inbox=inbox, requests=requests)

result = check_lists()
"""
