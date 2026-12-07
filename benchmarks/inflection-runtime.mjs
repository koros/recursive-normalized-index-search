// Trace-free adaptation of the pinned user-provided Inflection Sort prototype.
// See inflection-source.json. No animation frames or counters are constructed.
import {readFileSync} from 'node:fs';
import {performance} from 'node:perf_hooks';
import {pathToFileURL} from 'node:url';

export function inflectionSort(input, version=5) {
  if (![1,2,3,4,5].includes(version)) throw new RangeError('Unknown version');
  if (!input.every(Number.isFinite)) throw new TypeError('Finite numbers required');
  const a=[...input], runs=[];
  for(let s=0;s<a.length;) {
    let e=s+1;
    const d=e<a.length && a[e]<a[s]?-1:1;
    while(e<a.length && (d===-1?a[e]<a[e-1]:a[e]>=a[e-1]))e++;
    const run={s,e,d};
    if(version<=2 && d===-1) {
      for(let i=s,j=e-1;i<j;i++,j--)[a[i],a[j]]=[a[j],a[i]];
      run.d=1;
    }
    runs.push(run);s=e;
  }
  if(runs.length===1 && runs[0].d===-1)a.reverse();
  function merge(group) {
    const cursors=group.map(r=>r.d===1?r.s:r.e-1);
    const valid=i=>i>=0 && cursors[i]>=group[i].s && cursors[i]<group[i].e;
    let size=1;while(size<group.length)size*=2;
    const tree=Array(size*2).fill(-1);
    const winner=(i,j)=>{
      if(!valid(i))return valid(j)?j:-1;
      if(!valid(j))return i;
      return a[cursors[i]]<=a[cursors[j]]?i:j;
    };
    for(let i=0;i<group.length;i++)tree[size+i]=i;
    for(let i=size-1;i>0;i--)tree[i]=winner(tree[2*i],tree[2*i+1]);
    const output=[];
    while(tree[1]>=0) {
      const w=tree[1];output.push(a[cursors[w]]);cursors[w]+=group[w].d;
      let t=size+w;tree[t]=valid(w)?w:-1;
      for(t=Math.floor(t/2);t>0;t=Math.floor(t/2))tree[t]=winner(tree[2*t],tree[2*t+1]);
    }
    const s=group[0].s,e=group.at(-1).e;
    for(let i=0;i<output.length;i++)a[s+i]=output[i];
    return {s,e,d:1};
  }
  let active=runs;
  if(version===1) {
    while(active.length>1)active=[merge(active.slice(0,2)),...active.slice(2)];
  } else {
    while(active.length>1) {
      const width=version===5?active.length:version===4?4:2,next=[];
      for(let i=0;i<active.length;i+=width) {
        const group=active.slice(i,i+width);
        next.push(group.length===1?group[0]:merge(group));
      }
      active=next;
    }
  }
  return a;
}

export function timed(request) {
  const {values,version,warmup=1}=request;
  const metadata={node:process.version,v8:process.versions.v8,clock:'node:perf_hooks performance.now; elapsed ms converted to ns',memory_bytes:null};
  if(!values.every(Number.isSafeInteger))return {...metadata,status:'skipped',execution_ns:null,reason:'Input outside exact JavaScript safe-integer domain'};
  if(version===1 && values.length>2000)return {...metadata,status:'skipped',execution_ns:null,reason:'V1 quadratic reference guard: n > 2000'};
  const sort=version===0?xs=>[...xs].sort((a,b)=>a-b):xs=>inflectionSort(xs,version);
  const expected=[...values].sort((a,b)=>a-b), original=[...values];
  const verify=output=>{
    if(output.length!==expected.length || output.some((v,i)=>v!==expected[i]) || values.some((v,i)=>v!==original[i]))throw Error('Sort correctness/input mutation mismatch');
  };
  for(let i=0;i<warmup;i++)verify(sort(values));
  const copyStart=performance.now(), working=[...values],copy_ns=(performance.now()-copyStart)*1e6;
  if(global.gc)global.gc();
  const start=performance.now(),output=sort(working),execution_ns=(performance.now()-start)*1e6;
  verify(output);
  if(working.some((v,i)=>v!==original[i]))throw Error('Timed input mutated');
  return {...metadata,status:'ok',execution_ns,copy_ns,correctness:true,output};
}

if(process.argv[2]==='--worker' && import.meta.url===pathToFileURL(process.argv[1]).href) {
  try {console.log(JSON.stringify(timed(JSON.parse(readFileSync(0,'utf8')))));}
  catch(error){console.error(error.stack);process.exitCode=1;}
}
