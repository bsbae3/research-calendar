"""Provide approved schedule sources and find links for curator review."""
import re
from collections import defaultdict
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

DBLP = 'https://dblp.org/'
VENUE_KEY = re.compile(r'(?:conf|series|journals)/[\w.-]+(?:/[\w.-]+)*\Z')
SITE_LABEL = re.compile(r'\b(?:official (?:website|site|homepage)|conference (?:website|site|homepage)|event (?:website|homepage))\b', re.I)


def source_list(current, records):
    sources = {item['url']: dict(item) for item in current}
    for record in records:
        url = record['official_url']
        if not url:
            continue
        source = sources.setdefault(url, dict(
            url=url, fields=['Computer Science'], kind='학회', domestic=False,
            priority=False, status='BK21 official source monitoring',
        ))
        source['verified_source'] = True
        source['max_pages'] = min(source.get('max_pages', 3), 3)
        codes = set(source.get('bk21_codes', []))
        source['bk21_codes'] = sorted(codes | {record['code']})
    return list(sources.values())


def venue_queue(records):
    by_key = defaultdict(list)
    for record in records:
        if VENUE_KEY.fullmatch(record['dblp']):
            by_key[record['dblp']].append(record)
    return sorted(by_key.items())


def website_candidates(page, soup):
    urls = set()
    for anchor in soup.select('a[href]'):
        label = ' '.join((anchor.get_text(' ', strip=True), anchor.get('title', '')))
        if not SITE_LABEL.search(label):
            continue
        url = urljoin(page, anchor['href'])
        parts = urlsplit(url)
        if parts.scheme in ('http', 'https') and parts.hostname and parts.hostname != 'dblp.org':
            urls.add(url)
    return sorted(urls)[:3]


def discover(records, today, fetch, parse_html):
    """DBLP links are review hints. Never fetch a discovered external URL here."""
    rows = venue_queue(records)
    selected = [item for index, item in enumerate(rows) if index % 7 == today.weekday()]
    links, logs = [], []
    if not selected:
        return links, logs
    robot = RobotFileParser()
    try:
        raw, _, final = fetch(urljoin(DBLP, 'robots.txt'))
        if urlsplit(final).hostname != 'dblp.org':
            raise ValueError('DBLP robots redirected to another host')
        robot.parse(raw.decode('utf-8', 'replace').splitlines())
    except Exception as exc:
        return links, [dict(url=DBLP, status='BK21 DBLP robots unavailable', count=0, errors=[str(exc)[:180]])]
    for venue_key, group in selected:
        if all(row['official_url'] for row in group):
            continue
        page = urljoin(DBLP, f'db/{venue_key}/index.html')
        if not robot.can_fetch('ResearchPortal', page):
            continue
        codes = ', '.join(r['code'] for r in group)
        log = dict(url=page, checked=today.isoformat(), count=0, status='BK21 official link not found')
        try:
            raw, _, final = fetch(page)
            if urlsplit(final).hostname != 'dblp.org' or len(raw) > 8_000_000:
                raise ValueError('DBLP response redirected or exceeds size limit')
            found = website_candidates(final, parse_html(raw))
            log['count'] = len(found)
            if found:
                log['status'] = 'BK21 homepage candidates found'
            for url in found:
                links.append(dict(
                    url=url, date_text='', status='BK21 homepage verification required',
                    evidence=f'BK21 {codes} {group[0]["abbr"]} · 홈페이지 후보 · DBLP {page}',
                ))
        except Exception as exc:
            log.update(status='BK21 DBLP lookup failed', errors=[str(exc)[:180]])
        logs.append(log)
    return links, logs
