import React,{useState,useEffect} from 'react';
import {createRoot} from 'react-dom/client';
import './style.css';
const API=import.meta.env.VITE_API_URL||'http://localhost:8000';
async function request(path,options){
 const r=await fetch(API+path,options);
 const data=await r.json();
 if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:'Request failed');
 return data;
}
function DocumentDashboard({kb}){
 const [files,setFiles]=useState([]),[records,setRecords]=useState([]),[busy,setBusy]=useState(false),[error,setError]=useState(''),[message,setMessage]=useState('');
 const refresh=()=>request('/documents?knowledge_base_id='+encodeURIComponent(kb)).then(setRecords);
 useEffect(()=>{if(!kb)return;let active=true;const poll=()=>request('/documents?knowledge_base_id='+encodeURIComponent(kb)).then(d=>{if(active)setRecords(d)}).catch(e=>{if(active)setError(e.message)});poll();const timer=setInterval(poll,3000);return()=>{active=false;clearInterval(timer)}},[kb]);
 async function process(d){try{await request('/documents/'+encodeURIComponent(d.id)+'/process?knowledge_base_id='+encodeURIComponent(kb),{method:'POST'});await refresh()}catch(e){setError(e.message)}}
 async function upload(e){
  e.preventDefault();if(!files.length||busy)return;
  setBusy(true);setError('');setMessage('');
  let done=0;const failures=[];
  try{
   for(const file of files){
    try{
     if(file.size>25*1024*1024)throw Error('Maximum PDF size is 25 MB');
     const body=new FormData();body.append('file',file);body.append('knowledge_base_id',kb);
     await request('/documents/upload',{method:'POST',body});done++;
    }catch(err){failures.push(file.name+': '+err.message)}
   }
   setMessage(done+' of '+files.length+' documents stored or already present.');
   setError(failures.join(' | '));await refresh();
  }catch(err){setError(err.message)}finally{setBusy(false)}
 }
 return <section className="ingestion-dashboard"><header><div><small>RESEARCH LIBRARY</small><h1>Document ingestion dashboard</h1></div><button disabled={busy} onClick={()=>refresh().catch(e=>setError(e.message))}>Refresh</button></header>
 <div className="conversation"><form className="uploadpanel" onSubmit={upload}><h2>Upload research documents</h2><p>Choose PDF files to store in your research library. Maximum 25 MB per file.</p><input aria-label="Choose PDF files" type="file" accept=".pdf,application/pdf" multiple disabled={busy} onChange={e=>setFiles(Array.from(e.target.files))}/><button disabled={busy||!files.length||!kb}>{busy?'Uploading…':'Upload documents'}</button></form>
 {message&&<p role="status">{message}</p>}{error&&<p role="alert">{error}</p>}
 <h2>Uploaded documents ({records.length})</h2><p className="hint">New uploads are automatically extracted, chunked and embedded.</p>
 {records.map(d=><div className="uploadrecord" key={d.id}><strong>{d.filename}</strong><small>{d.pages} pages · {(d.size_bytes/1048576).toFixed(2)} MB · {new Date(d.uploaded_at).toLocaleString()}</small><span>Stored · {({pending:'Awaiting processing',extracting:'Extracting PDF text',chunking:'Creating research chunks',embedding:'Generating embeddings',ready:'Embeddings stored successfully',failed:'Processing failed'})[d.processing_status]||d.processing_status}</span><ol className="ingestion-steps">{['Stored in S3','Extract PDF text','Create research chunks','Generate and store embeddings'].map((label,i)=>{const stage=({pending:0,extracting:1,chunking:2,embedding:3,ready:4})[d.processing_status]??0;return <li key={label} className={i<stage||i===0?'complete':i===stage&&d.processing_status!=='failed'?'current':''}>{label} — {i===0||i<stage?'Completed':i===stage&&d.processing_status!=='failed'?'In progress':'Pending'}</li>})}</ol>{d.processing_status==='embedding'&&<><progress max={d.total_chunks||1} value={d.embedded_chunks}/><small>{d.embedded_chunks} / {d.total_chunks} embeddings stored</small></>}{d.error&&<p role="alert">{d.error}</p>}{['pending','failed'].includes(d.processing_status)&&<button onClick={()=>process(d)}>{d.processing_status==='failed'?'Retry processing':'Start processing'}</button>}</div>)}
 {!records.length&&<p>No uploaded documents yet.</p>}</div></section>
}
function App(){
 const [kb,setKb]=useState(''),[error,setError]=useState('');
 useEffect(()=>{request('/knowledge-bases').then(b=>{const target=b.find(x=>x.id===(import.meta.env.VITE_KNOWLEDGE_BASE_ID||'cardiovascular_kb_001'));if(!target)throw Error('Configured knowledge base not found');setKb(target.id)}).catch(e=>setError(e.message))},[]);
 return <main className="ingestion-shell"><div className="brand">ResearchOS <small>DOCUMENT PROCESSING</small></div>{error?<p role="alert">{error}</p>:kb?<DocumentDashboard kb={kb}/>:<p role="status">Connecting to research library…</p>}</main>
}
createRoot(document.getElementById('root')).render(<App/>);
