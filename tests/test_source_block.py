"""The datasets carry `source.block` (hashes), not the source URL: the block must refuse exactly the pages same_page refuses."""
import json

from vnbench.tools import Tools, blocked_by, make_block, norm_url, same_page

LAW = 'https://bocongan.gov.vn/hoi-dap/chi-tiet-cau-hoi/1801b1f5-d157-425e-9416-3df2fe83993b'
LAW_Q = 'https://laocai.gov.vn/hoi-dap#q52460'
LAW_P = 'https://a.vn/detail.html?id=A'
HCC = 'https://dichvucong.gov.vn/thu-tuc-hanh-chinh/00000000-0000-0000-0000-000000000000'
HCC_P = 'https://moc.gov.vn/vn/pages/ChiTietHoiDap.aspx?chID=8937'
SOURCES = [LAW, LAW_Q, LAW_P, HCC, HCC_P]
CANDIDATES = SOURCES + [
    'https://www.bocongan.gov.vn/hoi-dap/chi-tiet-cau-hoi/1801b1f5-d157-425e-9416-3df2fe83993b?page=/x',
    'https://mps.gov.vn/chinh-sach-phap-luat/chi-tiet-cau-hoi/1801b1f5-d157-425e-9416-3df2fe83993b',
    'https://bocongan.gov.vn/hoi-dap/chi-tiet-cau-hoi/2222b1f5-d157-425e-9416-3df2fe83993b',
    'http://laocai.gov.vn/hoi-dap/', 'https://laocai.gov.vn/hoi-dap?page=2', 'https://laocai.gov.vn/hoi-dap/khac',
    'https://a.vn/detail.html?id=A&x=1', 'https://a.vn/detail.html?id=B', 'https://a.vn/detail.html',
    'https://dichvucong.gov.vn/p/home/dvc-tthc-thu-tuc-hanh-chinh-chi-tiet.html?ma_thu_tuc=00000000-0000-0000-0000-000000000000',
    'https://moc.gov.vn/vn/pages/ChiTietHoiDap.aspx?chID=8937&x=1', 'https://moc.gov.vn/vn/pages/ChiTietHoiDap.aspx?chID=8938',
    'https://MOC.gov.vn/vn/pages/ChiTietHoiDap.aspx?chID=8937', 'https://x.vn/a']


def test_block_equals_same_page():
    for src in SOURCES:
        b = make_block(src)
        for c in CANDIDATES:
            assert blocked_by(c, [b]) == same_page(c, [norm_url(src)]), (src, c)


def test_block_has_no_url_text():
    for src in SOURCES:
        text = json.dumps(make_block(src))
        assert '.vn' not in text and 'http' not in text and '1801b1f5' not in text
    assert make_block(None) is None and make_block('') is None


def test_tools_block_from_dataset_rows():
    for src, other in ((LAW, 'https://x.vn/a'), (HCC, 'https://x.vn/b')):
        row = {'source': {'kind': 'government', 'block': make_block(src)}}
        backend = lambda q: [{'title': 't', 'url': src, 'snippet': ''}, {'title': 'u', 'url': other, 'snippet': 's'}]  # noqa: E731,B023
        t = Tools(backend, [row['source']['block']], fetch=lambda url: 'page')
        r = t.call('search', {'query': 'q'})
        assert [x['url'] for x in r['results']] == [other] and t.blocked_hits == 1
        assert t.call('open_page', {'url': src})['blocked']
        assert not t.call('open_page', {'url': other}).get('blocked')
    assert Tools(lambda q: [], [None]).blocked == []                 # a row without a source page blocks nothing
