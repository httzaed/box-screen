// \u2500\u2500 Keyboard Shortcuts \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
window.addEventListener('keydown', (e) => {
  // Ne pas intercepter la frappe dans les champs de saisie
  if (e.target.closest('input, select, textarea, button, a, summary, [contenteditable], dialog')) return;

  const k = e.key;

  if (k.toLowerCase() === 'f') document.getElementById('force-viz-btn')?.click();


  if (k === 'ArrowUp' || k === 'ArrowDown') {
    e.preventDefault();
    const bright = document.getElementById('bright');
    if (bright) {
      const val = parseInt(bright.value);
      bright.value = Math.max(0, Math.min(100, val + (k === 'ArrowUp' ? 5 : -5)));
      bright.dispatchEvent(new Event('input'));
      bright.dispatchEvent(new Event('change'));
    }
  }

});

