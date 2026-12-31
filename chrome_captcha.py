"""Inspect visible CAPTCHA UI on demand inside the task's native browser_exec."""
import time


# Inspect the outer widget. The agent may also enter the challenge frame and read the response field through native browser_exec to solve the puzzle itself.
_STATUS = r"""(() => {
    const visible = el => {
        const rect = el.getBoundingClientRect();
        return rect.width > 0 && rect.height > 0 && rect.bottom > 0 && rect.right > 0 &&
            rect.top < innerHeight && rect.left < innerWidth &&
            !el.closest('[hidden], [aria-hidden="true"]') &&
            el.checkVisibility({opacityProperty:true, visibilityProperty:true, contentVisibilityAuto:true});
    };
    const control = 'input[type=checkbox], [role=checkbox], button, [role=button]';
    const challenge = 'input:is([type=text], [type=number], :not([type]))[name*="captcha" i], img[alt*="captcha" i]';
    const widget = '.g-recaptcha, .h-captcha, .cf-turnstile, [data-captcha]';
    let checked = false, pending = false;
    for (const el of document.querySelectorAll([control, challenge, widget, 'iframe'].join(', '))) {
        if (!visible(el)) continue;
        if (el.matches(challenge)) return [performance.timeOrigin, 'user_action_required'];
        if (el.tagName === 'IFRAME') {
            const title = el.title;
            const url = URL.parse(el.src, document.baseURI) || new URL('about:blank');
            const recaptcha = /(^|\.)(google\.com|recaptcha\.net)$/.test(url.hostname) &&
                              url.pathname.startsWith('/recaptcha/');
            const hcaptcha = /(^|\.)hcaptcha\.com$/.test(url.hostname);
            const turnstile = url.hostname === 'challenges.cloudflare.com' && url.pathname.includes('/turnstile/');
            if (!(recaptcha || hcaptcha || turnstile || /captcha|turnstile/i.test(title))) continue;
            if ((recaptcha && url.pathname.endsWith('/bframe')) ||
                (hcaptcha && /[?#&]frame=challenge\b/.test(url.href)) ||
                (/challenge|tantangan/i.test(title) && /captcha/i.test(title) &&
                 !/checkbox|kotak centang/i.test(title)))
                return [performance.timeOrigin, 'user_action_required'];
            pending = true;
        } else if (el.matches(control)) {
            const label = el.getAttribute('aria-label') || el.labels?.[0]?.textContent || el.textContent;
            if (!el.closest(widget) && !/captcha|not a robot|bukan robot|verify you are human|saya manusia/i.test(label))
                continue;
            if (el.checked || el.getAttribute('aria-checked') === 'true') checked = true;
            else pending = true;
        } else if (!el.querySelector('iframe, ' + control)) {
            pending = true;
        }
    }
    return [performance.timeOrigin, pending ? 'visible' : checked ? 'checked' : 'no_prompt'];
})()"""


def captcha_status(js, current_tab, target, *, wait_for_change=False):
    """Return a UI observation, never a verdict about login or successful verification."""
    def check_tab():
        tab = current_tab()
        if not isinstance(tab, dict) or not isinstance(target, str) or not target.strip() or tab.get('targetId') != target:
            raise ValueError('Use the original CAPTCHA tab. Recheck its targetId before continuing.')

    first = None
    deadline = time.monotonic() + 10
    while True:
        check_tab()
        sample = js(_STATUS)
        check_tab()
        if (not isinstance(sample, list) or len(sample) != 2 or type(sample[0]) not in (int, float)
                or sample[1] not in ('visible', 'checked', 'user_action_required', 'no_prompt')):
            raise RuntimeError('CAPTCHA inspection incomplete. Recheck the original page.')
        document, state = sample
        if first is None:
            first = sample
        if document != first[0]:
            state = 'document_changed'
        if not wait_for_change or sample != first or time.monotonic() + .5 >= deadline:
            return {'scope': 'tab', 'kind': 'captcha', 'state': state}
        time.sleep(.5)
