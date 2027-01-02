"""One in-document overlay predicate for inspection, actions, verification, and private input.

No page strings or geometry are returned to the caller. It deliberately cannot identify
browser chrome, extension windows, or OS prompts; those have separate ownership checks.
"""

_SURFACES = r"""((doc,identifyFrame=false)=>{
  const referenced=(n,strict=true,text=v=>v.textContent)=>{
    const ids=(n.getAttribute('aria-labelledby')||'').trim().split(/\s+/);
    if(!ids[0]||ids.length>8)return '';
    // ID references are local to the component; a document label can be a decoy.
    const scope=n.getRootNode();
    const items=ids.map(id=>scope.getElementById(id));
    if(items.some(v=>!v) || (strict&&ids.some(id=>scope.querySelectorAll('#'+CSS.escape(id)).length!==1)))return '';
    return items.map(v=>text(v).trim()).join(' ');
  };
  const label=n=>(n.getAttribute('aria-label')||referenced(n,false)).trim();
  function inside(n,selector){
    const visited=new Set();
    for(let v=n;v;v=v.assignedSlot||v.parentElement||v.getRootNode().host){
      if(visited.has(v)||v.matches(selector))return true;
      visited.add(v);
    }
    return false;
  }
  const excluded='[hidden],[inert],[aria-hidden=true]';
  const rendered=n=>n.checkVisibility({opacityProperty:true,visibilityProperty:true});
  const visible=n=>rendered(n) && !inside(n,excluded);
  // Only walk the rendered children of a potential prompt. Unassigned light
  // children must not compete with an identically named button in a slot.
  function parts(container,selector){
    const found=[], todo=[container], visited=new Set();
    while(todo.length){
      const item=todo.pop();
      if(visited.has(item))throw Error('ambiguous component');
      visited.add(item);
      if(item!==container && item.matches(selector))found.push(item);
      const assigned=item.localName==='slot' && item.assignedElements?.({flatten:true});
      const children=assigned?.length?assigned:(item.shadowRoot||item).children;
      for(const child of children)todo.push(child);
    }
    return found;
  }
  const dialogs='dialog[open],[role=dialog],[role=alertdialog],[aria-modal=true]';
  // An excluded modal is never a choice, but it can still cover the page.
  // Distinguish parked markup from a rendered question. An HTML modal can
  // keep its document inert even while fading out at zero opacity.
  let modalVeto=false;
  function inView(n){
    const b=n.getBoundingClientRect(), w=n.ownerDocument.defaultView;
    return b.width>0&&b.height>0&&b.right>0&&b.bottom>0&&b.left<w.innerWidth&&b.top<w.innerHeight;
  }
  function floating(n){
    for(let v=n;v;v=parent(v)){
      const position=v.ownerDocument.defaultView.getComputedStyle(v).position;
      if(position==='fixed'||position==='sticky')return true;
    }
    return false;
  }
  function obstructs(n){
    const modal=n.matches('dialog:modal');
    if(!modal&&(!rendered(n)||!inView(n)))return false;
    // A nonmodal, inline child of an inactive frame is not an overlay
    // on the parent. A floating frame or an explicit modal is different.
    let local=n.ownerDocument!==doc&&!modal&&!n.matches('[role=alertdialog],[aria-modal=true]')&&!floating(n);
    for(let f=n.ownerDocument.defaultView.frameElement;f;f=f.ownerDocument.defaultView.frameElement){
      if(!inView(f))return false;
      if(local&&floating(f))local=false;
    }
    if(local)return false;
    // A page may explicitly hide an older layer behind a new showModal().
    // Only Chrome's own top layer with a confirmed hit can take precedence.
    const above=n.ownerDocument===doc&&center(n,true)?.closest('dialog:modal');
    return !(above&&above!==n&&!encloses(above,n)&&visible(above));
  }
  const choices='button,[role=button],input,select,textarea,a[href]';
  const other='[role=alert],[role=status],[popover]:popover-open,[role=banner],'+
    '[role=region][aria-label],[role=region][aria-labelledby],aside[aria-label],'+
    'section[aria-label],div[aria-label*="cookie" i],div[aria-label*="consent" i]';
  const headingTags=new Set(['h1','h2','h3','h4','h5','h6']);
  const headings=[...headingTags,'[role=heading]'].join(',');
  const consent=/\b(cookies?|consent|privacy choices|kuki|persetujuan)\b/i;
  const isSurface=n=>{
    if(!visible(n))return false;
    if(n.matches(dialogs))return true;
    if(n.parentElement?.closest(dialogs))return false;
    // Do not classify an ordinary sticky header or navigation as a consent prompt.
    if(!n.matches('[role=alert],[role=status],[popover]:popover-open')&&
       !consent.test(label(n))&&!consent.test(referenced(n,false)))return false;
    return parts(n,choices).some(visible);
  };
  // Open components are separate selector scopes. Walk host links anew at each
  // check: a site may attach a root to an existing element without a DOM mutation.
  // No listener, cached element handles, user values or page text leave this call.
  const scopes=[doc], surfaces=new Set(), embeds=[], visited=new Set([doc]);
  const across=selector=>scopes.flatMap(scope=>[...scope.querySelectorAll(selector)]);
  const accounts=()=>across('[aria-label="Account"],[aria-label="Akun"]');
  // Match whole autocomplete tokens, including a section or billing prefix.
  // A revealed password can be a text field. Do not inspect values for this guard.
  const privateInputs='input[type=password],:is(input,textarea,select):is('+
    '[autocomplete~=one-time-code i],[autocomplete~=new-password i],[autocomplete~=current-password i],'+
    '[autocomplete~=cc-number i],[autocomplete~=cc-csc i],[autocomplete~=cc-exp i],'+
    '[autocomplete~=cc-exp-month i],[autocomplete~=cc-exp-year i])';
  const protectedFields=privateInputs;
  // aria-hidden and inert constrain interaction, not rendering. A visible
  // field can block even when it must never contribute a control or evidence.
  const hasPrivate=scope=>[...scope.querySelectorAll(protectedFields)].some(rendered);
  const privateOnly=[];
  let nestedPrivate=false, shadowLayout=false, opaqueFrame=false;
  const candidates=dialogs+','+other;
  const parent=v=>v.assignedSlot||v.parentElement||v.getRootNode().host;
  const notices=new Map();
  const decision=/^(accept|allow|agree|i agree|reject|decline|deny|manage|necessary|essential|only necessary|save preferences|ok|got it|terima|setuju|saya setuju|izinkan|tolak|kelola|atur|hanya|simpan preferensi)\b/i;
  // A floating choice plus separate visible consent text can block. A policy
  // link or a button caption alone is not a notice. Only one plain text run
  // can identify an unlabelled notice; ambiguous prose never authorizes a press.
  function notice(box){
    let hit=null, count=0;
    for(const n of [box,...parts(box,'*')]){
      if(n.shadowRoot||inside(n,choices)||!visible(n))continue;
      for(const t of n.childNodes){
        if(t.nodeType!==3||!t.data.trim())continue;
        count++;
        if(consent.test(t.data))hit=t;
      }
    }
    if(!hit)return false;
    if(count===1&&!parts(box,headings).some(visible)){
      for(let n=hit.parentElement;n;n=parent(n)){
        if(n.matches('[aria-label],[aria-labelledby],[role],[title]'))break;
        if(n===box){notices.set(box,hit);break}
      }
    }
    return true;
  }
  // A newly recognized floating notice can block but must not inherit an
  // existing preference for a named region. Never infer a choice from prose.
  function scan(scope,roots,found=new Set()){
    const buttons=[], titles=collect(scope,roots,buttons);
    for(const n of scope.querySelectorAll(candidates)){
      if(isSurface(n))found.add(n);
      else if(!modalVeto&&n.matches(dialogs)&&obstructs(n))modalVeto=true;
    }
    for(const h of titles){
      if(!visible(h)||!consent.test(h.innerText))continue;
      for(let n=parent(h);n&&!n.matches('body,html');n=parent(n)){
        if(found.has(n)||n.matches(dialogs))break;
        if(!['fixed','sticky'].includes(n.ownerDocument.defaultView.getComputedStyle(n).position))continue;
        if(visible(n)&&parts(n,choices).some(visible)){
          found.add(n);
          break;
        }
      }
    }
    if(!buttons.length)return found;
    const checked=new Set();
    for(const button of buttons){
      const caption=button.matches('input[type=button],input[type=submit]')?button.value:button.textContent;
      if(!decision.test(caption.trim())&&!decision.test(label(button)))continue;
      if(!visible(button))continue;
      for(let n=parent(button);n&&!n.matches('body,html');n=parent(n)){
        if(checked.has(n)||found.has(n)||n.matches(dialogs))break;
        checked.add(n);
        if(!['fixed','sticky'].includes(n.ownerDocument.defaultView.getComputedStyle(n).position))continue;
        if(visible(n)&&notice(n)){
          found.add(n);
          break;
        }
      }
    }
    return found;
  }
  const title=n=>n.matches(candidates)&&isSurface(n)?label(n):'';
  function heading(n){
    if(n.hasAttribute('aria-label')||n.hasAttribute('aria-labelledby'))return null;
    const list=parts(n,headings).filter(visible);
    return list.length===1&&consent.test(list[0].innerText)?list[0]:null;
  }
  function collect(scope,roots,buttons){
    // Reuse the component walk instead of matching seven more selectors on every element.
    const walker=doc.createTreeWalker(scope,1), titles=[];
    for(let host=walker.nextNode();host;host=walker.nextNode()){
      const type=host.localName, root=host.shadowRoot;
      const role=Element.prototype.getAttribute.call(host,'role');
      if(headingTags.has(type)||role==='heading')titles.push(host);
      if(type==='button'||role==='button'||(type==='input'&&(host.type==='button'||host.type==='submit')))
        buttons.push(host);
      if(root && root.host===host)
        (host.closest(excluded)?privateOnly:roots).push(root);
      if((type==='iframe'||type==='frame') && rendered(host)){
        const child=host.contentDocument;
        const b=host.getBoundingClientRect();
        if(!child&&b.width>0&&b.height>0)opaqueFrame=true;
        if(!child||visited.has(child))continue;
        if(b.width>0&&b.height>0){
          visited.add(child);
          const limited=roots===privateOnly || inside(host,excluded);
          (limited?privateOnly:embeds).push(child);
        }
      }
    }
    return titles;
  }
  for(const scope of scopes){
    scan(scope,scopes,surfaces);
    if(scope===doc)continue;
    if(!nestedPrivate)nestedPrivate=hasPrivate(scope);
    if(!shadowLayout)shadowLayout=!!scope.querySelector('input,textarea,[contenteditable],iframe,object,embed');
  }
  // A decision in a reachable frame blocks the page and sibling frames.
  // Never mix embedded labels, controls, accounts or evidence into the parent.
  let embedded=false, decisionFrame=null;
  for(const scope of embeds){
    // Identifying the owner of a dialog is optional. Waiting for a private
    // field in a visible, reachable child is not. Only the boolean propagates.
    if(!nestedPrivate)nestedPrivate=hasPrivate(scope);
    if(scan(scope,embeds).size){
      // Only a configured frame lookup needs to distinguish owners. A second
      // active document or a nested owner must not be treated as the first one.
      if(identifyFrame){
        const owner=(scope.ownerDocument||scope).defaultView?.frameElement;
        decisionFrame=embedded && decisionFrame!==owner ? null : owner;
      }
      embedded=true;
      if(!identifyFrame)break;
    }
  }
  // Walk excluded descendants for a veto only, never for a dialog decision.
  for(const scope of privateOnly){
    if(nestedPrivate&&modalVeto)break;
    if(!nestedPrivate)nestedPrivate=hasPrivate(scope);
    if(!modalVeto)modalVeto=[...scope.querySelectorAll(dialogs)].some(obstructs);
    if(!nestedPrivate||!modalVeto)collect(scope,privateOnly,[]);
  }
  const nodes=[...surfaces];
  if(modalVeto)decisionFrame=null;
  const blocked=modalVeto||embedded||nodes.length>0;
  // Node.contains stops at a shadow boundary; compare the rendered ancestry instead.
  function encloses(parent,node){
    const visited=new Set();
    for(let v=node;v;v=v.assignedSlot||v.parentElement||v.getRootNode().host){
      if(visited.has(v))return false;
      if(v===parent)return true;
      visited.add(v);
    }
    return false;
  }
  function center(n,deep=false){
    const b=n.getBoundingClientRect();
    if(!(b.width>0&&b.height>0))return null;
    return point(n,b.x+b.width/2,b.y+b.height/2,deep);
  }
  function point(n,x,y,deep=false){
    const chain=[];
    // For stacked components the hit can be in a different root than n.
    if(deep){
      let hit=doc.elementFromPoint(x,y);
      const seen=new Set();
      while(hit?.shadowRoot){
        if(seen.has(hit))return null;
        seen.add(hit);
        const child=hit.shadowRoot.elementFromPoint(x,y);
        if(child===hit)break;
        hit=child;
      }
      return hit;
    }
    for(let scope=n.getRootNode();scope!==doc;scope=scope.host.getRootNode()){
      if(!scope.host||scope.host.shadowRoot!==scope)return null;
      chain.push(scope);
    }
    // A hit in the inner tree is insufficient if an outer layer covers the host.
    let hit=doc.elementFromPoint(x,y);
    while(chain.length){
      const scope=chain.pop();
      if(hit!==scope.host)return null;
      hit=scope.elementFromPoint(x,y);
    }
    return hit;
  }
  // DOM order and z-index alone are not evidence. A native modal's backdrop can
  // also own the hit at the center of another dialog. Disjoint choices are ambiguous.
  function front(){
    if(modalVeto||embedded)return null;
    if(nodes.length===1)return nodes[0];
    if(!nodes.length || nodes.length>12)return null;
    const hits=nodes.map(v=>center(v,true));
    const top=nodes.filter((n,i)=>encloses(n,hits[i]) && nodes.every((v,j)=>
      v===n || encloses(v,n) || (!encloses(n,v)&&encloses(n,hits[j]))));
    return top.length===1?top[0]:null;
  }
  const privateControls=()=>nestedPrivate || hasPrivate(doc);
  const summary=()=>{
    const state={ready:doc.readyState,elements:across('button,a,input').length};
    if(blocked)state.interruption='dialog_pending';
    else if(privateControls())state.interruption='private_or_verification';
    else if(doc.title)state.title=doc.title;
    return state;
  };
  return {nodes,blocked,embedded,modalVeto,decisionFrame,title,referenced,heading,notices,front,center,point,
    privateControls,privateInputs,nestedPrivate,opaqueFrame,shadowLayout,summary,accounts,inside,parts,visible,across,encloses};
})"""


def with_surfaces(source):
    return source.replace('__SURFACES__', _SURFACES)
