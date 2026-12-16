"""Synthetic list with stable entry IDs and one latest-results view."""


def hitung_baru(context, inputs):
    page = context.browser("""
controls = list_controls(js)
if not any(c['package'] == package and c['name'] == 'terbaru' for c in controls):
    result = {'status': 'no_control'}
else:
    hit = resolve_control(js, package, 'terbaru')
    if hit['status'] != 'matched':
        result = hit
    else:
        click_at_xy(*hit['point'])
        result = js('''(() => {
            const list = document.querySelector('main[data-current=latest]');
            if (!list) return {status: 'view_missing'};
            return {status: 'ok', ids: Array.from(list.querySelectorAll('article'), a => a.dataset.id)};
        })()''')
""")
    if page['status'] != 'ok':
        return page
    return {'status': 'ok', 'new': context.record_new(page['ids'])}
