/* AI-agent analytics: loads AFTER penny.js in index.html.
   Adds a section of extra charts under the existing ones. It reuses the globals of the
   main script (S, $, get, css, usd, ACT, PAL, DEMO) and hooks render() and charts(), so it
   refreshes with the dashboard and follows the light/dark theme. */
(() => {
  const E = { log: [], truth: [], th: { idle_cpu_percent: 5, low_cpu_percent: 20, high_cpu_percent: 80 } };
  const AC = { ...ACT, retain: '#177a42', insufficient_data: '#64748b' };
  const CH = {};
  const TITLE = {
    decommission: 'decommission', downsize: 'downsize', schedule: 'schedule', upsize: 'upsize',
    retain: 'retain', insufficient_data: 'insufficient data',
  };

  /* ---------- page section ---------- */
  const panel = (id, title, note) =>
    `<div class="panel cb"><h2>${title}</h2><p class="note">${note}</p>
       <div class="cv"><canvas id="${id}" role="img" aria-label="${title}"></canvas></div>
       <p class="empty" id="${id}-e" hidden></p></div>`;
  const host = document.createElement('section');
  host.setAttribute('aria-labelledby', 'aiH');
  host.innerHTML = `
    <div class="panel head" style="margin-bottom:20px">
      <h2 id="aiH">AI agent analytics</h2>
      <span class="note" id="aiNote">Behaviour of the advisor and chat agent, taken from data/agent_log.jsonl and proposals.json.</span>
    </div>
    <div id="aiKpi" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:20px;margin-bottom:20px"></div>
    <div class="charts">
      ${panel('aiTools', 'Agent tool calls', 'Calls per tool. "Blocked" means a guardrail refused it or the tool returned an error.')}
      ${panel('aiTime', 'Agent activity over time', 'Logged events per day, grouped by kind.')}
      ${panel('aiFunnel', 'From detection to execution', 'How many instances reach each stage of the pipeline (human approval sits between propose and execute).')}
      ${panel('aiDecision', 'Proposal status', 'Where every agent proposal currently stands.')}
      ${panel('aiAcc', 'Rule-engine accuracy', 'Expected action (tests/ground_truth.csv) against the action the rule engine chose.')}
      ${panel('aiCpu', 'CPU against rule thresholds', 'Mean and 95th percentile CPU per instance with the idle, low and high thresholds.')}
      ${panel('aiSave', 'Saving per instance', 'Monthly compute cost split into what stays and what the recommendation saves (USD).')}
      ${panel('aiProj', '12-month cost projection', 'Cumulative compute cost with and without applying every recommendation (USD).')}
    </div>`;
  document.querySelector('footer').before(host);

  /* ---------- helpers ---------- */
  function defaults() {
    Chart.defaults.color = css('--muted'); Chart.defaults.borderColor = css('--line'); Chart.defaults.font.family = css('--sans');
  }
  const base = () => ({ responsive: true, maintainAspectRatio: false, plugins: { legend: { position: 'bottom', labels: { usePointStyle: true, boxWidth: 8 } } } });
  function mk(id, hasData, msg, cfg) {
    CH[id]?.destroy(); CH[id] = null;
    $(id).parentElement.hidden = !hasData; $(id + '-e').hidden = hasData; $(id + '-e').textContent = msg;
    if (hasData) CH[id] = new Chart($(id), cfg);
  }
  const count = (arr, f) => arr.filter(f).length;
  const pct = (a, b) => (b ? Math.round(100 * a / b) + '%' : '–');
  const kpi = (l, v, s) => `<div class="panel kpi" style="margin:0"><div class="lbl">${l}</div><div class="val num">${v}</div><div class="sub">${s}</div></div>`;
  const NOAGENT = 'No data yet. Run python -m agent.advisor or ask the agent a question.';

  /* ---------- drawing ---------- */
  function draw() {
    defaults();
    const calls = E.log.filter((e) => e.type === 'tool_call');
    const P = Object.entries(S.props).map(([name, p]) => ({ name, ...p }));
    const st = (s) => count(P, (p) => p.status === s);
    const needs = S.recs.filter((r) => !['retain', 'insufficient_data'].includes(r.action));
    const decided = st('approved') + st('rejected') + st('executed');
    const truth = E.truth, right = count(truth, (t) => t.expected === t.actual);
    const blocked = count(calls, (e) => e.blocked);

    $('aiKpi').innerHTML =
      kpi('Rule-engine accuracy', pct(right, truth.length), truth.length ? `${right} of ${truth.length} ground-truth instances` : 'no ground truth loaded') +
      kpi('Agent tool calls', calls.length, `${count(calls, (e) => e.source === 'chat')} from chat, ${count(calls, (e) => e.source !== 'chat')} from advisor`) +
      kpi('Guardrail blocks', blocked, `${pct(blocked, calls.length)} of tool calls refused`) +
      kpi('Human approval rate', pct(st('approved') + st('executed'), decided), `${decided} proposals decided, ${st('pending')} pending`);

    /* 1. tool calls, stacked ok / blocked */
    const tools = [...new Set(calls.map((e) => e.tool))].sort();
    mk('aiTools', tools.length, NOAGENT, { type: 'bar', data: { labels: tools, datasets: [
      { label: 'Succeeded', data: tools.map((t) => count(calls, (e) => e.tool === t && !e.blocked)), backgroundColor: css('--accent') },
      { label: 'Blocked', data: tools.map((t) => count(calls, (e) => e.tool === t && e.blocked)), backgroundColor: css('--danger') }] },
      options: { ...base(), indexAxis: 'y', scales: { x: { stacked: true, beginAtZero: true, ticks: { precision: 0 }, title: { display: true, text: 'calls' } }, y: { stacked: true, grid: { display: false } } } } });

    /* 2. activity per day */
    const KIND = { tool_call: 'Tool calls', chat_user: 'Chat messages', human_decision: 'Human decisions', executed: 'Executions', instance_action: 'Executions', final_report: 'Advisor reports' };
    const days = [...new Set(E.log.filter((e) => e.time).map((e) => e.time.slice(0, 10)))].sort();
    const kinds = [...new Set(E.log.map((e) => KIND[e.type]).filter(Boolean))];
    mk('aiTime', days.length, NOAGENT, { type: 'bar', data: { labels: days.map((d) => d.slice(5)), datasets: kinds.map((k, i) => ({
      label: k, backgroundColor: PAL[i % PAL.length], data: days.map((d) => count(E.log, (e) => e.time && e.time.slice(0, 10) === d && KIND[e.type] === k)) })) },
      options: { ...base(), scales: { x: { stacked: true, grid: { display: false } }, y: { stacked: true, beginAtZero: true, ticks: { precision: 0 }, title: { display: true, text: 'events' } } } } });

    /* 3. pipeline funnel */
    const stages = [['Instances monitored', S.recs.length], ['Need action', needs.length], ['Proposed by agent', P.length],
      ['Decided by human', decided], ['Approved', st('approved') + st('executed')], ['Executed', st('executed')]];
    mk('aiFunnel', S.recs.length, 'No instances yet.', { type: 'bar', data: { labels: stages.map((s) => s[0]), datasets: [{
      label: 'Instances', data: stages.map((s) => s[1]), backgroundColor: stages.map((_, i) => PAL[0] + ['55', '77', '99', 'bb', 'dd', 'ff'][i]) }] },
      options: { ...base(), indexAxis: 'y', plugins: { legend: { display: false } }, scales: { x: { beginAtZero: true, ticks: { precision: 0 } }, y: { grid: { display: false } } } } });

    /* 4. proposal status */
    const sts = [['pending', '#d68600'], ['approved', '#2257b8'], ['executed', '#177a42'], ['rejected', '#64748b']];
    mk('aiDecision', P.length, 'No proposals yet. The agent records them with propose_action.', { type: 'doughnut', data: { labels: sts.map((s) => s[0]),
      datasets: [{ data: sts.map((s) => st(s[0])), backgroundColor: sts.map((s) => s[1]), borderColor: css('--panel') }] },
      options: { ...base(), cutout: '62%' } });

    /* 5. accuracy vs ground truth, grouped by action */
    const acts = [...new Set(truth.flatMap((t) => [t.expected]))];
    mk('aiAcc', truth.length, 'No ground truth. Needs tests/ground_truth.csv and data/recommendations.csv.', { type: 'bar', data: { labels: acts.map((a) => TITLE[a] || a), datasets: [
      { label: 'Expected (ground truth)', data: acts.map((a) => count(truth, (t) => t.expected === a)), backgroundColor: css('--line') },
      { label: 'Correctly detected', data: acts.map((a) => count(truth, (t) => t.expected === a && t.actual === a)), backgroundColor: css('--accent') }] },
      options: { ...base(), scales: { x: { grid: { display: false } }, y: { beginAtZero: true, ticks: { precision: 0 }, title: { display: true, text: 'instances' } } } } });

    /* 6. CPU vs thresholds */
    const cpuRows = S.recs.filter((r) => r.mean_cpu !== '' && !isNaN(r.mean_cpu));
    const lab = cpuRows.map((r) => r.name), line = (v, l, c) => ({ type: 'line', label: l, data: lab.map(() => v), borderColor: c, borderDash: [6, 4], borderWidth: 1.5, pointRadius: 0, order: 0 });
    mk('aiCpu', cpuRows.length, 'No CPU statistics yet.', { type: 'bar', data: { labels: lab, datasets: [
      { label: 'Mean CPU %', data: cpuRows.map((r) => +r.mean_cpu), backgroundColor: cpuRows.map((r) => AC[r.action] || '#64748b'), order: 2 },
      { label: 'p95 CPU %', data: cpuRows.map((r) => +r.p95_cpu), backgroundColor: css('--line'), order: 3 },
      line(E.th.idle_cpu_percent, `idle < ${E.th.idle_cpu_percent}%`, '#c2271a'), line(E.th.low_cpu_percent, `low < ${E.th.low_cpu_percent}%`, '#d68600'), line(E.th.high_cpu_percent, `high > ${E.th.high_cpu_percent}%`, '#7a3bb5')] },
      options: { ...base(), scales: { x: { grid: { display: false } }, y: { beginAtZero: true, max: 100, title: { display: true, text: 'CPU %' } } } } });

    /* 7. saving per instance */
    const sv = S.savings.filter((r) => +r.baseline_usd_month > 0).sort((a, b) => +b.saving_usd_month - +a.saving_usd_month);
    mk('aiSave', sv.length, 'No savings estimate yet. Run python -m agent.savings.', { type: 'bar', data: { labels: sv.map((r) => r.name), datasets: [
      { label: 'Cost after optimisation', data: sv.map((r) => +r.baseline_usd_month - +r.saving_usd_month), backgroundColor: css('--line') },
      { label: 'Monthly saving', data: sv.map((r) => +r.saving_usd_month), backgroundColor: css('--save') }] },
      options: { ...base(), indexAxis: 'y', plugins: { ...base().plugins, tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${usd(c.parsed.x)}` } } },
        scales: { x: { stacked: true, beginAtZero: true, ticks: { callback: (v) => '$' + v } }, y: { stacked: true, grid: { display: false } } } } });

    /* 8. 12-month projection */
    const b = S.savings.reduce((t, r) => t + (+r.baseline_usd_month || 0), 0), s = S.savings.reduce((t, r) => t + (+r.saving_usd_month || 0), 0);
    const mo = Array.from({ length: 13 }, (_, i) => i);
    mk('aiProj', b > 0, 'No savings estimate yet.', { type: 'line', data: { labels: mo.map((m) => 'M' + m), datasets: [
      { label: 'Without optimisation', data: mo.map((m) => b * m), borderColor: '#c2271a', pointRadius: 0, borderWidth: 2 },
      { label: 'With optimisation', data: mo.map((m) => (b - s) * m), borderColor: css('--save'), backgroundColor: 'rgba(14,124,134,.15)', fill: '-1', pointRadius: 0, borderWidth: 2 }] },
      options: { ...base(), interaction: { mode: 'index', intersect: false }, plugins: { ...base().plugins, tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${usd(c.parsed.y)}` } } },
        scales: { x: { grid: { display: false } }, y: { beginAtZero: true, ticks: { callback: (v) => '$' + v } } } } });
  }

  /* ---------- data ---------- */
  function demoExtras() {
    const ev = [], d0 = Date.now() - 4 * 864e5, T = ['list_recommendations', 'get_instance_details', 'get_cost_summary', 'propose_action', 'request_decision'];
    const at = (d, h) => new Date(d0 + d * 864e5 + h * 36e5).toISOString();
    for (let d = 0; d < 5; d++) {
      T.forEach((t, i) => { for (let k = 0; k < (t === 'get_instance_details' ? 6 : 2); k++) ev.push({ time: at(d, 9 + i + k / 3), type: 'tool_call', source: d % 2 ? 'chat' : 'advisor', tool: t, blocked: t === 'propose_action' && d === 1 && k === 0 }); });
      ev.push({ time: at(d, 12), type: 'final_report' }, { time: at(d, 13), type: 'chat_user' });
    }
    ev.push({ time: at(3, 15), type: 'human_decision', decision: 'approved' }, { time: at(4, 10), type: 'human_decision', decision: 'approved' }, { time: at(4, 11), type: 'human_decision', decision: 'rejected' }, { time: at(4, 12), type: 'executed' });
    const truth = S.recs.filter((r) => r.action !== 'insufficient_data').map((r) => ({ name: r.name, expected: r.name === 'cache-dev' ? 'retain' : r.action, actual: r.action }));
    return { log: ev, truth, th: { idle_cpu_percent: 5, low_cpu_percent: 20, high_cpu_percent: 80 } };
  }
  async function refresh() {
    try {
      if (DEMO) Object.assign(E, demoExtras());
      else {
        const [log, truth, th] = await Promise.all(['agent-log', 'ground-truth', 'thresholds'].map((k) => get('/api/' + k)));
        Object.assign(E, { log, truth, th });
      }
      $('aiNote').textContent = 'Behaviour of the advisor and chat agent, taken from data/agent_log.jsonl and proposals.json.';
    } catch (e) {
      $('aiNote').textContent = `Could not load agent data: ${e.message}. Check that api/analytics.py is included in api/main.py.`;
    }
    draw();
  }

  /* ---------- hooks: refresh with the dashboard, redraw on theme change ---------- */
  const _render = render; render = function () { _render(); refresh(); };
  const _charts = charts; charts = function () { _charts(); if (S.at) draw(); };
  if (S.at) refresh();
})();
