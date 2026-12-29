"""The tool-use track's two tools (search, open_page) with the official limits and the source-page block.
- search: a pluggable backend (vnbench/search.py) returning title / url / snippet
- open_page: fetch over http(s) (public hosts only, connected by the checked address, every redirect re-checked; a page over
  MAX_PAGE_BYTES or FETCH_DEADLINE_S is refused), HTML -> text, 6,000-character windows
- the question's own source page is refused under every address it has: same host + path (percent-decoded) with every query
  parameter of the source present, or the same GUID anywhere in the URL (one document served on an alias path / host).
  The datasets carry no source URL: each row has `source.block`, one-way hashes of that page key (make_block), and the
  block is checked on the hashes (blocked_by) with exactly the same rule."""
import hashlib
import json
import html
import ipaddress
import re
import socket
import threading
import time
import zlib
from urllib.parse import parse_qsl, unquote, urljoin, urlparse

from .law.prompts import PAGE_CHARS

UA = 'vn-ai-index-bench/1.0 (benchmark evaluation; not used for AI training)'
FETCH_GAP_S = 1.6
MAX_PAGE_BYTES = 32 * 2**20      # largest page opened in the official runs: 3.7 MB of HTML (luatvietnam, Bộ luật Dân sự)
FETCH_DEADLINE_S = 120           # one page, redirects included
BLOCKED = 'Trang này không truy cập được.'
GUID_RE = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}')


def norm_url(u):
    u = (u or '').strip().lower()
    u = re.sub(r'^https?://(www\.)?', '', u)
    return u.split('#')[0].rstrip('/')


def page_key(u):
    path, _, query = norm_url(u).partition('?')
    return unquote(path).rstrip('/'), frozenset(parse_qsl(query, keep_blank_values=True))


def _h(s):
    return hashlib.sha256(s.encode('utf-8')).hexdigest()


def _param_h(k, v):
    return _h(json.dumps([k, v], ensure_ascii=False))


def make_block(url):
    """the source page as one-way hashes (no URL in the data): None for a row without a source URL"""
    if not url:
        return None
    path, params = page_key(url)
    return {'path_sha256': _h(path), 'params_sha256': sorted(_param_h(k, v) for k, v in params),
            'guid_sha256': sorted({_h(g) for g in GUID_RE.findall(unquote(norm_url(url)))})}


def blocked_by(u, blocks):
    """u is the page of one of `blocks` (make_block outputs) -- the same rule as same_page, on the hashes"""
    path, params = page_key(u)
    ph, pp = _h(path), {_param_h(k, v) for k, v in params}
    if any(b['path_sha256'] == ph and set(b['params_sha256']) <= pp for b in blocks):
        return True
    g = {_h(x) for x in GUID_RE.findall(unquote(norm_url(u)))}
    return bool(g) and any(g & set(b['guid_sha256']) for b in blocks)


def same_page(u, pages):
    """u is one of `pages` (normalised source URLs)"""
    path, params = page_key(u)
    if any(path == p and q <= params for p, q in map(page_key, pages)):
        return True
    g = set(GUID_RE.findall(unquote(norm_url(u))))
    return bool(g) and any(g & set(GUID_RE.findall(unquote(p))) for p in pages)


def resolve_public(url):
    """(addresses, None) when every address of the host is public, else (None, reason). The fetch connects only to these
    addresses, so a host that re-resolves to a private one between the check and the request (DNS rebinding) is never reached."""
    u = urlparse(url)
    if u.scheme not in ('http', 'https') or not u.hostname:
        return None, 'not a public web url'
    try:
        addrs = list(dict.fromkeys(str(ai[4][0]) for ai in socket.getaddrinfo(
            u.hostname, u.port or (443 if u.scheme == 'https' else 80), proto=socket.IPPROTO_TCP)))
    except Exception:                                              # noqa: BLE001
        return None, 'host does not resolve'
    if not addrs or any(not ipaddress.ip_address(a.split('%')[0]).is_global for a in addrs):
        return None, 'non-public address'
    return addrs, None


def not_public(url):
    return resolve_public(url)[1]


def pinned(url, addr):
    """url with its host replaced by the checked address (the Host header and TLS name stay the original host)"""
    u = urlparse(url)
    host = f'[{addr}]' if ':' in addr else addr
    return u._replace(netloc=host + (f':{u.port}' if u.port else '')).geturl()


BLOCK_OPEN = re.compile(r'(?i)<(script|style|noscript)')
BLOCK = re.compile(r'(?is)<(script|style|noscript)[^>]*>.*?</\1>')


def _next_match(rx, t, at, memo):
    """first match of rx in t at or after `at`; `at` never decreases between calls with one memo, so a found match ahead of `at`
    (or no match at all) is reused instead of scanning again -- this keeps html_text linear on any page"""
    pos, m = memo.get(rx, (-1, None))
    if pos < 0 or at < pos or (m is not None and at > m.start()):
        m = rx.search(t, at)
        memo[rx] = (at, m)
    return m


def html_text(t):
    """script / style / noscript blocks and tags -> spaces, entities decoded, whitespace collapsed. Same output as
    re.sub(r'(?is)<(script|style|noscript)[^>]*>.*?</\\1>', ' ') then re.sub(r'(?s)<[^>]+>', ' '), in linear time."""
    gt, memo, out, last, at, no_close = re.compile('>'), {}, [], 0, 0, {}
    while (m := BLOCK_OPEN.search(t, at)):
        g = _next_match(gt, t, m.end(), memo)
        if g is None:                                              # no '>' left: no block can open any more
            break
        name = m.group(1)                                          # the close tag is matched by the original backreference;
        block = None if g.end() >= no_close.get(name, len(t) + 1) else BLOCK.match(t, m.start())
        if block:                                                  # a failed search is remembered per tag text, so an
            out += [t[last:m.start()], ' ']                        # unclosed tag is scanned once, not once per opening
            last = at = block.end()
        else:
            no_close[name] = min(no_close.get(name, len(t) + 1), g.end())
            at = m.start() + 1
    t, out, last, at, memo = ''.join(out) + t[last:], [], 0, 0, {}
    while (lt := t.find('<', at)) >= 0:
        g = _next_match(gt, t, lt + 1, memo)
        if g is None:
            break
        if g.start() > lt + 1:
            out += [t[last:lt], ' ']
            last = g.end()
            at = last
        else:
            at = lt + 1
    t = ''.join(out) + t[last:]
    return re.sub(r'\s+', ' ', html.unescape(t)).strip()


def check_decoders():
    """the bounded decoders need brotli >= 1.2 (output_buffer_limit) and zstandard; a run refuses to start without them,
    so no page fails silently in the middle of a run (an old brotli raises on every br page otherwise)"""
    try:
        import brotli
        import zstandard  # noqa: F401
    except ImportError as e:
        raise RuntimeError(f'vnbench needs brotli>=1.2.0 and zstandard: pip install -U "brotli>=1.2.0" zstandard ({e})')
    if not hasattr(brotli.Decompressor(), 'can_accept_more_data'):
        raise RuntimeError(f'vnbench needs brotli>=1.2.0 (found {getattr(brotli, "__version__", "?")}): pip install -U "brotli>=1.2.0"')


class TooLarge(Exception):
    pass


class _Sink:
    """write target of the zstd stream writer: refuses to grow the body past MAX_PAGE_BYTES"""
    def __init__(self, body):
        self.body = body

    def write(self, b):
        if len(self.body) + len(b) > MAX_PAGE_BYTES:
            raise TooLarge
        self.body += b
        return len(b)


class Inflate:
    """identity / gzip / deflate / br / zstd body decoding (same bytes as httpx's decoders) that never grows the body past
    MAX_PAGE_BYTES: every decoder is driven with an output bound, so a compressed bomb stops at the limit"""
    ENCODINGS = ('identity', 'gzip', 'x-gzip', 'deflate', 'br', 'zstd')

    @classmethod
    def of(cls, encoding):
        enc = (encoding or 'identity').strip().lower()
        return cls(enc) if enc in cls.ENCODINGS else None

    def __init__(self, enc):
        self.enc, self.first = enc, True
        if enc in ('gzip', 'x-gzip', 'deflate'):
            self.z = zlib.decompressobj(zlib.MAX_WBITS | 16 if 'gzip' in enc else zlib.MAX_WBITS)
        elif enc == 'br':
            import brotli                                          # >= 1.2: process(..., output_buffer_limit)
            self.z = brotli.Decompressor()
        else:
            self.z = None                                          # zstd: stream writer made on the first feed

    def feed(self, data, body, last=False):
        """append the decoded `data` to `body`; False when the page would pass MAX_PAGE_BYTES"""
        room = MAX_PAGE_BYTES - len(body)
        if self.enc == 'identity':
            body += data[:room + 1]
            return len(data) <= room
        if self.enc == 'zstd':
            import zstandard
            if self.z is None:
                self.z = zstandard.ZstdDecompressor().stream_writer(_Sink(body), write_size=65536, closefd=False)
            try:
                if data:
                    self.z.write(data)
                if last:
                    self.z.flush()
            except TooLarge:
                return False
            return True
        if self.enc == 'br':
            out = bytearray(self.z.process(data, output_buffer_limit=room + 1))
            while len(out) <= room and not self.z.can_accept_more_data():
                out += self.z.process(b'', output_buffer_limit=room + 1 - len(out))
        elif last:
            out = self.z.flush()
        else:
            try:
                out = self.z.decompress(data, room + 1)
            except zlib.error:
                if not (self.first and self.enc == 'deflate'):     # raw deflate without the zlib header (as httpx)
                    raise
                self.z = zlib.decompressobj(-zlib.MAX_WBITS)
                out = self.z.decompress(data, room + 1)
            self.first = self.first and not data
        body += out[:room + 1]
        return len(out) <= room


class Tools:
    """the tools of ONE answer; every call is logged (the log goes into the submission's trace)"""
    _host_lock, _host_last = threading.Lock(), {}

    def __init__(self, search_backend, sources=(), fetch=None):
        """sources: the question's source page, as `source.block` dicts (the datasets) or URLs (made into blocks here)"""
        self.backend = search_backend
        self.blocked = [b for b in (make_block(x) if isinstance(x, str) else x for x in sources) if b]
        if fetch is None:
            check_decoders()
        self.fetch_text = fetch or self._fetch
        self.n, self.log, self.cache, self.blocked_hits = 0, [], {}, 0

    def call(self, name, args):
        self.n += 1
        t0 = time.time()
        try:
            out = (self.search(str(args.get('query') or '')) if name == 'search' else
                   self.open_page(str(args.get('url') or ''), int(args.get('start') or 0)) if name == 'open_page' else
                   {'error': f'unknown tool {name}'})
        except Exception as e:                                     # noqa: BLE001 -- the model sees the error
            out = {'error': f'{type(e).__name__}: {str(e)[:200]}'}
        self.log.append({'n': self.n, 'tool': name, 'args': args, 'latency_s': round(time.time() - t0, 2),
                         'result_urls': [r['url'] for r in out.get('results', [])] if name == 'search' else
                         ([out.get('url')] if not out.get('error') else []),
                         'error': out.get('error'), 'blocked': bool(out.get('blocked'))})
        return out

    def search(self, q):
        if not q.strip():
            return {'error': 'empty query'}
        res, k = [], 0
        for x in self.backend(q):
            if blocked_by(x['url'], self.blocked):
                self.blocked_hits += 1
                continue
            k += 1
            res.append({'n': k, 'title': x.get('title') or '', 'url': x['url'], 'snippet': x.get('snippet') or ''})
        return {'query': q, 'results': res}

    def open_page(self, url, start=0):
        if blocked_by(url, self.blocked):
            self.blocked_hits += 1
            return {'url': url, 'error': BLOCKED, 'blocked': True}
        text = self.cache.get(url)
        if text is None:
            text = self.fetch_text(url)
            if isinstance(text, dict):
                return dict(text, url=url)
            self.cache[url] = text
        start = max(0, start)
        end = min(len(text), start + PAGE_CHARS)
        return {'url': url, 'start': start, 'end': end, 'total_chars': len(text),
                'next_start': end if end < len(text) else None, 'text': text[start:end]}

    def _fetch(self, url):
        import httpx
        host = urlparse(url).netloc
        with self._host_lock:
            wait = self._host_last.get(host, 0) + FETCH_GAP_S - time.time()
            self._host_last[host] = time.time() + max(0, wait)
        if wait > 0:
            time.sleep(wait)
        deadline = time.time() + FETCH_DEADLINE_S
        with httpx.Client(timeout=30, follow_redirects=False) as client:
            for _ in range(6):
                addrs, bad = resolve_public(url)
                if bad:
                    return {'error': f'refused: {bad}'}
                got = self._get(client, url, addrs, deadline)
                if isinstance(got, dict):
                    return got
                status, location, text = got
                if status in (301, 302, 303, 307, 308) and location:
                    url = urljoin(url, location)
                    if blocked_by(url, self.blocked):               # a redirect onto the source page is the source page
                        self.blocked_hits += 1
                        return {'error': BLOCKED, 'blocked': True}
                    continue
                break
            else:
                return {'error': 'too many redirects'}
        if status in (403, 429):
            return {'error': f'HTTP {status}: the site refused'}
        if status >= 400:
            return {'error': f'HTTP {status}'}
        return html_text(text)

    @staticmethod
    def _get(client, url, addrs, deadline):
        """one GET to the checked addresses only (in resolver order, the next one on a connect error); the body is read up to
        MAX_PAGE_BYTES (decompressed) before FETCH_DEADLINE_S -- a larger or slower page is refused, never cut. Every
        content encoding is decoded here with an output bound (Inflate), so a compressed bomb never expands past the limit"""
        import httpx
        u = urlparse(url)
        headers = {'User-Agent': UA, 'Host': u.netloc.rsplit('@', 1)[-1], 'Accept-Encoding': 'gzip, deflate, br, zstd'}
        ext = {'sni_hostname': u.hostname} if u.scheme == 'https' else {}
        for k, addr in enumerate(addrs):
            try:
                r = client.send(client.build_request('GET', pinned(url, addr), headers=headers, extensions=ext), stream=True)
                break
            except httpx.ConnectError:
                if k == len(addrs) - 1:
                    raise
        try:
            if r.status_code in (301, 302, 303, 307, 308) and r.headers.get('location') or r.status_code >= 400:
                return r.status_code, r.headers.get('location'), ''
            size = r.headers.get('content-length') or ''
            if size.isdigit() and int(size) > MAX_PAGE_BYTES:
                return {'error': f'page larger than {MAX_PAGE_BYTES // 2**20} MB'}
            inflate = Inflate.of(r.headers.get('content-encoding'))
            if inflate is None:
                return {'error': f'unsupported content encoding {r.headers.get("content-encoding")}'}
            body = bytearray()
            for chunk in r.iter_raw():
                if not inflate.feed(chunk, body):
                    return {'error': f'page larger than {MAX_PAGE_BYTES // 2**20} MB'}
                if time.time() > deadline:
                    return {'error': f'page not downloaded within {FETCH_DEADLINE_S} s'}
            if not inflate.feed(b'', body, last=True):
                return {'error': f'page larger than {MAX_PAGE_BYTES // 2**20} MB'}
            return r.status_code, None, bytes(body).decode(r.encoding or 'utf-8', errors='replace')
        finally:
            r.close()
