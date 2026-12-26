"""V38: time the in-page guard in a fresh offline tab, not end-to-end action latency."""

import json
import time
from statistics import median

from isolated_chrome import browser
from original_engine.surfaces import _SURFACES

# Batch to reduce clock-quantization error. Exclude startup, population, layout
# flush, and compilation. Each check still has to rediscover all components.
_SAMPLE = """(size=>{
    const check=__GUARD__;
    document.body.innerHTML='<div></div>'.repeat(size);
    for(let i=0; i<50; ++i){
        document.body.children[i].attachShadow({mode:'open'}).innerHTML=
            '<span role="status">Ready</span><slot></slot>';
    }
    document.body.getBoundingClientRect();
    let found=0;
    const sample=()=>{
        const start=performance.now();
        for(let i=0; i<10; ++i)found+=check(document).nodes.length;
        return (performance.now()-start)/10;
    };
    sample();
    const ms=Array.from({length:30}, sample);
    return {ms,found};
})""".replace('__GUARD__', _SURFACES)


def run():
    with browser() as lab:
        wire = lab.control
        before = lab.pages()
        target = wire.call('Target.createTarget', dict(url='about:blank'))['targetId']
        try:
            sid = wire.call('Target.attachToTarget', dict(targetId=target, flatten=True))['sessionId']
            for size in (500, 2000, 10000):
                reply = wire.call(
                    'Runtime.evaluate', dict(expression=f'{_SAMPLE}({size})', returnByValue=True), sid
                )
                if 'exceptionDetails' in reply:
                    raise RuntimeError('guard did not finish')
                result = reply['result']['value']
                values = sorted(result['ms'])
                if result['found'] != 0 or len(values) != 30:
                    raise RuntimeError('unexpected interruption or sample count')
                print(
                    json.dumps(
                        dict(nodes=size, median_ms=round(median(values), 3), p95_ms=round(values[28], 3))
                    )
                )
        finally:
            wire.call('Target.closeTarget', dict(targetId=target))
        deadline = time.monotonic() + 3
        while lab.pages() != before:
            if time.monotonic() >= deadline:
                raise RuntimeError('unexpected target after cleanup')
            time.sleep(0.02)


if __name__ == '__main__':
    run()
