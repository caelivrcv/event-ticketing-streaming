/* No runtime CDN, frontend framework or client-side availability authority. */
const $ = (s, root = document) => root.querySelector(s);
const $$ = (s, root = document) => [...root.querySelectorAll(s)];
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money = n => new Intl.NumberFormat('en-US', {style:'currency', currency:'USD'}).format((n || 0) / 100);
const date = value => new Date(value).toLocaleString([], {dateStyle:'medium', timeStyle:'short'});
const key = () => crypto.randomUUID();
const path = location.pathname;
let actor, events = [], eventMap = new Map();
const main = $('#content');
const privileged = (...roles) => actor && (actor.role === 'superadmin' || roles.includes(actor.role));
function notice(message) { $('#notice').textContent = message; setTimeout(() => $('#notice').textContent = '', 7000); }
function errorHTML(e) { return `<div class="error" role="alert">${esc(e.message)}</div>`; }
async function api(url, options = {}) {
  const headers = {...options.headers};
  if (options.body !== undefined) { headers['Content-Type'] = 'application/json'; options.body = JSON.stringify(options.body); }
  if (options.method && options.method !== 'GET') {
    headers['X-CSRF-Token'] = decodeURIComponent(document.cookie.split('; ').find(c => c.startsWith('csrf='))?.slice(5) || '');
  }
  const response = await fetch('/api/v1' + url, {...options, headers});
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const err = new Error(body.error?.message || `Request failed (${response.status})`);
    err.status = response.status;
    err.details = body.error?.details;
    if (err.details) err.message += ': ' + err.details.map(d => `${d.field}: ${d.message}`).join('; ');
    throw err;
  }
  return response.json();
}
const post = (url, body = {}, idem = false) => api(url, {method:'POST', body, headers: idem ? {'Idempotency-Key':key()} : {}});
function field(name, label, type = 'text', value = '', extra = '') {
  return `<div><label for="${esc(name)}">${esc(label)}</label><input class="form-control" id="${esc(name)}" name="${esc(name)}" type="${type}" value="${esc(value)}" ${extra}></div>`;
}
function select(name, label, options, extra = '') {
  return `<div><label for="${name}">${label}</label><select class="form-select" name="${name}" id="${name}" ${extra}>${options}</select></div>`;
}
const option = (value, label) => `<option value="${esc(value)}">${esc(label)}</option>`;
const options = values => values.map(v => option(v, v.replaceAll('_', ' '))).join('');
function form(id, title, fields, action) {
  return `<details class="panel"><summary>${title}</summary><form id="${id}"><div class="form-grid">${fields}</div><div class="actions"><button class="btn btn-primary">${action}</button></div><div class="form-error"></div></form></details>`;
}
function bindForm(id, callback) {
  const f = $('#' + id); if (!f) return;
  f.addEventListener('submit', async event => {
    event.preventDefault(); const button = $('button[type=submit],button:not([type])', f);
    button.disabled = true; const original = button.textContent; button.textContent = 'Saving…';
    $('.form-error', f).innerHTML = '';
    try { await callback(Object.fromEntries(new FormData(f)), f); }
    catch (error) { $('.form-error', f).innerHTML = errorHTML(error); }
    finally { button.disabled = false; button.textContent = original; }
  });
}
function head(title, subtitle = '', action = '') {
  return `<div class="pagehead"><div><h1>${esc(title)}</h1><p class="muted">${esc(subtitle)}</p></div>${action}</div>`;
}
function table(headers, rows) {
  if (!rows.length) return '<div class="empty">No records yet. New activity will appear here.</div>';
  return `<div class="table-wrap"><table class="table"><thead><tr>${headers.map(h => `<th scope="col">${h}</th>`).join('')}</tr></thead><tbody>${rows.map(r => `<tr>${r.map(c => `<td>${c}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
}
const status = value => `<span class="tag status">${esc(value)}</span>`;
const short = value => `<code title="${esc(value)}">${esc(value.slice(0, 8))}</code>`;
async function loadEvents() {
  events = (await api(actor?.role !== 'customer' ? '/manage/events?limit=100' : '/events?limit=100')).items;
  eventMap = new Map(events.map(e => [e.id, e]));
}
function shell() {
  $('#topnav').innerHTML = `<a href="/">Explore events</a>${actor ? `<a href="/account/tickets">My tickets</a>${actor.role !== 'customer' ? '<a href="/portal">Organizer portal</a>' : ''}<button class="btn btn-sm btn-outline-primary" id="logout">Sign out</button>` : '<a href="/login">Sign in</a>'}`;
  $('#logout')?.addEventListener('click', async () => {
    try { await post('/auth/logout'); sessionStorage.clear(); localStorage.removeItem('stagepass-offline-actor'); location.href = '/'; }
    catch (e) { notice(e.message); }
  });
  if (path.startsWith('/portal') && actor) {
    const links = [
      ['/portal', 'Overview', ['org_admin','finance','event_manager']],
      ['/portal/events', 'Events & seating', ['org_admin','event_manager']],
      ['/portal/venues', 'Venues', ['org_admin','event_manager']],
      ['/portal/reservations', 'Reservations', ['org_admin','event_manager','box_office']],
      ['/portal/orders', 'Orders & payments', ['org_admin','finance','box_office']],
      ['/portal/access', 'Entrance control', ['org_admin','entrance','box_office']],
      ['/portal/streaming', 'Streaming', ['org_admin','streaming']],
      ['/portal/users', 'Team & roles', ['org_admin']],
      ['/portal/organizations', 'Organizers', ['superadmin']],
      ['/portal/audit', 'Audit history', ['org_admin','finance']]
    ].filter(([, , roles]) => privileged(...roles));
    $('#sidebar').hidden = false;
    $('#sidebar').innerHTML = `<p class="muted">${esc(actor.name)}<br><small>${esc(actor.role.replace('_',' '))}</small></p>` + links.map(([url,label]) => `<a href="${url}" ${path === url || (url === '/portal/events' && path.startsWith('/portal/events/')) ? 'aria-current="page"' : ''}>${label}</a>`).join('');
  }
}
async function loginPage() {
  main.innerHTML = `<div class="auth panel"><h1>Welcome to Stagepass</h1><p class="muted">Your events, tickets and entrances in one place.</p><form id="login-form">${field('email','Email','email','','required autocomplete="username"')}${field('password','Password','password','','required autocomplete="current-password"')}<button class="btn btn-primary w-100">Sign in</button><div class="form-error"></div></form><details><summary>Local demo accounts</summary><p>Use <strong>customer@demo.test</strong> or <strong>admin@aurora.test</strong>.<br>Ask the local operator for the password assigned when the demo was seeded.</p><p class="muted">All accounts and transactions are fictional.</p></details></div>`;
  if(document.body.dataset.demo !== 'true') $('details', main)?.remove();
  bindForm('login-form', async values => {
    const result = await post('/auth/login', values);
    sessionStorage.setItem('stagepass-actor', JSON.stringify(result.user));
    const next = new URLSearchParams(location.search).get('next');
    location.href = next?.startsWith('/') && !next.startsWith('//') ? next : result.user.role === 'customer' ? '/' : '/portal';
  });
}
function eventCards(items) {
  return items.length ? `<div class="grid">${items.map(e => `<article class="event-card"><div class="poster">${esc(e.title)}</div><div class="body">${status(e.kind)}<h2><a href="/events/${e.id}">${esc(e.title)}</a></h2><p class="muted">${date(e.starts_at)}</p><p>${esc(e.description.slice(0, 130))}</p><a class="btn btn-outline-primary" href="/events/${e.id}">Choose tickets</a></div></article>`).join('')}</div>` : '<div class="empty">No events match this search.</div>';
}
async function explore() {
  const result = await api('/events');
  main.innerHTML = `<section class="hero"><div><h1>Be there for the moments that matter.</h1><p>Find your place in the audience. Book a seat, step through the gate, or join from wherever you are.</p><a class="btn btn-primary" href="#events">Find your next event</a></div><div class="ticket-art" aria-hidden="true"><strong>One ticket.<br>A world of possibility.</strong><span>In person &nbsp; / &nbsp; Online &nbsp; / &nbsp; Together</span></div></section><section id="events"><h2>Coming to a stage near you</h2><form class="toolbar" id="search"><label class="visually-hidden" for="q">Search events</label><input class="form-control" id="q" name="q" placeholder="Search events"><button class="btn btn-outline-primary">Search events</button><div class="form-error"></div></form><div id="event-cards">${eventCards(result.items)}</div></section>`;
  bindForm('search', async values => { $('#event-cards').innerHTML = eventCards((await api('/events?q=' + encodeURIComponent(values.q))).items); });
}
async function eventPage(id) {
  const e = await api('/events/' + id);
  const kinds = new Map(e.ticket_types.map(t => [t.id,t]));
  const reserved = e.units.filter(u => kinds.get(u.ticket_type_id).mode === 'reserved');
  const general = e.ticket_types.filter(t => t.mode === 'general');
  const selected = new Set();
  main.innerHTML = head(e.title, `${date(e.starts_at)} · ${e.venue?.name || 'Online event'}`) + `<p>${esc(e.description)}</p><div class="split"><section class="panel"><h2>Find your place</h2>${reserved.length ? `<p class="legend">Available: outlined &nbsp; Selected: filled &nbsp; Held / sold: disabled</p><div class="stage">Stage</div><div class="seats">${reserved.map(u => `<button class="seat" data-seat="${u.id}" aria-pressed="false" ${u.state !== 'available' ? 'disabled' : ''} aria-label="${esc(u.label)}, ${money(kinds.get(u.ticket_type_id).price_cents)}, ${u.state}${u.accessible ? ', accessible seating' : ''}">${esc(u.label)}${u.accessible ? ' ♿' : ''}</button>`).join('')}</div>` : ''}${general.length ? `<div class="form-grid">${select('category','General admission', '<option value="">Select a category</option>' + general.map(t => option(t.id, `${t.name} · ${money(t.price_cents)} · ${e.units.filter(u=>u.ticket_type_id===t.id&&u.state==='available').length} available`)).join(''))}${field('quantity','Quantity','number',1,'min="1" max="12"')}</div>` : ''}</section><aside class="panel"><h2>Your reservation</h2><p id="selection" aria-live="polite">Choose seats or general admission tickets.</p><p class="total" id="total">$0.00</p><p class="muted">USD. Platform fees are included. A temporary hold protects your selection during checkout.</p><button class="btn btn-primary w-100" id="reserve">Reserve tickets</button><div id="booking-error"></div><hr><h3>Schedule</h3>${e.sessions.map(s=>`<p>${esc(s.title)}<br><small class="muted">${date(s.starts_at)} – ${date(s.ends_at)}</small></p>`).join('')}</aside></div>`;
  const update = () => {
    const category = $('#category')?.value;
    const quantity = Number($('#quantity')?.value || 1);
    let total = [...selected].reduce((sum,id)=>sum+kinds.get(e.units.find(u=>u.id===id).ticket_type_id).price_cents,0);
    if (category) total += kinds.get(category).price_cents * quantity;
    $('#total').textContent = money(total);
    $('#selection').textContent = selected.size ? `${selected.size} reserved seat${selected.size===1?'':'s'} selected` : category ? `${quantity} general admission ticket${quantity===1?'':'s'}` : 'Choose seats or general admission tickets.';
  };
  $$('[data-seat]').forEach(button=>button.addEventListener('click',()=>{
    if (selected.has(button.dataset.seat)) selected.delete(button.dataset.seat);
    else { if(selected.size>=12) return notice('You can reserve up to 12 seats at once.'); selected.add(button.dataset.seat); }
    button.setAttribute('aria-pressed',selected.has(button.dataset.seat));
    if ($('#category')) $('#category').value=''; update();
  }));
  $('#category')?.addEventListener('change',()=>{ selected.clear(); $$('[data-seat]').forEach(b=>b.setAttribute('aria-pressed','false')); update(); });
  $('#quantity')?.addEventListener('input',update);
  $('#reserve').addEventListener('click',async event=>{
    if(!actor) { location.href='/login?next='+encodeURIComponent(path); return; }
    const button=event.currentTarget; button.disabled=true; $('#booking-error').innerHTML='';
    try {
      const payload=selected.size ? {unit_ids:[...selected]} : {ticket_type_id:$('#category')?.value || null,quantity:Number($('#quantity')?.value || 1)};
      const fingerprint = id + JSON.stringify(payload);
      let pending = JSON.parse(sessionStorage.getItem('pending-reservation') || 'null');
      if(!pending || pending.fingerprint!==fingerprint) { pending={fingerprint,key:key()}; sessionStorage.setItem('pending-reservation',JSON.stringify(pending)); }
      const reservation=await api(`/events/${id}/reservations`,{method:'POST',body:payload,headers:{'Idempotency-Key':pending.key}});
      sessionStorage.removeItem('pending-reservation');
      const order=await post('/checkout',{reservation_id:reservation.id},true);
      location.href='/account/orders/'+order.id;
    } catch(error) { $('#booking-error').innerHTML=errorHTML(error); button.disabled=false; }
  });
}
async function orderPage(id) {
  const order=await api('/orders/'+id);
  main.innerHTML=head('Checkout', 'Simulated payments only. No card or bank details are collected.') + `<div class="split"><section class="panel"><h2>Order ${esc(id.slice(0,8))}</h2><p>${status(order.status)}</p><p class="total">${money(order.total_cents)}</p><p class="muted">Platform fee included: ${money(order.fee_cents)}</p><p>Payment status: ${esc(order.payment.status)}</p><p class="muted">Reservation deadline: ${date(order.expires_at)}</p>${['pending','failed'].includes(order.status)?'<div class="actions"><button class="btn btn-primary" id="pay">Simulate successful payment</button><button class="btn btn-outline-primary" id="fail">Simulate failed payment</button></div><p class="muted">After a failure, retry before the reservation expires.</p>':''}<div id="payment-error"></div>${order.status==='paid'?'<div class="success">Payment confirmed. Your tickets are ready.</div><div class="actions"><a class="btn btn-primary" href="/account/tickets">View my tickets</a></div>':''}</section><section class="panel"><h2>A place with your name on it</h2><p>Your seat is confirmed when this payment succeeds. If your hold expires, choose tickets again.</p><a href="/account/reservations">View reservation deadlines</a></section></div>`;
  for(const [selector,outcome] of [['#pay','succeeded'],['#fail','failed']]) $(selector)?.addEventListener('click',async()=>{
    $$('.actions button').forEach(b=>b.disabled=true);
    try { await post(`/orders/${id}/confirm`,{outcome},true); await orderPage(id); }
    catch(e) { $('#payment-error').innerHTML=errorHTML(e); $$('.actions button').forEach(b=>b.disabled=false); }
  });
}
async function ticketsPage() {
  const tickets=(await api('/tickets?limit=100')).items;
  const all=(await api('/events?limit=100')).items; const map=new Map(all.map(e=>[e.id,e]));
  main.innerHTML=head('Your tickets','Keep your QR code ready at the entrance.', '<a href="/account/reservations">Reservations & orders</a>') + (tickets.length?tickets.map(t=>`<article class="ticket"><div><h2>${esc(t.event_title || map.get(t.event_id)?.title || 'Event ticket')}</h2>${status(t.status)}<p>Ticket ${short(t.id)}<br>Seat / admission ${esc(t.unit_label || t.unit_id)}</p><details><summary>Show code for gate entry</summary><code>${esc(t.qr_token)}</code></details>${['virtual','hybrid'].includes(t.event_kind || map.get(t.event_id)?.kind)&&t.status!=='cancelled'?`<a class="btn btn-outline-primary" href="/account/watch/${t.event_id}">Enter virtual event</a>`:''}</div><img src="/api/v1/tickets/${t.id}/qr" alt="Unique admission QR code"></article>`).join(''):'<div class="empty">Your next event starts here. <a href="/">Explore events</a></div>');
}
async function reservationsPage() {
  const [reservations,orders]=await Promise.all([api('/reservations?limit=100'),api('/orders?limit=100')]);
  main.innerHTML=head('Reservations & orders','Unpaid holds are released automatically after their deadline.','<a href="/account/tickets">My tickets</a>') + table(['Reservation','Status','Total','Expires','Actions'],reservations.items.map(r=>[
    short(r.id),status(r.status),money(r.total_cents),date(r.expires_at),r.status==='held'?`<button class="btn btn-sm btn-primary" data-resume="${r.id}">Continue checkout</button> <button class="btn btn-sm btn-outline-primary" data-cancel="${r.id}">Cancel hold</button>`:'—'
  ])) + '<h2 class="mt-4">Order history</h2>' + table(['Order','Status','Total','Created',''],orders.items.map(o=>[short(o.id),status(o.status),money(o.total_cents),date(o.created_at),`<a href="/account/orders/${o.id}">View order</a>`]));
  $$('[data-resume]').forEach(b=>b.onclick=async()=>{ try { const o=await post('/checkout',{reservation_id:b.dataset.resume},true); location.href='/account/orders/'+o.id; } catch(e){notice(e.message);} });
  $$('[data-cancel]').forEach(b=>b.onclick=async()=>{ try { await post(`/reservations/${b.dataset.cancel}/cancel`,{},true); await reservationsPage(); }catch(e){notice(e.message);} });
}
async function overview() {
  if(!privileged('org_admin','finance','event_manager')) {
    location.replace(privileged('entrance')?'/portal/access':privileged('streaming')?'/portal/streaming':'/portal/orders'); return;
  }
  const r=await api('/reports');
  main.innerHTML=head('The house, at a glance','Sales and attendance across your organization.') + `<div class="metrics">${[[money(r.net_cents),'Net ticket sales'],[money(r.organizer_cents),'Organizer revenue'],[r.inventory.sold||0,'Tickets sold'],[r.attendance,'Checked in']].map(([value,label])=>`<div class="metric"><strong>${value}</strong><span>${label}</span></div>`).join('')}</div><div class="split"><section class="panel"><h2>Event operations</h2>${table(['Event','Date','Format','Status'],events.map(e=>[`<a href="/portal/events/${e.id}">${esc(e.title)}</a>`,date(e.starts_at),esc(e.kind),status(e.status)]))}</section><section class="panel"><h2>Revenue reconciliation</h2><p>Gross sales <strong>${money(r.gross_cents)}</strong></p><p>Refunds <strong>${money(r.refund_cents)}</strong></p><p>Platform fees <strong>${money(r.fee_cents)}</strong></p><p>Processor net <strong>${money(r.payment_net_cents)}</strong></p><p class="success">${r.reconciled?'Balanced: payments match net sales.':'Mismatch: review orders and payments.'}</p><h3>Availability</h3><p>${r.inventory.available||0} available / ${r.inventory.held||0} held / ${r.inventory.sold||0} sold</p><p>${r.active_viewers} active viewers</p></section></div>`;
}
async function orgOptions() { return (await api('/organizations')).items.map(o=>option(o.id,o.name)).join(''); }
async function adminEvents() {
  const [orgs,venues]=await Promise.all([orgOptions(),api('/venues')]);
  main.innerHTML=head('Events & seating','Create an event, configure its inventory, then publish.') + form('event-create','Create an event', select('organization_id','Organizer',orgs)+field('title','Event title','text','','required maxlength="150"')+select('kind','Format',options(['physical','virtual','hybrid']))+select('venue_id','Venue','<option value="">Online / choose venue</option>'+venues.items.map(v=>option(v.id,v.name)).join(''))+field('starts_at','Start time (your local timezone)','datetime-local','','required')+`<div class="wide"><label for="description">Description</label><textarea class="form-control" id="description" name="description" rows="3"></textarea></div>`,'Create draft') + table(['Event','Start','Format','State',''],events.map(e=>[esc(e.title),date(e.starts_at),esc(e.kind),status(e.status),`<a class="btn btn-sm btn-outline-primary" href="/portal/events/${e.id}">Manage event</a>`]));
  bindForm('event-create',async v=>{ v.starts_at=new Date(v.starts_at).toISOString(); v.venue_id=v.venue_id||null; const e=await post('/events',v); location.href='/portal/events/'+e.id; });
}
async function manageEventPage(id) {
  const e=await api('/manage/events/'+id);
  const draft=e.status==='draft' && privileged('org_admin','event_manager');
  main.innerHTML=head(e.title,`${e.kind} event · ${e.status}`,e.status==='published'?`<a class="btn btn-outline-primary" href="/events/${id}">View event page</a>`:'') + `<div class="metrics">${['available','held','sold'].map(state=>`<div class="metric"><strong>${e.units.filter(u=>u.state===state).length}</strong><span>${state} seats / admissions</span></div>`).join('')}</div>` + (draft ? form('session-create','Add a scheduled session',field('title','Session title','text','','required')+field('starts_at','Start','datetime-local','','required')+field('ends_at','End','datetime-local','','required'),'Add session') + form('type-create','Configure seats or general admission',field('name','Ticket category','text','','required')+field('price_cents','Price in cents (USD)','number',2500,'required min="0"')+select('mode','Inventory mode',options(['reserved','general']))+field('section','Section / zone label','text','Main','required')+field('rows','Reserved: rows','number',4,'min="1" max="26"')+field('seats_per_row','Reserved: seats per row','number',8,'min="1" max="40"')+field('quantity','General admission: capacity','number',100,'min="1" max="5000"')+select('accessible','Accessible seating',option('false','Standard')+option('true','Accessible')),'Create inventory') : '') + `<section class="panel"><h2>Schedule</h2>${e.sessions.length?e.sessions.map(s=>`<p><strong>${esc(s.title)}</strong><br>${date(s.starts_at)} – ${date(s.ends_at)}</p>`).join(''):'<p>No sessions yet. Add one before publication.</p>'}<h2 class="mt-4">Ticket categories</h2>${table(['Category','Mode','Price','Capacity'],e.ticket_types.map(t=>[esc(t.name),esc(t.mode),money(t.price_cents),e.units.filter(u=>u.ticket_type_id===t.id).length]))}</section>${['hybrid','virtual'].includes(e.kind)?`<section class="panel"><h2>Virtual event</h2><p>${e.stream?'Stream configured: '+esc(e.stream.state):'Configure the local stream before publication.'}</p>${!e.stream?'<button class="btn btn-outline-primary" id="configure-stream">Configure stream</button>':'<a href="/portal/streaming">Manage media & stream</a>'}</section>`:''}${draft?'<div class="actions"><button class="btn btn-primary" id="publish">Publish event</button><span class="muted">Publication opens ticket sales and locks seating configuration.</span></div>':''}<div id="event-error"></div>`;
  if(e.status !== 'cancelled' && privileged('org_admin')) {
    $('#event-error').insertAdjacentHTML('beforebegin','<details class="panel"><summary>Cancel this event</summary><p>Cancellation closes sales and refunds all unused paid orders. Events with accepted entries require manual review.</p><button class="btn btn-danger" id="cancel-event">Cancel event & refund unused orders</button></details>');
    $('#cancel-event').onclick=async()=>{if(!confirm('Cancel this event and simulate refunds for all unused paid orders?'))return;try{await post(`/events/${id}/cancel`,{},true);await manageEventPage(id);}catch(e){$('#event-error').innerHTML=errorHTML(e);}};
  }
  if(!privileged('org_admin','streaming')) $$('a[href="/portal/streaming"]',main).forEach(a=>a.remove());
  if(!privileged('org_admin','streaming','event_manager')) $('#configure-stream')?.remove();
  bindForm('session-create',async v=>{v.starts_at=new Date(v.starts_at).toISOString();v.ends_at=new Date(v.ends_at).toISOString();await post(`/events/${id}/sessions`,v);await manageEventPage(id);});
  bindForm('type-create',async v=>{for(const n of ['price_cents','rows','seats_per_row','quantity'])v[n]=Number(v[n]);v.accessible=v.accessible==='true';await post(`/events/${id}/ticket-types`,v);await manageEventPage(id);});
  $('#publish')?.addEventListener('click',async()=>{try{await post(`/events/${id}/publish`);await manageEventPage(id);}catch(e){$('#event-error').innerHTML=errorHTML(e);}});
  $('#configure-stream')?.addEventListener('click',async()=>{try{await post(`/events/${id}/stream`);await manageEventPage(id);}catch(e){$('#event-error').innerHTML=errorHTML(e);}});
}
async function venuesPage() {
  const [orgs,rows]=await Promise.all([orgOptions(),api('/venues')]);
  main.innerHTML=head('Venues','Create locations, then configure event-specific seating sections.') + form('venue-create','Add a venue',select('organization_id','Organizer',orgs)+field('name','Venue name','text','','required')+field('address','Address'),'Create venue') + table(['Venue','Address'],rows.items.map(v=>[esc(v.name),esc(v.address)]));
  bindForm('venue-create',async v=>{await post('/venues',v);await venuesPage();});
}
async function usersPage() {
  const [orgs,rows]=await Promise.all([orgOptions(),api('/users?limit=100')]);
  main.innerHTML=head('Team & roles','Access is scoped to the organizer assigned to each staff account.')+form('user-create','Add a team member',select('organization_id','Organizer',orgs)+field('name','Full name','text','','required')+field('email','Email','email','','required')+field('password','Temporary password','password','','required minlength="12" autocomplete="new-password"')+select('role','Role',options(['org_admin','event_manager','box_office','entrance','finance','streaming','customer'])),'Create account')+table(['Name','Email','Role'],rows.items.map(u=>[esc(u.name),esc(u.email),esc(u.role.replace('_',' '))]));
  bindForm('user-create',async v=>{await post('/users',v);await usersPage();});
}
async function organizationsPage() {
  const rows=await api('/organizations');
  main.innerHTML=head('Organizers','Independent organizations with isolated staff, inventory and finances.')+form('org-create','Add an organizer',field('name','Organization name','text','','required')+field('fee_bps','Platform fee in basis points','number',500,'min="0" max="10000" required'),'Create organizer')+table(['Organization','Platform fee'],rows.items.map(o=>[esc(o.name),(o.fee_bps/100)+'%']));
  bindForm('org-create',async v=>{v.fee_bps=Number(v.fee_bps);await post('/organizations',v);await organizationsPage();});
}
async function operationsPage(resource,offset=0) {
  const rows=await api(`/manage/${resource}?limit=30&offset=${offset}`);
  main.innerHTML=head(resource==='orders'?'Orders & payments':'Reservation monitor','Latest persisted states. Expiry worker restores abandoned inventory.') + (resource==='orders'?table(['Order','Event','State','Total','Fee','Action'],rows.items.map(o=>[short(o.id),esc(eventMap.get(o.event_id)?.title),status(o.status),money(o.total_cents),money(o.fee_cents),o.status==='paid'&&privileged('org_admin','finance')?`<button class="btn btn-sm btn-outline-primary" data-refund="${o.id}">Simulate full refund</button>`:'—'])):table(['Reservation','Event','State','Total','Deadline'],rows.items.map(r=>[short(r.id),esc(eventMap.get(r.event_id)?.title),status(r.status),money(r.total_cents),date(r.expires_at)]))) + `<div class="actions"><button id="prev" class="btn btn-outline-primary" ${offset===0?'disabled':''}>Previous</button><span>${offset+1}–${Math.min(offset+30,rows.total)} of ${rows.total}</span><button id="next" class="btn btn-outline-primary" ${offset+30>=rows.total?'disabled':''}>Next</button></div>`;
  $('#prev').onclick=()=>operationsPage(resource,Math.max(0,offset-30));$('#next').onclick=()=>operationsPage(resource,offset+30);
  $$('[data-refund]').forEach(b=>b.onclick=async()=>{if(!confirm('Simulate a full refund and cancel these unused tickets?'))return;try{await post(`/orders/${b.dataset.refund}/refund`,{},true);await operationsPage(resource,offset);}catch(e){notice(e.message);}});
}
async function accessPage() {
  main.innerHTML=head('Entrance control','Online scans are authoritative. Offline decisions remain provisional until synchronized.') + `<div class="split"><section class="panel"><form id="scan-form"><div class="form-grid">${select('event_id','Event',events.map(e=>option(e.id,e.title)).join(''))}${field('checkpoint','Checkpoint','text','Main entrance','required')}${field('qr_token','Ticket QR content','text','','required autocomplete="off"')}</div><div class="actions"><button class="btn btn-primary">Validate & check in</button><button type="button" class="btn btn-outline-primary" id="offline-enable">Prepare offline gate</button></div><div class="form-error"></div></form><div id="scan-result" aria-live="polite"></div></section><section class="panel"><h2>Offline queue</h2><p id="queue-count"></p><p class="muted">Prepare this device while online. A snapshot cannot detect another disconnected gate using the same ticket. The first accepted scan received by the server wins.</p><button class="btn btn-outline-primary" id="sync">Synchronize queued scans</button><p id="sync-result" aria-live="polite"></p></section></div>`;
  const storageKey='gate-queue:'+actor.id;
  const queue=()=>JSON.parse(localStorage.getItem(storageKey)||'[]');
  const update=()=>$('#queue-count').textContent=`${queue().length} scan(s) awaiting synchronization.`;update();
  $('#offline-enable').onclick=async()=>{
    try{
      const id=$('#event_id').value;const manifest=await api(`/events/${id}/access-manifest`);
      localStorage.setItem('gate-manifest:'+actor.id+':'+id,JSON.stringify(manifest));
      localStorage.setItem('gate-events:'+actor.id,JSON.stringify(events));
      localStorage.setItem('stagepass-offline-actor',JSON.stringify(actor));
      if('serviceWorker' in navigator) { await navigator.serviceWorker.register('/sw.js'); await navigator.serviceWorker.ready; }
      notice('Offline gate prepared. Keep this browser profile on this device.');
    }catch(e){notice(e.message);}
  };
  bindForm('scan-form',async v=>{
    const scan={scan_id:key(),qr_token:v.qr_token,checkpoint:v.checkpoint,scanned_at:new Date().toISOString()};let result;
    try { result=await api(`/events/${v.event_id}/check-in`,{method:'POST',body:{qr_token:scan.qr_token,checkpoint:scan.checkpoint},headers:{'Idempotency-Key':scan.scan_id}}); }
    catch(e){
      if(e.status) throw e;
      const snapshot=JSON.parse(localStorage.getItem('gate-manifest:'+actor.id+':'+v.event_id)||'null');
      if(!snapshot) throw new Error('Prepare an offline snapshot while connected before scanning offline.');
      const hash=[...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(scan.qr_token)))].map(b=>b.toString(16).padStart(2,'0')).join('');
      const ticket=snapshot.tickets.find(t=>t.token_hash===hash);
      const queued=queue();const duplicate=queued.some(s=>s.event_id===v.event_id&&s.qr_token===scan.qr_token);
      result={outcome:ticket?.status==='valid'&&!duplicate?'provisional':duplicate?'duplicate':'invalid'};
      if(result.outcome==='provisional'){queued.push({...scan,event_id:v.event_id});localStorage.setItem(storageKey,JSON.stringify(queued));update();}
    }
    $('#scan-result').innerHTML=`<div class="check-result ${!['accepted','provisional'].includes(result.outcome)?'rejected':''}">${esc(result.outcome)}${result.outcome==='provisional'?'<p class="fs-6">Offline decision. Server confirmation pending.</p>':''}</div>`;
    $('#qr_token').value='';$('#qr_token').focus();
  });
  $('#sync').onclick=async()=>{
    const queued=queue();let processed=0;const outcomes=[];
    try{
      for(const eventId of new Set(queued.map(s=>s.event_id))){
        const group=queued.filter(s=>s.event_id===eventId);
        // Send individually to preserve local scan order and allow partial progress.
        for(const item of group){
          const {event_id,...scan}=item;
          const result=await post(`/events/${eventId}/offline-sync`,{scans:[scan]});
          outcomes.push(result.items[0].outcome);processed++;
          localStorage.setItem(storageKey,JSON.stringify(queue().filter(s=>s.scan_id!==scan.scan_id)));update();
        }
      }
      $('#sync-result').textContent=`Synchronized ${processed}: ${outcomes.join(', ')||'queue empty'}.`;
    }catch(e){notice(`Synchronized ${processed}. ${e.message}`);}
  };
}
async function streamingPage() {
  const virtual=events.filter(e=>['virtual','hybrid'].includes(e.kind));
  main.innerHTML=head('Streaming operations','Local WebM playlist delivery with ticket-based access.')+`<section class="panel"><div class="form-grid">${select('stream-event','Event',virtual.map(e=>option(e.id,e.title)).join(''))}</div><div class="actions"><button class="btn btn-primary" id="configure">Configure stream</button>${['ready','live','ended'].map(s=>`<button class="btn btn-outline-primary" data-state="${s}">Set ${s}</button>`).join('')}</div><div id="stream-status" aria-live="polite"></div></section>`+form('segment-create','Catalog a local media segment',field('filename','Filename inside media directory','text','welcome.webm','required pattern="[a-zA-Z0-9_-]+\\.webm"')+field('sequence','Sequence','number',0,'required min="0"')+field('duration_ms','Duration in milliseconds','number',4000,'required min="1"'),'Catalog segment');
  const eventId=()=>$('#stream-event').value;
  const show=async()=>{try{const e=await api('/manage/events/'+eventId());$('#stream-status').textContent=e.stream?'Current state: '+e.stream.state:'No stream configured.';}catch(e){notice(e.message);}};
  $('#stream-event').onchange=show;if(virtual.length)await show();
  $('#configure').onclick=async()=>{try{await post(`/events/${eventId()}/stream`);await show();}catch(e){notice(e.message);}};
  $$('[data-state]').forEach(b=>b.onclick=async()=>{try{await api(`/events/${eventId()}/stream/state`,{method:'PUT',body:{state:b.dataset.state}});await show();}catch(e){notice(e.message);}});
  bindForm('segment-create',async v=>{v.sequence=Number(v.sequence);v.duration_ms=Number(v.duration_ms);await post(`/events/${eventId()}/stream/segments`,v);notice('Media segment cataloged.');});
}
async function watchPage(eventId) {
  const playback=await post(`/events/${eventId}/playback`);
  const manifest=await api(`/playback/${playback.id}/manifest`,{headers:{'X-Playback-Token':playback.token}});
  main.innerHTML=head('Your virtual event','Authorized local playback. Each WebM segment is independently playable.')+`<section class="panel"><video id="player" controls playsinline preload="metadata"></video><p id="play-status" aria-live="polite">Ready to play</p><button class="btn btn-outline-primary" id="restart">Restart playlist</button></section>`;
  let index=0;const player=$('#player');
  function playSegment(){const segment=manifest.segments[index];if(!segment){$('#play-status').textContent='Playback complete';return;}player.src='/api/v1'+segment.url.replace('/api/v1','')+'?token='+encodeURIComponent(playback.token);$('#play-status').textContent=`Segment ${index+1} of ${manifest.segments.length}`;}
  playSegment();player.onended=()=>{index++;if(index<manifest.segments.length){playSegment();player.play().catch(()=>{});}else $('#play-status').textContent='Playback complete';};
  player.onerror=()=>$('#play-status').textContent='Playback is unavailable or this browser does not support WebM. Reload to request a new playback session.';
  $('#restart').onclick=()=>{index=0;playSegment();player.play().catch(()=>{});};
  // Tokens are scoped to this playback and are never placed in local storage.
  const heartbeat=setInterval(()=>api(`/playback/${playback.id}/heartbeat`,{method:'POST',body:{},headers:{'X-Playback-Token':playback.token}}).catch(e=>{clearInterval(heartbeat);$('#play-status').textContent=e.message;}),30000);
  window.addEventListener('pagehide',()=>clearInterval(heartbeat),{once:true});
}
async function auditPage(offset=0) {
  const rows=await api('/audit?limit=30&offset='+offset);
  main.innerHTML=head('Audit history','Persistent records of operator actions and financial transitions.')+table(['Time','Action','Actor','Subject','Detail'],rows.items.map(a=>[date(a.created_at),esc(a.action),short(a.actor_id),short(a.subject_id),esc(JSON.stringify(a.detail))]))+`<div class="actions"><button id="prev" class="btn btn-outline-primary" ${offset===0?'disabled':''}>Previous</button><span>${rows.total} records</span><button id="next" class="btn btn-outline-primary" ${offset+30>=rows.total?'disabled':''}>Next</button></div>`;
  $('#prev').onclick=()=>auditPage(Math.max(0,offset-30));$('#next').onclick=()=>auditPage(offset+30);
}
async function boot() {
  try { actor=await api('/auth/me'); sessionStorage.setItem('stagepass-actor',JSON.stringify(actor)); }
  catch(e){ if(!navigator.onLine && path==='/portal/access') actor=JSON.parse(localStorage.getItem('stagepass-offline-actor')||'null'); }
  shell();
  try {
    if(path==='/login')return await loginPage();
    if((path.startsWith('/portal')||path.startsWith('/account'))&&!actor){location.replace('/login?next='+encodeURIComponent(path));return;}
    if(path==='/')return await explore();
    if(path.startsWith('/events/'))return await eventPage(path.split('/')[2]);
    if(path==='/account/tickets')return await ticketsPage();
    if(path==='/account/reservations')return await reservationsPage();
    if(path.startsWith('/account/orders/'))return await orderPage(path.split('/')[3]);
    if(path.startsWith('/account/watch/'))return await watchPage(path.split('/')[3]);
    if(path.startsWith('/portal')){
      if(actor.role==='customer')throw new Error('Organizer access is required. Use My tickets to view your purchases.');
      try{await loadEvents();}catch(e){if(path==='/portal/access'&&!navigator.onLine){events=JSON.parse(localStorage.getItem('gate-events:'+actor.id)||'[]');}else throw e;}
      if(path==='/portal')return await overview();
      if(path==='/portal/events')return await adminEvents();
      if(path.startsWith('/portal/events/'))return await manageEventPage(path.split('/')[3]);
      if(path==='/portal/venues')return await venuesPage();
      if(path==='/portal/users')return await usersPage();
      if(path==='/portal/organizations')return await organizationsPage();
      if(path==='/portal/orders')return await operationsPage('orders');
      if(path==='/portal/reservations')return await operationsPage('reservations');
      if(path==='/portal/access')return await accessPage();
      if(path==='/portal/streaming')return await streamingPage();
      if(path==='/portal/audit')return await auditPage();
    }
    main.innerHTML=head('Page not found')+'<a href="/">Explore events</a>';
  }catch(e){main.innerHTML=head('Unable to load this page')+errorHTML(e)+'<a href="/">Return to events</a>';}
}
boot();

