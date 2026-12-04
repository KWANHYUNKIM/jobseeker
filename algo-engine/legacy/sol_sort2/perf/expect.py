import sys
def ints(f): return list(map(int, open(f).read().split()))
def wr(n,s): open(n,'w',newline='\n').write(s)
for f in ['2751_random','2751_sorted']:
    v=ints(f+'.in')[1:]; wr(f+'.out','\n'.join(map(str,sorted(v)))+'\n')
for f in ['11004_random','11004_sorted','11004_same']:
    v=ints(f+'.in'); n,k=v[0],v[1]; a=sorted(v[2:]); wr(f+'.out',str(a[k-1])+'\n')
for f in ['1517_reversed','1517_random']:
    v=ints(f+'.in')[1:]
    # BIT inversion count
    s=sorted(set(v)); idx={x:i+1 for i,x in enumerate(s)}; m=len(s); t=[0]*(m+1); inv=0
    for i,x in enumerate(reversed(v)):
        j=idx[x]-1
        while j>0: inv+=t[j]; j-=j&-j
        j=idx[x]
        while j<=m: t[j]+=1; j+=j&-j
    wr(f+'.out',str(inv)+'\n')
v=ints('10989_max.in')[1:]; wr('10989_max.out','\n'.join(map(str,sorted(v)))+'\n')
