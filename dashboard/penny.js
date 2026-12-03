/* Penny: loads AFTER the main script in index.html. Overrides send() and addConfirm(). */
(() => {
  const SVG = `<svg viewBox="0 0 100 100" class="penny" role="img" aria-label="Penny"><line x1="50" y1="15" x2="50" y2="25" stroke="#e0951a" stroke-width="3"/><circle cx="50" cy="11" r="8" fill="#f5b84b"/><text x="50" y="15" font-size="11" font-weight="700" text-anchor="middle" fill="#7a4b00">$</text><path d="M26 80a18 18 0 0 1-2-35 24 24 0 0 1 46-6 20 20 0 0 1 10 41z" fill="#4fd1c5" stroke="#1a8f86" stroke-width="2"/><ellipse class="eye" cx="40" cy="60" rx="4.5" ry="6" fill="#0b2a33"/><ellipse class="eye" cx="62" cy="60" rx="4.5" ry="6" fill="#0b2a33"/><circle cx="41.5" cy="57.5" r="1.6" fill="#fff"/><circle cx="63.5" cy="57.5" r="1.6" fill="#fff"/><ellipse cx="32" cy="70" rx="5" ry="3" fill="#ff9db4" opacity=".8"/><ellipse cx="70" cy="70" rx="5" ry="3" fill="#ff9db4" opacity=".8"/><path d="M45 70q6 6 12 0" fill="none" stroke="#0b2a33" stroke-width="2.4" stroke-linecap="round"/></svg>`;
  $('fab').innerHTML = SVG + '<span>Ask Penny</span>';
  const h = document.querySelector('.chat-h'); h.insertAdjacentHTML('afterbegin', SVG);
  h.querySelector('h2').textContent = 'Penny'; h.querySelector('.note').textContent = 'your cost-saving agent';
  $('chatIn').placeholder = 'e.g. stop idle-1, rightsize 24x7, decommission all idle';
  $('sugg').insertAdjacentHTML('beforeend', '<button class="chip" type="button">Stop all idle instances</button><button class="chip" type="button">Schedule the 24x7 instance</button>');

  const VERBS = [['decommission', /decom|terminate|delete|remove/], ['rightsize', /right.?size|downsize|resize|shrink/], ['schedule', /resched|schedul|office.?hours/], ['stop', /\b(stop|shut ?down|pause)\b/], ['start', /\b(start|resume|boot)\b/]];
  const WORD = { decommission: 'Decommission (permanently terminate)', rightsize: 'Rightsize', schedule: 'Put on an office-hours schedule:', stop: 'Stop', start: 'Start' };
  const DONE = { decommission: 'decommissioned', rightsize: 'rightsized', schedule: 'scheduled', stop: 'stopped', start: 'started' };
  function targets(t) {
    const all = S.recs, last = (n, k) => n.split('-').slice(-k).join('-');
    if (/\ball\b|everything/.test(t)) return /idle/.test(t) ? all.filter((r) => /idle/.test(r.name) || r.action === 'decommission') : all.filter((r) => !['retain', 'insufficient_data'].includes(r.action));
    return all.filter((r) => { const n = r.name.toLowerCase(); return t.includes(n) || t.includes(last(n, 2)) || (all.filter((x) => x.name.endsWith(last(n, 1))).length === 1 && t.includes(last(n, 1))); });
  }
  const origSend = window.send;
  window.send = function (text) {
    const t = text.trim().toLowerCase(), v = (VERBS.find(([, re]) => re.test(t)) || [])[0];
    if (!v || /\b(what|which|why|how|summar)/.test(t) || /^(approve|reject)/.test(t)) return origSend(text);
    const tg = targets(t);
    if (!tg.length) return origSend(text);   /* let the LLM handle vague requests */
    addMsg('u', text); $('sugg').hidden = true;
    addMsg('a', `On it! ${tg.length > 1 ? 'Please confirm each one:' : 'Please confirm:'}`);
    tg.forEach((r) => addConfirm({ decision: v, action: v, name: r.name }));
  };
  window.addConfirm = function (c) {
    const direct = !['approve', 'reject'].includes(c.decision), danger = c.decision === 'decommission';
    const d = document.createElement('div'); d.className = 'confirm' + (danger ? ' danger' : '');
    const q = direct ? `${WORD[c.decision]} <b>${esc(c.name)}</b>?` : `<b>${c.decision === 'approve' ? 'Approve' : 'Reject'}</b> the ${esc(c.action)} proposal for <b>${esc(c.name)}</b>?`;
    d.innerHTML = `<p>${q}${danger ? '<br><span class="note">This cannot be undone.</span>' : ''}</p><div class="btns" style="justify-content:flex-start"><button class="btn ${danger ? 'dng' : 'pri'}" type="button">Confirm</button><button class="btn" type="button">Cancel</button></div>`;
    const [yes, no] = d.querySelectorAll('button');
    no.onclick = () => { d.remove(); addMsg('a', `No problem, ${c.name} is unchanged.`); };
    yes.onclick = async () => {
      yes.disabled = no.disabled = true;
      try {
        const url = direct ? `/api/instances/${encodeURIComponent(c.name)}/${c.decision}` : `/api/proposals/${encodeURIComponent(c.name)}/${c.decision}`;
        const r = await fetch(url, { method: 'POST' }), j = await r.json().catch(() => ({}));
        if (!r.ok) throw new Error(j.detail || r.statusText);
        d.remove();
        addMsg('a', direct ? (j.dry_run ? `🧪 Dry run: I would have ${DONE[c.decision]} ${c.name}. ${j.message || ''}` : `✅ ${c.name} ${DONE[c.decision]}. ${j.message || ''}`) : `${c.name}: ${c.decision === 'approve' ? 'approved' : 'rejected'}.`);
        load();
      } catch (err) { d.remove(); addMsg('a', 'Oops, that did not work: ' + err.message); }
    };
    $('chatLog').append(d); $('chatLog').scrollTop = $('chatLog').scrollHeight;
  };
})();
