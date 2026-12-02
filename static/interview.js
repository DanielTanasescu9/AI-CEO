'use strict';
// Separate candidate browser: a fragment-only bearer access link, no company cookie.
// This client never uploads audio except to the opt-in locally configured speech endpoint.
(() => {
  const root = document.querySelector('#interview-root');
  const token = new URLSearchParams(location.hash.slice(1)).get('access') || '';
  const safe = value => String(value ?? '').replaceAll('&', '&amp;').replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;').replaceAll('"', '&quot;').replaceAll("'", '&#39;');
  let state = null, speech = null, usingASR = false, busy = false, capture = null;
  const rand = () => [...crypto.getRandomValues(new Uint8Array(16))].map(x => x.toString(16).padStart(2, '0')).join('');
  async function request(path, method = 'GET', body = undefined, audio = false) {
    const headers = {'X-Interview-Token': token, 'Cache-Control': 'no-store'};
    if (!audio && method !== 'GET') headers['Content-Type'] = 'application/json';
    if (audio) {headers['Content-Type'] = 'audio/wav';headers['X-Interview-Voice-Consent'] = 'local-processing';}
    if (path === '/speak') headers['X-Interview-Voice-Consent'] = 'local-processing';
    const res = await fetch('/api/interviews/guest' + path, {method, headers, credentials:'omit', cache:'no-store', body: audio ? body : (body === undefined ? undefined : JSON.stringify(body))});
    const result = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(typeof result.detail === 'string' ? result.detail : 'Interview operation unavailable');
    return result;
  }
  function flash(message) {const target = document.querySelector('#candidate-error');if(target)target.textContent=message;}
  async function run(fn) {if(busy)return;busy=true;try{flash('');await fn();}catch(e){flash(e.message || 'Operation failed');}finally{busy=false;}}
  function template(inner) {
    root.innerHTML = `<header class="candidate-header"><span class="candidate-brand">AI-CEO / INTERVIEW</span><span class="candidate-chip">Private candidate access</span></header>${inner}<p id="candidate-error" class="candidate-feedback" role="alert" aria-live="assertive"></p>`;
  }
  function actions() {
    return `<div class="candidate-controls"><button class="candidate-button secondary" type="button" data-action="human">Request human-led alternative</button><button class="candidate-button danger" type="button" data-action="withdraw">Withdraw interview participation</button></div>`;
  }
  function render() {
    if (!state) return;
    if (state.status === 'scheduled') {
      template(`<section class="candidate-panel"><p class="candidate-progress">PRIVATE INTERVIEW · INFORMED CHOICE</p><h1>Interview invitation</h1><p>Your scheduled time: <strong>${safe(state.local_time)} (${safe(state.timezone)})</strong>. Planned length ${Number(state.duration_minutes)} minutes.</p>
      <div class="candidate-callout">${safe(state.disclosure)}</div><p>Applicant privacy notice reference: <strong>${safe(state.privacy_notice_ref)}</strong>.</p><p><a href="${safe(state.privacy_notice_url)}" target="_blank" rel="noopener noreferrer">Read the recruitment privacy notice in a separate tab</a>. Review it before consenting. If it is unavailable or inaccurate, do not consent and request a human alternative.</p>
      <p class="small">Your responses will be retained as written evidence for individual human review, until the applicant retention deadline or the owner's earlier active-record erasure. The owner must manage backup and external copies separately. Only typed text is required; optional speech never stores an audio recording.</p>
      <form id="candidate-consent"><label class="candidate-check"><input type="checkbox" name="agree" required> I voluntarily consent to this structured interview and the stated use of my written answers.</label>
      <label class="candidate-check"><input type="checkbox" name="machine" required> I understand that an automated scripted question flow, not a human interviewer, presents these questions, with no automated hiring decision.</label>
      <label class="candidate-check"><input type="checkbox" name="transcript" required> I understand my written answers are saved for individual human review and may be corrected before final submission.</label>
      <label class="candidate-check"><input type="checkbox" name="alternative" required> I know I can use text, request a human-led alternative, or withdraw without being automatically rejected.</label>
      <div class="candidate-controls"><button class="candidate-button" type="submit">Accept and begin</button></div></form>${actions()}</section>`);
      document.querySelector('#candidate-consent').addEventListener('submit',e=>{e.preventDefault();run(async()=>{const d=new FormData(e.target);state=await request('/consent','POST',{revision:state.revision,accepted:d.has('agree'),exact_privacy_notice_ref:state.privacy_notice_ref,acknowledge_machine_facilitated_interview:d.has('machine'),acknowledge_written_transcript_human_review:d.has('transcript'),acknowledge_accessible_text_and_human_alternative:d.has('alternative')});await updateSpeech();render();});});
    } else if (state.status === 'in_progress') {
      const index = state.transcript.length, questions = state.questions, done = index === questions.length;
      template(`<section class="candidate-panel"><p class="candidate-progress">VOLUNTARY · ${index} OF ${questions.length} RESPONSES</p><h1>Structured interview</h1><p>Written answers are preserved for direct human review. An AI system will not rank or evaluate you. You can revise a prior answer before final submission.</p>
      ${questions.map((q,i)=>i<index?`<section class="candidate-evidence"><p><strong>Question ${i+1}:</strong> ${safe(q.prompt)}</p><p>${safe(state.transcript[i].text)}</p><button class="candidate-button secondary" type="button" data-action="edit" data-index="${i}">Edit this answer</button></section>`:'').join('')}
      ${done?`<div class="candidate-callout">All questions answered. Check your answers and submit when ready. Final submission disables this access token.</div><button class="candidate-button" data-action="submit">Submit for human review</button>`:
      `<h2>Question ${index+1} of ${questions.length}</h2><p class="candidate-evidence">${safe(questions[index].prompt)}</p><form id="candidate-answer"><label class="candidate-label" for="candidate-text">Your answer (2–2500 characters; edit freely)</label><textarea id="candidate-text" class="candidate-input" name="text" rows="7" required minlength="2" maxlength="2500" placeholder="Explain your experience in your own words. Do not include sensitive information unrelated to the job."></textarea><p class="candidate-count">No scoring, ranking, inferred emotion or automated selection.</p><div class="candidate-controls"><button class="candidate-button" type="submit">Save answer and continue</button></div></form>
      <fieldset class="candidate-voice"><legend>Optional local speech tools</legend>${speech?.recognition||speech?.synthesis?`<label class="candidate-check"><input type="checkbox" id="speech-opt-in"> I explicitly consent to optional local speech processing for this operation. Audio is not stored, and recognized text appears as an editable draft.</label>${speech?.recognition?`<button class="candidate-button secondary" type="button" data-action="record">Record up to 30 seconds</button><button class="candidate-button secondary" type="button" data-action="stop-record" disabled>Stop and transcribe</button>`:''}${speech?.synthesis?`<button class="candidate-button secondary" type="button" data-action="speak" data-index="${index}">Play spoken question</button>`:''}`:'<p>Local speech support is not configured. Text responses work without a microphone.</p>'}<p id="voice-status" role="status" aria-live="polite"></p></fieldset>`}
      ${actions()}</section>`);
      document.querySelector('#candidate-answer')?.addEventListener('submit',e=>{e.preventDefault();const text=new FormData(e.target).get('text');run(async()=>{state=await request('/answers','POST',{revision:state.revision,criterion_index:state.transcript.length,text,request_key:rand(),origin:usingASR?'local_asr_edited':'text'});usingASR=false;render();});});
    }
    document.querySelectorAll('[data-action]').forEach(button=>button.addEventListener('click',()=>run(()=>handle(button.dataset.action,button.dataset.index))));
  }
  function terminal(kind) {
    state=null;
    template(`<section class="candidate-panel"><h1>${kind==='submitted'?'Interview submitted':'Your choice has been recorded'}</h1><p>${kind==='submitted'?'Written answers are queued for human review. Submission is not acceptance or rejection.':kind==='human_requested'?'The owner can see that a human-led alternative was requested. No automatic invitation or follow-up has been sent.':'Your active interview transcript has been cleared and your access link revoked. This does not erase the separately held recruitment application or backups.'}</p><p>Your interview access is now closed. Contact the hiring organization directly for questions about further rights or alternatives.</p></section>`);
  }
  async function updateSpeech() {
    try{speech=await request('/capabilities');}catch{speech={recognition:false,synthesis:false};}
  }
  async function handle(action,indexText) {
    const index=Number(indexText);
    if(action==='withdraw'||action==='human'){
      if(!confirm(action==='withdraw'?'Withdraw and clear the active interview transcript?':'Request human-led interview and revoke this interview link?'))return;
      const result=await request(action==='withdraw'?'/withdraw':'/request-human','POST',{revision:state.revision});terminal(result.status);return;
    }
    if(action==='edit'){
      const old=state.transcript[index],revised=prompt('Correct your saved written answer (no auto-scoring):',old.text);
      if(revised===null)return;
      state=await request('/edit','POST',{revision:state.revision,criterion_index:index,text:revised});render();return;
    }
    if(action==='submit'){
      if(!confirm('Submit every written answer for human-only review and close this link?'))return;
      await request('/submit','POST',{revision:state.revision});terminal('submitted');return;
    }
    if(action==='record')return beginRecording();
    if(action==='stop-record')return finishRecording();
    if(action==='speak'){
      if(!document.querySelector('#speech-opt-in')?.checked)throw new Error('Select the explicit local-speech permission checkbox first');
      const result=await request('/speak','POST',{criterion_index:index,confirm_optional_local_speech:true});
      const binary=atob(result.audio_wav_b64),data=Uint8Array.from(binary,x=>x.charCodeAt(0)),url=URL.createObjectURL(new Blob([data],{type:'audio/wav'}));
      const player=new Audio(url);player.onended=()=>URL.revokeObjectURL(url);player.onerror=()=>URL.revokeObjectURL(url);await player.play();
    }
  }
  async function beginRecording() {
    if(capture)throw new Error('Already recording; stop before starting another operation');
    if(!document.querySelector('#speech-opt-in')?.checked)throw new Error('Select the explicit local-speech permission checkbox first');
    if(!navigator.mediaDevices?.getUserMedia)throw new Error('Microphone capture is not available; use the text field');
    const stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true},video:false});
    let context;
    try{
      context=new (window.AudioContext||window.webkitAudioContext)();
      const src=context.createMediaStreamSource(stream),script=context.createScriptProcessor(4096,1,1),sink=context.createGain();
      sink.gain.value=0;
      const frames=[];
      script.onaudioprocess=e=>frames.push(new Float32Array(e.inputBuffer.getChannelData(0)));
      src.connect(script);script.connect(sink);sink.connect(context.destination);
      capture={stream,context,script,frames,rate:context.sampleRate,timeout:setTimeout(()=>{if(capture)finishRecording().catch(e=>flash(e.message));},29000)};
      const voiceText=document.querySelector('#voice-status');if(voiceText)voiceText.textContent='Recording microphone locally. Click Stop or wait up to 29 seconds.';
      document.querySelector('[data-action="record"]').disabled=true;
      document.querySelector('[data-action="stop-record"]').disabled=false;
    }catch(error){stream.getTracks().forEach(x=>x.stop());if(context)await context.close();throw error;}
  }
  function pcmWav(frames,rate) {
    const source=new Float32Array(frames.reduce((sum,x)=>sum+x.length,0));let at=0;
    for(const frame of frames){source.set(frame,at);at+=frame.length;}
    const count=Math.floor(source.length*16000/rate);
    if(count<1600||count>480000)throw new Error('Capture must be between 0.1 and 30 seconds');
    const bytes=new ArrayBuffer(44+count*2),view=new DataView(bytes);
    const tag=(i,s)=>{for(let n=0;n<s.length;n++)view.setUint8(i+n,s.charCodeAt(n));};
    tag(0,'RIFF');view.setUint32(4,bytes.byteLength-8,true);tag(8,'WAVE');tag(12,'fmt ');view.setUint32(16,16,true);
    view.setUint16(20,1,true);view.setUint16(22,1,true);view.setUint32(24,16000,true);view.setUint32(28,32000,true);
    view.setUint16(32,2,true);view.setUint16(34,16,true);tag(36,'data');view.setUint32(40,count*2,true);
    for(let i=0;i<count;i++){const pos=i*rate/16000,p=Math.floor(pos),fraction=pos-p;
      const sample=(source[p]||0)*(1-fraction)+(source[Math.min(source.length-1,p+1)]||0)*fraction;
      view.setInt16(44+i*2,Math.round(Math.max(-1,Math.min(1,sample))*32767),true);}
    return bytes;
  }
  async function finishRecording() {
    const current=capture;if(!current)return;
    clearTimeout(current.timeout);capture=null;current.script.disconnect();current.stream.getTracks().forEach(x=>x.stop());
    await current.context.close();
    const status=document.querySelector('#voice-status');if(status)status.textContent='Converting voice locally for optional transcription…';
    const wav=pcmWav(current.frames,current.rate);
    const result=await request('/transcribe','POST',wav,true);
    const input=document.querySelector('#candidate-text');if(input){input.value=result.draft_text.slice(0,2500);input.focus();usingASR=true;}
    if(status)status.textContent='Speech was transcribed locally; review and edit the text before saving. Raw audio is not retained.';
    const record=document.querySelector('[data-action="record"]'),stop=document.querySelector('[data-action="stop-record"]');if(record)record.disabled=false;if(stop)stop.disabled=true;
  }
  async function init() {
    if(!/^[A-Za-z0-9_-]{40,140}$/.test(token)){
      template('<section class="candidate-panel"><h1>Private invitation required</h1><p>Open the complete invitation link privately supplied by the hiring organization. The link must contain its access fragment; no candidate account is required.</p></section>');return;
    }
    try{state=await request('');if(state.status==='in_progress')await updateSpeech();render();}
    catch(e){template(`<section class="candidate-panel"><h1>Invitation unavailable</h1><p>${safe(e.message)}</p><p>Request a new private invitation from the hiring organization. No candidate personal information is displayed.</p></section>`);}
  }
  init();
})();
