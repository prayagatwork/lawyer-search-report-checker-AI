const $ = id => document.getElementById(id);
let activeReview = null, signedIn = false, busy = false;
const labels = {receiving:'Receiving',queued:'Queued',extracting:'Reading PDF',reviewing:'AI reviewing',writing:'Saving reports',issues_found:'Issues flagged',no_issues_flagged:'No issues flagged',incomplete:'Review incomplete',failed:'Failed',interrupted:'Interrupted'};
function element(tag, text, cls) {const el=document.createElement(tag);if(text!==undefined)el.textContent=text;if(cls)el.className=cls;return el;}
async function api(path, options={}) {
  const response=await fetch(path,{...options,headers:{'X-Legal-Review':'1',...(options.headers||{})}});
  let body;try{body=await response.json();}catch{throw new Error('The host returned an unreadable response. Try again.');}
  if(!response.ok){if(response.status===401 && path!=='/api/login')showLogin();throw new Error(body.error||'Request failed.');}return body;
}
function error(message){$('global-error').textContent=message;$('global-error').classList.toggle('hidden',!message);}
function showLogin(){signedIn=false;$('workspace').classList.add('hidden');$('logout').classList.add('hidden');$('login-panel').classList.remove('hidden');$('employee').textContent='';}
async function enter(employee){signedIn=true;$('employee').textContent=employee;$('workspace').classList.remove('hidden');$('logout').classList.remove('hidden');$('login-panel').classList.add('hidden');await refresh();}
$('login-form').addEventListener('submit',async e=>{e.preventDefault();try{const r=await api('/api/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({employee:$('name').value,password:$('password').value})});$('password').value='';$('login-error').textContent='';await enter(r.employee);}catch(err){$('login-error').textContent=err.message;}});
$('logout').addEventListener('click',async()=>{try{await api('/api/logout',{method:'POST'});activeReview=null;showLogin();}catch(err){error(err.message);}});
$('pdf').addEventListener('change',()=>{$('file-label').textContent=$('pdf').files[0]?.name||'Choose a draft legal report';});
$('upload-form').addEventListener('submit',async e=>{e.preventDefault();const file=$('pdf').files[0];if(!file)return;if(file.size>30*1024*1024){error('Choose a PDF under 30 MB.');return;}$('upload-button').disabled=true;error('');try{const data=new FormData();data.append('pdf',file);data.append('reference',$('reference').value);const job=await api('/api/reviews',{method:'POST',body:data});$('upload-form').reset();$('file-label').textContent='Choose a draft legal report';await refresh();await openReview(job.id,true);}catch(err){error(err.message);}finally{$('upload-button').disabled=false;}});
function fileLink(id,name,label,page){const a=element('a',label);a.href=`/api/reviews/${id}/files/${name}${page?'#page='+page:'?download=1'}`;if(page){a.target='_blank';a.rel='noopener';}return a;}
async function refresh(){if(!signedIn||busy)return;busy=true;try{const [status, jobs]=await Promise.all([api('/api/status'),api('/api/reviews')]);$('ai-state').textContent=status.ai.message;$('ai-model').textContent=`${status.ai.model} · ${status.queued} queued`;$('ai-light').classList.toggle('ready',status.ai.ready);$('folder-label').textContent=`Reports saved in: ${status.storage_dir}`;$('reviews').replaceChildren();if(!jobs.reviews.length)$('reviews').append(element('p','Your uploaded reports will appear here.','empty'));for(const job of jobs.reviews){const row=element('div',undefined,'review-row');const description=element('div');description.append(element('strong',job.reference||job.filename));description.append(element('small',`${job.employee} · ${new Date(job.created_at).toLocaleString()} · ${job.filename}`));const button=element('button','Open review','quiet');button.addEventListener('click',()=>openReview(job.id,true).catch(err=>error(err.message)));row.append(description,element('span',labels[job.status]||job.status,'badge '+job.status),button);$('reviews').append(row);}if(activeReview)await openReview(activeReview,false);}catch(err){error(err.message);}finally{busy=false;}}
async function openReview(id,scroll=false){
  const job=await api('/api/reviews/'+id);
  activeReview=id;
  $('detail').classList.remove('hidden');
  $('detail-title').textContent=job.reference||job.filename;
  const elapsed=job.ai_seconds===undefined?'':` · AI time: ${Math.round(job.ai_seconds/60)} min`;
  $('detail-status').textContent=`${labels[job.status]||job.status} · ${job.message}${elapsed}`;
  $('downloads').replaceChildren(fileLink(id,'original.pdf','Original PDF',1));
  $('findings').replaceChildren();
  $('coverage').replaceChildren();
  $('coverage').classList.add('hidden');
  $('detail-actions').replaceChildren();
  const result=job.result||job.preliminary_result;
  if(result){
    const preliminary=Boolean(result.preliminary);
    if(preliminary){
      $('downloads').append(fileLink(id,'preliminary_report.pdf','Preliminary one-page summary'),
        fileLink(id,'preliminary_details.pdf','Preliminary findings with evidence'));
      $('findings').append(element('p','Preliminary findings only. The full AI review has not completed.','preliminary-notice'));
    }else{
      $('downloads').append(fileLink(id,'discrepancy_report.pdf','One-page summary'),
        fileLink(id,'detailed_report.pdf','Full discrepancy report'),fileLink(id,'findings.json','Findings JSON'));
    }
    if(result.warnings.length){
      $('coverage').classList.remove('hidden');
      $('coverage').append(element('strong',preliminary?'Preliminary review status':'Coverage notes'));
      const list=element('ul');
      for(const warning of result.warnings)list.append(element('li',warning));
      $('coverage').append(list);
    }
    for(const finding of result.findings){
      const block=element('article',undefined,'finding');
      block.append(element('span',`${finding.id} · ${finding.severity}`,'badge '+finding.severity),
        element('h3',finding.title),element('p',finding.explanation));
      for(const ev of finding.evidence){
        const quote=element('blockquote');
        quote.append(fileLink(id,'original.pdf',`Original PDF · page ${ev.page}${ev.ocr?' · OCR':''}`,ev.page),
          element('span',ev.quote));
        block.append(quote);
      }
      block.append(element('p','Action: '+finding.action));
      $('findings').append(block);
    }
    if(!result.findings.length)$('findings').append(element('p',preliminary?
      'The document checks flagged no issues so far. AI analysis is still pending.':
      'No issues were flagged. This does not prove that the report is error-free; review the original and any coverage notes.'));
  }
  if(['incomplete','failed','interrupted'].includes(job.status)){
    const retry=element('button','Retry review','quiet inline-action');
    retry.addEventListener('click',async()=>{retry.disabled=true;try{
      await api('/api/reviews/'+id+'/retry',{method:'POST'});await refresh();
    }catch(err){error(err.message);retry.disabled=false;}});
    $('detail-actions').append(retry);
  }
  if(scroll)$('detail').scrollIntoView({behavior:'smooth',block:'start'});
}
$('refresh').addEventListener('click',refresh);$('close-detail').addEventListener('click',()=>{activeReview=null;$('detail').classList.add('hidden');});
setInterval(()=>{if(signedIn&&!document.hidden)refresh();},5000);
api('/api/session').then(r=>enter(r.employee)).catch(()=>showLogin());
