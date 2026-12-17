"""Monitor Threads lists, read an open conversation or inspect changed inbox rows."""
import json


def baca_percakapan(context, inputs):
    """Return the mounted messages to the caller in native browser_exec only."""
    if not hasattr(context, 'js'):
        return {'status': 'conversation_required'}
    from site_packages import site_manifests

    origin = context.identity['origin']
    manifest = next((m for m in site_manifests(origin) if m['id'] == context.identity['package']), None)
    if not manifest or not context.active():
        return {'status': 'inactive'}
    marker = manifest['controls']['kotak_masuk']['account']
    args = json.dumps([origin, marker, inputs.get('account'), inputs.get('target'), inputs.get('activity')])
    result = context.js('(' + _CONVERSATION + ')(' + args + ')')
    return result if context.active() else {'status': 'inactive'}


_CONVERSATION = r"""([origin, marker, account, target, activity]) => {
    const all = (root, selector) => [...root.querySelectorAll(selector)].filter(n =>
        n.checkVisibility({opacityProperty:true, visibilityProperty:true}) &&
        !n.closest('[hidden],[aria-hidden=true]'));
    const one = nodes => nodes.length === 1 ? nodes[0] : null;
    if (location.origin !== origin || !/^\/messages\/t\/\d+\/$/.test(target) ||
        location.pathname !== target) return {status:'target_mismatch'};
    if (!account || one(all(document, marker.selector))?.getAttribute(marker.attribute) !== account)
        return {status:'account_mismatch'};

    const grid = one(all(document, '[role=grid]'));
    if (!grid || all(document, '[role=dialog],[aria-busy=true],[role=progressbar]').length)
        return {status:'unconfirmed'};
    const pane = grid.parentElement.parentElement;
    const profile = 'a[role=link][href^="/@"]:has(img)';
    const header = one(all(pane, profile).filter(a => !grid.contains(a)));
    const peer = header?.getAttribute('href');
    // The navigation icon also points to the open thread. Only the inbox row
    // has both the peer's handle and its activity time.
    const entry = one(all(document, 'a[role=link][href="' + target + '"]:has(time[datetime])')
        .filter(a => !a.closest('[role=navigation],[role=grid]')));
    const handle = n => n && all(n, 'span[dir=auto]')[0]?.innerText.trim();
    const name = handle(header);
    if (!name || peer === account || '/@' + name !== peer || handle(entry) !== name)
        return {status:'peer_unconfirmed'};
    if (activity !== null) {
        const time = one([...entry.querySelectorAll('time[datetime]')]);
        if (!time || Date.parse(time.dateTime) !== activity) return {status:'activity_changed'};
        for (let box = grid; box && box !== document.body; box = box.parentElement) {
            if (['auto','scroll'].includes(getComputedStyle(box).overflowY) &&
                box.scrollHeight - box.clientHeight - box.scrollTop > 1)
                return {status:'unconfirmed'};
        }
    }

    const rows = all(grid, '[data-message-id]');
    if (!rows.length) return {status:'unconfirmed'};
    const ids = new Set(), messages = [];
    // The last bubble of an incoming group carries the profile link. Walk back
    // from that link and never extend its attribution past an outgoing row.
    let anchored = false;
    for (const row of rows.reverse()) {
        const id = row.dataset.messageId;
        if (!id || ids.has(id)) return {status:'ambiguous_message'};
        ids.add(id);
        const wrap = row.lastElementChild;
        const side = n => getComputedStyle(n).justifyContent;
        const bubble = wrap && one([...wrap.children].filter(n => ['start','end'].includes(side(n))));
        if (!bubble || ![side(bubble), 'flow-' + side(bubble), 'flex-' + side(bubble)].includes(side(wrap)))
            return {status:'direction_unconfirmed'};
        const incoming = side(bubble) === 'start';
        const avatars = all(bubble, profile);
        if (avatars.length) {
            if (!incoming || one(avatars)?.getAttribute('href') !== peer)
                return {status:'peer_unconfirmed'};
            anchored = true;
        }
        if (incoming && !anchored) return {status:'peer_unconfirmed'};
        if (!incoming) anchored = false;

        const message = {id, sender:incoming ? peer : account, direction:incoming ? 'incoming' : 'outgoing'};
        const media = all(bubble, 'img,video,audio').some(n => !n.closest('a[href^="/@"]'));
        const text = one(all(bubble, 'span[dir=auto]').filter(n =>
            !n.closest('button,[role=button],a[href^="/@"],[contenteditable=true]')))?.innerText.trim();
        message.kind = media ? 'media' : text ? 'text' : 'unknown';
        if (message.kind === 'text') message.text = text;
        messages.push(message);
    }
    const trailing = [];
    for (const m of messages) {
        if (m.direction !== 'incoming') break;
        trailing.push(m.id);
    }
    return {status:'ok', target, peer, messages:messages.reverse(), trailing_incoming:trailing.reverse()};
}"""


def pantau_pesan(context, inputs):
    return _report(context, context.browser(_SCAN))


def pantau_percakapan(context, inputs):
    return _report(context, context.browser(_SCAN + _FOLLOW))


def _report(context, pages):
    if 'status' in pages:
        return pages
    result = {'status': 'ok'}
    if 'conversations' in pages:
        result['conversations'] = pages.pop('conversations')
        result['inbox'] = pages.pop('inbox')
        if result['conversations']['unresolved']:
            result['status'] = 'partial'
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

deadline = time.monotonic() + 40
targets = {}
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
                if path == '/messages':
                    targets.update(zip(events, seen.items()))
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


_FOLLOW = r"""
from site_runner import _Context, run_site_step

def inspect_changed(target, stamp):
    goto_url(origin + target)
    stop = min(deadline, time.monotonic() + 7)
    previous = None
    while time.monotonic() < stop:
        if js('[location.origin, location.pathname, document.readyState]') == [origin, target, 'complete']:
            view = run_site_step(js, package, 'baca_percakapan',
                                 dict(account=account, target=target, activity=stamp))
            if view['status'] in ('account_mismatch', 'inactive'):
                return view
            if view['status'] == 'ok' and view == previous:
                return view
            previous = view
        time.sleep(.35)
    return dict(status='unconfirmed')

def follow(pages):
    # Use the same binding lock and hashed progress inside this browser call.
    # Neither conversation URLs nor message contents cross the job boundary.
    progress = _Context(None, package, key, version)
    events = pages['inbox']['events']
    inbox = dict(status='ok', observed=len(events), baseline=False, changed=0)
    counts = dict(incoming_last=0, outgoing_last=0, reply_candidates=0, unresolved=0)

    def process(fresh):
        if 'inbox' in fresh:
            inbox['baseline'] = True
            return True
        inbox['changed'] = len(fresh)
        confirmed = []
        for event in fresh:
            if time.monotonic() >= deadline:
                break
            progress.check()
            number, stamp = targets[event]
            view = inspect_changed('/messages/t/' + number + '/', stamp)
            if view['status'] in ('account_mismatch', 'inactive'):
                pages.clear()
                pages.update(view)
                return None
            if view['status'] != 'ok':
                continue
            confirmed.append(event)
            if view['trailing_incoming']:
                counts['incoming_last'] += 1
                last = view['trailing_incoming'][-1]
                confirmed.append('last:' + number + ':' + last)
            else:
                counts['outgoing_last'] += 1
        checked = counts['incoming_last'] + counts['outgoing_last']
        counts['unresolved'] = len(fresh) - checked
        counts['reply_candidates'] = progress.record_new(confirmed) - checked
        # The confirmed subset and last-message IDs were recorded together.
        # Leave any unresolved rows pending for the next complete scan.
        return None

    progress.process_new(['inbox', *events], process)
    if 'status' not in pages:
        pages.update(inbox=inbox, conversations=counts)

if result.get('inbox', {}).get('status') == 'ok':
    follow(result)
"""
