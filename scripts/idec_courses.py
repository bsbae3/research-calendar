"""Read IDEC's public application tables, preserving course and enrollment dates."""
import re
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

from collect import valid

PAGES = (
    'https://www.idec.or.kr/edu/apply/list/?type=list',
    'https://www.idec.or.kr/edu/apply/lst2/?type=lst2',
)
DATE = re.compile(r'\b20\d{2}-\d{2}-\d{2}\b')
FIELDS = ['반도체 소자 및 공정', 'TFT 집적회로']


def course_entries(course, today, limit):
    if course['end'] < today.isoformat() or course['start'] > limit.isoformat():
        return []
    events = [valid(course)]
    for field, kind in [('application_start', '교육 신청 시작'), ('application_end', '교육 신청 마감')]:
        date = course.get(field)
        if date and today.isoformat() <= date <= limit.isoformat():
            events.append(valid(dict(course, title=f"{course['title']} — {kind}",
                                     kind=kind, start=date, end=date)))
    return events


def parse(soup, url, today, limit):
    events = []
    for row in soup.select('tr'):
        cells = row.find_all('td', recursive=False)
        if len(cells) < 4:
            continue
        campus, delivery, title = [cell.get_text(' ', strip=True).lstrip('\ufeff') for cell in cells[:3]]
        date_cells = ' '.join(cell.get_text(' ', strip=True) for cell in cells[3:])
        dates = DATE.findall(date_cells)
        if len(dates) not in (2, 4) or not campus or not title or not re.search(r'대면|온라인|혼합', delivery):
            continue
        if re.search(r'폐강|취소', date_cells):
            continue
        event = dict(title='IDEC — '+title, start=dates[0], end=dates[1],
                     location=campus+', 대한민국', country='대한민국', delivery=delivery,
                     kind='세미나' if '세미나' in title else '교육', fields=FIELDS,
                     organizer='IDEC', source_url=url, origin='IDEC official application table')
        if len(dates) == 4 and dates[2] <= dates[3] <= dates[1]:
            event.update(application_start=dates[2], application_end=dates[3])
        try:
            events.extend(course_entries(event, today, limit))
        except ValueError:
            continue
    return events


def collect(today, limit, fetch, parse_html):
    results, logs = [], []
    robots = RobotFileParser()
    try:
        raw, _, url = fetch('https://www.idec.or.kr/robots.txt')
        if urlsplit(url).hostname != 'www.idec.or.kr':
            raise ValueError('unexpected robots host')
        robots.parse(raw.decode('utf-8', 'replace').splitlines())
    except Exception as exc:
        if getattr(exc, 'code', None) != 404:
            return results, [dict(url=PAGES[0], checked=today.isoformat(), count=0,
                                  status='IDEC robots unavailable', errors=[str(exc)[:180]])]
        robots.parse([])
    for page in PAGES:
        log = dict(url=page, checked=today.isoformat(), count=0, status='IDEC robots disallowed')
        if robots.can_fetch('ResearchPortal', page):
            try:
                raw, _, url = fetch(page)
                if urlsplit(url).hostname != 'www.idec.or.kr' or len(raw) > 8_000_000:
                    raise ValueError('unexpected response host or size')
                items = parse(parse_html(raw), url, today, limit)
                results.extend(items)
                log.update(count=len(items), status='IDEC table collected' if items else 'IDEC table: no upcoming rows parsed')
            except Exception as exc:
                log.update(status='IDEC fetch or parse failed', errors=[str(exc)[:180]])
        logs.append(log)
    return results, logs
