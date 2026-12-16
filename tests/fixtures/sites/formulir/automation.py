"""Synthetic form. Only a matching row can confirm the mark."""


def tandai(context, inputs):
    return context.browser("""
def inspect_row(click=False):
    hit = resolve_control(js, package, 'tandai', account=account, target=inputs['row'])
    if hit['status'] != 'matched':
        return hit['status']
    data = js('({...document.elementFromPoint(...' + json.dumps(hit['point']) + ').dataset})')
    if data.get('event') != inputs['event']:
        return 'event_changed'
    if click and data.get('state') == 'ready':
        click_at_xy(*hit['point'])
    return data.get('state', 'unknown')

result = effect('mark', inputs['row'], inputs['event'], inspect_row, lambda: inspect_row(click=True))
""")
