import datetime
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import digest_mix as mix


class DigestMixTests(unittest.TestCase):
    def test_recent_independent_coverage(self):
        now=datetime.datetime.now(datetime.timezone.utc)
        base='測試工具發布語音轉文字模型提供逐字稿'
        def article(title,publisher,age=1):
            return {'title':title,'url':'https://example.org/'+publisher,'_publisher':publisher,
                    'date':(now-datetime.timedelta(hours=age)).isoformat()}
        rows=mix.cluster_news([article(base+' - 一','a'),article(base+' - 二','b'),
                               article(base+'與時間戳記 - 三','c'),article(base+'與時間戳記 - 四','d'),
                               article(base,'d',49)],now.timestamp())
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[0]['coverage'],2)
        self.assertNotIn('coverage',rows[1])

    def test_independent_modes_and_quotas(self):
        items=[]
        for video in (True,False):
            for n in range(3):
                url=f'https://youtu.be/abcdefghij{n}' if video else f'https://example.org/{n}'
                items.append({'url':url,'date':f'2026-12-0{3-n}',('views' if video else 'coverage'):10**n})
        candidates=[{'index':i,'tags':[]} for i in range(6)]
        def pick(total,videos,vm,nm,pool=candidates):
            config=dict(total=total,videos=videos,video_mode=vm,news_mode=nm)
            return [c['index'] for c in mix.choose(pool,items,config)]
        self.assertEqual(pick(2,1,'popular','latest'),[2,3])
        self.assertEqual(pick(2,1,'latest','popular'),[0,5])
        self.assertEqual(pick(2,2,'latest','popular',candidates[3:]),[])
        self.assertEqual(len(pick(5,2,'popular','popular',candidates[2:])),4)
        self.assertEqual(pick(2,0,'latest','popular'),[5,4])
        del items[0]['views']
        self.assertEqual(pick(1,1,'popular','popular',candidates[:1]),[0])

    def test_input_validation(self):
        self.assertTrue(mix.valid(mix.DEFAULT))
        for invalid in ({'total':True},{'total':6},{'videos':-1},{'videos':6},{'news_mode':'random'}):
            self.assertFalse(mix.valid({**mix.DEFAULT,**invalid}))


if __name__=='__main__':
    unittest.main()
