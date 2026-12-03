const $ = id => document.getElementById(id);
const token = document.querySelector('meta[name="review-token"]').content;
const labels = {anger:'화남',disgust:'혐오',fear:'두려움',joy:'기쁨',neutral:'무표정',sad:'슬픔',surprise:'놀람'};
const reasons = {
  noFace:'얼굴 영역을 찾지 못했어요. 얼굴 각도·가림·크기 때문에 놓칠 수 있어요.',
  multiFace:'얼굴이 여러 개 보여요. 한 사람만 나온 사진인지 확인해 주세요.',
  fileError:'사진 파일을 읽지 못했어요.', detectError:'얼굴 검출 중 오류가 났어요.',
  inferenceError:'얼굴은 찾았지만 감정 분석을 마치지 못했어요.',
  lowConfidence:'AI 추천 점수가 낮아요. 사진을 직접 확인해 주세요.',
  mismatch:'목표 감정과 AI 추천이 달라요.', noIntended:'목표 감정이 아직 없어요.',
  notAnalyzed:'아직 AI로 분석하지 않은 사진이에요.'
};
let state = {photos:[],job:{}}, selected = null, uploading = false, saving = false;
let lastJobRunning = false, announcedError = null, poll = null;
const drafts = new Map();
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const displayName = value => String(value).normalize('NFC');
const getPhoto = () => state.photos.find(p => p.id === selected);
// 저장된 검수 결과를 우선하고, 미확정 사진에서는 추천만 미리 선택한다.
// 최종 확정은 사용자가 검수 저장을 누를 때에만 이루어진다.
const defaultTag = record => record.confirmedTag || record.aiTag || null;

function notice(message, kind='success') {
  $('notice').hidden = !message;
  $('notice').className = 'notice ' + kind;
  $('notice').textContent = message;
}
async function api(path, data, raw=false) {
  const options = data === undefined ? {} : {method:'POST',headers:{'X-Review-Token':token,'Content-Type':raw?'application/octet-stream':'application/json'},body:raw?data:JSON.stringify(data)};
  const response = await fetch(path, options);
  const result = await response.json();
  if (!response.ok) {
    if (response.status === 409 && path.startsWith('/api/review/')) {
      const current = await api('/api/state');
      state = current;
      // 입력 중인 내용을 남겨 두고 최신 버전을 확인한 뒤 다시 저장하도록 한다.
      const photo = getPhoto(), draft = drafts.get(selected);
      if (photo && draft) draft.version = photo.version;
      render();
    }
    throw new Error(result.error || '작업을 마치지 못했어요. 다시 시도해 주세요.');
  }
  return result;
}
function capture() {
  const photo = getPhoto();
  if (!photo) return;
  const checked = document.querySelector('input[name="emotion"]:checked');
  const previous = drafts.get(selected);
  const draft={version:previous?.version ?? photo.version,intended:$('intended').value || null,
    tag:checked?.value || null,note:$('note').value};
  const r=photo.record;
  if(draft.intended===r.intended && draft.tag===defaultTag(r) && draft.note===(r.reviewNote || '')) drafts.delete(selected);
  else drafts.set(selected,draft);
}
function filtered() {
  const query = $('search').value.trim().normalize('NFC').toLocaleLowerCase();
  return state.photos.filter(p => {
    const r=p.record, tag=r.confirmedTag, f=$('filter').value;
    return (!query || displayName(r.file).toLocaleLowerCase().includes(query)) &&
      (f==='all' || (f==='pending'&&!tag) || (f==='flagged'&&p.analyzed&&r.aiNeedsReview) ||
       (f==='done'&&tag&&tag!=='reject') || (f==='reject'&&tag==='reject'));
  });
}
function badge(photo) {
  const tag = photo.record.confirmedTag;
  return tag==='reject'?'사용하지 않음':tag?`✓ ${labels[tag]} 확정`:photo.analyzed?'검수 기다림':'분석 전';
}
function renderList() {
  const photos = filtered();
  $('visible-count').textContent = `${photos.length}장`;
  $('photo-list').innerHTML = photos.length ? photos.map(p => `<button class="photo-item ${p.id===selected?'selected':''}" data-photo="${p.id}" aria-pressed="${p.id===selected}"><img src="/api/image/${p.id}" alt="" loading="lazy"><span><strong title="${esc(displayName(p.record.file))}">${esc(displayName(p.record.file))}</strong><small>${esc(badge(p))}</small></span></button>`).join('') : `<p class="list-empty">${state.photos.length?'조건에 맞는 사진이 없어요.':'아직 사진이 없어요.<br>사진을 추가해 주세요.'}</p>`;
}
function renderAI(photo) {
  if (!photo) {
    $('ai-result').innerHTML = '<p class="muted">사진을 올린 뒤 AI 분석을 눌러 보세요.<br>분석 전에도 직접 검수할 수 있어요.</p>';
    return;
  }
  const r=photo.record;
  if (!r.aiScores) {
    const description = photo.analyzed ? (reasons[r.error] || 'AI 추천 결과가 없어요.') : reasons.notAnalyzed;
    $('ai-result').innerHTML = `<div class="ai-empty"><strong>${photo.analyzed?'사진을 직접 확인해 주세요':'AI 분석 전'}</strong>${esc(description)}</div><p class="muted">아래에서 최종 감정을 직접 고를 수 있어요.</p>`;
    return;
  }
  const sorted=Object.entries(r.aiScores).sort((a,b)=>b[1]-a[1]);
  $('ai-result').innerHTML = `<div class="ai-tag"><strong>${esc(labels[r.aiTag])}</strong><span>AI 추천 · 확정 전</span></div>`+
    sorted.map(([key,value])=>`<div class="score-row ${key===r.aiTag?'top':''}"><span>${esc(labels[key])}</span><progress max="1" value="${Number(value)}" aria-label="${esc(labels[key])} 추천 점수"></progress><span>${Math.round(value*100)}%</span></div>`).join('')+
    (r.reviewReasons.length ? `<p class="reasons">${r.reviewReasons.map(code=>esc(reasons[code] || code)).join('<br>')}</p>`:'')+
    '<p class="muted">점수는 표정 추천값이며, 학습 난이도가 아니에요.</p>';
}
function renderDetail() {
  const photo=getPhoto(), photos=filtered(), index=photos.findIndex(p=>p.id===selected);
  $('photo-details').hidden=!photo;
  $('empty-photo').hidden=!!photo;
  $('photo-image').hidden=!photo;
  $('emotion-options').disabled=!photo || saving;
  $('note').disabled=!photo || saving;
  $('save-review').disabled=!photo || saving;
  $('retry-analysis').disabled=!photo || !!state.job.running;
  $('unconfirm').hidden=!photo?.record.confirmedTag;
  if (!photo) { $('photo-image').removeAttribute('src'); $('photo-position').textContent=''; renderAI(null); return; }
  const r=photo.record, draft=drafts.get(selected) || {version:photo.version,tag:defaultTag(r),intended:r.intended,note:r.reviewNote||''};
  const imagePath='/api/image/'+photo.id;
  if ($('photo-image').getAttribute('src')!==imagePath) $('photo-image').src=imagePath;
  $('photo-image').alt=displayName(r.file)+' 검수 사진';
  $('file-name').textContent=displayName(r.file);
  $('review-badge').textContent=badge(photo);
  $('photo-position').textContent=index>=0?`${index+1} / ${photos.length}`:'';
  $('previous').disabled=index<=0;
  $('next').disabled=index<0 || index>=photos.length-1;
  $('intended').value=draft.intended || '';
  $('note').value=draft.note;
  document.querySelectorAll('input[name="emotion"]').forEach(input=>{input.checked=input.value===draft.tag;});
  $('saved-info').textContent=r.confirmedTag?`${r.confirmedBy} · ${new Date(r.confirmedAt).toLocaleString('ko-KR')} 저장`:'AI 추천은 자동으로 확정되지 않아요.';
  renderAI(photo);
}
function render() {
  const photos=state.photos, done=photos.filter(p=>p.record.confirmedTag && p.record.confirmedTag!=='reject').length;
  $('count-all').textContent=photos.length;
  $('count-done').textContent=done;
  $('count-pending').textContent=photos.filter(p=>!p.record.confirmedTag).length;
  $('count-reject').textContent=photos.filter(p=>p.record.confirmedTag==='reject').length;
  $('analyze-button').disabled=uploading || !!state.job.running || !photos.some(p=>!p.analyzed);
  $('upload-button').disabled=uploading;
  $('upload-button').lastChild.textContent=uploading?' 올리는 중…':'사진 추가';
  $('job-box').hidden=!state.job.running;
  $('job-title').textContent=state.job.message || '분석 준비 중';
  $('job-count').textContent=`${state.job.done || 0} / ${state.job.total || 0}`;
  $('job-progress').max=state.job.total || 1;
  $('job-progress').value=state.job.done || 0;
  const missing=!state.dependenciesReady;
  $('model-notice').hidden=!missing;
  $('model-notice').textContent=missing?`AI 분석 도구는 첫 설치가 필요해요. 사진 검수·저장은 지금 사용할 수 있어요.${state.freeMB<3000?' 현재 저장 공간이 부족해요. 모델 설치 전 여유 공간을 확보해 주세요.':''}`:'';
  renderList(); renderDetail();
}
async function refresh() {
  state=await api('/api/state');
  if (!selected && state.photos.length) selected=state.photos[0].id;
  render();
  if (state.job.error && state.job.error!==announcedError) {notice(state.job.error,'error');announcedError=state.job.error;}
  else if (lastJobRunning && !state.job.running && !state.job.error) notice(state.job.message);
  lastJobRunning=state.job.running;
  clearTimeout(poll);
  if (state.job.running) poll=setTimeout(()=>refresh().catch(e=>notice(e.message,'error')),1200);
}
async function upload(files) {
  if (uploading) return;
  capture();uploading=true;render();
  let first=null, count=0;const failed=[];
  try {
    for (const file of files) {
      try {
        if (file.size>25*1024*1024) throw new Error(`${file.name}: 25MB를 넘는 사진이에요.`);
        const added=await api('/api/photos?name='+encodeURIComponent(file.name),file,true);
        first ||= added.id;count++;
      } catch(error) {failed.push(error.message);}
    }
    if (first) selected=first;
    await refresh();
    notice(`${count}장을 추가했어요.${failed.length?' '+failed.join(' '):' AI 분석을 하거나 직접 검수를 시작해 주세요.'}`,failed.length?'error':'success');
  } finally {uploading=false;$('file-input').value='';render();}
}
async function analyze(id=null) {
  capture();
  try {announcedError=null;notice('');await api('/api/analyze',{id});await refresh();}
  catch(error){notice(error.message,'error');}
}
async function save(action='review') {
  capture();const photo=getPhoto();if(!photo || saving)return;
  const draft=drafts.get(selected) || {version:photo.version,intended:photo.record.intended,tag:defaultTag(photo.record),note:photo.record.reviewNote || ''}, current=selected;
  if(action==='review' && !draft.tag){notice('최종 감정 또는 사용하지 않음을 골라 주세요.','error');return;}
  saving=true;renderDetail();
  try {
    const before=filtered(), index=before.findIndex(p=>p.id===current);
    const updated=await api('/api/review/'+current,{...draft,reviewer:$('reviewer').value,action});
    state.photos=state.photos.map(p=>p.id===current?updated:p);drafts.delete(current);
    if(action==='intended' && (draft.tag!==defaultTag(updated.record) || draft.note!==(updated.record.reviewNote || ''))) drafts.set(current,{...draft,version:updated.version});
    if(action==='review') {
      const visible=filtered();
      const next=before.slice(index+1).find(p=>visible.some(v=>v.id===p.id));
      selected=next?.id || (visible.some(p=>p.id===current)?current:visible[0]?.id) || null;
    }
    notice(action==='review'?'검수 내용을 이 컴퓨터에 저장했어요.':action==='intended'?'목표 감정을 저장했어요.':'확정을 취소했어요. 다시 검수할 수 있어요.');
    try{localStorage.setItem('maeum.photoReview.reviewer',$('reviewer').value);}catch{}
  } catch(error){notice(error.message,'error');}
  finally{saving=false;render();}
}
function move(delta) {
  capture();const photos=filtered(), index=photos.findIndex(p=>p.id===selected), next=photos[index+delta];
  if(next){selected=next.id;render();}
}
const options=Object.entries(labels);
$('intended').innerHTML='<option value="">모름 / 미설정</option>'+options.map(([key,label])=>`<option value="${key}">${label}</option>`).join('');
$('emotion-grid').innerHTML=[...options,['reject','사용 안 함']].map(([key,label])=>`<label class="emotion-option"><input type="radio" name="emotion" value="${key}"><span>${label}</span></label>`).join('');
try{$('reviewer').value=localStorage.getItem('maeum.photoReview.reviewer') || '';}catch{}
$('upload-button').onclick=$('empty-upload').onclick=()=>$('file-input').click();
$('file-input').onchange=event=>upload([...event.target.files]).catch(e=>notice(e.message,'error'));
$('analyze-button').onclick=()=>analyze();
$('retry-analysis').onclick=()=>analyze(selected);
$('review-form').onsubmit=event=>{event.preventDefault();save();};
$('unconfirm').onclick=()=>save('unconfirm');
$('save-intended').onclick=()=>save('intended');
$('previous').onclick=()=>move(-1);$('next').onclick=()=>move(1);
$('photo-list').onclick=event=>{const item=event.target.closest('[data-photo]');if(item){capture();selected=item.dataset.photo;render();}};
for(const id of ['search','filter']) $(id).addEventListener(id==='search'?'input':'change',()=>{capture();const photos=filtered();if(!photos.some(p=>p.id===selected))selected=photos[0]?.id || null;render();});
for(const id of ['emotion-options','note','intended']) $(id).addEventListener('input',capture);
const drop=$('drop-zone');
for(const event of ['dragover','dragenter']) drop.addEventListener(event,e=>{e.preventDefault();drop.classList.add('drag');});
for(const event of ['dragleave','drop']) drop.addEventListener(event,e=>{e.preventDefault();drop.classList.remove('drag');});
drop.addEventListener('drop',e=>upload([...e.dataTransfer.files]).catch(error=>notice(error.message,'error')));
window.addEventListener('beforeunload',event=>{if(drafts.size){event.preventDefault();event.returnValue='';}});
refresh().catch(error=>notice('페이지를 불러오지 못했어요. 실행 창이 켜져 있는지 확인해 주세요. '+error.message,'error'));
