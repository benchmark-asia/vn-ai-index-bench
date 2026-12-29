"""Offline tests of the page fetch guards: public addresses only, connection pinned to the checked address, linear HTML -> text."""
import html
import random
import re
import time

from vnbench import tools as T


def regex_text(t):                                                 # the original two-regex version html_text must equal
    t = re.sub(r'(?is)<(script|style|noscript)[^>]*>.*?</\1>', ' ', t)
    t = re.sub(r'(?s)<[^>]+>', ' ', t)
    return re.sub(r'\s+', ' ', html.unescape(t)).strip()


def test_html_text_same_as_regex():
    parts = ['<', '>', '</', 'script', 'SCRIPT', 'style', 'noscript', 'ſcript', 'scrİpt', 'a', ' ', '\n', '&amp;', '<>',
             '</script>', '</style>', '</noscript>', '<script>', '<style x=1>', 'đ', '"', '<br/>']
    rnd = random.Random(0)
    for _ in range(20000):
        t = ''.join(rnd.choice(parts) for _ in range(rnd.randint(0, 50)))
        assert T.html_text(t) == regex_text(t), t


def test_html_text_linear_on_hostile_pages():
    t0 = time.time()
    for t in ('<script ' * 200000, '<a' * 1000000, '<script>a' * 100000):
        T.html_text(t)
    assert time.time() - t0 < 5


def test_private_and_non_web_refused():
    for u in ('http://localhost/', 'http://127.0.0.1/', 'http://[::1]/', 'http://10.0.0.1/', 'http://169.254.169.254/', 'file:///etc/passwd'):
        assert T.resolve_public(u)[0] is None and T.not_public(u)


def test_pinned_keeps_path_query_port():
    assert T.pinned('https://a.vn:8443/x/y?q=1#f', '1.2.3.4') == 'https://1.2.3.4:8443/x/y?q=1#f'
    assert T.pinned('http://a.vn/x', '2001:db8::1') == 'http://[2001:db8::1]/x'


def test_inflate_matches_and_bounds():
    import gzip
    import zlib

    T.check_decoders()                                             # a clear message when brotli < 1.2 / zstandard missing

    import brotli
    import zstandard
    page = ('<p>Điều 1. Phạm vi điều chỉnh</p>' * 5000).encode()
    raw = zlib.compressobj(wbits=-zlib.MAX_WBITS)
    two_frames = zstandard.ZstdCompressor().compress(page[:9000]) + zstandard.ZstdCompressor().compress(page[9000:])
    for enc, data in (('gzip', gzip.compress(page)), ('deflate', zlib.compress(page)), ('deflate', raw.compress(page) + raw.flush()),
                      ('br', brotli.compress(page)), ('zstd', zstandard.ZstdCompressor().compress(page)), ('zstd', two_frames),
                      ('identity', page)):
        inf, body = T.Inflate.of(enc), bytearray()
        assert all(inf.feed(data[i:i + 997], body) for i in range(0, len(data), 997)) and inf.feed(b'', body, last=True)
        assert bytes(body) == page, enc
    assert T.Inflate.of('compress') is None and T.Inflate.of('gzip, gzip') is None
    zeros = b'\0' * (T.MAX_PAGE_BYTES * 4)                             # 128 MB of zeros, each bomb a few hundred KB or less
    for enc, bomb in (('gzip', gzip.compress(zeros)), ('br', brotli.compress(zeros)), ('zstd', zstandard.ZstdCompressor().compress(zeros))):
        inf, body = T.Inflate.of(enc), bytearray()
        assert not all(inf.feed(bomb[i:i + 65536], body) for i in range(0, len(bomb), 65536)), enc
        assert len(body) <= T.MAX_PAGE_BYTES + 1, enc
