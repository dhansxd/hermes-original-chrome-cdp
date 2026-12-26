// Loaded only in a test-owned copy of the viewer. Fixed synthetic steps, never a live account.
let phase = 0, checking = false;
function report(code) {
    $.NSFileHandle.fileHandleWithStandardOutput.writeData($(code + '\n').dataUsingEncoding($.NSUTF8StringEncoding));
}
function prepare(window) {
    window.styleMask = 0;
    window.hasShadow = false;
    window.opaque = false;
    window.backgroundColor = $.NSColor.clearColor;
    window.ignoresMouseEvents = true;
    window.contentView.alphaValue = 0;
}
function probe(window, view, app, test) {
    if (app.active || !window.ignoresMouseEvents || Number(window.contentView.alphaValue) !== 0 ||
        view.configuration.websiteDataStore.persistent || window.restorable) throw Error('unsafe viewer');
    const manage = test.action === 'update' || test.action === 'delete';
    const delivery = test.action === 'redirect' || test.action === 'delivered';
    if (checking || view.loading || phase > (manage || delivery ? 3 : 2)) return;
    const script = '(' + String(checkForm) + ')(' + phase + ',' + JSON.stringify(test.action) + ',' +
        JSON.stringify(phase === 0 ? test.old : test.marker) + ')';
    checking = true;
    view.evaluateJavaScriptCompletionHandler(script, function(value, error) {
        checking = false;
        const result = ObjC.unwrap(value);
        if (result === 'wait') return;
        if (result !== 'ok') {
            report('invalid');
            window.close;
            return;
        }
        if (phase === 0) {
            report('edited');
            if (test.action === 'loss') {
                phase = 3;
                return;
            }
            window.orderOut(null);
        } else if (phase === 1) {
            report('cleared');
            window.orderFrontRegardless;
        } else if (test.action === 'site_first') {
            report('pending');
        } else if (delivery && phase === 3) {
            report('settled');
            window.close;
        } else if (test.action === 'close') {
            report('closed');
            window.close;
        }
        phase++;
    });
}

function checkForm(step, op, marker) {
    const form = document.querySelector('form');
    const input = document.querySelector('input');
    if (!form || !input || document.readyState !== 'complete') return 'wait';
    if (location.hostname !== '127.0.0.1' || location.search || location.hash ||
        location.pathname !== '/' || '__ocFormTicket' in window || localStorage.length ||
        sessionStorage.length || document.cookie || input.type !== 'password') return 'invalid';
    if (step === 1) {
        if (!document.hidden) return 'wait';
        return form.hidden && input.disabled && !input.value && !document.querySelector('dl').textContent
            ? 'ok' : 'invalid';
    }
    if (op === 'redirect' || op === 'delivered') {
        if (step === 3) {
            const expected = op === 'redirect' ? 'Koneksi terputus. Periksa status tugas' : 'Input telah digunakan.';
            if (!document.querySelector('#scope').textContent.startsWith(expected)) return 'wait';
            return form.hidden && !input.value && input.disabled && !document.querySelector('dl').textContent
                ? 'ok' : 'invalid';
        }
        op = 'use';
    }
    if (document.hidden || form.hidden) return 'wait';
    if (step === 3) {
        const confirm = form.querySelector('button[value="' + op + '"]');
        if (!confirm || confirm.hidden || confirm.disabled) return 'wait';
        if (input.value || input.disabled !== (op === 'delete')) return 'invalid';
        if (op === 'update') input.value = marker;
        confirm.click();
        return 'ok';
    }
    if (input.disabled || input.value) return 'invalid';
    if (step === 0) {
        const actions = [...form.querySelectorAll('button:not([hidden])')];
        if (!actions.length || actions.some(button => {
            const box = button.getBoundingClientRect();
            return box.top < 0 || box.bottom > innerHeight || box.left < 0 ||
                box.right > innerWidth || box.height < 44 || button.scrollWidth > button.clientWidth;
        })) return 'invalid';
        input.value = marker;
        return input.value.length === marker.length ? 'ok' : 'invalid';
    }
    if (op === 'site_first') {
        input.value = marker;
        return input.value.length === marker.length ? 'ok' : 'invalid';
    }
    if (op === 'close') return 'ok';
    if (op === 'update' || op === 'delete') {
        form.querySelector('button[value=manage]').click();
        const prepare = form.querySelector('button[value="prepare_' + op + '"]');
        if (prepare.disabled || prepare.hidden) return 'invalid';
        prepare.click();
        return 'ok';
    }
    const button = form.querySelector('button[value="' + op + '"]');
    if (!button || button.disabled || button.hidden) return 'invalid';
    if (op === 'use' || op === 'save') input.value = marker;
    button.click();
    return 'ok';
}
