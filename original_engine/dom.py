"""Fixed in-page queries. Model input is JSON data, never code or a selector."""

from .surfaces import with_surfaces

DOM = with_surfaces(r"""(spec => {
  const surfaces=__SURFACES__;
  if(spec.mode==='summary'){
    const layers=surfaces(document), state=layers.summary();
    if(['http:','https:'].includes(location.protocol) && (!state.interruption ||
       state.interruption==='private_or_verification'))state.origin=location.origin;
    if(state.interruption!=='private_or_verification'||layers.nestedPrivate||
       location.protocol!=='https:'||window!==top||!spec.labels)return state;
    // Only match public names understood by the private form. Never read a
    // value or return arbitrary text. The private binder still checks the
    // empty field, submit routes, purpose and account in its isolated world.
    const inputs=[...document.querySelectorAll('input')].filter(n=>layers.visible(n));
    state.private_fields=[];
    spec.labels.forEach(([kind,label],index)=>{
      const hits=inputs.filter(n=>n.getAttribute('aria-label')===label||layers.referenced(n)===label||
        Array.from(n.labels||[]).some(l=>l.textContent.trim()===label));
      if(hits.length!==1)return;
      const n=hits[0], otp=n.matches('[autocomplete~=one-time-code i]');
      if(n.matches(':disabled,[readonly]')||layers.inside(n,'[aria-disabled=true]'))return;
      if(kind==='otp'? !otp||!['text','tel','password'].includes(n.type) : otp||n.type!=='password')return;
      const r=n.getBoundingClientRect();
      if(!r.width||!r.height||document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)!==n)return;
      // Mirror the existing private form contract. A missing HTML method
      // defaults to GET even if a page normally handles submission in JS.
      if(n.form&&n.form.method!=='post'){state.private_form='post_required';return;}
      if(n.form&&URL.parse(n.form.action,location.href)?.origin!==location.origin){
        state.private_form='wrong_origin';return;
      }
      const current=n.matches('[autocomplete~=current-password i]');
      const fresh=n.matches('[autocomplete~=new-password i]');
      if(current&&fresh)return;
      state.private_fields.push([index,otp?'verification':fresh?'signup':current?'login':null]);
    });
    return state;
  }
  const visible = n => n.checkVisibility({opacityProperty:true,visibilityProperty:true})
      && !n.closest('[hidden],[aria-hidden="true"],[inert]');
  const find = (root,selector) => [...root.querySelectorAll(selector)].filter(visible);
  const status = status => ({status});
  const lookup=spec.mode==='preference' && spec.frames;
  const outer=(lookup || spec.frame) ? surfaces(document,!!lookup || spec.mode==='dialog') : null;
  const owner=lookup && outer.decisionFrame?.title;
  const title=spec.frame||(owner && lookup.includes(owner) ? owner : '');
  const framedChoice=title && (spec.mode==='dialog' || spec.mode==='preference');
  // Both the child and the top page must expose the same click or proof point.
  function exposed(n,layers,line=null){
    const r=line||n.getBoundingClientRect();
    if(!(r.width>0&&r.height>0))return false;
    const x=r.x+r.width/2,y=r.y+r.height/2,hit=layers.point(n,x,y);
    // A descendant may label its own button but can also cover a sibling text node.
    if(line ? hit!==n : !n.contains(hit))return false;
    if(!framedChoice)return true;
    const f=n.ownerDocument.defaultView.frameElement, b=f.getBoundingClientRect();
    return outer.point(f,b.x+f.clientLeft+x,b.y+f.clientTop+y)===f;
  }
  function readable(text,layers){
    const node=text.parentElement;
    const style=node.ownerDocument.defaultView.getComputedStyle(node);
    if(style.textTransform!=='none'||style.fontSize==='0px')return false;
    const range=node.ownerDocument.createRange();
    range.selectNodeContents(text);
    const lines=[...range.getClientRects()];
    return lines.length>0&&lines.every(r=>exposed(node,layers,r));
  }
  const query=(document,location,performance,innerWidth,checked=null)=>{
  const page = {origin:location.protocol==='about:'?'about:':location.origin,path:location.pathname,document:String(performance.timeOrigin),
                language:document.documentElement.lang.slice(0,24),layout:innerWidth<720?'compact':'wide',
                frame:title?'same:'+title:'main'};
  if(title) page.parent=top.location.pathname;
  if(framedChoice)page.document=String(top.performance.timeOrigin)+':'+page.document;
  const selected=[...document.querySelectorAll('[aria-current=page],[role=tab][aria-selected=true]')];
  if(selected.length){
    const items=[...document.querySelectorAll('[role=tab],nav a,nav button')];
    page.section=selected.map(n=>items.indexOf(n)).join(',');
  }
  const layers=surfaces(document);
  if(spec.mode==='passkey_prompt'){
    // Only the site's sign-in launcher, not a credential, picker or confirmation.
    if(location.protocol!=='https:' || location.origin!==spec.origin)return status('origin_changed');
    if(spec.document && spec.document!==page.document)return status('document_changed');
    if(layers.blocked)return status('dialog_pending');
    if(layers.privateControls())return status('private_or_verification');
    const email=spec.trigger==='empty_email'||spec.trigger==='focused_email';
    const controls=email
      ? layers.across('input').filter(n=>layers.visible(n) && (n.type==='email' ||
          (n.type==='text' && (n.inputMode==='email' || /\bemail\b/i.test(n.getAttribute('aria-label')||'')))))
      : layers.across('button').filter(n=>layers.visible(n) && n.textContent.trim()==='Sign in with a passkey');
    if(!controls.length)return status('no_control');
    if(controls.length!==1)return status('ambiguous_control');
    const n=controls[0];
    if(email && (n.readOnly || n.value!==''))return status('effect_conflict');
    if(spec.trigger==='focused_email' && (!document.hasFocus() || !n.matches(':focus')))
      return status('email_focus_changed');
    if(layers.inside(n,':disabled,[aria-disabled=true],[contenteditable=true]'))return status('disabled');
    // The dedicated passkey button can be a form's default submitter. Never
    // dispatch the form itself or carry a filled account into a different flow.
    if(n.form && n.type==='submit' && [...n.form.elements].some(field=>
        field.matches('input:not([type=hidden]),textarea') && field.value.length))
      return status('effect_conflict');
    if(!spec.press)n.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'});
    if(!n.contains(layers.center(n)))return status('obstructed');
    const b=n.getBoundingClientRect();
    return {status:'ready',document:page.document,x:b.x+b.width/2,y:b.y+b.height/2};
  }
  const area=n=>layers.title(n)||layers.heading(n)?.innerText.trim()||layers.notices.get(n)?.data.trim();
  if(spec.mode==='preference'){
    if(location.protocol!=='https:' || location.origin!==spec.origin || String(top.performance.timeOrigin)!==spec.document)
      return status('document_changed');
    const modal=layers.front();
    if(!modal)return status('ambiguous_dialog');
    const index=spec.names.indexOf(area(modal));
    if(index<0 || (spec.frames?.[index]||'')!==title || !!spec.headings?.[index]!==!!layers.heading(modal)||
       !!spec.notices?.[index]!==layers.notices.has(modal))
      return status('dialog_needs_decision');
    return {status:'matched',index,document:page.document};
  }
  if(spec.mode==='dialog'){
    if(location.protocol!=='https:' || location.origin!==spec.origin)return status('origin_changed');
    if(spec.document && page.document!==spec.document)return status('document_changed');
    if(layers.embedded||layers.modalVeto)return status('dialog_pending');
    const modals=layers.nodes;
    // Never authorize a choice or confirm its receipt from a conflicting accessible
    // name. A contradictory candidate cannot be ignored in favor of a second one.
    const matching=(nodes,expected)=>{
      const matches=[];
      for(const n of nodes){
        if(!layers.visible(n))continue;
        const text=(n.innerText||'').trim(), label=n.getAttribute('aria-label');
        const ref=n.hasAttribute('aria-labelledby')?layers.referenced(n):null;
        const name=(label||text).trim();
        if(name!==expected && text!==expected && ref!==expected)continue;
        if(name!==expected || (text&&text!==expected) || (ref!==null&&ref!==expected))return null;
        matches.push(n);
      }
      return matches;
    };
    if(layers.privateControls())
      return status('private_or_verification');
    // Check the same component scopes both before a press and when confirming it.
    const proof=matching(layers.across('h1,h2,h3,[role=heading],[role=status]'),spec.expect);
    if(!proof)return status('ambiguous_result');
    const modal=layers.front();
    if(modals.length&&!modal)return status('ambiguous_dialog');
    const same=modals.filter(n=>area(n)===spec.area);
    if(!same.length && (!modal || spec.document)){
      if(proof.length===1 && (!modal||layers.encloses(modal,proof[0])) && exposed(proof[0],layers))
        return modal?{status:'verified',interruption:'dialog_pending'}:status('verified');
      return status('missing_dialog');
    }
    if(same.length>1 || proof.length)return status('ambiguous_dialog');
    if(!modal || same[0]!==modal || layers.parts(modal,'input,textarea,select,form,iframe,[contenteditable]').length)
       return status('dialog_conflict');
    const notice=layers.notices.get(modal);
    if(!!notice!==!!spec.notice || (notice && !readable(notice,layers)))return status('dialog_conflict');
    const heading=layers.heading(modal);
    if(!!heading!==!!spec.heading || (heading && (!matching([heading],spec.area)?.length||!exposed(heading,layers))))
       return status('dialog_conflict');
    if(modal.hasAttribute('aria-labelledby')&&layers.referenced(modal)!==spec.area)
       return status('dialog_conflict');
    const options=matching(layers.parts(modal,'button'),spec.label);
    if(!options||options.length!==1)return status('ambiguous_control');
    const n=options[0];
    if(n.form || n.disabled || layers.inside(n,'form,:disabled,[aria-disabled=true],[contenteditable]') ||
       !exposed(n,layers))return status('obstructed');
    if(!spec.press)return {status:'ready',document:page.document};
    n.click();
    return status('dispatched');
  }
  const front=layers.blocked&&(spec.front||spec.page?.front)&&layers.front();
  if (layers.blocked&&!front){
    if(spec.mode==='page'&&!title)return {status:'dialog_pending',origin:page.origin,document:page.document};
    return status('dialog_pending');
  }
  // A sign-in field is not a page-wide lock. Ordinary browsing can use
  // public controls; a verification workflow still needs its own proof.
  if(layers.privateControls()){
    if(!(spec.browse || spec.page?.form))return status('private_or_verification');
    page.form=true;
  }
  if(front){
    page.front=true;
    page.section='front:'+(page.section||'');
  }else if(spec.page?.front&&spec.mode!=='proof')return status('document_changed');
  if (spec.mode==='page') return {status:'page',page};
  const previous=spec.page;
  const arriving=spec.mode==='proof' && spec.destination;
  if(arriving && page.document===previous.document)return status('ready');
  const origin=arriving?new URL(spec.destination).origin:previous.origin;
  if(arriving && page.origin!==origin && ['http:','https:'].includes(location.protocol))
    return {status:'origin_changed',origin:page.origin};
  if (page.origin!==origin || page.frame!==previous.frame || page.parent!==previous.parent) return status('origin_changed');
  if (spec.mode!=='proof' && Object.keys(page).some(k=>page[k]!==previous[k])) return status('document_changed');
  if (spec.mode==='preflight' && Object.keys(previous).some(k=>!(k in page))) return status('document_changed');
  const name = n => (n.getAttribute('aria-label') || n.innerText || '').trim().replace(/\s+/g,' ');
  const control=spec.control || {};
  // An installed workflow with no namesake control passes {} here and in the worker.
  const unbound=Object.keys(control).length===0;
  let root = front||document;
  if (control.account) {
    const accounts=find(document,control.account.selector);
    if (accounts.length!==1 || accounts[0].getAttribute(control.account.attribute)!==spec.account)
      return status('account_mismatch');
  } else if (unbound && spec.account) {
    // A public result heading alone cannot confirm a scoped CLI operation.
    const accounts=layers.across('[data-account],[aria-label="Account"],[aria-label="Akun"]').filter(layers.visible);
    if(accounts.length!==1 || (accounts[0].getAttribute('data-account')??accounts[0].innerText.trim())!==spec.account)
      return status('account_mismatch');
  }
  if (control.target) {
    const items=find(document,control.target.selector).filter(n=>n.getAttribute(control.target.attribute)===spec.object);
    if (items.length!==1) return status(items.length?'ambiguous_target':'missing_target');
    root=items[0];
  } else if (unbound && spec.object) {
    const items=layers.across('[data-id],[data-object],[id],article[aria-label],[role=group][aria-label]')
      .filter(n=>layers.visible(n) &&
        (n.getAttribute('data-id')??n.getAttribute('data-object')??n.getAttribute('aria-label')??n.id)===spec.object);
    if(items.length!==1)return status(items.length?'ambiguous_target':'missing_target');
    root=items[0];
  }
  if (spec.area) {
    const areas=find(root,'section,main,form,nav,[role=region]').filter(n=>
      n.getAttribute('aria-label')===spec.area ||
      (spec.effect==='navigate' && n.matches('form[aria-labelledby]:not([aria-label])') &&
       layers.referenced(n)===spec.area));
    if (areas.length!==1) return status(areas.length?'ambiguous_area':'missing_area');
    root=areas[0];
  }
  function publicText(container){
    // Rendered public text only. Do not read form values, editable content,
    // resource URLs, scripts, attributes or browser storage.
    // Follow rendered children in order, including open components. A slotted
    // caption belongs at its slot, not a second time under the component host.
    const parts=[], todo=[container];
    while(todo.length){
      const node=todo.pop();
      if(node.nodeType!==Node.TEXT_NODE){
        const assigned=node.localName==='slot' && node.assignedNodes?.({flatten:true});
        const children=assigned?.length?assigned:(node.shadowRoot||node).childNodes;
        for(let i=children.length-1;i>=0;i--)todo.push(children[i]);
        continue;
      }
      const el=node.parentElement||node.getRootNode().host;
      if(!el || !layers.visible(el) || layers.inside(el,'script,style,noscript,template,input,textarea,select,option,[contenteditable],[role=textbox]'))continue;
      const text=node.textContent.trim().replace(/\s+/g,' ');
      if(text)parts.push(text);
    }
    return parts;
  }
  if(spec.mode==='read'){
    const content=publicText(root).join('\n');
    const reply={status:content?'verified':'empty',content};
    // Only the exact public address can be reopened. Never strip a query or fragment.
    if(content && root===document && !title && location.protocol==='https:' && location.href===page.origin+page.path){
      const headings=find(document,'h1,[role=heading][aria-level="1"]');
      if(headings.length===1 && content.includes(name(headings[0])))reply.heading=name(headings[0]);
    }
    return reply;
  }
  function available(selector){
    // Match navigation and its result in the same open components as a
    // public read, without widening account or transaction checks.
    return (spec.mode==='controls'||spec.effect==='navigate'||spec.effect==='interact')&&!spec.account&&!spec.object
      ? layers.across(selector).filter(n=>layers.visible(n)&&(root===document||layers.encloses(root,n)))
      : find(root,selector);
  }
  const links='a[href],[role=link]', buttons='button,[role=button]';
  // CLI pointer helpers use CSS pixels in the current viewport. A control's
  // geometric centre can be outside it even when part of the control is usable.
  function viewportPoint(b){
    const left=Math.max(0,b.left), right=Math.min(innerWidth,b.right);
    const top=Math.max(0,b.top), bottom=Math.min(document.defaultView.innerHeight,b.bottom);
    return left<right && top<bottom ? [(left+right)/2,(top+bottom)/2] : null;
  }
  const publicControl=n=>!layers.inside(n,'form,[contenteditable],[role=textbox]')&&exposed(n,layers);
  // A decorative icon can contribute its ligature to innerText. Use the
  // same rendered caption for finding, pressing and verifying the control.
  const caption=n=>publicText(n).join(' ');
  const labelledBy=n=>layers.referenced(n,true,caption).trim().replace(/\s+/g,' ');
  function controlName(n){
    if(n.hasAttribute('aria-labelledby')&&!n.hasAttribute('aria-label'))return labelledBy(n)||name(n);
    if(n.hasAttribute('aria-label')||!n.querySelector('[aria-hidden=true]'))
      return name(n);
    return caption(n)||name(n);
  }
  // A single CLI click can name a known public control without saving its coordinates.
  if(spec.mode==='point_control'){
    const n=document.elementFromPoint(...spec.point)?.closest(links+','+buttons);
    if(!n || !root.contains(n) || !publicControl(n) || n.form || n.hasAttribute('download'))
      return status('no_control');
    const label=controlName(n);
    if(!label)return status('no_control');
    const actions=spec.controls.filter(c=>c.selectors.some(s=>n.matches(s))).map(c=>c.action);
    return {status:'matched',label,role:n.matches(links)?'link':'button',actions};
  }
  function results(){
    if(!spec.expect)return [];
    if(spec.expect_role)
      return available(spec.expect_role==='link'?links:buttons).filter(n=>controlName(n)===spec.expect&&publicControl(n));
    return available('h1,h2,h3,h4,h5,h6,[role=heading],[role=status]').filter(n=>name(n)===spec.expect);
  }
  // A local navigation already has a structural locator. Check for an existing
  // result before resolving it, in the same synchronous turn as the final guards.
  if (spec.mode==='proof' || spec.mode==='preflight' || (spec.mode==='act' && spec.locator)) {
    const found=results();
    // Bind a public link destination to the very document that proved the result.
    // Never reconstruct an address by dropping parameters or a fragment.
    if(found.length===1 && spec.mode==='proof' && spec.effect==='navigate' && spec.role==='link'
       && !title && !spec.account && !spec.object && !spec.expect_role && location.protocol==='https:'
       && location.href===page.origin+page.path)
      return {status:'verified',landing:location.href};
    if(found.length)return status(found.length>1?'ambiguous_result':'verified');
    if(spec.mode==='preflight'&&!control.selectors)return {status:'page',page};
    if(spec.mode==='proof')return {status:'ready',hidden:document.hidden};
  }
  // Compact reads only. Keep identity in the document, never in attributes,
  // a saved locator or a URL returned to the caller. Re-rendering invalidates it.
  function controlState(n){
    const state={};
    for(const key of ['expanded','pressed','checked','selected']){
      const value=n.getAttribute('aria-'+key);
      if(value==='true'||value==='false')state[key]=value==='true';
      if(value==='mixed')state[key]=value;
    }
    if(n.matches('input[type=checkbox],input[type=radio]'))state.checked=n.indeterminate?'mixed':n.checked;
    return state;
  }
  function nodeToken(n){
    const slot=Symbol.for('original-chrome.public-controls');
    if(!document[slot])Object.defineProperty(document,slot,{value:new WeakMap()});
    const refs=document[slot], prior=refs.get(n);
    const state=JSON.stringify([n.href,n.target,n.type,controlState(n)]);
    if(prior && prior.state===state)return prior.token;
    const token=crypto.getRandomValues(new Uint32Array(3)).join('-');
    refs.set(n,{state,token});
    return token;
  }
  if(spec.mode==='controls'){
    const query=spec.label.toLowerCase(), content=[];
    const fields='input:not([type=hidden]),textarea,select,[role=textbox],[role=searchbox],'+
      '[contenteditable]:not([contenteditable=false i])';
    const toggles=spec.compact?',[role=checkbox],[role=radio],[role=switch],[role=tab]':'';
    const roles={search:'searchbox',checkbox:'checkbox',radio:'radio',range:'slider',number:'spinbutton',
      button:'button',submit:'button',reset:'button',image:'button',file:'button'};
    for(const n of available(links+','+buttons+','+fields+toggles)){
      const point=viewportPoint(n.getBoundingClientRect());
      if(!point || !n.contains(layers.point(n,...point)))continue;
      const field=n.matches(fields);
      // Never derive a field name from its value, editor text or selected option.
      const role=field ? n.getAttribute('role') || (n.localName==='select'?'combobox':roles[n.type]||'textbox')
                       : n.matches(links)?'link':n.matches(buttons)?'button':n.getAttribute('role');
      const label=field ? (n.getAttribute('aria-label') || labelledBy(n) ||
        Array.from(n.labels||[],caption).join(' ') || n.getAttribute('placeholder') || n.title || '')
        .trim().replace(/\s+/g,' ') : controlName(n);
      if(!label.toLowerCase().includes(query))continue;
      const row={role,label};
      // A frame's local coordinates are not top-level CLI coordinates.
      if(!title)row.point=point;
      if(n.getRootNode().activeElement===n)row.focused=true;
      if(n.matches(':disabled')||layers.inside(n,'[aria-disabled=true]'))row.disabled=true;
      if(n.readOnly||n.matches('[aria-readonly=true]'))row.readonly=true;
      if(n.form && n.type==='submit')row.submit=true;
      if(spec.compact){
        Object.assign(row,controlState(n));
        if(label && (role==='link'||role==='button') && !row.submit && !row.disabled){
          row.node=nodeToken(n);
          delete row.point;
        }
      }
      content.push(row);
    }
    return {status:'verified',content,...(spec.compact?{viewport:[document.defaultView.scrollX,
      document.defaultView.scrollY,innerWidth,document.defaultView.innerHeight]}:{})};
  }
  const role = spec.role === 'link' ? links : buttons;
  function matchesLabel(n){
    if(name(n)===spec.label || (spec.effect==='navigate'&&controlName(n)===spec.label))return true;
    // A decorative icon can contribute its ligature to innerText but not
    // to the button's name. Only accept a direct caption next to such icons.
    if(spec.role!=='button'||spec.effect!=='navigate'||n.hasAttribute('aria-label')||
       n.hasAttribute('aria-labelledby')||!n.children.length||
       !Array.from(n.children).every(c=>c.matches('[aria-hidden=true]')))return false;
    const caption=Array.from(n.childNodes).filter(c=>c.nodeType===Node.TEXT_NODE)
      .map(c=>c.data).join(' ').trim().replace(/\s+/g,' ');
    return caption===spec.label;
  }
  let options;
  if (spec.locator) {
    const candidate = document.querySelector('body>'+spec.locator);
    options=candidate && root.contains(candidate) && visible(candidate) ? [candidate] : [];
  } else if (control.selectors?.length && !spec.discover) {
    options=[...new Set(control.selectors.flatMap(selector=>find(root,selector)))];
    if(control.target&&spec.mode!=='match')
      options=options.filter(n=>n.parentElement?.closest(control.target.selector)===root);
  } else {
    options=available(role).filter(matchesLabel);
  }
  if (!options.length) return status('no_control');
  if (options.length!==1) return status('ambiguous_control');
  if (spec.mode==='match') return status('matched');
  const n=options[0];
  if(spec.node && nodeToken(n)!==spec.node)return status('stale_reference');
  if(spec.mode==='preflight'){
    if(n.closest(':disabled,[aria-disabled=true],[inert]'))return status('disabled');
    if(spec.point){
      const point=viewportPoint(n.getBoundingClientRect());
      if(!point)return status('offscreen');
      if(!n.contains(layers.point(n,...point)))return status('obscured');
      return {status:'page',page,point};
    }
    for(const selector of control.selectors){
      const nodes=document.querySelectorAll(selector);
      if(nodes.length===1&&nodes[0]===n)return {status:'page',page,selector};
    }
    return status('ambiguous_control');
  }
  if (!n.matches(role) || !matchesLabel(n))
    return status(spec.locator?'stale':'semantic_conflict');
  if (layers.inside(n,'[hidden],[aria-hidden=true],[inert],:disabled,[aria-disabled=true],[contenteditable=true]'))
    return status('disabled');
  const navigation=page.form && spec.effect==='navigate' && n.matches('button[type=button],a[href]');
  const form=!navigation && (n.form || layers.inside(n,'form'));
  if (form && !spec.area && !spec.object) return status('form_scope_required');
  if (form && spec.effect==='navigate' && n.type==='submit') return status('effect_conflict');
  if(spec.destination && n.href!==spec.destination)return status('link_scope_changed');
  if(n.matches('a[href]')){
    if(n.hasAttribute('download'))return status('link_scope_changed');
    if(n.origin!==page.origin){
      if(title || form || spec.effect!=='navigate' || spec.role!=='link' || spec.account || spec.object ||
         control.selectors || !['http:','https:'].includes(n.protocol) || n.username || n.password)
        return status('link_scope_changed');
      // The host checks the actual link, then we resolve it again before the click.
      if(spec.mode==='act' && !spec.destination)return {status:'link_destination',href:n.href};
    }
  }
  const steps=[];
  for(let v=n; v && v!==document.body; v=v.parentElement||v.getRootNode().host) {
    const siblings=[...v.parentNode.children].filter(x=>x.localName===v.localName);
    steps.unshift(v.localName+':nth-of-type('+(1+siblings.indexOf(v))+')');
    // Bind the check and press to the same host. A shadow path is not a
    // document CSS selector and must not be replayed as one.
    if(!v.parentElement)steps.unshift('#shadow');
  }
  const locator=steps.join('>');
  if (spec.mode==='act') {
    if (spec.locator && available(role).filter(matchesLabel).length!==1)
      return status('ambiguous_control');
    if (results().length) return status('state_changed');
    if (locator!==spec.resolved) return status('document_changed');
    const b=n.getBoundingClientRect(), point=viewportPoint(b);
    const hit=point && layers.point(n,...point);
    // An offscreen link isn't an overlay. Reveal once, never scroll past a
    // failed in-viewport hit test, and never press in the scroll dispatch.
    const outside=b.bottom<=0 || b.top>=window.innerHeight;
    if(spec.afterReveal || (spec.reveal && outside)){
      const x=b.x+b.width/2;
      if(!spec.reveal || title || form || spec.effect!=='navigate' || spec.role!=='link' ||
         location.protocol!=='https:' || !crypto.subtle ||
         !n.matches('a[href]') || n.username || n.password ||
         n.matches('[ping],[onclick],[attributionsrc]') || document.querySelector('base[target]') ||
         (n.target&&n.target!=='_self') || !(b.width>0&&b.height>0&&x>=0&&x<innerWidth))
        return status('obstructed');
      // Neither URL goes into the reply. A fresh nonce binds these two calls only.
      const state=JSON.stringify([spec.reveal,location.href,n.href,n.target,n.rel,locator]);
      const stamp=async()=>{
        const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(state));
        return Array.from(new Uint8Array(digest),v=>v.toString(16).padStart(2,'0')).join('');
      };
      if(!spec.afterReveal){
        n.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'});
        const paint=new Promise(done=>{
          const id=requestAnimationFrame(()=>{clearTimeout(timeout);done(true)});
          const timeout=setTimeout(()=>{cancelAnimationFrame(id);done(false)},350);
        });
        return Promise.all([stamp(),paint]).then(([mark,painted])=>
          painted?{status:'revealed',mark}:status('obstructed'));
      }
      if(!checked){
        const start=performance.now();
        return stamp().then(mark=>{
          if(mark!==spec.afterReveal || performance.now()-start>100)return status('state_changed');
          // Repeat all synchronous guards after the asynchronous comparison.
          return query(document,location,performance,innerWidth,{node:n,state});
        });
      }
      if(n!==checked.node||state!==checked.state)return status('state_changed');
    }
    if (!hit || !n.contains(hit)) return status('obstructed');
    if(title){
      const f=document.defaultView.frameElement;
      const frame=f.getBoundingClientRect();
      if(top.document.elementFromPoint(frame.x+f.clientLeft+point[0],
          frame.y+f.clientTop+point[1])!==f)return status('obstructed');
    }
    n.click();
    if(!title && spec.role==='button' && spec.effect==='navigate'){
      // React can commit the named dialog after the click microtask. Allow
      // a paint before deciding whether this dispatch has a deferred child.
      return new Promise(done=>{
        const stop=new AbortController();
        function finish(){
          clearInterval(timer);
          clearTimeout(deadline);
          stop.abort();
          done(status('dispatched'));
        }
        let modal;
        const timer=setInterval(()=>{
          if(!modal){
            const overlay=surfaces(document);
            modal=overlay.front();
            if(!modal || (overlay.title(modal)||overlay.heading(modal)?.innerText.trim())!==spec.expect)
              return finish();
          }
          if(!modal.isConnected || !navigator.userActivation.isActive)finish();
        },50);
        const deadline=setTimeout(finish,1500);
        // Stop attribution before any manual action can create another tab.
        for(const type of ['pointerdown','keydown','click','pagehide'])
          window.addEventListener(type,finish,{capture:true,signal:stop.signal});
      });
    }
    return status('dispatched');
  }
  return {status:'matched',locator};
  };
  if(window!==top)return status('unsupported_page');
  if(!title)return query(document,location,performance,innerWidth);
  if(outer.blocked && (!framedChoice || outer.nodes.length || !outer.decisionFrame))
    return status('dialog_pending');
  if(outer.privateControls() || (framedChoice && location.protocol!=='https:'))
    return status('private_or_verification');
  const frames=(framedChoice ? outer.across('iframe[title]').filter(outer.visible) :
    find(document,'iframe[title]')).filter(n=>n.title===title);
  if(frames.length!==1)return status('frame_unavailable');
  const f=frames[0], d=f.contentDocument;
  if(!d || !d.defaultView || d.readyState!=='complete' || d.location.origin!==location.origin ||
     f.hasAttribute('sandbox') || f.hasAttribute('srcdoc') || !/^https?:$/.test(d.location.protocol))
    return status('frame_unavailable');
  const b=f.getBoundingClientRect();
  if(!b.width || !b.height || outer.center(f)!==f)return status('obstructed');
  if(framedChoice){
    if(outer.embedded && outer.decisionFrame!==f)return status('dialog_pending');
    // A CSS transform, zoom or padding invalidates the offset between hit tests.
    for(let n=f;n;n=n.assignedSlot||n.parentElement||n.getRootNode().host){
      const s=getComputedStyle(n);
      if(s.transform!=='none'||s.rotate!=='none'||s.scale!=='none'||s.translate!=='none'||
         s.zoom!=='1'||(n===f && (s.paddingLeft!=='0px'||s.paddingTop!=='0px')))
        return status('obstructed');
    }
  }
  return query(d,d.location,d.defaultView.performance,d.defaultView.innerWidth);
})""")
