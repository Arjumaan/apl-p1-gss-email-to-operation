// Audit-only SQLite read; no credentials or full execution payloads are printed.
const {DatabaseSync}=require('node:sqlite');
const db=new DatabaseSync('/home/node/.n8n/database.sqlite',{readOnly:true});
function decode(raw){
 const a=JSON.parse(raw);if(!Array.isArray(a))return a;
 const seen=new Map();
 function ref(i){if(seen.has(i))return seen.get(i);const n=a[i];if(!n||typeof n!=='object')return n;
  const out=Array.isArray(n)?[]:{};seen.set(i,out);
  for(const [k,v]of Object.entries(n))out[k]=typeof v==='string'?ref(Number(v)):v;return out;}
 return ref(0);
}
const recent=db.prepare('select id,status,workflowId,startedAt,stoppedAt from execution_entity order by id desc limit 100').all();
const failed=[];
for(const row of recent.filter(r=>r.status==='error')){
 const entry=db.prepare('select data from execution_data where executionId=?').get(row.id);
 const result=decode(entry.data).resultData;
 const nodes=Object.entries(result.runData||{}).filter(([name,runs])=>runs.some(run=>run.error)).map(([name,runs])=>({node:name,message:runs.find(r=>r.error).error.message}));
 failed.push({...row,lastNode:result.lastNodeExecuted,message:result.error?.message,nodes});
}
console.log(JSON.stringify({workflows:db.prepare('select id,active from workflow_entity order by id').all(),recent_count:recent.length,statuses:recent.reduce((m,r)=>(m[r.status]=(m[r.status]||0)+1,m),{}),failed},null,2));
