"use strict";
// The icon set: 24×24, drawn with lines only; colour and size come from the text around it (.i in app.css).
const ICONS={
  picture:'<rect x="3" y="5" width="18" height="14" rx="2.5"/><circle cx="8.5" cy="10" r="1.6"/><path d="M4 17.5l5-4 3.5 2.8L16.5 12l4.5 4.5"/>',
  motion:'<rect x="2.5" y="6" width="13" height="12" rx="2.5"/><path d="M15.5 10.5l6-3v9l-6-3"/>',
  music:'<path d="M9 17.5V5.5l11-2v12"/><circle cx="6.5" cy="17.5" r="2.5"/><circle cx="17.5" cy="15.5" r="2.5"/>',
  sound:'<path d="M3 10v4M7.5 6.5v11M12 3.5v17M16.5 7.5v9M21 10.5v3"/>',
  voice:'<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11.5a6.5 6.5 0 0013 0M12 18v3"/>',
  mix:'<path d="M5 4v7M5 15v5M12 4v2M12 10v10M19 4v10M19 18v2M3 13h4M10 8h4M17 16h4"/>',
  check:'<path d="M4.5 12.5l5 5 10-11"/>',
  plus:'<path d="M12 5v14M5 12h14"/>',
  x:'<path d="M6 6l12 12M18 6L6 18"/>',
  left:'<path d="M14.5 5.5L8 12l6.5 6.5"/>', right:'<path d="M9.5 5.5L16 12l-6.5 6.5"/>',
  copy:'<rect x="8.5" y="8.5" width="11.5" height="11.5" rx="2.5"/><path d="M15.5 5.5A2 2 0 0013.5 4H6a2 2 0 00-2 2v7.5a2 2 0 001.5 2"/>',
  trash:'<path d="M4 6.5h16M9 6.5V4.5h6v2M6.5 6.5l1 13h9l1-13M10 10.5v5M14 10.5v5"/>',
  upload:'<path d="M12 16V4.5M7 9l5-5 5 5M4.5 15.5V19h15v-3.5"/>', download:'<path d="M12 4v11.5M7 11l5 5 5-5M4.5 16v3.5h15V16"/>',
  redo:'<path d="M20 5v5h-5M19.6 9.5A8 8 0 1019.5 15"/>',
  spark:'<path d="M12 3.5l2 6.5 6.5 2-6.5 2-2 6.5-2-6.5-6.5-2 6.5-2z"/>',
  scenes:'<rect x="3" y="4" width="8" height="7" rx="1.5"/><rect x="13" y="4" width="8" height="7" rx="1.5"/><rect x="3" y="14" width="8" height="6" rx="1.5"/><rect x="13" y="14" width="8" height="6" rx="1.5"/>',
  globe:'<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c5 5.5 5 11.5 0 17c-5-5.5-5-11.5 0-17"/>',
  pen:'<path d="M4 20l1-4.5L16.5 4l3.5 3.5L8.5 19z"/>',
};
const icon=n=>`<svg class="i" viewBox="0 0 24 24" aria-hidden="true">${ICONS[n]}</svg>`;
