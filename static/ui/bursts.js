/* A short burst of vector dots from the button you pressed when a computer is approved, a checkpoint is saved or a handoff
   is sent. One small SVG at that spot that ignores the pointer and removes itself; nothing at all with Motion off. */
(() => {
const {$, animate, svg} = window.AIHubUI;
const TONES = {approve: ['tone-accent', 'tone-success', 'tone-accent'], save: ['tone-accent', 'tone-warn', 'tone-info'], handoff: ['tone-info', 'tone-accent', 'tone-success']};

function burst(from, kind) {
  if (!animate() || !from || !from.getBoundingClientRect) return;
  const r = from.getBoundingClientRect();
  if (!r.width) return;
  const size = 180, pic = svg('svg', {class: 'ui-burst', width: size, height: size, viewBox: `${-size / 2} ${-size / 2} ${size} ${size}`, 'aria-hidden': 'true'});
  pic.style.left = `${r.left + r.width / 2 - size / 2}px`;
  pic.style.top = `${r.top + r.height / 2 - size / 2}px`;
  const tones = TONES[kind] || TONES.save, count = 16;
  for (let i = 0; i < count; i++) {
    const c = svg('circle', {r: (1.8 + Math.random() * 2.4).toFixed(1), class: tones[i % tones.length]});
    pic.append(c);
    const a = (i / count) * Math.PI * 2 + Math.random() * 0.4, d = 34 + Math.random() * 44;
    const lift = kind === 'handoff' ? -18 : 14;
    c.animate([{transform: 'translate(0px,0px) scale(1)', opacity: 1},
      {transform: `translate(${(Math.cos(a) * d).toFixed(1)}px,${(Math.sin(a) * d + lift).toFixed(1)}px) scale(.3)`, opacity: 0}],
      {duration: 700 + Math.random() * 400, easing: 'cubic-bezier(.2,.7,.3,1)', fill: 'forwards'});
  }
  document.body.append(pic);
  setTimeout(() => pic.remove(), 1300);
}

function startBursts() {
  window.AIHubUI.onApi((op, args, r) => {
    if (op === 'device_code_approve') burst(document.querySelector('#signin-check button.primary') || document.querySelector('#signin-form button'), 'approve');
    if (op === 'checkpoint' && r && r.revision && args && !args.hashes) burst(document.querySelector('#checkpoint-form button.primary') || document.querySelector('#checkpoint-form button'), 'save');
    if (op === 'handoff_send') burst($('handoff-send'), 'handoff');
  });
}
window.AIHubUI.burst = burst;
window.AIHubUI.startBursts = startBursts;
})();
