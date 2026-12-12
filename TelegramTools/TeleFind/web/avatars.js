const artwork = [
  [
    '#90d7ff',
    '<circle cx="43" cy="19" r="10" fill="#fff6db"/><path d="M-2 50 25 17Q29 13 34 17L66 49Z" fill="#2768b5"/><path d="M13 31 25 17Q29 13 34 17L47 30 35 26 39 34 29 26 24 30 24 25Z" fill="white"/><path d="M0 35Q18 46 35 40T65 36V64H0" fill="#234777"/><path d="M0 47Q32 40 64 47V64H0" fill="#4ba8e9"/><path d="M8 50h29m-7 5h19" stroke="white" stroke-width="1.6"/><path d="M4 17 16 41M2 26l20 2M4 54l13-17" stroke="#803b53" stroke-width="3"/><g fill="#ff9ebf"><circle cx="6" cy="20" r="9"/><circle cx="18" cy="26" r="5"/><circle cx="7" cy="36" r="8"/><circle cx="16" cy="41" r="5"/><circle cx="3" cy="47" r="8"/></g>',
  ],
  [
    '#252732',
    '<path d="M11 30 24 13H41L31 30Z" fill="#ffb453"/><path d="M26 12H43L54 29H36Z" fill="#ff6858"/><path d="M44 15 55 32 46 49 37 32Z" fill="#ee74a9"/><path d="M45 50H24L34 34Z" fill="#a07fea"/><path d="M42 52H20L10 35H31Z" fill="#5ca4f8"/><path d="M9 33 19 16 29 33Z" fill="#5ddac1"/><circle cx="32" cy="32" r="11" fill="#252732"/>',
  ],
  [
    '#28baa9',
    '<path d="M13 20q0-3 3-3h12l5 5h15q3 0 3 3v21H13Z" fill="#bbf4ea"/><path d="M10 28H54L50 46Q49 49 46 49H17Q14 49 13 46" fill="white"/>',
  ],
  [
    '#ffb160',
    '<path d="M12 29h40q-1 18-20 18T12 29" fill="white"/><path d="M24 47h16M11 29h42" stroke="#b7482f" stroke-width="4"/><path d="M22 26q-5-7 8-6 11-8 13 5" fill="#ffdd6c" stroke="#fff5cc" stroke-width="3"/><path d="M30 21 49 8M35 23 54 13" stroke="#7d402d" stroke-width="3"/>',
  ],
  [
    '#8263db',
    '<path d="M32 10 53 22 32 34 11 22" fill="white"/><path d="M11 26 30 37V56L11 44" fill="#d0c4ff"/><path d="M53 26 34 37V56L53 44" fill="#b29bef"/>',
  ],
  [
    '#fac0c9',
    '<text x="32" y="47" font-size="42" font-weight="bold" text-anchor="middle" fill="#ad3954">A</text>',
  ],
  [
    '#c9e8cd',
    '<circle cx="42" cy="19" r="10" fill="#fffac4"/><path d="M0 49 25 15 52 53H0" fill="#5fac79"/><path d="M0 55 42 23 64 44V64H0" fill="#347963"/>',
  ],
]
function avatar(i, size = 36) {
  const [bg, shape] = artwork[i % artwork.length]
  return `<svg class="avatar" width="${size}" height="${size}" viewBox="0 0 64 64" aria-hidden="true"><rect width="64" height="64" fill="${bg}"/>${shape}</svg>`
}
function face(i, size = 32) {
  const colors = ['#badef5', '#ffd5b2', '#d5c8ff', '#bce8cf', '#ffd2dd', '#ffe4a9']
  const fur = ['#fff7ec', '#e99449', '#535068', '#f7f8ee', '#f1ae6b', '#fff9ec'][i]
  return `<svg class="avatar" width="${size}" height="${size}" viewBox="0 0 64 64" aria-hidden="true"><rect width="64" height="64" fill="${colors[i]}"/><g stroke="#423846" stroke-width="2.3" stroke-linejoin="round" fill="${fur}"><path d="M9 40 13 13Q14 10 17 12L28 22Q34 21 39 23L51 13Q53 12 54 16L56 40Q60 57 32 57T9 40Z"/><path d="M28 44q3 4 5-1 2 5 5 1M31 41h4l-2 2Z" fill="#453843"/><path d="M23 35v3m19-3v3" stroke-width="4.5" stroke-linecap="round" stroke="${i === 2 ? 'white' : '#342d3a'}"/></g><path d="M15 43h6m23 0h6" stroke="#f6a099" stroke-width="4" stroke-linecap="round"/>${i === 0 ? '<path d="M19 15Q23 3 40 10L47 22 15 20Z" fill="#3075ca"/><path d="M11 20h35" stroke="#2251a3" stroke-width="4" stroke-linecap="round"/>' : ''}</svg>`
}
