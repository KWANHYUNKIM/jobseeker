import unittest
from learning import accumulate,decision,evaluate,features,ROLES

def job(i):
    return dict(key=str(i),company=f'사{i}',title='백엔드',kind='고정',career='신입' if i%2 else '경력 5년',min=3000 if i%2 else 7000,seen=f'2024-{1+i//28:02d}-{1+i%28:02d}')
class Tests(unittest.TestCase):
    def test_merge(self):
        a,b=job(1),job(2)
        self.assertEqual(accumulate([a,b],[a,b]),[a,b])
        changed=dict(b,min=8000)
        self.assertEqual(accumulate([a,b],[changed]),[a,changed])
    def test_gate(self):
        for args in [(1000,1010,1200,20),(1000,990,1200,20),(1000,900,880,20),(1000,900,1100,19)]:
            self.assertFalse(decision(*args)[0])
        self.assertTrue(decision(1000,900,1100,20)[0])
    def test_fresh(self):
        jobs=[job(i) for i in range(120)]
        m={'coefficients':[0]*11,'roles':ROLES,'cutoff':jobs[90]['seen']}
        r,active,n=evaluate(jobs,None,m,'a')
        self.assertTrue(r['promote'])
        self.assertLess(active['train_until'],r['cutoff'])
        self.assertFalse(set(active['firms']) & {x['company'] for x in r['test']})
        self.assertEqual(evaluate(jobs,r,active,'b'),(r,active,0))
        r2,active2,n=evaluate(jobs+[job(i) for i in range(120,145)],r,active,'c')
        self.assertGreater(r2['cutoff'],r['through'])
        self.assertEqual(len(r2['test']),25)
    def test_company(self):
        x=dict(job(1),title='데이터플로에서 JAVA 백엔드 개발자 채용',company='데이터플로')
        self.assertEqual(features(x,dict(roles=ROLES,clean_company=True))[7],0)
if __name__=='__main__':unittest.main()
