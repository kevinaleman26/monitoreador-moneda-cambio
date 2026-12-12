"""JavaScript que se inyecta en la página de OANDA para mostrar qué hace el scraper:
un panel con los pasos y un recuadro sobre el elemento del que se leyó el valor."""

PANEL_JS = r"""
(args) => {
  const id = '__scraper_panel__';
  let panel = document.getElementById(id);
  if (!panel) {
    panel = document.createElement('div');
    panel.id = id;
    panel.style.cssText = [
      'position:fixed', 'right:16px', 'bottom:16px', 'z-index:2147483647', 'width:360px',
      'background:rgba(15,23,42,.94)', 'color:#e2e8f0', 'font:13px/1.45 ui-monospace,Menlo,monospace',
      'border:1px solid #38bdf8', 'border-radius:12px', 'padding:12px 14px',
      'box-shadow:0 10px 30px rgba(0,0,0,.45)', 'pointer-events:none'
    ].join(';');
    panel.innerHTML = '<div style="font-weight:700;color:#38bdf8;margin-bottom:6px">🛰️ Scraper · Monitoreador de moneda</div><ol id="__scraper_steps__" style="margin:0;padding-left:18px"></ol>';
    document.documentElement.appendChild(panel);
  }
  // Se vuelve a dibujar completo: al navegar, la página se reemplaza y el panel se pierde.
  const list = document.getElementById('__scraper_steps__');
  list.innerHTML = '';
  const steps = (args.steps || []).slice(-9);
  steps.forEach((t, i) => {
    const li = document.createElement('li');
    li.textContent = t;
    const last = i === steps.length - 1;
    li.style.opacity = last ? '1' : '.65';
    if (last) li.style.color = args.color || '#fde047';
    list.appendChild(li);
  });
}
"""

HIGHLIGHT_JS = r"""
(el, label) => {
  el.scrollIntoView({block: 'center', behavior: 'instant'});
  el.style.outline = '4px solid #f43f5e';
  el.style.outlineOffset = '4px';
  el.style.borderRadius = '6px';
  el.style.boxShadow = '0 0 0 9999px rgba(15,23,42,.35)';
  const r = el.getBoundingClientRect();
  const tag = document.createElement('div');
  tag.textContent = label;
  tag.style.cssText = [
    'position:fixed', 'z-index:2147483647', 'left:' + Math.max(8, r.left) + 'px',
    'top:' + Math.max(8, r.top - 40) + 'px', 'background:#f43f5e', 'color:#fff',
    'font:600 14px/1 system-ui,sans-serif', 'padding:8px 10px', 'border-radius:8px',
    'box-shadow:0 6px 18px rgba(0,0,0,.35)', 'pointer-events:none'
  ].join(';');
  document.documentElement.appendChild(tag);
}
"""
