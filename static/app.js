let state={bots:[],items:[],runs:[]}; const $=id=>document.getElementById(id); const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pages=['review','article-history','bots','settings','history'];
function showPage(){
 const requested=location.hash.slice(1);const active=pages.includes(requested)?requested:'review';
 for(const id of pages)$(id).hidden=id!==active;
 document.querySelectorAll('nav a[href^="#"]').forEach(link=>{if(link.getAttribute('href')==='#'+active)link.setAttribute('aria-current','page');else link.removeAttribute('aria-current')});
}
window.addEventListener('hashchange',showPage);showPage();
function tagEvidence(i){try{let data=JSON.parse(i.tag_evidence||'{}');return Object.entries(data).map(([tag,quote])=>esc(tag)+'：'+esc(quote)).join('；')}catch{return ''}}
function notice(s){$('notice').textContent=s;window.scrollTo({top:0,behavior:'smooth'})}
async function post(url,data={}){let r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});let j=await r.json();if(!r.ok)throw Error(j.error||'操作失敗');return j}
$('password-form')?.addEventListener('submit', async event => {
 event.preventDefault();
 const form = event.currentTarget;
 const button = form.querySelector('button');
 const status = $('password-result');
 $('password-login').hidden = true;
 if (form.elements.password.value !== form.elements.confirm.value) {
  status.textContent = '兩次輸入的新密碼不同。';
  form.elements.confirm.focus();
  return;
 }
 button.disabled = true;
 try {
  const response = await fetch(form.action, {
   method: 'POST', headers: {'Content-Type':'application/json'},
   body: JSON.stringify(Object.fromEntries(new FormData(form)))
  });
  const result = await response.json();
  if (response.ok) {
   form.reset();
   status.textContent = '管理密碼已更新。手機現在可以用新密碼登入。';
  } else {
   status.textContent = result.error;
   $('password-login').hidden = !(result.login || response.status === 401);
  }
 } catch {
  status.textContent = '未能確認儲存結果，請檢查網路連線。';
 } finally { button.disabled = false; }
});
function showKeyState(provider, field, saved) {
 const input = $(field);
 input.hidden = saved;
 input.disabled = saved;
 if (saved) input.value = '';
 $(provider+'-saved').hidden = !saved;
}

async function removeLocalKey(provider, button) {
 const name = provider === 'openai' ? 'OpenAI' : 'YouTube';
 if (!confirm(`要撤銷議題雷達站的 ${name} 金鑰嗎？所有 Bot 將停止使用這把金鑰。金鑰在供應商帳戶中仍然有效。`)) return;
 button.disabled = true;
 try {
  await post('/api/settings/keys/'+provider+'/remove');
  await load();
  notice(name+' 本站金鑰已撤銷，可以重新輸入。');
 } catch (error) {
  notice(error.message);
 } finally {
  button.disabled = false;
 }
}
async function load(){let sel=$('filter').value;state=await (await fetch('/api/state')).json();$('filter').innerHTML=state.bots.map(b=>`<option value="${b.id}">${esc(b.name)}</option>`).join('');if(state.bots.some(b=>String(b.id)===sel))$('filter').value=sel;$('historyFilter').innerHTML=$('filter').innerHTML;$('historyFilter').value=$('filter').value;showKeyState('openai','key',state.has_key);showKeyState('youtube','youtube_key',state.has_youtube_key);showSavedModel(state.model);showDigestMix();render()}
function renderCard(item) {
 const {id, status} = item;
 const labels = {pending:'待審核', approved:'已核准', rejected:'已排除'};
 const bot = state.bots.find(bot => bot.id === item.bot_id);
 const evidence = tagEvidence(item);
 const canSend = status === 'pending' && bot?.has_review_webhook;
 const tags = (item.tags || []).map(tag => `<span class="tag">${esc(tag)}</span>`).join('');
 return `<article class="card news">
  <div class="metadata"><span class="badge ${esc(status)}">${esc(labels[status])}</span><span>${esc(item.published)}</span></div>
  <h3>${esc(item.title)}</h3>
  <p class="abstract">${esc(item.summary)}</p>
  <div class="source"><a href="${esc(item.url)}" target="_blank" rel="noopener noreferrer">閱讀來源 ↗</a><span>${esc(item.basis)}</span></div>
  <div class="tags">${tags}</div>
  <details class="editor"><summary>編輯摘要與議題標籤</summary>
   <label>摘要<textarea id="item-${id}">${esc(item.summary)}</textarea></label>
   <button class="outline" onclick="saveItem(${id},'${esc(status)}')">儲存摘要</button>
   <label>議題標籤（以逗號分隔，最多 5 個）<input id="tags-${id}" value="${esc((item.tags||[]).join('、'))}"></label>
   <p class="muted">標籤依據：${esc(item.tag_source || '尚未標記')}${evidence ? ' · '+evidence : item.tag_source?.startsWith('AI') ? ' · 尚無逐項來源引文' : ''}</p>
   <button class="outline" onclick="saveTags(${id})">儲存標籤</button>
  </details>
  <div class="actions decisions">
   ${status !== 'approved' ? `<button onclick="saveItem(${id},'approved')">喜歡・核准</button>` : ''}
   ${status !== 'rejected' ? `<button class="outline" onclick="saveItem(${id},'rejected')">不喜歡・排除</button>` : ''}
   ${status !== 'pending' ? `<button class="quiet" onclick="saveItem(${id},'pending')">移回待審</button>` : ''}
   ${canSend ? `<button class="quiet" onclick="sendForReview(${item.bot_id},${id})">送至 LINE 審稿</button>` : ''}
  </div></article>`;
}
function render(){let id=Number($('filter').value);renderPreference(id);$('botlist').innerHTML=state.bots.length?state.bots.map(b=>`<div class="botrow"><div><b>${esc(b.name)}</b><div class="muted">${esc(b.direction)} · ${b.enabled?'每日 '+esc(b.schedule):'排程未啟用'} · 私人審稿 ${b.has_review_webhook?(b.review_flex_enabled?'Flex 已啟用':'接線站文字'):b.has_token?'LINE 直連':'未設定'}${b.review_flex_enabled?' · '+esc(b.feedback_status):''}</div></div><div class="actions"><button class="outline" onclick="editBot(${b.id})">編輯</button><button onclick="runBot(${b.id},this)">立即搜尋</button></div></div>`).join(''):'<p class="hint">還沒有 Bot，請先建立設定。</p>';
let items=state.items.filter(i=>i.bot_id===id);$('historyFilter').value=String(id);
let pending=items.filter(i=>i.status==='pending'),reviewed=items.filter(i=>i.status!=='pending');
$('pendingCount').textContent=pending.length;
const sharing=approved();
$('shareCount').textContent=sharing.length ? '查看本次分享的 '+sharing.length+' 篇文章' : '尚無已核准文章';
$('sharePreview').innerHTML=sharing.map(item=>'<li>'+esc(item.title)+'</li>').join('');
document.querySelectorAll('.sharebox button').forEach(button=>button.disabled=!sharing.length);
$('items').innerHTML=pending.length?pending.map(renderCard).join(''):'<p class="hint">目前沒有待審文章。</p>';
$('historyItems').innerHTML=reviewed.length?reviewed.map(renderCard).join(''):'<p class="hint">這個 Bot 尚無已審核文章。</p>';
$('runs').innerHTML=state.runs.length?state.runs.map(r=>`<div class="run"><b>${esc(state.bots.find(b=>b.id===r.bot_id)?.name||'Bot')} · ${esc(r.started)}</b><div>${esc(r.result)}</div>${r.manual_query?`<div class="muted">人工順位延伸查詢：${esc(r.manual_query)}</div>`:''}${r.preference_query?`<div class="muted">延伸查詢：${esc(r.preference_query)} · ${esc(r.preference_reason)}</div>`:''}<div class="muted">輸入 ${r.input_tokens} / 輸出 ${r.output_tokens} tokens</div></div>`).join(''):'<p class="hint">尚無執行紀錄。</p>'}
function selectHistoryBot(){$('filter').value=$('historyFilter').value;render()}

function fillVideoSlots(total, videos){
 const list=$('mixVideos');
 list.replaceChildren();
 for(let n=0;n<=total;n++)list.add(new Option(`文章 ${total-n} 則 ＋ YouTube ${n} 則`,n));
 list.value=String(Math.min(total,videos));
}
function showDigestMix(){
 const bot=state.bots.find(b=>b.digest_mix);
 $('mixPanel').hidden=!bot;
 if(!bot)return;
 const config=bot.digest_mix;
 for(const [id,mode] of [['newsMode',config.news_mode],['videoMode',config.video_mode]]){
  const el=$(id);
  el.replaceChildren();
  for(const [value,label] of [['latest','最新優先'],['balanced','平衡'],['popular','熱門優先']])el.add(new Option(label,value));
  el.value=mode;
 }
 const total=$('mixTotal');
 total.replaceChildren();
 for(let n=1;n<=5;n++)total.add(new Option(n+' 則',n));
 total.value=config.total;
 fillVideoSlots(config.total,config.videos);
 for(const input of $('articleSourcesForm').querySelectorAll('input')){
  input.checked=bot.article_sources.includes(input.value);
 }
}
$('articleSourcesForm').onsubmit=async event=>{
 event.preventDefault();
 const bot=state.bots.find(b=>b.digest_mix);
 if(!bot)return;
 const form=event.currentTarget,button=form.querySelector('button');
 const ids=Array.from(form.querySelectorAll('input:checked'),input=>input.value);
 button.disabled=true;
 try{
  await post('/api/bot/'+bot.id+'/article-sources',ids);
  bot.article_sources=ids;
  notice('文章來源已儲存，從下一批搜尋起生效。');
 }catch(e){notice(e.message)}finally{button.disabled=false}
};
$('mixTotal').onchange=()=>fillVideoSlots(Number($('mixTotal').value),Number($('mixVideos').value));
$('mixForm').onsubmit=async event=>{
 event.preventDefault();
 const bot=state.bots.find(b=>b.digest_mix);
 if(!bot)return;
 const config={total:Number($('mixTotal').value),videos:Number($('mixVideos').value),
               news_mode:$('newsMode').value,video_mode:$('videoMode').value};
 const button=event.currentTarget.querySelector('button');
 button.disabled=true;
 try{
  await post('/api/bot/'+bot.id+'/digest-mix',config);
  bot.digest_mix=config;
  notice('推播設定已儲存，從下一次手動搜尋或排程起生效。');
 }catch(e){notice(e.message)}finally{button.disabled=false}
};
function renderPreference(id){
 renderDialogue(id);
 let p=state.preferences?.[id];let box=$('preferencePanel');if(!p){box.innerHTML='<p class="hint">建立 Bot 後可查看審核偏好。</p>';return}
 let latest=state.runs.find(r=>r.bot_id===id&&r.preference_query);
 let explanation=!p.enabled?'已停用自動參考；下次搜尋只依原本設定。':!p.enough?'審核回饋不足兩筆，下次以原本設定為主。':'下次選題會參考下列案例；至少兩筆核准時，另嘗試一組延伸搜尋。';
 let list=p.reviews.length?p.reviews.map(x=>`<li>${x.status==='approved'?'核准':'排除'}：${esc(x.title)}（${esc(x.tags?.join('、')||'尚無標籤')}）</li>`).join(''):'<li>尚無核准或排除紀錄。</li>';
 let top=p.topics||[];let row=(t,i)=>`<li class="topic-row"><div><b>${i+1}. ${esc(t.tag)}</b><br>喜歡 ${t.approved} · 不想看 ${t.rejected} · 樣本 ${t.sample_count} · 喜好比例 ${t.like_percentage===null?'資料不足':t.like_percentage+'%'}<br><span class="muted">${esc(t.signal)}</span></div><div class="topic-controls"><button class="outline" aria-label="${esc(t.tag)} 上移" onclick="moveTopic(${id},${i},-1)" ${i===0?'disabled':''}>↑</button><button class="outline" aria-label="${esc(t.tag)} 下移" onclick="moveTopic(${id},${i},1)" ${i===top.length-1?'disabled':''}>↓</button></div></li>`;let topics=top.length?top.slice(0,5).map(row).join(''):'<li>尚無議題標籤。</li>';let more=top.length>5?`<details><summary>查看其餘 ${top.length-5} 個議題</summary><ul>${top.slice(5).map((t,i)=>row(t,i+5)).join('')}</ul></details>`:'';let missing=p.reviews.filter(x=>!x.tags.length&&!x.tag_source).length;
 box.innerHTML=`<div class="card"><h3>依審核結果調整</h3><p class="muted">全期間統計：喜好比例＝喜歡 ÷（喜歡＋不想看），並列出樣本數；待審不計。一篇有多個標籤時，每個標籤各計一次，因此排除一篇不代表討厭所有議題。以箭頭調整搜尋優先順序，歷史統計不會改變。少量樣本僅供參考。</p><ul>${topics}</ul>${more}<p class="muted">${missing} 筆已審核項目尚未回填標籤；舊資料若未保存來源內文，只能依保存的標題判斷，可能不準確。</p><button class="outline" onclick="backfillTags(${id},this)">為已審核舊資料回填標籤</button><p class="muted">${esc(explanation)} 全期間共 ${p.total_reviewed} 筆已審核；搜尋案例參考最近 ${p.count} 筆：核准 ${p.approved_count}、排除 ${p.rejected_count}。待審不算排除；個別排除不會變成永久禁題。原始關注與排除設定優先，仍保留一般搜尋。</p><details><summary>查看參考的案例（依候選建立順序，最多 20 筆）</summary><ul>${list}</ul></details>${latest?`<p class="muted">最近一次產生的延伸查詢：${esc(latest.preference_query)}<br>當時的規劃依據：${esc(latest.preference_reason||'未提供')}</p>`:''}<p class="muted">${p.manual_order?.length?'已儲存人工順位；下次優先參考前列議題。':'目前依資料量排列，尚未設定人工順位。'} 已設定順位時會多搜尋第一順位，並盡量保留不同或新議題；候選來源不足時無法保證比例。</p><label class="check"><input type="checkbox" id="prefEnabled" ${p.enabled?'checked':''}> 下次搜尋參考此 Bot 的審核結果</label><label>補充偏好（選填，最多 500 字）<textarea id="prefNotes" maxlength="500" placeholder="例如：更重視可以實際操作的工具；保留新議題">${esc(p.notes)}</textarea></label><button class="outline" onclick="savePreference(${id})">儲存偏好設定</button><p class="muted">這是搜尋與選題參考，並未訓練模型。原始設定及審核紀錄不會被改寫。規劃延伸查詢可能增加一次 OpenAI 呼叫與用量。</p></div>`;
}
function renderDialogue(id){
 const preferences=state.preferences?.[id];
 const dialogue=preferences?.dialogue;
 $('dialoguePanel').hidden=!dialogue;
 if(!dialogue)return;
 const selected=new Set(dialogue.selected);
 $('dialogueStatus').textContent=preferences.enabled
  ? `下次搜尋與選稿會參考 ${selected.size} 則。最多帶入八則，先取最近四則，其餘依議題相關性補足。同一件事以較新的修正為準。`
  : '已暫停參考。在「議題偏好與排序」啟用偏好後，下次搜尋才會使用這些紀錄。';
 $('dialogueHistory').replaceChildren();
 for(const message of dialogue.messages){
  const li=document.createElement('li');
  const expired=message.scope==='today' && message.created.slice(0,10)!==dialogue.today;
  const status=!message.active?'已停止參考':expired?'已到期':selected.has(message.id)?'下次參考':'已保存';
  const label=document.createElement('small');
  label.textContent=`${message.created.slice(0,16).replace('T',' ')} · ${message.scope==='today'?'當日':'長期'} · ${status}`;
  const body=document.createElement('p');
  body.textContent=message.text;
  li.append(label,body);
  if(message.active && !expired){
   const stop=document.createElement('button');
   stop.className='outline';stop.textContent='停止參考';
   stop.onclick=async()=>{
    stop.disabled=true;
    try{await post(`/api/preferences/${id}/dialogue/${message.id}`,{action:'withdraw'});await load()}
    catch(e){stop.disabled=false;notice(e.message)}
   };
   li.append(stop);
  }
  $('dialogueHistory').append(li);
 }
 if(!dialogue.messages.length)$('dialogueHistory').textContent='尚未留下對話偏好。';
}
let pendingDialogue;
$('dialogueForm').addEventListener('submit',async event=>{
 event.preventDefault();
 const id=Number($('filter').value),text=$('dialogueText').value.trim(),scope=$('dialogueScope').value;
 if(!text){$('dialogueText').focus();return}
 const signature=JSON.stringify([id,text,scope]);
 if(pendingDialogue?.signature!==signature)pendingDialogue={signature,id:crypto.randomUUID()};
 const button=event.currentTarget.querySelector('button');
 button.disabled=true;
 try{
  await post(`/api/preferences/${id}/dialogue/${pendingDialogue.id}`,{text,scope});
  if($('dialogueText').value.trim()===text)$('dialogueText').value='';
  pendingDialogue=null;
  await load();
  notice('搜尋偏好已儲存，可展開對話紀錄查看。');
 }catch(e){notice(e.message)}finally{button.disabled=false}
});
async function moveTopic(id,index,delta){let topics=state.preferences?.[id]?.topics||[];let order=topics.map(t=>t.tag);let next=index+delta;if(next<0||next>=order.length)return;[order[index],order[next]]=[order[next],order[index]];try{await post('/api/preferences/'+id+'/order',{order});await load();notice('議題順位已儲存；統計次數與比例不變。')}catch(e){notice(e.message)}}
async function saveTags(id){let tags=$('tags-'+id).value.split(/[,，、]/).map(x=>x.trim()).filter(Boolean);try{await post('/api/item/'+id+'/tags',{tags});await load();notice('議題標籤已儲存。')}catch(e){notice(e.message)}}
async function backfillTags(id,el){el.disabled=true;el.textContent='回填中…';try{let r=await post('/api/preferences/'+id+'/backfill');await load();notice(r.result)}catch(e){notice(e.message)}finally{el.disabled=false}}
async function savePreference(id){try{await post('/api/preferences/'+id,{enabled:$('prefEnabled').checked,notes:$('prefNotes').value});await load();notice('偏好設定已儲存，將從下次搜尋生效。')}catch(e){notice(e.message)}}
function showConnectorFields(bot) {
 const hasHook = Boolean(bot?.has_review_webhook);
 const hasFeedback = Boolean(bot?.has_feedback_key);
 $('review_webhook').placeholder = hasHook ? '已設定，留空沿用' : '貼上這條串接的發送網址';
 $('review_feedback_key').placeholder = hasFeedback ? '已設定，留空沿用' : '貼上接線站管理員提供的回報金鑰';
 $('feedbackOptions').hidden = !$('review_flex_enabled').checked;
 $('directLine').open = !hasHook && Boolean(bot?.has_token || bot?.has_secret || bot?.recipient || bot?.review_recipient);
}
$('review_flex_enabled').addEventListener('change', () => {
 $('feedbackOptions').hidden = !$('review_flex_enabled').checked;
 if ($('feedbackOptions').hidden) $('review_feedback_key').value = '';
});
function resetBot(){$('botform').reset();$('bid').value='';$('formtitle').textContent='新增 Bot';showConnectorFields(null)}
function editBot(id){$('botEditor').open=true;let b=state.bots.find(x=>x.id===id);for(let k of ['id','name','direction','exclusions','sources','schedule','recipient','review_recipient','youtube_query'])$(k==='id'?'bid':k).value=b[k]||'';$('enabled').checked=!!b.enabled;$('review_auto').checked=!!b.review_auto;$('token').value='';$('channel_secret').value='';$('review_webhook').value='';$('review_feedback_key').value='';$('review_flex_enabled').checked=!!b.review_flex_enabled;showConnectorFields(b);$('formtitle').textContent='編輯 '+b.name;$('botform').scrollIntoView({behavior:'smooth'})}
$('botform').onsubmit=async e=>{e.preventDefault();let d={id:Number($('bid').value)||null,enabled:$('enabled').checked,review_auto:$('review_auto').checked};for(let k of ['name','direction','exclusions','sources','schedule','token','channel_secret','review_webhook','recipient','review_recipient','youtube_query'])d[k]=$(k).value;let old=state.bots.find(b=>b.id===d.id),want=$('review_flex_enabled').checked,key=$('review_feedback_key').value;try{let r=await post('/api/bot',d);if(key||want!==!!old?.review_flex_enabled){try{await post('/api/bot/'+r.id+'/review-flex',{enabled:want,key})}catch(ex){await load();notice('Bot 基本設定已儲存；Flex 設定未完成：'+ex.message);return}}resetBot();await load();$('filter').value=r.id;render();notice('Bot 已儲存')}catch(e){notice(e.message)}};
function toggleCustomModel() {
 const custom = $('model').value === '';
 $('custom-model-label').hidden = !custom;
 $('custom-model').required = custom;
 $('custom-model').disabled = !custom;
}
function showSavedModel(model) {
 const known = [...$('model').options].some(option => option.value === model);
 $('model').value = known ? model : '';
 $('custom-model').value = known ? '' : model;
 toggleCustomModel();
}
$('model').addEventListener('change', toggleCustomModel);
$('settingsform').onsubmit = async event => {
 event.preventDefault();
 const model = $('model').value || $('custom-model').value.trim();
 if (!model) return notice('請輸入模型 ID。');
 try {
  await post('/api/settings', {key: $('key').value, youtube_key: $('youtube_key').value, model});
  $('key').value = '';
  $('youtube_key').value = '';
  await load();
  notice('設定已儲存');
 } catch (error) { notice(error.message); }
};
async function runBot(id,el){el.disabled=true;el.textContent='搜尋中…';try{let r=await post('/api/run/'+id);await load();$('filter').value=id;render();notice(r.result)}catch(e){notice(e.message)}finally{el.disabled=false;el.textContent='立即搜尋'}}
async function refreshReviews(){if([...document.querySelectorAll('#items input,#items textarea,#historyItems input,#historyItems textarea,#prefNotes')].some(el=>el.value!==el.defaultValue)&&!confirm('更新會清除尚未儲存的修改，是否繼續？'))return;try{await load();notice('已更新審核狀態。')}catch(e){notice('更新失敗：'+e.message)}}
async function sendForReview(bid,iid){try{let r=await post('/api/review-connector/'+bid+'/'+iid);notice(r.result)}catch(e){notice(e.message)}}
async function saveItem(id,status){try{await post('/api/item/'+id,{summary:$('item-'+id).value,status});await load();notice('已儲存審核結果')}catch(e){notice(e.message)}}
function approved(){return state.items.filter(i=>i.bot_id===Number($('filter').value)&&i.status==='approved').slice(0,5)}
function textFor(items){return items.map(i=>`${i.title}\n${i.summary}\n日期：${i.published}\n依據：${i.basis}\n${i.url}`).join('\n\n')}
async function copyApproved(){let a=approved();if(!a.length)return notice('請先核准至少一則');try{await navigator.clipboard.writeText(textFor(a));notice('已複製，可自行貼到 LINE 或 OpenChat。')}catch(e){notice('無法自動複製，請在已核准內容中手動複製。')}}
async function sendApproved(){let b=state.bots.find(x=>x.id===Number($('filter').value));if(!b)return notice('請先建立並選擇 Bot');if(!confirm(`確定要將最新的已核准內容發送至「${b.name}」設定的聊天室嗎？`))return;try{let r=await post('/api/send/'+b.id);notice(r.result)}catch(e){notice(e.message)}}
load().catch(e=>notice('無法連線：'+e.message));
