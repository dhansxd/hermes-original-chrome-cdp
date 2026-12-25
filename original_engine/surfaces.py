"""One in-document overlay predicate for inspection, actions, verification, and private input.

No page strings or geometry are returned to the caller. It deliberately cannot identify
browser chrome, extension windows, or OS prompts; those have separate ownership checks.
"""

_SURFACES = r"""(doc=>{
  const title=n=>{
    const label=n.getAttribute('aria-label');
    if(label)return label.trim();
    const ids=(n.getAttribute('aria-labelledby')||'').trim().split(/\s+/);
    if(!ids[0]||ids.length>8)return '';
    const items=ids.map(id=>doc.getElementById(id));
    if(items.some(v=>!v))return '';
    return items.map(v=>v.textContent.trim()).join(' ');
  };
  const visible=n=>n.checkVisibility({opacityProperty:true,visibilityProperty:true})
    && !n.closest('[hidden],[inert],[aria-hidden=true]');
  const dialogs='dialog[open],[role=dialog],[role=alertdialog],[aria-modal=true]';
  const choices='button,[role=button],input,select,textarea,a[href]';
  const other='[role=alert],[role=status],[popover]:popover-open,[role=banner],'+
    '[role=region][aria-label],[role=region][aria-labelledby],aside[aria-label],'+
    'section[aria-label],div[aria-label*="cookie" i],div[aria-label*="consent" i]';
  const nodes=[...doc.querySelectorAll(dialogs+','+other)].filter(n=>{
    if(!visible(n))return false;
    if(n.matches(dialogs))return true;
    if(n.parentElement?.closest(dialogs))return false;
    const actionable=[...n.querySelectorAll(choices)].some(v=>visible(v));
    if(!actionable)return false;
    if(n.matches('[role=alert],[role=status],[popover]:popover-open'))return true;
    // Do not classify an ordinary sticky header or navigation as a consent prompt.
    return /\b(cookies?|consent|privacy choices|kuki|persetujuan)\b/i.test(title(n));
  });
  function center(n){
    const b=n.getBoundingClientRect();
    return b.width>0&&b.height>0?doc.elementFromPoint(b.x+b.width/2,b.y+b.height/2):null;
  }
  // DOM order and z-index alone are not evidence. A native modal's backdrop can
  // also own the hit at the center of another dialog. Disjoint choices are ambiguous.
  function front(){
    if(nodes.length===1)return nodes[0];
    if(!nodes.length || nodes.length>12)return null;
    const top=nodes.filter(n=>n.contains(center(n)) && nodes.every(v=>
      v===n || v.contains(n) || (!n.contains(v)&&n.contains(center(v)))));
    return top.length===1?top[0]:null;
  }
  return {nodes,title,front,center};
})"""


def with_surfaces(source):
    return source.replace('__SURFACES__', _SURFACES)
