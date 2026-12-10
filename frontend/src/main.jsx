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
const fileUrl=(id,kb,page)=>API+'/publications/'+encodeURIComponent(id)+'/file?knowledge_base_id='+encodeURIComponent(kb)+(page?'#page='+page:'');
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
 return <section className="chat"><header><div><small>RESEARCH LIBRARY</small><h1>Document management</h1></div><button disabled={busy} onClick={()=>refresh().catch(e=>setError(e.message))}>Refresh</button></header>
 <div className="conversation"><form className="uploadpanel" onSubmit={upload}><h2>Upload research documents</h2><p>Choose PDF files to store in your research library. Maximum 25 MB per file.</p><input aria-label="Choose PDF files" type="file" accept=".pdf,application/pdf" multiple disabled={busy} onChange={e=>setFiles(Array.from(e.target.files))}/><button disabled={busy||!files.length||!kb}>{busy?'Uploading…':'Upload documents'}</button></form>
 {message&&<p role="status">{message}</p>}{error&&<p role="alert">{error}</p>}
 <h2>Uploaded documents ({records.length})</h2><p className="hint">New uploads are processed automatically. Ready documents are available in the research assistant.</p>
 {records.map(d=><div className="uploadrecord" key={d.id}><strong>{d.filename}</strong><small>{d.pages} pages · {(d.size_bytes/1048576).toFixed(2)} MB · {new Date(d.uploaded_at).toLocaleString()}</small><span>Stored · {({pending:'Awaiting processing',extracting:'Extracting PDF text',chunking:'Creating research chunks',embedding:'Generating embeddings',ready:'Ready for research',failed:'Processing failed'})[d.processing_status]||d.processing_status}</span>{d.processing_status==='embedding'&&<><progress max={d.total_chunks||1} value={d.embedded_chunks}/><small>{d.embedded_chunks} / {d.total_chunks} passages processed</small></>}{d.error&&<p role="alert">{d.error}</p>}{['pending','failed'].includes(d.processing_status)&&<button onClick={()=>process(d)}>{d.processing_status==='failed'?'Retry processing':'Start processing'}</button>}</div>)}
 {!records.length&&<p>No uploaded documents yet.</p>}</div></section>
}
function App(){
 const [view,setView]=useState('chat');
 const [bases,setBases]=useState([]),[kb,setKb]=useState(''),[docs,setDocs]=useState([]),[selected,setSelected]=useState(null);
 const [question,setQuestion]=useState(''),[history,setHistory]=useState([]),[error,setError]=useState(''),[busy,setBusy]=useState(false),[loading,setLoading]=useState(true),[filter,setFilter]=useState(''),[pdf,setPdf]=useState(null);
 useEffect(()=>{request('/knowledge-bases').then(b=>{setBases(b);setKb(b[0]?.id||'');if(!b.length)setLoading(false)}).catch(e=>{setError(e.message);setLoading(false)})},[]);
 useEffect(()=>{
  if(!kb)return;
  let active=true;
  setLoading(true);setDocs([]);setSelected(null);setHistory([]);setPdf(null);setError('');
  request('/publications?knowledge_base_id='+encodeURIComponent(kb)).then(d=>{if(active)setDocs(d)}).catch(e=>{if(active)setError(e.message)}).finally(()=>{if(active)setLoading(false)});
  return ()=>{active=false};
 },[kb]);
 useEffect(()=>{if(!kb)return;let active=true;const poll=()=>{request('/publications?knowledge_base_id='+encodeURIComponent(kb)).then(d=>{if(active)setDocs(d)}).catch(()=>{});request('/knowledge-bases').then(b=>{if(active)setBases(b)}).catch(()=>{})};poll();const timer=setInterval(poll,5000);return()=>{active=false;clearInterval(timer)}},[kb]);
 const ids=selected??docs.map(d=>d.id);
 async function submit(e){
  e.preventDefault();const q=question.trim();if(!q||busy||loading||!ids.length)return;
  setBusy(true);setError('');setQuestion('');
  try{
   const result=await request('/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:q,knowledge_base_id:kb,document_ids:selected,mode:'hybrid'})});
   setHistory(h=>[...h,{question:q,result,kb}]);
  }catch(e){setError(e.message);setQuestion(q)}finally{setBusy(false)}
 }
 return <main className="workspace">
 <aside className="sidebar"><div className="brand">ResearchOS <small>RESEARCH WORKSPACE</small></div>
 <div className="selection"><button disabled={busy} onClick={()=>setView("chat")}>Research assistant</button><button disabled={busy} onClick={()=>setView("documents")}>Documents</button></div>
 <label>Knowledge base<select value={kb} disabled={busy||loading} onChange={e=>setKb(e.target.value)}>{bases.map(b=><option key={b.id} value={b.id}>{b.name} ({b.publication_count})</option>)}</select></label>
 <h2>Publications <span>{ids.length}/{docs.length}</span></h2>
 <input placeholder="Search publications" value={filter} onChange={e=>setFilter(e.target.value)}/>
 <div className="selection"><button disabled={busy||loading} onClick={()=>setSelected(null)}>Select all</button><button disabled={busy||loading} onClick={()=>setSelected([])}>Clear</button></div>
 <div className="documents">{docs.filter(d=>(d.title+' '+d.filename).toLowerCase().includes(filter.toLowerCase())).map(d=><div className="document" key={d.id}><input type="checkbox" aria-label={'Select '+d.title} checked={ids.includes(d.id)} disabled={busy} onChange={e=>setSelected(e.target.checked?[...ids,d.id]:ids.filter(id=>id!==d.id))}/><div><button className="doclink" onClick={()=>setPdf({url:fileUrl(d.id,kb),title:d.title})}>{d.title}</button><small>{d.pages} pages</small></div></div>)}</div>
 <p className="hint">Select the publications you want to explore.</p></aside>
 {view==="documents"?<DocumentDashboard key={kb} kb={kb}/>:<section className="chat"><header><div><small>SCIENTIFIC QUESTION ANSWERING</small><h1>Research assistant</h1></div><button disabled={busy} onClick={()=>{setHistory([]);setPdf(null)}}>New chat</button></header>
 <div className="conversation" aria-live="polite">{!history.length&&!busy&&<div className="empty"><h2>Explore your research</h2><p>Ask a question about the selected publications. Answers include original quotations and page citations.</p></div>}
 {history.map((h,i)=><article key={i}><div className="question">{h.question}</div><div className="answer"><small>RESEARCHOS</small><p>{h.result.answer}</p>{h.result.claims.map((c,j)=><details key={j}><summary>Evidence {j+1} · Page {c.citation.page}</summary><p>{c.claim}</p><blockquote>{c.quote}</blockquote><button className="doclink" onClick={()=>setPdf({url:fileUrl(c.citation.document_id,h.kb,c.citation.page),title:c.citation.title||c.citation.filename})}>{c.citation.title||c.citation.filename} · Page {c.citation.page}</button></details>)}</div></article>)}
 {busy&&<p role="status">Retrieving and verifying scientific evidence… This may take a few minutes.</p>}{error&&<p role="alert">{error}</p>}</div>
 <form onSubmit={submit}><textarea required maxLength={4000} value={question} onChange={e=>setQuestion(e.target.value)} placeholder="Ask a research question…" disabled={busy}/><div className="formfooter"><small>{ids.length} publications selected · Questions are independent</small><button disabled={busy||loading||!ids.length||!question.trim()}>{busy?'Processing…':'Ask ResearchOS'}</button></div></form></section>}
 {view==="chat"&&pdf&&<aside className="viewer"><header><strong>{pdf.title}</strong><button onClick={()=>setPdf(null)}>Close</button></header><a href={pdf.url} target="_blank" rel="noreferrer">Open PDF in new tab</a><iframe title="Original research PDF" src={pdf.url}/></aside>}
 </main>
}
createRoot(document.getElementById('root')).render(<App/>);
