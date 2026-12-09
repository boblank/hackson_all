#!/usr/bin/env python3
"""Collect public event listings. Run once from cron, or pass --interval HOURS."""
import argparse
from bisect import bisect_right
import concurrent.futures
import fcntl
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser

DATA = Path(__file__).resolve().parents[1] / 'data'
BOT = 'EventAtlasBot'
MONTH = r'(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?'
RANGE = re.compile(rf'\b({MONTH})\s+(\d{{1,2}})\s*[-–—]\s*(?:({MONTH})\s+)?(\d{{1,2}}),?\s+(20\d{{2}})\b', re.I)
BRANDS = re.compile(r'\b(?:Google|Kaggle|NVIDIA|Microsoft|Amazon|AWS|Alibaba|Intel|Meta|IBM|Atlassian|Apple|Salesforce|Databricks|Samsung|AMD|Qualcomm)\b', re.I)


def clean(value):
    return ' '.join(html.unescape(str(value or '')).split())


def url_key(url):
    parsed = urlsplit(url)
    if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password:
        return ''
    query = [(k, v) for k, v in parse_qsl(parsed.query) if not k.lower().startswith('utm_') and k.lower() not in ('ref', 'fbclid')]
    return urlunsplit((parsed.scheme, parsed.netloc.lower(), parsed.path.rstrip('/') or '/', urlencode(sorted(query)), ''))


def allowed(url, source):
    host = urlsplit(url).hostname or ''
    known = source.get('hosts', [urlsplit(source['url']).hostname])
    return bool(url_key(url)) and any(host == domain or host.endswith('.' + domain) for domain in known)


class GuardRedirect(HTTPRedirectHandler):
    def __init__(self, source):
        self.source = source

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed(newurl, self.source):
            raise ValueError('重定向至未配置的域名')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Reader:
    def __init__(self, source, timeout):
        self.source, self.timeout = source, timeout
        self.opener = build_opener(GuardRedirect(source))
        self.robots, self.last = {}, {}

    def request(self, url):
        req = Request(url, headers={'User-Agent': BOT + '/1.0', 'Accept': 'text/html,application/json;q=0.9,*/*;q=0.5'})
        with self.opener.open(req, timeout=self.timeout) as reply:
            data = reply.read(4_000_001)
            if len(data) > 4_000_000:
                raise ValueError('页面超过 4 MB')
            return data.decode(reply.headers.get_content_charset() or 'utf-8', 'replace')

    def __call__(self, url):
        if self.source['mode'] == 'kaggle-cli':
            return kaggle_listing(self.timeout, dict(parse_qsl(urlsplit(url).query)).get('page','1'))
        if not allowed(url, self.source):
            raise ValueError('非配置的项目域名')
        origin = urlsplit(url).scheme + '://' + urlsplit(url).netloc
        if origin not in self.robots:
            robots = RobotFileParser()
            try:
                robots.parse(self.request(origin + '/robots.txt').splitlines())
            except HTTPError as exc:
                if exc.code not in (404, 410):
                    raise
                robots.parse([])
            self.robots[origin] = robots
        rules = self.robots[origin]
        if not rules.can_fetch(BOT, url):
            raise ValueError('robots.txt 限制访问')
        pause = max(0.4, rules.crawl_delay(BOT) or 0)
        if pause > 30:
            raise ValueError('站点要求较长访问间隔，本轮跳过')
        time.sleep(max(0, self.last.get(origin, 0) + pause - time.monotonic()))
        self.last[origin] = time.monotonic()
        return self.request(url)


class Page(HTMLParser):
    def __init__(self, raw):
        super().__init__(convert_charrefs=True)
        self.links, self.frames, self.ld, self.parts = [], [], [], []
        self.meta, self.heading = {}, {}
        self.link_meta = []
        self.link_heading = None
        self.capture = self.hidden = self.anchor = None
        self.feed(raw)
        self.close()
        self.text = clean(' '.join(self.parts))

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'script' and 'ld+json' in (attrs.get('type') or '').lower():
            self.hidden = 'json'
            self.ld.append('')
        elif tag in ('script', 'style', 'noscript'):
            self.hidden = tag
        elif tag == 'a':
            self.anchor = [attrs.get('href') or '', [], len(self.parts), []]
        elif self.anchor and tag in ('h2','h3','h4'):
            self.link_heading = tag
        elif tag == 'iframe':
            self.frames.append(attrs.get('src') or '')
        elif tag in ('h1', 'title') and tag not in self.heading:
            self.capture = tag
            self.heading[tag] = []
        elif tag == 'meta':
            self.meta[attrs.get('property') or attrs.get('name')] = clean(attrs.get('content'))

    def handle_data(self, data):
        if self.hidden == 'json':
            self.ld[-1] += data
        elif not self.hidden:
            self.parts.append(data)
            if self.anchor:
                self.anchor[1].append(data)
                if self.link_heading:
                    self.anchor[3].append(data)
            if self.capture:
                self.heading[self.capture].append(data)

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'noscript'):
            self.hidden = None
        elif tag == 'a' and self.anchor:
            self.links.append((self.anchor[0], clean(' '.join(self.anchor[1]))))
            self.link_meta.append((self.anchor[2],len(self.parts),clean(' '.join(self.anchor[3]))))
            self.link_heading = None
            self.anchor = None
        elif tag == self.link_heading:
            self.link_heading = None
        elif tag == self.capture:
            self.capture = None

    def title(self):
        title = self.meta.get('og:title') or clean(' '.join(self.heading.get('h1', []))) or clean(' '.join(self.heading.get('title', [])))
        return re.split(r'\s+(?:\||–|-)\s+(?=HKU|Harvard|Undergraduate / Postgraduate|Google Developers)', title)[0][:200]


def iso(value):
    try:
        return date.fromisoformat(str(value)[:10]).isoformat()
    except ValueError:
        return None


def english_date(year, mon, day):
    try:
        return datetime.strptime(f'{year} {mon[:3].title()} {day}', '%Y %b %d').date().isoformat()
    except ValueError:
        return None


def date_range(match):
    m1, d1, m2, d2, y = match.groups()
    return english_date(y, m1, d1), english_date(y, m2 or m1, d2)


def event(source, url, title, today, edition='', **values):
    url = url_key(url)
    key = f'{url}#{edition}'
    row = dict(id='web-' + hashlib.sha256(key.encode()).hexdigest()[:18], title=clean(title)[:200],
               organizer=source.get('organizer', ''), category=source['category'], region='', city='', format='待公布',
               start=None, end=None, deadline=None, summary='', audience='', outcome='', eligibility='', fee='',
               sourceUrl=url, sourceName=source['name'], checked=today, registration='unknown', sourceId=source['id'], edition=edition)
    row.update(values)
    platform = {'devpost':'Devpost', 'kaggle':'Kaggle', 'mlh':'Major League Hacking',
                'ethglobal':'ETHGlobal', 'hackster':'Hackster.io', 'modelscope':'ModelScope',
                'modelscope-events':'ModelScope','modelscope-editions':'ModelScope','bilibili':'哔哩哔哩'}
    source_id = source['id']
    if source_id in platform:
        row.setdefault('platform',platform[source_id])
    if row['category']=='hack' and not row.get('kind'):
        if source_id=='hackster':
            row.update(kind='硬件创新赛',track='硬件')
        elif source_id in ('mlh','ethglobal','nvidia-gtc','nvidia-community') or re.search(r'hackathons?|黑客松|黑客马拉松',row['title'],re.I):
            row['kind'] = '黑客松'
        elif source_id in ('devpost','modelscope','modelscope-editions','goai'):
            row['kind'] = '开发者挑战赛'
        elif source_id=='kaggle' and re.search(r'forecast|predict|classif|segmentation|数据|算法',row['title'],re.I):
            row.update(kind='数据竞赛',track='数据算法')
    if (row['end'] and row['end'] < today) or (row['deadline'] and row['deadline'] < today):
        row['registration'] = 'closed'
    return row


def walk_json(obj):
    if isinstance(obj, list):
        for part in obj:
            yield from walk_json(part)
    elif isinstance(obj, dict):
        yield obj
        for part in obj.values():
            yield from walk_json(part)


def structured(source, page, url, today):
    rows = []
    for raw in page.ld:
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        for obj in walk_json(data):
            kinds = obj.get('@type', [])
            if not isinstance(kinds, list):
                kinds = [kinds]
            if not any(isinstance(kind, str) and kind.endswith('Event') for kind in kinds):
                continue
            start = iso(obj.get('startDate'))
            title = obj.get('name')
            if not isinstance(title, str) or not title.strip() or not start:
                continue
            link = urljoin(url, obj.get('url') if isinstance(obj.get('url'), str) else url)
            if not allowed(link, source):
                link = url
            mode = str(obj.get('eventAttendanceMode', ''))
            mode_names = {'OnlineEventAttendanceMode':'线上','OfflineEventAttendanceMode':'线下','MixedEventAttendanceMode':'混合'}
            organizer = obj.get('organizer')
            if isinstance(organizer, dict):
                organizer = organizer.get('name')
            year = start[:4]
            # On calendars, events may share the listing URL or recur within a year.
            edition = f'{title}/{start}' if url_key(link) == url_key(source['url']) else year
            status = 'closed' if str(obj.get('eventStatus', '')).endswith('EventCancelled') else 'unknown'
            rows.append(event(source, link, title, today, edition, start=start, end=iso(obj.get('endDate')),
                              organizer=organizer if isinstance(organizer, str) else source.get('organizer',''),
                              registration=status, format=mode_names.get(mode.rsplit('/',1)[-1], '待公布'),
                              summary=Page(str(obj.get('description',''))).text[:230]))
    return rows


def detail_rows(source, page, url, label, today):
    rows = structured(source, page, url, today)
    parser = source['parser']
    if parser == 'nvidia-event':
        rows = [r for r in rows if re.search(r'\bhack(?:athon|s|ing)?\b|黑客松', r['title'], re.I)]
        if rows:
            return rows
        title = page.title()
        if not re.search(r'\bhack(?:athon|s|ing)?\b|黑客松', title, re.I):
            return []
        title = re.sub(r'\s*·\s*Luma$', '', title)
        if not re.search(r'(?:Hosted By|Presented by)\s+NVIDIA',page.text,re.I):
            return []
        return [event(source,url,title,today, organizer='NVIDIA',
                      summary=page.meta.get('description','')[:230],
                      registration='closed' if 'Past Event' in page.text else 'unknown')]
    if rows:
        return rows
    title = page.title()
    if parser == 'structured' or not title:
        return []
    if parser in ('bilibili','goai'):
        if parser == 'goai':
            if not re.search(r'报名公告|开放报名|报名启动|启动报名|开始报名|报名开启|招募公告',title):
                return []
        elif not re.search(r'黑客松|开发者挑战赛|AI\s*创造公开赛|硬件挑战赛|机器人挑战赛',title,re.I):
            return []
        return [event(source,url,title,today,summary=page.meta.get('description','')[:230])]
    if parser == 'announcement':
        if not re.search(r'hackathon|challenge', title, re.I) or re.search(r'winners?|winning|results|recap|highlights|what we learned|how the community', title, re.I):
            return []
        # Limit to actual announcements pointing to a competition registration page.
        if not any(re.search(r'(?:kaggle\.com/competitions/|\.devpost\.com/|luma\.com/)', href) for href, _ in page.links):
            return []
    if parser == 'exchange':
        if not re.search(r'Type [UG] \(For (?:Undergraduates|Graduates)\)', label, re.I):
            return []
        group = '本科生' if 'Undergraduates' in label else '研究生'
        series = 'Type U' if group == '本科生' else 'Type G'
        title = f'东京大学 USTEP 校际交换 · {series}'
        fields = dict(audience=group, region='亚洲', city='东京', summary='东京大学校际交换项目。各学期的提名和申请时间见官网。')
        if 'nominat' in page.text.lower() and 'home universit' in page.text.lower():
            fields['eligibility'] = '须取得所在院校提名；请向校际交换办公室确认资格。'
        if 'university courses for credit' in page.text.lower():
            fields['outcome'] = '可选修大学学分课程'
        return [event(source,url,title,today,**fields)]
    if parser == 'competition' and not re.search('赛|competition|hackathon', title, re.I):
        return []
    if parser == 'competition' and re.search(r'^(算法大赛|天池大赛|Alibaba Cloud Tianchi|Competition Details)', title, re.I):
        return []
    if parser == 'program' and source['id'] == 'nus':
        title = label  # Named by the official programme directory.
    start = end = None
    if parser == 'hku':
        dates = RANGE.search(label)
        if dates:
            start, end = date_range(dates)
    if parser == 'program':
        dates = re.search(rf'(?:Program(?:me)? Dates)\s*:?\s*({RANGE.pattern})', page.text, re.I)
        if dates:
            start, end = date_range(RANGE.search(dates.group(1)))
    fields = dict(start=start,end=end,summary=page.meta.get('description','')[:230])
    if parser == 'hku':
        # The generic catalogue features distinct early-bird, local and international deadlines.
        # Extract a deadline only when the actual listing provides one unqualified date.
        deadline = re.search(rf'Application Deadline\s*:\s*({MONTH})\s+(\d{{1,2}}),\s*(20\d{{2}})(?:\s*\((?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\))?\s*$', label, re.I)
        if deadline:
            mon, day, year = deadline.groups()
            fields['deadline'] = english_date(year, mon, day)
        if re.match(r'^(Open|Limited Seats)\b', label, re.I):
            fields['registration'] = 'open'
        if 'Undergraduate' in label:
            fields['audience'] = '本科生' + ('、研究生' if 'Postgraduate' in label else '')
            if 'Grade 10 - 12' in label:
                fields['audience'] += '、高中生'
        fees = re.search(r'Programme Fee\s*HKD\s*([0-9][0-9,]*)', page.text, re.I)
        if fees:
            fields['fee'] = 'HKD ' + fees.group(1)
        if 'Non-credit Bearing' in label:
            fields['outcome'] = '非学分项目'
        elif re.search(r'\b6-credit\b', label, re.I):
            fields['outcome'] = '6 学分项目，转学分由本校认定'
        if 'Face-to-face / Online' in label:
            fields['format'] = '混合'
        elif 'Face-to-face' in label:
            fields['format'] = '线下'
    return [event(source, url, title, today, (start or '')[:4], **fields)]


def edition_rows(source, page, today):
    result = []
    if source['mode'] == 'ces':
        for match in re.finditer(rf'\bCES\s+(20\d{{2}})\s*:\s*({MONTH})\s+(\d{{1,2}})[–—-](\d{{1,2}}),\s*\1\b', page.text, re.I):
            y, m, d1, d2 = match.groups()
            first, last = english_date(y, m, d1), english_date(y, m, d2)
            if first and last and first <= last:
                result.append(event(source, source['url'], 'CES '+y+' 国际消费电子展', today, y, start=first, end=last,format='线下',
                                    summary='CTA 在 Future Show Dates 中公布本届展期。'))
    else:
        match = re.search(rf'Pet Fair Asia returns to Shanghai on\s+(\d{{1,2}})\s*[–—-]\s*(\d{{1,2}})\s+({MONTH}),?\s*(20\d{{2}})', page.text, re.I)
        if match:
            d1, d2, m, y = match.groups()
            first, last = english_date(y, m, d1), english_date(y, m, d2)
            if first and last and first <= last:
                result.append(event(source, source['url'], '亚洲宠物展览会 '+y, today, y,
                                    start=first,end=last,region='亚洲',city='上海',format='线下',summary='官方展会介绍公布了本届上海展的举办日期。'))
    return result


def bounded_window(records, limit, progress):
    keys = sorted(records)
    index = bisect_right(keys, (progress or {}).get('cursor') or '')
    window = (keys[index:] + keys[:index])[:limit]
    if window and progress is not None:
        progress['cursor'] = window[-1]
    return [records[k] for k in window]


def platform_rows(source, page, today, season=None):
    """Use labelled fields from organizer directory cards, never arbitrary off-site fetches."""
    rows = {}
    for link_no, (href, label) in enumerate(page.links):
        url = url_key(urljoin(source['url'],href))
        if not url or not label:
            continue
        mode = source['mode']
        path = urlsplit(url).path
        evidence = {'directoryUrl':source['url']}
        if mode == 'mlh':
            when = re.search(rf'\b({MONTH})\s+(\d{{1,2}})\s*[-–—]\s*(?:({MONTH})\s+)?(\d{{1,2}})\b',label,re.I)
            if not when:
                continue
            pos = re.search(r'\b(In-Person|Digital|Hybrid)\b',label[when.end():],re.I)
            if not pos:
                continue
            month, d1, m2, d2 = when.groups()
            # The MLH member season runs from July through the following June.
            suffix = int(season or today[:4])
            month_num = datetime.strptime(month[:3].title(),'%b').month
            year = suffix - int(month_num >= 7)
            prefix = clean(label[:when.start()])
            address_text = clean(label[when.end():when.end()+pos.start()])
            chunks = [s.strip() for s in address_text.split(',')]
            local_label = ', '.join(chunks[:-1])
            title = page.link_meta[link_no][2] or prefix
            if local_label and title.casefold().startswith(local_label.casefold()+' '):
                title = title[len(local_label):].strip()
            city = chunks[0] if len(chunks)>1 and chunks[0]!='Everywhere' else ''
            start = english_date(year,month,d1)
            end = english_date(year + int(month[:3].lower()=='dec' and (m2 or '')[:3].lower()=='jan'),m2 or month,d2)
            if not start or not end or end < start or end < today or not title:
                continue
            region = {'US':'北美洲','CA':'北美洲','MX':'北美洲','GB':'欧洲','ES':'欧洲','IN':'亚洲','SG':'亚洲','AU':'大洋洲'}.get(chunks[-1],'')
            row = event(source,url,title,today,str(year),start=start,end=end,city=city,region=region,
                        format={'in-person':'线下','digital':'线上','hybrid':'混合'}[pos[1].lower()],
                        summary='MLH 当季会员活动。报名条件以各场主办方官网为准。', **evidence)
            if re.search(r'\bHardware\b',label,re.I):
                row.update(tags=['硬件'], track='含硬件赛道')
        elif mode == 'ethglobal':
            if not allowed(url,source) or not (re.match(r'^/events/[a-z\d-]+/?$',path,re.I) or path=='/events' and 'event=' in urlsplit(url).query):
                continue
            if not re.search(r'\b(?:IRL|Async|Online|Virtual) Hackathon\b',label,re.I):
                continue
            span = re.match(rf'({MONTH})\s+(\d{{1,2}})\s+(?:(?:[-–—]\s*)?(\d{{1,2}})\s+)?(?:[A-Za-z]{{3}}(?:[–—-][A-Za-z]{{3}})?)\s+',label,re.I)
            tag = re.search(r'\b(IRL|Async|Online|Virtual) Hackathon\b',label,re.I)
            before = label[span.end() if span else 0:tag.start()].strip()
            titled = re.match(r'(.+?\b20\d\d)\s*(.*)', before)
            title = page.link_meta[link_no][2] or (titled[1] if titled else before)
            if not title or len(title)>160:
                continue
            year = re.search(r'\b(20\d\d)\b',title)
            start = end = None
            if year and span:
                m,d1,d2 = span.groups()
                start,end = english_date(year[1],m,d1),english_date(year[1],m,d2 or d1)
            if end and end < today:
                continue
            row = event(source,url,title,today,year[1] if year else '',start=start,end=end,
                        city=titled[2].split(',')[0].strip() if titled and ',' in titled[2] else '',
                        format='线下' if tag[1].lower()=='irl' else '线上',
                        registration='open' if 'Apply to Attend' in label else 'unknown', **evidence)
        elif mode == 'hackster':
            if not allowed(url,source) or not re.fullmatch(r'/contests/[a-z0-9-]+',path) or len(label)<5:
                continue
            if re.search(r'^(?:Participate|View prizes|Learn more|See all)',label,re.I):
                continue
            # Scope the date to the actual contest card, stopping at its next action.
            _, finish, _ = page.link_meta[link_no]
            stop = min(finish+45,len(page.parts))
            for j,(next_href,_) in enumerate(page.links[link_no+1:],link_no+1):
                if '/contests/' in next_href:
                    stop = min(stop,page.link_meta[j][0])
                    break
            card = clean(' '.join(page.parts[finish:stop]))
            until = re.search(rf'Participation open until\s*:\s*({MONTH})\s+(\d{{1,2}}),\s*(20\d{{2}})',card,re.I)
            if not until:
                continue
            deadline = english_date(until[3],until[1],until[2])
            if not deadline or deadline < today:
                continue
            row = event(source,url,label,today,deadline[:4],deadline=deadline,registration='open',tags=['硬件'],
                        summary='Hackster 硬件竞赛目录公布了本场参赛截止日期。', **evidence)
        elif mode == 'modelscope-editions':
            number = re.fullmatch(r'/editions/([1-9]\d*)',path)
            span = re.search(r'(20\d{2}\.\d{2}\.\d{2})\s*[—–~-]\s*(20\d{2}\.\d{2}\.\d{2})',label)
            if not (number and allowed(url,source) and span):
                continue
            start,end = (iso(item.replace('.','-')) for item in span.groups())
            if not start or not end or end<start:
                continue
            title = clean(label[:span.start()])
            if not title or len(title)>100:
                continue
            topic = re.split(r'\d+\s*个公开作品|查看赛题',label[span.end():])[0].strip()
            row = event(source,urljoin(source['url'],path),'魔搭 AI+∞ 第'+number[1]+'期 · '+title,today,
                        '第'+number[1]+'期',start=start,end=end,summary=topic, **evidence)
        else:  # ModelScope cards have explicit Ongoing / Ended state for each edition.
            if not allowed(url,source) or not re.fullmatch(r'/events/\d+(?:/[^/]+)?',path):
                continue
            parts = re.split(r'(进行中|已结束|即将开始|Ongoing|Ended|Upcoming)',label,maxsplit=1,flags=re.I)
            if len(parts)!=3:
                continue
            title,status,payload = parts
            title = clean(title)
            bounty = '悬赏' in title and bool(re.search(r'代码.*开源|开源.*代码',payload))
            if not (title and len(title)<180 and (bounty or re.search(r'黑客松|挑战赛|创作大赛|创作赛|开发者大赛|hackathon|competition|challenge',title,re.I))):
                continue
            deadline_m = re.search(r'(20\d\d-\d\d-\d\d)(?:\s+\d\d:\d\d)?\s*(?:Registration deadline|报名截止)',payload,re.I)
            if not deadline_m:
                deadline_m = re.search(r'(?:Registration deadline|报名截止)[：:\s]*(20\d\d-\d\d-\d\d)',payload,re.I)
            deadline = iso(deadline_m[1]) if deadline_m else None
            if bounty:
                evidence['kind'] = '开源工程悬赏'
                if re.search(r'机器人|机器人犬|四足|机械臂',payload):
                    evidence['tags'] = ['机器人']
            elif re.search(r'开发者大赛|开发挑战赛', title):
                evidence['kind'] = '开发者挑战赛'
            ended = status.lower() in ('已结束','ended')
            row = event(source,urljoin(source['url'],re.match(r'/events/\d+',path)[0]),title,today,
                        end=None,deadline=deadline,registration='closed' if ended else
                        'open' if re.search(r'Register Now|立即报名',payload,re.I) else 'unknown', **evidence)
        rows[row['id']] = row
    return rows


def kaggle_rows(source, raw, today):
    items = json.loads(raw)
    if not isinstance(items,list):
        raise ValueError('Kaggle CLI 返回了无法识别的列表格式')
    rows = {}
    for item in items:
        ref = clean(item.get('ref') or item.get('url'))
        if re.fullmatch(r'[a-zA-Z0-9_-]+',ref):
            ref = 'https://www.kaggle.com/competitions/' + ref
        link = url_key(ref)
        if not link or not allowed(link,source):
            continue
        slug = re.fullmatch(r'/(?:c|competitions)/([\w-]+)',urlsplit(link).path)
        if not slug:
            continue
        url = 'https://www.kaggle.com/competitions/' + slug[1]
        title = clean(item.get('title')) or slug[1].replace('-',' ')
        submission = iso(item.get('deadline'))
        entry = iso(item.get('entryDeadline') or item.get('entry_deadline'))
        if submission and submission < today:
            continue
        reward = clean(item.get('reward'))
        summary = 'Kaggle 公开竞赛目录。'
        if submission:
            summary += f'作品提交截止 {submission}。'
        row = event(source,url,title,today,deadline=entry,submissionDeadline=submission,summary=summary,reward=reward,platform='Kaggle')
        rows[row['id']] = row
    return rows


def kaggle_listing(timeout, page):
    executable = shutil.which('kaggle')
    if not executable:
        raise ValueError('未安装官方 Kaggle CLI。安装 kaggle 后可读取公开竞赛目录。')
    try:
        result = subprocess.run([executable,'competitions','list','--group','general','--sort-by','recentlyCreated','--page',str(page),'--format','json'],
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                text=True,timeout=max(8,timeout), check=False)
    except subprocess.TimeoutExpired:
        raise ValueError('Kaggle 官方 CLI 读取超时')
    if result.returncode:
        raise ValueError('Kaggle CLI 列表请求失败。请检查网络、CLI 版本及官方认证配置。')
    return result.stdout


def devpost_rows(source, raw, today):
    items = json.loads(raw)['hackathons']
    rows = []
    for item in items:
        org = clean(item.get('organization_name'))
        title = clean(item.get('title'))
        url = url_key(str(item.get('url','')))
        if not (title and url and allowed(url, source)):
            continue
        dates = clean(item.get('submission_period_dates'))
        final_date = re.search(rf'[-–—]\s*({MONTH})\s+(\d{{1,2}}),?\s+(20\d{{2}})$',dates,re.I)
        submission = RANGE.fullmatch(dates)
        deadline = english_date(final_date[3],final_date[1],final_date[2]) if final_date else date_range(submission)[1] if submission else None
        registration = {'open':'open','upcoming':'upcoming','ended':'closed'}.get(str(item.get('open_state','')).lower(),'unknown')
        place = item.get('displayed_location') or {}
        themes = [clean(t.get('name')) for t in (item.get('themes') or []) if isinstance(t,dict) and t.get('name')]
        reward = Page(str(item.get('prize_amount') or '')).text.replace('$ ','$')[:100]
        if deadline and deadline < today and registration == 'open':
            registration = 'unknown'
        if reward in ('$0','0',''):
            reward = ''
        if clean(item.get('open_state')).lower() == 'ended':
            continue
        rows.append(event(source, url, title, today, organizer=org, submissionDeadline=deadline, registration=registration,
                          tags=(['大厂主办'] if BRANDS.search(org) else [])+themes[:8],
                          reward=reward, eligibility='限获邀团队' if item.get('invite_only') is True else '',
                          platform='Devpost',
                          format='线上' if isinstance(place, dict) and place.get('location') == 'Online' else '待公布',
                          summary='Devpost 官方赛事目录收录。' + (f'作品提交截止 {deadline}。' if deadline else '')))
    return rows


def collect_competitions(source, read, today, progress):
    """Always check new listings first, then advance through up to seven older pages."""
    devpost = source['mode'] == 'devpost'
    base = source.get('fetchUrl', source['url'])
    marker = re.fullmatch(r'page:(\d+)', (progress or {}).get('cursor') or '')
    previous = int(marker[1]) if marker else 0
    pages = [1, previous + 1] if 1 <= previous < 8 else [1]
    results = {}
    hashes = hashlib.sha256()
    last_page = 0
    for number in pages:
        query = dict(parse_qsl(urlsplit(base).query))
        query['page'] = str(number)
        if devpost:
            query.update({'status[]': 'open', 'order_by': 'recently-added'})
        address = base.split('?')[0] + '?' + urlencode(query)
        try:
            raw = read(address)
            if devpost:
                rows = devpost_rows(source, raw, today)
                items = json.loads(raw)['hackathons']
            else:
                rows = kaggle_rows(source, raw, today).values()
                items = json.loads(raw)
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
            if number == 1:
                raise
            return list(results.values()), 'partial', f'首页已解析，第 {number} 页待重试。{clean(error)[:100]}', hashes.hexdigest()
        hashes.update(raw.encode())
        for row in rows:
            results.setdefault(row['id'], row)
        if not items:
            last_page = 0
            break
        last_page = number
    if progress is not None:
        progress['cursor'] = f'page:{last_page}' if last_page else ''
    detail = f'已检查最新首页和第 {last_page} 页。' if last_page > 1 else '已检查最新首页。'
    return list(results.values()), 'ok', detail, hashes.hexdigest()


def collect(source, read, today, detail_limit, progress=None):
    mode = source['mode']
    address = source.get('fetchUrl', source['url'])
    season = None
    if mode in ('kaggle-cli', 'devpost'):
        return collect_competitions(source, read, today, progress)
    if mode == 'mlh':
        day = date.fromisoformat(today)
        season = day.year + int(day.month>=7)
        address = re.sub(r'/seasons/20\d\d/',f'/seasons/{season}/',address)
        source = dict(source,url=address)
    raw = read(address)
    digest = hashlib.sha256(raw.encode()).hexdigest()
    if mode == 'monitor':
        return [], 'monitor', source['coverage'], digest
    page = Page(raw)
    if mode in ('mlh','ethglobal','hackster','modelscope-list','modelscope-editions'):
        catalog = platform_rows(source,page,today,season)
        rows = bounded_window(catalog,detail_limit,progress)
        if rows:
            return rows, 'ok', f'本页匹配 {len(catalog)} 条，本轮采集 {len(rows)} 条。', digest
    elif mode in ('ces','petfair'):
        rows = edition_rows(source, page, today)
    elif mode == 'modelscope':
        for frame in page.frames:
            url = urljoin(source['url'], frame)
            if urlsplit(url).hostname == 'mseo-ai-inf.ms.show':
                page = Page(read(url))
                digest = hashlib.sha256(page.text.encode()).hexdigest()
                break
        match = re.search(r'(第[一二三四五六七八九十百零\d]+期)主题\s*[:：]?\s*(.{2,90}?)(?:\s+不会写代码|\s+本期创作内容|\s+使用 AI)', page.text)
        rows = []
        if match:
            number, theme = match.groups()
            rows = [event(source, source['url'], f'AI+∞ 开发者创作大赛 · {number}', today, number,
                          summary=theme[:100])]
    elif mode == 'structured':
        rows = structured(source, page, source['url'], today)
    else:
        links = {}
        for href, label in page.links:
            url = url_key(urljoin(source['url'], href))
            if not allowed(url, source) or not re.search(source['detailPath'], url, re.I):
                continue
            if source.get('linkText') and not re.search(source['linkText'], label, re.I):
                continue
            if url not in links or len(label) > len(links[url]):
                links[url] = label
        rows = []
        failed_urls = []
        ordered = sorted(links)
        last_url = (progress or {}).get('cursor') or ''
        start_index = bisect_right(ordered, last_url)
        window = (ordered[start_index:] + ordered[:start_index])[:detail_limit]
        pending = [url for url in (progress or {}).get('retryUrls', []) if url in links]
        # Reserve one extra detail request for a previous failure, keeping discovery moving.
        retry = pending[:1]
        for url in dict.fromkeys(window + retry):
            label = links[url]
            try:
                rows.extend(detail_rows(source, Page(read(url)), url, label, today))
            except (OSError, ValueError, TimeoutError):
                failed_urls.append(url)
        if progress is not None:
            examined = set(window + retry)
            progress['retryUrls'] = [url for url in pending if url not in examined] + failed_urls
            if window:
                progress['cursor'] = window[-1]
        if failed_urls:
            return rows, 'partial', f'目录匹配 {len(links)} 页，{len(failed_urls)} 个详情页待重试。', digest
        if rows:
            return rows, 'ok', f'目录匹配 {len(links)} 页，本次检查 {min(len(links), detail_limit)} 页。', digest
    if rows:
        return rows, 'ok', '已抽取官方页面活动字段。', digest
    return [], 'monitor', '页面可访问，本次未能解析出确定活动。', digest


def read_json(path, default):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return default


def save_json(path, data):
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,delete=False) as tmp:
        json.dump(data, tmp, indent=2, ensure_ascii=False)
        tmp.write('\n')
        tmp.flush()
        os.fsync(tmp.fileno())
    os.replace(tmp.name, path)


def merge_record(events, row):
    old = events.get(row['id'])
    if not old:
        # Detail URLs often gain dates after their initial announcement. Keep the
        # original identifier across enrichment, but keep known editions separate.
        aliases = [record for record in events.values()
                   if record['sourceId'] == row['sourceId'] and record['sourceUrl'] == row['sourceUrl']
                   and record['title'] == row['title'] and (not record.get('edition') or not row.get('edition'))
                   and (not record.get('start') or not row.get('start') or record['start'][:4] == row['start'][:4])]
        if len(aliases) == 1:
            old = aliases[0]
            row['id'] = old['id']
        elif len(aliases) > 1:
            return
    if old:
        carried = {}
        for field in ('organizer','region','city','format','start','end','deadline','summary','audience','outcome','eligibility','fee','edition','registration','submissionDeadline','reward'):
            if row.get(field) in (None,'','待公布','unknown') and old.get(field) not in (None,'','待公布','unknown'):
                carried[field] = old.get('carriedFields',{}).get(field,old['checked'])
                row[field] = old[field]
        # An editor may have reviewed a more specific track or role than the
        # broad platform labels. Keep those annotations across later API pulls.
        for field in ('kind','track','platform','publicRole','additionalSources'):
            if old.get(field):
                row[field] = old[field]
        for field in ('aliases','tags'):
            if old.get(field):
                row[field] = list(dict.fromkeys([*old[field],*row.get(field,[])]))
        if carried:
            row['carriedFields'] = carried
        if 'registration' in carried:
            row['registrationChecked'] = carried['registration']
        if any(row[field] and row[field] < row['checked'] for field in ('end','deadline')):
            row['registration'] = 'closed'
    events[row['id']] = row


def platform_identity(url):
    parsed = urlsplit(url_key(url))
    host, path = parsed.hostname or '', parsed.path.rstrip('/')
    if host.endswith('.devpost.com') and host not in ('www.devpost.com','info.devpost.com') and path in ('','/rules','/details','/overview'):
        return 'devpost:'+host
    if host in ('kaggle.com','www.kaggle.com'):
        match = re.fullmatch(r'/(?:competitions|c)/([\w-]+)(?:/(?:overview(?:/[\w-]+)?|rules))?',path)
        return 'kaggle:'+match[1] if match else None
    if host in ('modelscope.cn','www.modelscope.cn'):
        match = re.fullmatch(r'/events/(\d+)(?:/[^/]+)?',path)
        return 'modelscope:'+match[1] if match else None
    if host == 'mseo-ai-inf.ms.show' and re.fullmatch(r'/editions/\d+',path):
        return host+path
    if host in ('ethglobal.com','www.ethglobal.com') and re.fullmatch(r'/events/[\w-]+(?:/info)?',path):
        return 'ethglobal:'+path.split('/')[2]
    if host in ('www.hackster.io','hackster.io') and re.fullmatch(r'/contests/[\w-]+(?:/(?:rules|brief|faq))?',path):
        return 'hackster:'+path.split('/')[2]
    return None


def curated_ids(records):
    index = {}
    for record in records:
        for url in [record.get('sourceUrl'), *(v.get('url') if isinstance(v,dict) else v for v in record.get('additionalSources',[]))]:
            if isinstance(url,str):
                key = platform_identity(url)
                if key:
                    index.setdefault(key,set()).add(record['id'])
                if record.get('start'):
                    index.setdefault((url_key(url),record['start']),set()).add(record['id'])
    return {key:next(iter(ids)) for key,ids in index.items() if len(ids)==1}


def ingest(directory, selected, timeout, max_details, workers, reader_factory=Reader, now=None, due_only=False):
    directory = Path(directory)
    fixed_time = now
    with (directory / 'sources.json').open(encoding='utf-8') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        now = fixed_time or datetime.now(timezone.utc)
        stamp = now.isoformat(timespec='seconds')
        today = now.date().isoformat()
        previous_health = read_json(directory/'health.json', {})
        health = {row['id']: row for row in previous_health.get('sources', [])}
        sources = json.load(lock)
        if selected:
            if set(selected) - {s['id'] for s in sources}:
                raise ValueError('未配置的来源 ID')
            sources = [s for s in sources if s['id'] in selected]
        if due_only:
            sources = [s for s in sources if not health.get(s['id'], {}).get('nextDue')
                       or datetime.fromisoformat(health[s['id']]['nextDue']) <= now]
        if not sources:
            return []
        events = {x['id']:x for x in read_json(directory/'discovered.json', [])}
        seed_ids = curated_ids(read_json(directory/'events.json', []))
        before = dict(events)
        def check(source):
            prior = health.get(source['id'], {})
            progress = {'cursor':prior.get('cursor'), 'retryUrls':prior.get('retryUrls', [])}
            try:
                result = collect(source, reader_factory(source, timeout), today, max_details, progress)
            except (ValueError, OSError, KeyError, TypeError, AttributeError) as err:
                result = ([], 'error', clean(str(err))[:200], None)
            return (*result, progress)
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            for source, (rows, status, detail, digest, progress) in zip(sources, pool.map(check, sources)):
                old = health.get(source['id'], {})
                for row in rows:
                    seed_id = seed_ids.get(platform_identity(row['sourceUrl'])) or seed_ids.get((row['sourceUrl'],row.get('start')))
                    if seed_id and row['id'] != seed_id:
                        previous = events.pop(row['id'],None)
                        if previous and seed_id not in events:
                            events[seed_id] = dict(previous,id=seed_id)
                        row['id'] = seed_id
                    merge_record(events, row)
                finished = fixed_time or datetime.now(timezone.utc)
                finished_stamp = finished.isoformat(timespec='seconds')
                failures = old.get('consecutiveFailures', 0) + 1 if status in ('partial', 'error') else 0
                minutes = source.get('intervalMinutes', 720)
                delay = min(minutes, 30 * 2 ** min(failures - 1, 8)) if failures else minutes
                next_due = (finished + timedelta(minutes=delay)).isoformat(timespec='seconds')
                success = finished_stamp if rows else old.get('lastSuccess')
                reached = finished_stamp if digest else old.get('lastReachable')
                if status == 'error':
                    progress = old
                health[source['id']] = dict(old, id=source['id'],status=status,detail=detail,cursor=progress.get('cursor'),retryUrls=progress.get('retryUrls', []),count=len(rows),lastChecked=stamp,
                                            lastSuccess=success,lastReachable=reached,consecutiveFailures=failures,nextDue=next_due,contentHash=digest or old.get('contentHash'),
                                            changed=(old.get('contentHash') != digest) if old.get('contentHash') and digest else None)
        if before != events or not (directory/'discovered.json').exists():
            save_json(directory/'discovered.json', sorted(events.values(), key=lambda x:x['id']))
        finished_stamp = (fixed_time or datetime.now(timezone.utc)).isoformat(timespec='seconds')
        results = [health[s['id']] for s in sources]
        runs = previous_health.get('runs', [])
        receipt = dict(startedAt=stamp, finishedAt=finished_stamp, attempted=len(results),
                       sourceIds=[r['id'] for r in results], errors=sum(r['status']=='error' for r in results),
                       partial=sum(r['status']=='partial' for r in results),
                       reached=sum(r['status'] != 'error' for r in results),
                       parsedSources=sum(r['count'] > 0 for r in results), parsedRows=sum(r['count'] for r in results),
                       addedRecords=len(events.keys() - before.keys()))
        save_json(directory/'health.json', dict(checkedAt=stamp, runs=(runs + [receipt])[-60:],
                                                sources=sorted(health.values(), key=lambda x:x['id'])))
    return [health[s['id']] for s in sources]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--source', action='append', help='Process a particular source id (repeatable)')
    cli.add_argument('--data-dir', type=Path, default=DATA)
    cli.add_argument('--max-details', type=int, default=24)
    cli.add_argument('--timeout', type=float, default=8)
    cli.add_argument('--workers', type=int, default=3)
    cli.add_argument('--interval', type=float, help='Repeat every N hours after completion')
    args = cli.parse_args()
    if args.max_details < 1 or args.timeout <= 0 or args.workers < 1 or (args.interval is not None and args.interval <= 0):
        cli.error('Intervals and limits must be positive')
    while True:
        result = ingest(args.data_dir, args.source, args.timeout, args.max_details, args.workers)
        for row in result:
            print(f"{row['id']:12} {row['status']:8} {row['count']:3}  {row['detail']}",flush=True)
        if not args.interval:
            return 1 if all(r['status']=='error' for r in result) else 0
        time.sleep(args.interval*3600)


if __name__ == '__main__':
    sys.exit(main())
