import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import crawl

SOURCES = {s['id']: s for s in crawl.read_json(crawl.DATA / 'sources.json', [])}
TODAY = '2026-12-08'


class CrawlTests(unittest.TestCase):
    def test_edition_dates_survive_repeated_url(self):
        s = SOURCES['ces']
        raw = 'CES 2027: Jan. 6-9, 2027 CES 2028: Jan. 11-14, 2028 CES 2029: Feb. 30-31, 2029'
        rows, status, _, _ = crawl.collect(s, lambda url: raw, TODAY, 4)
        self.assertEqual(status, 'ok')
        self.assertEqual([r['end'] for r in rows], ['2027-01-09','2028-01-14'])
        self.assertNotEqual(rows[0]['id'], rows[1]['id'])
        self.assertEqual(rows[1]['registration'], 'unknown')

    def test_distinguish_deadline_from_programme_and_discount(self):
        s = SOURCES['hku']
        label = 'Open Research Summer July 05 - July 15, 2027 Undergraduate Non-credit Bearing Face-to-face '
        page = crawl.Page('<h1>Research Summer</h1>')
        run = lambda suffix: crawl.detail_rows(s,page,'https://www.summerinstitute.hku.hk/programmes/detail/demo',label+suffix,TODAY)[0]
        row = run('Application Deadline: Dec 18, 2026 (Fri)')
        self.assertEqual([row['start'],row['end'],row['deadline']], ['2027-07-05','2027-07-15','2026-12-18'])
        self.assertIsNone(run('Application Deadline: January 31, 2027 (Early bird) April 10, 2027 (Local)')['deadline'])
        self.assertEqual(run('Application Deadline: Dec 1, 2026')['registration'], 'closed')

    def test_jsonld_graph_and_local_calendar_dates(self):
        s = SOURCES['nvidia-gtc']
        obj = {'@graph':[{'@type':'Event','name':'Hardware Hack','startDate':'2026-12-09T00:30:00+08:00',
                         'eventAttendanceMode':'https://schema.org/OnlineEventAttendanceMode',
                         'endDate':'2026-12-12T12:30:00+08:00'}]}
        raw = '<script type="application/ld+json">'+json.dumps(obj)+'</script>'
        first = '<a href="https://luma.com/hardware-hack?utm_campaign=x">RSVP</a><a href="https://luma.com/hardware-hack">RSVP</a>'
        docs = {s['url']:first,'https://luma.com/hardware-hack':raw}
        rows,status,_,_ = crawl.collect(s,docs.__getitem__,TODAY,10)
        self.assertEqual(status,'ok')
        self.assertEqual(len(rows),1)
        self.assertEqual((rows[0]['start'],rows[0]['format']),('2026-12-09','线上'))

    def test_dynamic_shell_does_not_fabricate_event(self):
        s = SOURCES['modelscope']
        for raw in ['<html><h1>Loading</h1></html>', '<iframe src="https://unknown.example/">']:
            rows,status,_,_ = crawl.collect(s,lambda url:raw,TODAY,5)
            self.assertEqual(rows,[])
            self.assertEqual(status,'monitor')

    def test_failed_source_does_not_erase_or_revalidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            crawl.save_json(path/'sources.json',[SOURCES['ces']])
            content = 'CES 2027: Jan. 6-9, 2027'
            now = datetime(2026,12,8,12,tzinfo=timezone.utc)
            ok = lambda s,timeout: lambda url:content
            def fail(s,timeout):
                raise OSError('network unavailable')
            result = crawl.ingest(path,None,1,5,1,ok,now)
            saved = (path/'discovered.json').read_text()
            health = crawl.read_json(path/'health.json', {})
            health['sources'][0].update(snapshotVerified='2026-11-01',snapshotCount=3)
            crawl.save_json(path/'health.json',health)
            retry = crawl.ingest(path,None,1,5,1,fail,now.replace(day=9))
            self.assertEqual((path/'discovered.json').read_text(),saved)
            self.assertEqual(result[0]['lastSuccess'],retry[0]['lastSuccess'])
            self.assertEqual(retry[0]['status'],'error')
            self.assertEqual(retry[0]['snapshotCount'],3)
            self.assertEqual(retry[0]['snapshotVerified'],'2026-11-01')

    def test_devpost_host_filter_and_separate_deadline(self):
        s = SOURCES['devpost']
        records = [{'title':'Cloud Challenge','organization_name':'Google Cloud','url':'https://cloud-demo.devpost.com/?utm_source=test',
                    'submission_period_dates':'Dec 1 - Jan 3, 2027','open_state':'open'},
                   {'title':'Build on Google Cloud','organization_name':'Unrelated Club','url':'https://other.devpost.com'}]
        rows = crawl.devpost_rows(s,json.dumps({'hackathons':records}),TODAY)
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[0]['submissionDeadline'],'2027-01-03')
        self.assertIsNone(rows[0]['deadline'])
        self.assertEqual(rows[1]['organizer'],'Unrelated Club')
        self.assertNotIn('大厂主办',rows[1]['tags'])
        self.assertIn('大厂主办', rows[0]['tags'])
        self.assertIsNone(rows[0]['end'])

    def test_persistent_catalog_rotation(self):
        s = SOURCES['hku']
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            crawl.save_json(path/'sources.json',[s])
            slugs = ['aa','bb','cc','dd','ee']
            urls = [f'https://www.summerinstitute.hku.hk/programmes/detail/{k}' for k in slugs]
            listing = ''.join(f'<a href="{url}">Program {i}</a>' for i,url in enumerate(urls))
            fetched = []
            def read(url):
                if url == s['url']:
                    return listing
                fetched.append(url)
                return '<h1>' + url.rsplit('/',1)[-1] + '</h1>'
            for unused in range(3):
                crawl.ingest(path,None,1,2,1,lambda s,timeout:read)
            self.assertEqual(fetched,urls+[urls[0]])
            self.assertEqual(len(crawl.read_json(path/'discovered.json',[])),5)

    def test_partial_fields_keep_provenance_and_edition(self):
        s = SOURCES['hku']
        url = 'https://www.summerinstitute.hku.hk/programmes/detail/example'
        old = crawl.event(s,url,'Exchange',TODAY,'2027',fee='HKD 3000', registration='open',start='2027-02-08')
        new = crawl.event(s,url,'Exchange','2027-01-15',audience='本科生')
        events = {old['id']:old}
        crawl.merge_record(events,new)
        self.assertEqual(len(events),1)
        row = events[old['id']]
        self.assertEqual((row['fee'],row['start'],row['registrationChecked']),('HKD 3000','2027-02-08',TODAY))
        self.assertEqual((row['edition'],row['carriedFields']['fee']),('2027',TODAY))
        newer = crawl.event(s,url,'Exchange','2027-01-16','2028',start='2028-03-10')
        crawl.merge_record(events,newer)
        self.assertEqual(len(events),2)
        self.assertFalse(events[newer['id']]['fee'])

    def test_luma_calendar_filters_non_hacks(self):
        s = SOURCES['nvidia-community']
        docs = {s['url']:'<a href="/demo-night"></a><a href="/spark-hack"></a>',
                'https://luma.com/demo-night':'<h1>NVIDIA Demo Night</h1>',
                'https://luma.com/spark-hack':'<h1>DGX Spark Hack</h1> Presented by NVIDIA Past Event'}
        rows, status, _, _ = crawl.collect(s,docs.__getitem__,TODAY,4)
        self.assertEqual(status,'ok')
        self.assertEqual([(r['title'],r['registration']) for r in rows],[('DGX Spark Hack','closed')])

    def test_exchange_nomination_and_cycle_dates(self):
        s = SOURCES['tokyo-exchange']
        u = 'https://www.u-tokyo.ac.jp/en/academics/ustep-type-u.html'
        docs = {s['url']:f'<a href="{u}">Type U (For Undergraduates)</a>',
                u:'<h1>Type U</h1>must be nominated by your home university. Application deadline: September 30'}
        rows, status, _, _ = crawl.collect(s,docs.__getitem__,TODAY,3)
        self.assertEqual(status,'ok')
        self.assertIsNone(rows[0]['deadline'])
        self.assertIn('提名',rows[0]['eligibility'])

    def test_mlh_season_and_external_host_attribution(self):
        source = SOURCES['mlh']
        page = ('<a href="https://hackcanada.org/">Toronto, Ontario Hack Canada 2027 JAN 08 - 10 Toronto, Ontario, CA In-Person Hardware</a>'
                '<a href="https://club.example/ny">New York, NY <h3>Winter Hack</h3> DEC 28 - JAN 02 New York, NY, US In-Person</a>'
                '<a href="https://shop.example/">Buy a Ticket</a>')
        rows,state,_,_=crawl.collect(source,lambda u:page,'2026-12-09',20)
        self.assertEqual(state,'ok')
        records={r['title']:r for r in rows}
        self.assertEqual(records['Hack Canada 2027']['start'],'2027-01-08')
        self.assertEqual(records['Hack Canada 2027']['organizer'],'')
        self.assertEqual(records['Hack Canada 2027']['tags'],['硬件'])
        self.assertEqual(records['Winter Hack']['end'],'2027-01-02')
        self.assertEqual(records['Winter Hack']['start'],'2026-12-28')

    def test_hackster_card_bounds_and_giveaway(self):
        page = ('<a href="/contests/holiday">Holiday Giveaway</a> With Lab <a href="/contests/holiday">Learn more</a>'
                '<a href="/contests/embedded">Embedded Challenge</a> With <a href="/chipmaker">Chipmaker</a> '
                'Participation open until: Jan 04, 2027 <a href="/contests/embedded">Participate</a>')
        rows,status,_,_=crawl.collect(SOURCES['hackster'],lambda u:page,TODAY,20)
        self.assertEqual(status,'ok')
        self.assertEqual([(r['title'],r['deadline'],r['organizer']) for r in rows],[('Embedded Challenge','2027-01-04','')])

    def test_ethglobal_only_hackathons(self):
        page = ('<a href="/events/cannes2027">April 14 16 Wed—Fri ETHGlobal Cannes 2027 Cannes, France IRL Hackathon Apply to Attend</a>'
                '<a href="/events/pragma2027">Apr 15 Thu Pragma Cannes 2027 Cannes, France Conference Apply to Attend</a>')
        rows,status,_,_=crawl.collect(SOURCES['ethglobal'],lambda u:page,TODAY,20)
        self.assertEqual(status,'ok')
        self.assertEqual([(r['title'],r['start'],r['end']) for r in rows],[('ETHGlobal Cannes 2027','2027-04-14','2027-04-16')])

    def test_kaggle_cli_documented_ref_and_deadline(self):
        raw = json.dumps([{'ref':'https://www.kaggle.com/c/example-hack','deadline':'2027-01-01 23:59:59','reward':'$1,000'},
                          {'ref':'https://www.kaggle.com/competitions/example-hack','deadline':'2027-01-01'},
                          {'ref':'https://evil.example/c/example-hack','deadline':'2027-01-01'}])
        rows,status,_,_=crawl.collect(SOURCES['kaggle'],lambda u:raw,TODAY,20)
        self.assertEqual(status,'ok')
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['sourceUrl'],'https://www.kaggle.com/competitions/example-hack')
        self.assertEqual(rows[0]['submissionDeadline'],'2027-01-01')
        self.assertIsNone(rows[0]['deadline'])
        self.assertFalse(rows[0]['organizer'])

    def test_modelscope_list_and_social_monitor(self):
        cards = ('<a href="/events/439">机器人黑客松Ongoing简介 2027-01-03 12:00 Registration deadline Register Now</a>'
                 '<a href="/events/655">魔搭开发者大会Ongoing大会</a>')
        rows,status,_,_=crawl.collect(SOURCES['modelscope-events'],lambda u:cards,TODAY,20)
        self.assertEqual(status,'ok')
        self.assertEqual([(r['title'],r['deadline']) for r in rows],[('机器人黑客松','2027-01-03')])
        rows,status,_,_=crawl.collect(SOURCES['xiaohongshu'],lambda u:cards,TODAY,20)
        self.assertEqual((rows,status),([],'monitor'))

    def test_goai_news_filters_awards(self):
        s=SOURCES['goai']
        docs={s['url']:'<a href="/news/register">GOAI 大赛报名公告</a><a href="/news/awards">奖金公示</a>',
              'https://www.goaihz.com/news/register':'<h1>GOAI 大赛报名公告</h1>'}
        rows,status,_,_=crawl.collect(s,docs.__getitem__,TODAY,20)
        self.assertEqual(status,'ok')
        self.assertEqual([r['title'] for r in rows],['GOAI 大赛报名公告'])

    def test_reused_platform_permalink_matches_editorial_id(self):
        seeds = [{'id':'official','sourceUrl':'https://www.kaggle.com/competitions/q-compute/overview/description'},
                 {'id':'hardware','sourceUrl':'https://www.hackster.io/contests/embedded/faq'}]
        ids = crawl.curated_ids(seeds)
        self.assertEqual(ids[crawl.platform_identity('https://kaggle.com/c/q-compute')], 'official')
        self.assertEqual(ids[crawl.platform_identity('https://www.hackster.io/contests/embedded')], 'hardware')
        self.assertIsNone(crawl.platform_identity('https://ethglobal.com/events'))
        s = SOURCES['devpost']
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            crawl.save_json(p/'sources.json',[s])
            crawl.save_json(p/'events.json',[{'id':'my-event','sourceUrl':'https://embedded.devpost.com/rules'}])
            result = json.dumps({'hackathons':[{'title':'Embedded Event','organization_name':'Campus Lab','url':'https://embedded.devpost.com'}]})
            crawl.ingest(p,None,1,10,1,lambda source,timeout:lambda url:result)
            self.assertEqual(crawl.read_json(p/'discovered.json',[])[0]['id'],'my-event')

    def test_editions_cards_keep_public_dates_and_remove_return_parameters(self):
        page = ('<a href="/editions/2?return_to=%2Feditions">AI+影视2026.08.19 — 2026.09.19 AI+影视流 234 个公开作品</a>'
                '<a href="/editions/1">AI+运营2026.07.14 — 2026.08.15 AI+运营 查看赛题</a>')
        rows,status,_,_=crawl.collect(SOURCES['modelscope-editions'],lambda u:page,TODAY,24)
        self.assertEqual(status,'ok')
        self.assertEqual(len(rows),2)
        record=next(r for r in rows if r['edition']=='第2期')
        self.assertEqual((record['start'],record['end'],record['sourceUrl']),('2026-08-19','2026-09-19','https://mseo-ai-inf.ms.show/editions/2'))

    def test_check_front_page_while_rotating_older_pages(self):
        calls = []
        def api(url):
            page = int(dict(crawl.parse_qsl(crawl.urlsplit(url).query))["page"])
            calls.append(page)
            items = [{"title":"Hack One","url":"https://one.devpost.com"}] if page < 3 else []
            return json.dumps({"hackathons":items})
        progress = {}
        for _ in range(4):
            rows, status, _, _ = crawl.collect(SOURCES["devpost"], api, TODAY, 2, progress)
            self.assertEqual((len(rows), status), (1, "ok"))
        self.assertEqual(calls, [1, 1, 2, 1, 3, 1])

    def test_failed_backfill_keeps_new_kaggle_records_and_cursor(self):
        def api(url):
            if "page=4" in url:
                raise OSError("unavailable")
            return json.dumps([{"ref":"new-hack","title":"New Hackathon"}])
        progress = {"cursor":"page:3"}
        rows, status, _, _ = crawl.collect(SOURCES["kaggle"], api, TODAY, 2, progress)
        self.assertEqual((rows[0]["title"], status, progress["cursor"]), ("New Hackathon", "partial", "page:3"))

    def test_editorial_classification_survives_live_refresh(self):
        s = SOURCES['devpost']
        url = 'https://existing.devpost.com'
        old = crawl.event(s,url,'Existing Challenge', TODAY,kind='游戏创作赛',track='软硬结合',aliases=['老名称'],tags=['已核标签'])
        old['platform'] = 'Devpost'
        fresh = crawl.event(s,url,'Existing Challenge','2026-12-10',tags=['硬件'])
        events = {old['id']:old}
        crawl.merge_record(events,fresh)
        row = events[old['id']]
        self.assertEqual([row[k] for k in ('track','kind','platform')],['软硬结合','游戏创作赛','Devpost'])
        self.assertEqual(row['aliases'],['老名称'])
        self.assertEqual(row['tags'],['已核标签','硬件'])

    def test_link_allowlist(self):
        self.assertTrue(crawl.allowed('https://hack.devpost.com/',SOURCES['devpost']))
        for url in ['https://devpost.com.evil.example','file:///etc/hosts','https://somebody@devpost.com/']:
            self.assertFalse(crawl.allowed(url,SOURCES['devpost']))


if __name__ == '__main__':
    unittest.main()
