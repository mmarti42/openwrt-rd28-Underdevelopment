'use strict';
'require view';
'require rpc';
'require ui';
'require poll';

const api = (method, params) => rpc.declare({object: 'rd28.vpn', method, params, reject: true});
const status = api('status', []), sites = api('sites', []);
const change = api('change', ['revision', 'op', 'value', 'route', 'id']);

return view.extend({
	load() { return Promise.all([status(), sites()]); },
	render([state, geo]) {
		const root = E('div', {class:'rd28'});
		const readonly = !L.hasViewPermission();
		let busy = false, page = 0, filter = '', mode = 'all';
		const base = state.defaults.concat(
			geo.domain_suffix.map(domain => ({domain, route:'direct'})),
			geo.domain.map(domain => ({domain, route:'direct', exact:true})));
		const notify = msg => ui.addNotification(null, E('p', {}, [String(msg)]), 'error');
		const btn = (label, action, style='') => E('button', {type:'button',
			class:'btn ' + style, disabled:readonly || null,
			click: ev => { ev.preventDefault(); if (!busy && !readonly) action(); }}, [label]);
		async function apply(op, value='', route='', id=0) {
			if (busy || readonly) return;
			busy = true;
			root.setAttribute('aria-busy','true');
			try {
				const next = await change(state.revision, op, value, route, id);
				if (next.error || !next.servers) throw Error(next.error || 'Invalid response');
				state = next;
				page = 0;
				draw();
			} catch(e) { notify(e.message || e); }
			finally { busy=false; root.removeAttribute('aria-busy'); }
		}
		function draw() {
			const badge = E('span', {class:'rd-status'});
			function showStatus(s) {
				badge.textContent = s.running ? 'Routing service running' : 'Routing service stopped or starting';
				badge.style.color = s.running ? '#138365' : '#bb6500';
			}
			showStatus(state);
			const toggle = btn(state.enabled?'Turn VPN off':'Turn VPN on', () => {
				if (state.enabled && !confirm('Turn VPN off? All clients will use the direct connection.')) return;
				apply(state.enabled?'off':'on');
			}, state.enabled?'cbi-button-negative':'cbi-button-positive');
			if (!state.selected) toggle.disabled=true;
			const link = E('input', {type:'password',autocomplete:'off',spellcheck:'false',placeholder:'vless://…', 'aria-label':'VLESS link'});
			const add = btn('Add server', () => {
				const uri=link.value.trim();
				link.value='';
				if (!uri.startsWith('vless://')) return notify('Paste a VLESS link.');
				apply('add',uri);
			},'cbi-button-add');
			const cards = state.servers.map(v => E('div',{class:'rd-line'},[
				E('span',{class:'rd-grow'},[E('strong',{},[v.label]), E('small',{},[v.host+':'+v.port])]),
				state.selected===v.id ? E('strong',{},['Selected']) : btn('Select',()=>apply('select','','',v.id)),
				btn('Delete',()=>{ if(confirm('Delete this server?')) apply('delete','','',v.id); },'cbi-button-negative')
			]));
			const domain = E('input', {type:'text',placeholder:'example.org',autocomplete:'off','aria-label':'Domain'});
			const route = E('select', {'aria-label':'Route'}, [
				E('option',{value:'direct'},['Direct']), E('option',{value:'vpn'},['VPN'])]);
			const save = btn('Add rule', () => {
				const raw = domain.value.trim().replace(/^\*?\./,'').replace(/\.$/,'');
				if (!raw || /[\/\\:%@?#\s]/.test(raw)) return notify('Enter a domain only.');
				let ascii;
				try { ascii=new URL('https://'+raw).hostname; }
				catch { return notify('Invalid domain.'); }
				filter=''; mode='all'; apply('rule',ascii,route.value);
			},'cbi-button-add');
			const reset = btn('Reset domains', () => {
				if (confirm('Restore the original subscription rules? Servers will be kept.')) {
					filter='';mode='all';apply('reset');
				}
			});
			const search=E('input',{type:'search',placeholder:'Search domains','aria-label':'Search domains'});
			search.value=filter;
			const selector=E('select',{'aria-label':'Filter rules'},[
				E('option',{value:'all'},['All rules']),E('option',{value:'custom'},['My changes']),
				E('option',{value:'direct'},['Direct']),E('option',{value:'vpn'},['VPN'])
			]);
			selector.value=mode;
			const list=E('div'), pager=E('div',{class:'rd-line'});
			const changed=new Set(state.changes.map(v=>v.domain));
			const rows=state.changes.map(v=>({...v,custom:true})).concat(base.filter(v=>!changed.has(v.domain)));
			function update() {
				const visible=rows.filter(v=>(mode==='all'||mode===v.route||(mode==='custom'&&v.custom)) && v.domain.includes(filter));
				const start=page*15;
				list.replaceChildren(...visible.slice(start,start+15).map(v=>E('div',{class:'rd-line'},[
					E('span',{class:'rd-grow'},[v.domain,E('small',{},[(v.custom?'Custom':'Subscription')+(v.exact?' · Exact':' · Includes subdomains')])]),
					E('strong',{},[v.route==='vpn'?'VPN':'Direct']),
					v.custom ? btn('Remove',()=>apply('remove',v.domain)) :
						btn(v.route==='direct'?'Exclude':'Use direct',()=>v.route==='direct'?
							apply('exclude',v.domain,'vpn',v.exact?1:0):apply('rule',v.domain,'direct'))
				])));
				const prev=E('button',{class:'btn',type:'button',click:()=>{page--;update();}},['Previous']);
				const next=E('button',{class:'btn',type:'button',click:()=>{page++;update();}},['Next']);
				prev.disabled=page<=0; next.disabled=start+15>=visible.length;
				pager.replaceChildren(E('span',{class:'rd-grow'},[visible.length?
					(start+1)+'–'+Math.min(start+15,visible.length)+' of '+visible.length:'No matching domains']),prev,next);
			}
			search.oninput=()=>{filter=search.value.trim().toLowerCase();page=0;update();};
			selector.onchange=()=>{mode=selector.value;page=0;update();};
			update();
			root.replaceChildren(
				E('style',{},['.rd28{max-width:880px}.rd28[aria-busy=true]{opacity:.65;pointer-events:none}.rd28 .rd-line{display:flex;gap:.65rem;align-items:center;flex-wrap:wrap;padding:.62rem 0;border-bottom:1px solid #8797a52f}.rd28 section{margin:1rem 0;padding:1rem;border:1px solid #8797a54a;border-radius:8px}.rd28 input,.rd28 .rd-grow{flex:1 1 12rem;min-width:0;overflow-wrap:anywhere}.rd28 small{display:block;opacity:.8}.rd28 .rd-status{font-weight:bold}.rd28 h3{margin:0 0 .6rem}']),
				E('h2',{},['VPN & Routing']),
				E('section',{},[E('div',{class:'rd-line'},[E('h3',{class:'rd-grow'},[state.enabled?'VPN on':'VPN off']),toggle]),
					badge, E('p',{},[state.enabled?'Unmatched traffic uses VLESS. Direct exceptions stay local. Server reachability is not monitored.':'All internet traffic uses the direct route. Select a server and turn VPN on to apply rules.'])]),
				E('section',{},[E('h3',{},['Servers']),...cards,E('div',{class:'rd-line'},[link,add]),
					E('small',{},['VLESS · TCP with REALITY or TLS, or WebSocket with TLS. Links are stored on this router.'])]),
				E('section',{},[E('h3',{},['Domain rules']),E('p',{},['Newest changes win. Exclude sends a default domain through VPN. Remove restores inherited routing. '+state.networks+' Russian IPv4 networks use Direct after domain rules.']),
					E('div',{class:'rd-line'},[domain,route,save]), E('div',{class:'rd-line'},[search,selector,reset]),list,pager])
			);
		}
		draw();
		poll.add(async () => {
			if (busy || !root.isConnected) return;
			const next=await status();
			if (!busy && state.revision===next.revision && state.running!==next.running) {
				state.running=next.running;
				const badge=root.querySelector('.rd-status');
				badge.textContent=next.running?'Routing service running':'Routing service stopped or starting';
				badge.style.color=next.running?'#138365':'#bb6500';
			}
		},5);
		return root;
	},
	handleSaveApply:null, handleSave:null, handleReset:null
});
