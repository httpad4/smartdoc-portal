/* Sign-in-only kiosk illustration (kept separate from the shared auth-art used
   by forgot/reset so refreshing sign-in does not alter those pages). */
export const LOGIN_ART = `<svg viewBox="0 0 480 420" role="img" aria-label="SmartDoc kiosk connected to document capture, edge processing and cloud">
  <circle cx="270" cy="210" r="190" fill="#fff" fill-opacity="0.04"/>
  <ellipse cx="322" cy="374" rx="132" ry="24" fill="#081a36" fill-opacity="0.6"/>
  <g fill="none" stroke="#7f9ac6" stroke-width="2">
    <path d="M100 100h40v220h-40M100 210h150"/>
    <circle cx="64" cy="100" r="36"/><circle cx="64" cy="210" r="36"/><circle cx="64" cy="320" r="36"/>
  </g>
  <g fill="none" stroke="#fff" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
    <path d="M52 84h16l9 9v23H52zM58 99h13M58 107h13"/>
    <path d="M52 198h24v24H52zM60 206h8v8h-8zM58 198v-7M70 198v-7M58 222v7M70 222v7M52 204h-7M52 216h-7M76 204h7M76 216h7"/>
    <path d="M52 330c-12 0-12-17 1-17 2-13 22-12 22 2 11 0 11 15 0 15z"/>
  </g>
  <g fill="#f0a63f"><circle cx="140" cy="210" r="5"/><circle cx="250" cy="210" r="5"/></g>
  <path d="M222 332l60-30 154 77-60 30z" fill="#c5d2e8"/>
  <path d="M222 332l154 77v9l-154-77z" fill="#8fa5c9"/>
  <path d="M376 409l60-30v9l-60 30z" fill="#6d85ad"/>
  <path d="M250 70l120 60v250l-120-60z" fill="#eef3fb"/>
  <path d="M370 130l40-20v250l-40 20z" fill="#a9bbda"/>
  <path d="M250 70l40-20 120 60-40 20z" fill="#fff"/>
  <path d="M264 92l92 46v92l-92-46z" fill="#0b1f42"/>
  <path d="M288 148l14 22 30-24" fill="none" stroke="#f0a63f" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M272 232l76 38" stroke="#0b1f42" stroke-width="9" stroke-linecap="round"/>
  <path d="M278 235l64 32-62 46-64-32z" fill="#fff" stroke="#8fa5c9" stroke-width="1.5"/>
  <path d="M268 253l38 19M254 263l38 19M240 273l26 13" stroke="#8fa5c9" stroke-width="3" stroke-linecap="round"/>
  <path d="M244 254l68 34" stroke="#f0a63f" stroke-width="3" stroke-linecap="round"/>
</svg>`;

export function mountLoginArt(id = "aside-art") {
  const host = document.getElementById(id);
  if (host) host.innerHTML = LOGIN_ART;
}
