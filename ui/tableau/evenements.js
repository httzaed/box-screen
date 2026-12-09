// ── Event Handlers ─────────────────────────────────────────────────────────────
// Cascade only : plus de sélection de modes. Visualisation forcée = seul réglage.
document.getElementById('force-viz-btn')?.addEventListener('click', () => {
  const next = !state.force_viz;
  post('/api/cascade/force-viz/' + (next ? 'on' : 'off'));
  state.force_viz = next;  // feedback immédiat, confirmé au prochain poll
  const fv = document.getElementById('force-viz-btn');
  if (fv) fv.setAttribute('aria-checked', String(next));
});

document.querySelectorAll('.color-swatch').forEach(swatch => {
  swatch.tabIndex = 0;
  swatch.setAttribute('role', 'button');
  swatch.setAttribute('aria-label', swatch.dataset.zone + ' : ' + (COLOR_LABELS[swatch.dataset.color] || 'Arc-en-ciel'));
  swatch.addEventListener('keydown', event => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      swatch.click();
    }
  });
});

// Zone selection handlers
document.querySelectorAll('.zone-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    ledZoneTarget = btn.dataset.zone;
    document.querySelectorAll('.zone-btn').forEach(b => {
      b.classList.toggle('active', b.dataset.zone === ledZoneTarget);
      b.setAttribute('aria-pressed', String(b.dataset.zone === ledZoneTarget));
    });
    updateLeds();
    log(`LED target → ${ledZoneTarget}`);
  });
});

document.querySelectorAll('.led-mode-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    const mode = btn.dataset.ledMode || btn.textContent.trim();

    if(ledZoneTarget==='keyboard') post('/api/led/keyboard_mode/'+mode);
    // Apply to selected zone(s)
    if (ledZoneTarget === 'case' || ledZoneTarget === 'both') {
      post(`/api/led/case_mode/${mode}`);
    }
    if (ledZoneTarget === 'fans' || ledZoneTarget === 'both') {
      post(`/api/led/fan_mode/${mode}`);
    }

    log(`mode ${mode} → ${ledZoneTarget}`);
  });
});

document.querySelectorAll('.color-swatch').forEach(swatch => {
  swatch.addEventListener('click', () => {
    const color = swatch.dataset.color;
    const zone = swatch.dataset.zone; // 'fans', 'fans2', or 'case'

    if (!state.led) state.led = {};

    if (['keyboard','keyboard2','case2'].includes(zone)) {
      post('/api/led/' + COLOR_FIELDS[zone] + '/' + encodeURIComponent(color));
      state.led[COLOR_FIELDS[zone]] = color;
      updateLeds();
      return;
    }
    if (color === 'rainbow') {
      // Rainbow mode - apply to specific zone
      if (zone === 'fans') {
        post('/api/led/fan_mode/rainbow');
        log('fans mode → rainbow');
      } else if (zone === 'fans2') {
        post('/api/led/fan_mode/rainbow');
        log('fans2 mode → rainbow');
      } else if (zone === 'case') {
        post('/api/led/case_mode/rainbow');
        log('case mode → rainbow');
      }
    } else {
      // Solid color - apply to specific zone (use backend name)
      if (zone === 'fans') {
        post(`/api/led/fans_color/${color}`);
        state.led.fan_color = color; // Store backend name
        log(`fans color → ${color}`);
      } else if (zone === 'fans2') {
        post(`/api/led/fans_color2/${color}`);
        state.led.fan_color2 = color; // Store backend name
        log(`fans2 color → ${color}`);
      } else if (zone === 'case') {
        post(`/api/led/case_color/${color}`);
        state.led.case_color = color; // Store backend name
        log(`case color → ${color}`);
      }
    }

    // Update UI immediately for feedback
    updateLeds();
    update3DCase();

    swatch.animate([
      { transform: 'scale(1.4)' },
      { transform: 'scale(1)' }
    ], { duration: 240 });
  });
});



document.querySelectorAll('.slider-row input').forEach(input => {
  // Track drag state
  input.addEventListener('pointerdown', (e) => {
    activeSliders.add(input.id);
  });

  input.addEventListener('pointerup', (e) => {
    activeSliders.delete(input.id);
  });

  input.addEventListener('pointercancel', (e) => {
    activeSliders.delete(input.id);
  });

  input.addEventListener('input', (e) => {
    const row = e.target.closest('.slider-row');
    const val = row.querySelector('.slider-val');
    if (val) val.textContent = e.target.id === 'lyrics-offset' ? fmtOffset(e.target.value) : e.target.value;
  });

  input.addEventListener('change', (e) => {
    const id = e.target.id;
    const val = e.target.value;
    log(`param ${id} = ${val}`);

    // UNIFIED mapping - PRIMARY sliders control backend params
    const paramMap = {
      'speed': 'case_speed',
      'bright': 'brightness',
      'decay': 'case_decay',
    };

    // Skip lyrics-offset (handled separately)
    if (id === 'lyrics-offset') {
      // Handle lyrics offset separately
      sendLyricsOffset(val);
      return;
    }

    const ledParam = id==='speed' ? (ledZoneTarget==='fans'?'fan_speed':ledZoneTarget==='keyboard'?'keyboard_speed':'case_speed') : (paramMap[id] || id);

    // Convertir les valeurs de slider vers les plages attendues par le backend
    let sendVal = val;
    if (ledParam === 'brightness') {
      sendVal = (val / 100).toFixed(2);  // 0-100 → 0.0-1.0
    } else if (ledParam === 'case_speed' || ledParam === 'fan_speed' || ledParam === 'keyboard_speed') {
      sendVal = (val / 10).toFixed(1);  // 0-100 → 0.0-10.0
    } else if (ledParam === 'case_decay') {
      sendVal = (val / 100).toFixed(2);  // 0-100 → 0.0-1.0
    }

    if (id === 'speed' && ledZoneTarget === 'both') post(`/api/led/fan_speed/${sendVal}`);
    fetch(`/api/led/${ledParam}/${sendVal}`, {method: 'POST'})
      .then(r => r.json())
      .then(d => {
        if (d.ok) {
          log(`LED param ${ledParam} = ${sendVal}`);
        } else {
          log(`LED error: ${d.error || 'unknown'}`);
        }
      })
      .catch(e => log('slider error: ' + e));
  });
});

