/* The sign-in illustration, shared by the sign in / forgot / reset pages so the
   artwork lives in one place. `mountAuthArt()` fills the <div id="aside-art">. */
export const AUTH_ART = `<svg viewBox="0 0 440 400" aria-hidden="true">
  <defs>
    <radialGradient id="login-halo" cx="50%" cy="45%" r="62%">
      <stop offset="0%" stop-color="#ffffff" stop-opacity=".18"/>
      <stop offset="100%" stop-color="#ffffff" stop-opacity=".03"/>
    </radialGradient>
  </defs>

  <circle cx="238" cy="188" r="178" fill="url(#login-halo)"/>
  <circle cx="238" cy="188" r="178" fill="none" stroke="#ffffff" stroke-opacity=".22"/>
  <ellipse cx="262" cy="372" rx="118" ry="18" fill="#0b1c33" opacity=".2"/>

  <!-- network spine linking the feature badges to the kiosk -->
  <g fill="none" stroke="#ffffff" stroke-opacity=".4" stroke-width="2" stroke-linejoin="round">
    <path d="M126 112h18v152h-18"/>
    <path d="M144 188h108"/>
  </g>

  <!-- feature badges -->
  <g fill="#ffffff" fill-opacity=".12" stroke="#ffffff" stroke-opacity=".5" stroke-width="1.6">
    <circle cx="94" cy="112" r="32"/>
    <circle cx="94" cy="188" r="32"/>
    <circle cx="94" cy="264" r="32"/>
  </g>
  <g fill="none" stroke="#ffffff" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
    <!-- OCR: a document with text lines -->
    <rect x="82" y="100" width="24" height="24" rx="3.5"/>
    <path d="M87.5 108h13M87.5 114h13M87.5 120h8"/>
    <!-- edge chip -->
    <rect x="86" y="180" width="16" height="16" rx="3"/>
    <rect x="91" y="185" width="6" height="6" rx="1.4"/>
    <path d="M94 175v5M94 196v5M79 188h5M104 188h5"/>
    <!-- cloud -->
    <path d="M101 272H89a7.5 7.5 0 1 1 7.2-9.6h1.9a4.8 4.8 0 1 1 0 9.6z"/>
  </g>

  <!-- kiosk (isometric) -->
  <g stroke="#8fa4c2" stroke-width="1" stroke-linejoin="round">
    <polygon points="252,322 322,357 322,371 252,336" fill="#c3cfe2"/>
    <polygon points="322,357 298,369 298,383 322,371" fill="#aebdd4"/>
    <polygon points="322,357 298,369 298,219 322,207" fill="#b9c7dc"/>
    <polygon points="252,322 322,357 322,207 252,172" fill="#d5deec"/>
    <polygon points="252,172 322,207 298,219 228,184" fill="#ffffff"/>
  </g>
  <polygon points="262,185 312,210 312,260 262,235" fill="#22314f"/>
  <polygon points="262,185 312,210 291,221 262,199" fill="#33507f" opacity=".65"/>
  <polygon points="266,247 308,268 308,276 266,255" fill="#22314f"/>
  <polygon points="268,258 282,265 282,268 268,261" fill="#e8862e"/>

  <!-- the document being digitised -->
  <polygon points="266,255 308,276 250,324 208,303" fill="#fbfcff" stroke="#c9d5e6" stroke-width="1" stroke-linejoin="round"/>
  <g stroke="#aebdd4" stroke-width="1.7" stroke-linecap="round">
    <path d="M258 269l30 15"/>
    <path d="M247 279l30 15"/>
    <path d="M235 289l31 15"/>
    <path d="M225 298l29 14"/>
  </g>
</svg>`;

export function mountAuthArt(id = "aside-art") {
  const host = document.getElementById(id);
  if (host) host.innerHTML = AUTH_ART;
}
