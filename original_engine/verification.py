"""Read-only evidence for the independent Harness. No challenge contents or field values."""

if '.' in __package__:
    from ..chrome_captcha import captcha_status
else:
    from chrome_captcha import captcha_status


# Supplement the original, tab-wide observation with the visible outer widgets.
# Form ordinals refer only to this sample; never retain them as action locators.
_WIDGETS = r"""(() => {
  const forms = [...document.forms], rows = [];
  const wrapper = '.g-recaptcha,.h-captcha,.cf-turnstile,[data-captcha]';
  for (const n of document.querySelectorAll(wrapper+',iframe')) {
    if (n.closest('[hidden],[aria-hidden="true"]') ||
        !n.checkVisibility({opacityProperty:true,visibilityProperty:true})) continue;
    const r = n.getBoundingClientRect();
    if (!r.width || !r.height || r.bottom<=0 || r.right<=0 ||
        r.top>=innerHeight || r.left>=innerWidth) continue;
    const box = n.closest(wrapper);
    const frame = n.localName==='iframe';
    if (!frame && n.querySelector('iframe')) continue;
    const url = frame && URL.parse(n.src, document.baseURI);
    const host = url && url.hostname;
    let provider = 'unknown';
    if (box?.matches('.g-recaptcha') || (host && /(^|\.)(google\.com|recaptcha\.net)$/.test(host)
        && url.pathname.startsWith('/recaptcha/'))) provider='recaptcha';
    else if (box?.matches('.h-captcha') || (host && /(^|\.)hcaptcha\.com$/.test(host))) provider='hcaptcha';
    else if (box?.matches('.cf-turnstile') || (host==='challenges.cloudflare.com'
        && url.pathname.includes('/turnstile/'))) provider='turnstile';
    else if (!box && !/captcha|turnstile/i.test(n.title)) continue;
    const hint = (box || n).getAttribute('data-captcha-state');
    const checked = !frame && n.querySelector('input[type=checkbox]:checked,[role=checkbox][aria-checked=true]');
    const state = ['expired','error'].includes(hint) ? hint : checked ? 'checked' : 'visible';
    rows.push([forms.indexOf(n.closest('form'))+1,provider,state]);
  }
  return [performance.timeOrigin, rows];
})()"""


def observe_captcha(js, current_tab, target, *, wait_for_change):
    if current_tab()['targetId'] != target:
        raise ValueError('target_lost')
    document = js('performance.timeOrigin')
    result = captcha_status(js, current_tab, target, wait_for_change=wait_for_change)
    if result['state'] == 'document_changed':
        return result
    after, rows = js(_WIDGETS)
    if current_tab()['targetId'] != target:
        raise ValueError('target_lost')
    if after != document:
        return dict(result, state='document_changed')
    widgets = []
    for form, provider, state in rows:
        if (
            type(form) is not int
            or form < 0
            or provider not in ('recaptcha', 'hcaptcha', 'turnstile', 'unknown')
            or state not in ('visible', 'checked', 'expired', 'error')
        ):
            raise ValueError('invalid_widget_observation')
        widgets.append(dict(form=form or None, provider=provider, state=state))
    return dict(result, widgets=widgets)
