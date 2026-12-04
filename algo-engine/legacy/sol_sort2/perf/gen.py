import random, sys
random.seed(7)
def wr(name, s):
    open(name,'w',newline='\n').write(s)
v = random.sample(range(-1000000,1000001), 1000000)
wr('2751_random.in', '1000000\n' + '\n'.join(map(str,v)) + '\n')
wr('2751_sorted.in', '1000000\n' + '\n'.join(map(str,sorted(v))) + '\n')
n=5000000
a=[random.randint(-10**9,10**9) for _ in range(n)]
wr('11004_random.in', f'{n} {n//2}\n' + ' '.join(map(str,a)) + '\n')
wr('11004_sorted.in', f'{n} {n//2}\n' + ' '.join(map(str,sorted(a))) + '\n')
wr('11004_same.in', f'{n} 123\n' + ' '.join(['7']*n) + '\n')
n=500000
wr('1517_reversed.in', f'{n}\n' + ' '.join(str(10**9-i) for i in range(n)) + '\n')
wr('1517_random.in', f'{n}\n' + ' '.join(str(random.randint(-10**9,10**9)) for _ in range(n)) + '\n')
n=10000000
wr('10989_max.in', f'{n}\n' + '\n'.join(str(random.randint(1,10000)) for _ in range(n)) + '\n')
