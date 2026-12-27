"""Read-only evidence for the independent Harness. No challenge contents or field values."""

import time

if '.' in __package__:
    from ..chrome_captcha import captcha_status
else:
    from chrome_captcha import captcha_status


# Supplement the original, tab-wide observation with the visible outer widgets.
# Form ordinals refer only to this sample; never retain them as action locators.
_WIDGETS = r"""(() => {
  const forms = [...document.forms], rows = [];
  const wrapper = '.g-recaptcha,.h-captcha,.cf-turnstile,[data-captcha]';
  const control='input[type=checkbox],[role=checkbox],button,[role=button]';
  const challenge='input:is([type=text],[type=number],:not([type]))[name*="captcha" i],img[alt*="captcha" i]';
  const visible=n=>{
    if (n.closest('[hidden],[aria-hidden="true"]') ||
        !n.checkVisibility({opacityProperty:true,visibilityProperty:true,contentVisibilityAuto:true})) return false;
    const r = n.getBoundingClientRect();
    return r.width>0 && r.height>0 && r.bottom>0 && r.right>0 &&
        r.top<innerHeight && r.left<innerWidth;
  };
  const parts='iframe,'+control+','+challenge;
  for (const n of document.querySelectorAll(wrapper+','+parts)) {
    if (!visible(n)) continue;
    const box = n.closest(wrapper);
    const frame = n.localName==='iframe';
    if (box===n && [...n.querySelectorAll(parts+','+wrapper)].some(visible)) continue;
    if (!box && n.matches(control)) {
      const label=n.getAttribute('aria-label') || n.labels?.[0]?.textContent || n.textContent;
      if (!/captcha|not a robot|bukan robot|verify you are human|saya manusia/i.test(label)) continue;
    }
    const url = frame && URL.parse(n.src, document.baseURI);
    const host = url && url.hostname;
    let provider = 'unknown';
    if (box?.matches('.g-recaptcha') || (host && /(^|\.)(google\.com|recaptcha\.net)$/.test(host)
        && url.pathname.startsWith('/recaptcha/'))) provider='recaptcha';
    else if (box?.matches('.h-captcha') || (host && /(^|\.)hcaptcha\.com$/.test(host))) provider='hcaptcha';
    else if (box?.matches('.cf-turnstile') || (host==='challenges.cloudflare.com'
        && url.pathname.includes('/turnstile/'))) provider='turnstile';
    else if (frame && !box && !/captcha|turnstile/i.test(n.title)) continue;
    const hint = n.getAttribute('data-captcha-state') || box?.getAttribute('data-captcha-state');
    const interactive = n.matches(challenge) || (frame && (
      (provider==='recaptcha' && url?.pathname.endsWith('/bframe')) ||
      (provider==='hcaptcha' && /[?#&]frame=challenge\b/.test(url?.href)) ||
      (/challenge|tantangan/i.test(n.title) && /captcha/i.test(n.title) &&
       !/checkbox|kotak centang/i.test(n.title))));
    const checked = n.matches('input[type=checkbox]:checked,[role=checkbox][aria-checked=true]');
    const state = ['expired','error','closed'].includes(hint) ? hint :
        interactive ? 'user_action_required' : checked ? 'checked' : 'visible';
    const owner = 'form' in n ? n.form : n.closest('form');
    rows.push([forms.indexOf(owner)+1,provider,state]);
  }
  return rows;
})()"""


def _widgets(rows):
    if not isinstance(rows, list):
        raise ValueError('invalid_widget_observation')
    widgets = []
    for form, provider, state in rows:
        if (
            type(form) is not int
            or form < 0
            or provider not in ('recaptcha', 'hcaptcha', 'turnstile', 'unknown')
            or state not in ('visible', 'checked', 'expired', 'error', 'closed', 'user_action_required')
        ):
            raise ValueError('invalid_widget_observation')
        widgets.append(dict(form=form or None, provider=provider, state=state))
    return widgets


def _transition(history, target, document, result, waiting):
    # Compare the public states across calls without retaining widget locators.
    # A change on one form is not a tab-wide disappearance or a site verdict.
    previous = history.get(target)
    if previous is not None and previous[0] != document:
        previous = None
    widgets = result['widgets']
    present = result['state'] != 'no_prompt' or bool(widgets)
    if not present and previous is None:
        history.pop(target, None)
        return None, False
    signature = hash((result['state'], tuple((w['form'], w['provider'], w['state']) for w in widgets)))
    # A status read seeds the next wait. Consecutive waits still start with
    # their own first sample, except for the existing tab-level transitions.
    history[target] = document, present, None if waiting else signature
    if previous is None:
        return None, False
    if previous[1] != present:
        return ('reappeared' if present else 'disappeared'), True
    return None, previous[2] is not None and previous[2] != signature


def observe_captcha(js, current_tab, target, *, wait_for_change, history=None):
    """Watch all forms even when the native tab-wide status stays the same."""
    if current_tab()['targetId'] != target:
        raise ValueError('target_lost')
    document = js('performance.timeOrigin')
    deadline = time.monotonic() + 10
    first = rows = stamp = None

    def snapshot(script):
        # Run the original tab check and outer widget observation in one JS turn.
        nonlocal rows, stamp
        sample, rows = js('[' + script + ',' + _WIDGETS + ']')
        stamp, _ = sample
        return sample

    while True:
        result = captcha_status(snapshot, current_tab, target)
        if stamp != document:
            if history is not None:
                history.pop(target, None)
            return dict(result, state='document_changed')
        result['widgets'] = _widgets(rows)
        transition, changed = None, False
        if history is not None:
            transition, changed = _transition(history, target, document, result, wait_for_change)
        if first is None:
            first = result
        changed = changed or result != first
        if not wait_for_change or changed or time.monotonic() + .5 >= deadline:
            break
        time.sleep(.5)
    if wait_for_change:
        result['changed'] = changed
    if transition:
        result['transition'] = transition
    return result
