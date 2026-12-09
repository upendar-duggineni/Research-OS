import React,{useState,useEffect} from 'react';
import {createRoot} from 'react-dom/client';
import './style.css';
const API=import.meta.env.VITE_API_URL||'http://localhost:8000';
async function request(path,options){const r=await fetch(API+path,options);const data=await r.json();if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:'Request failed');return data;}
function App(){
 const [docs,setDocs]=useState([]),[question,setQuestion]=useState(''),[result,setResult]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),[filter,setFilter]=useState('');
 const refresh=()=>request('/publications').then(setDocs);
 useEffect(()=>{refresh().catch(e=>setError(e.message))},[]);
 async function run(fn){setBusy(true);setError('');try{await fn()}catch(e){setError(e.message)}finally{setBusy(false)}}
 return <main><header><small>RESEARCH WORKSPACE</small><h1>ResearchOS</h1><p>Evidence-grounded publication analysis</p></header>
 {error&&<p role="alert">{error}</p>}
 <section><h2>Knowledge base · {docs.length} publications</h2><input aria-label="Upload publication" type="file" accept=".pdf,.xml" disabled={busy} onChange={e=>{const f=e.target.files[0];if(f)run(async()=>{const body=new FormData();body.append('file',f);await request('/publications',{method:'POST',body});await refresh()})}}/>
 <input placeholder="Filter publications" value={filter} onChange={e=>setFilter(e.target.value)}/>
 <ul>{docs.filter(d=>d.filename.toLowerCase().includes(filter.toLowerCase())).map(d=><li key={d.id}><a href={API+'/publications/'+d.id+'/file'}>{d.filename}</a> · {d.pages} sections · {d.status}</li>)}</ul></section>
 <section><h2>Ask your publications</h2><form onSubmit={e=>{e.preventDefault();run(async()=>{setResult(null);setResult(await request('/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question})}))})}}><textarea required value={question} onChange={e=>setQuestion(e.target.value)} placeholder="Ask a research question in your own words"/><button disabled={busy}>{busy?'Processing…':'Ask ResearchOS'}</button></form>
 {result&&<div>{result.status==='insufficient_evidence'?<p>Insufficient verified evidence in the knowledge base.</p>:result.claims.map((c,i)=><article key={i}><p>{c.text}</p>{c.evidence.map((s,j)=><blockquote key={j}>{s.quote}<footer><a href={API+'/publications/'+s.document_id+'/file'}>{docs.find(d=>d.id===s.document_id)?.filename||s.document_id}</a> · {s.locator}</footer></blockquote>)}</article>)}</div>}</section></main>
}
createRoot(document.getElementById('root')).render(<App/>);
