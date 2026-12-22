// Minimal hash router: #/path/a/b?x=1 → { path: '/path/a/b', parts: ['path','a','b'], query: {x:'1'} }
export const route = $state({ path: '/', parts: [], query: {} });

function parse() {
  const h = decodeURI(location.hash.replace(/^#/, '')) || '/';
  const [p, q = ''] = h.split('?');
  const path = p.startsWith('/') ? p : '/' + p;
  route.path = path;
  route.parts = path.split('/').filter(Boolean);
  route.query = Object.fromEntries(new URLSearchParams(q));
}

parse();
window.addEventListener('hashchange', parse);

export function go(path, { replace = false } = {}) {
  const h = '#' + path;
  if (replace) {
    history.replaceState(history.state, '', h);
    parse();
  } else if (location.hash !== h) {
    location.hash = h;
  } else {
    parse();
  }
}

export const href = (path) => '#' + path;
