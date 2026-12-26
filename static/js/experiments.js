/* Experiments (hub 1.324.0; hubstore/experiments.py, hubweb/experiment_ops.py, docs/experiments.md), a tool of the project (static/js/project-tools.js, Test and check).
   One question, written down first; every combination of the settings run several times; then what the runs say and how much they differ.
   - The list, a form, and one experiment with its results. While the form changes the hub says how many runs it is and what they may cost (experiment_check);
     nothing runs before Start, which asks first.
   - What is typed stays while the page is open (xpKept), also when the pop-up is closed; Save as a draft keeps it on the hub.
   - Results: sentences from the hub, a strip per setting (each dot a run, the bar the average and its 95 percent interval), the same numbers as a table, every run
     with what it printed, and the files for a paper.
   What must hold here: an answer that comes late never draws over something newer (s.seq); an experiment is asked for again only while somebody looks at it.
   Everything is set as text. Every top-level name starts with xp. */
const XP_SOON=3000,XP_LATER=10000,XP_SHOWN=100,xpKept=new Map();   // xpKept: project and draft -> what is typed there, for as long as the page is open
const XP_STATES={draft:'Draft',running:'Running',paused:'Stopped',done:'Done'},XP_RUN={waiting:'waits',sent:'sent',running:'runs now',done:'done',failed:'failed',lost:'did not run',stopped:'stopped'};
const XP_OWN={question:['length'],command:[],task:['passed','criteria','retries']},XP_ALWAYS=['seconds','cost','tokens'];
function xpMay(){return typeof portalMay!=='function'||portalMay('experiment_list')}
function xpButton(text,cls,fn,id){const b=el('button',text,cls||'sm');b.type='button';if(id)b.id=id;b.onclick=busyHandler(b,fn);return b}
function xpMoney(x){return typeof fmtMoney==='function'?fmtMoney(x,{max:x>=1?2:4}):'$'+Number(x).toFixed(2)}
function xpSpan(s){return s<90?`${Math.round(s)} seconds`:s<5400?`${Math.round(s/60)} minutes`:`${(s/3600).toFixed(1).replace(/\.0$/,'')} hours`}
function xpInto(box,project){const s={project,box,seq:0,timer:0,open:'',raw:new Map()};box._xp=s;return xpList(s)}
function xpKey(s,id){return s.project+' '+(id||'')}
function xpHere(s){return s.box._xp===s&&s.box.isConnected!==false&&(!$('ptool-dialog')||$('ptool-dialog').open)}
function xpField(label,input,hint,wide){const l=el('label',undefined,'xp-field'+(wide?' is-wide':''));l.append(el('span',label),input);if(hint)l.append(el('small',hint,'muted'));return l}
function xpInput(id,value,set,o={}){const n=el(o.rows?'textarea':'input');n.id=id;if(o.rows)n.rows=o.rows;else n.type=o.type||'text';for(const k of ['min','max','step','placeholder','maxLength'])if(o[k]!==undefined)n[k]=String(o[k]);n.autocomplete='off';n.spellcheck=!!o.words;n.value=value??'';n.oninput=()=>set(n.value);return n}
function xpSelect(id,rows,value,set){const n=el('select');n.id=id;for(const [v,t] of rows){const o=el('option',t);o.value=v;n.append(o)}n.value=value;n.onchange=run(()=>set(n.value));return n}
function xpTick(id,label,on,set){const l=el('label',undefined,'xp-tick'),c=el('input');c.type='checkbox';c.id=id;c.checked=on;c.onchange=()=>set(c.checked);l.append(c,el('span',label));return l}

/* ---- The list ---- */
async function xpList(s,focus){
  const seq=++s.seq,got=await api('experiment_list',{project_id:s.project});if(seq!==s.seq||!xpHere(s))return;
  s.can=got;s.open='';clearTimeout(s.timer);const out=[],rows=el('div',undefined,'rows');
  const mine=xpKept.get(xpKey(s)),make=xpButton(mine?'Go on with the new one':'New experiment','primary',()=>{s.f=mine||xpNew(s);xpForm(s,'xp-question')},'xp-new');
  out.push(el('p','Ask one question, run every setting several times, and see whether the difference is more than chance.','muted'),make);
  for(const x of got.experiments){
    const row=el('div',undefined,'token-row'),t=el('div'),line=el('p'),b=xpButton('Open','sm',()=>xpOpen(s,x.id));b.setAttribute('aria-label',`Open ${x.name}`);
    line.append(el('strong',x.name));t.append(line,el('p',[XP_STATES[x.state],x.state!=='draft'&&`${x.over} of ${countNoun(x.runs,'run')}`,x.state==='running'&&x.wait].filter(Boolean).join(' · '),'muted small-note'));row.append(t,b);rows.append(row);
  }
  if(got.experiments.length)out.push(rows);
  s.box.replaceChildren(...out);if(focus)make.focus({preventScroll:true});
}
async function xpOpen(s,id){
  const seq=++s.seq,v=await api('experiment_get',{id});if(seq!==s.seq||!xpHere(s))return;
  if(v.state==='draft'){if(!s.can)s.can=await api('experiment_list',{project_id:s.project});s.f=xpKept.get(xpKey(s,id))||xpFormOf(s,v.plan,id);return xpForm(s,'xp-question')}
  s.open=id;s.shown=XP_SHOWN;s.raw.clear();xpShow(s,v,true);
}

/* ---- The form: what is typed (f), and the plan made from it ---- */
function xpNew(s){
  const c=s.can,kind=c.writers.length?'question':'command';
  return {key:'',id:'',name:'',question:'',expect:'',kind,check:c.checks[0]||'',host:(c.computers.find(x=>x.online)||c.computers[0]||{}).key||'',image:'python:3.12-slim',network:false,minutes:'30',each:'',text:'',extra:'',tasks:[],models:c.writers.slice(0,1).map(w=>w.id),agents:[],
    temps:'',factors:[{name:'',text:''}],fields:'',measures:[{name:'right',how:'answer'}],main:'',better:'',failed:'out',compare:'',base:0,repeats:'5',seed:'1',usd:'1',free:false,hours:'24',together:'1',revision:''};
}
function xpLevels(text,answers){   // one a line; settings of several lines stand between lines of ---
  const parts=/^---\s*$/m.test(text)?text.split(/^---\s*$/m):text.split('\n');
  return parts.map(x=>x.trim()).filter(Boolean).map(x=>{const at=answers?x.lastIndexOf('=>'):-1;return at>0?{value:x.slice(0,at).trim(),expected:x.slice(at+2).trim()}:{value:x}});
}
function xpPlan(f){
  const n=v=>/^-?\d+$/.test(String(v).trim())?Number(v):v,money=v=>String(v).trim()===''?null:Number(v),q=f.kind==='question',pick=ids=>ids.map(value=>({value}));
  const factors=f.factors.filter(x=>x.name.trim()||x.text.trim()).map(x=>({name:x.name,levels:xpLevels(x.text,q)}));
  if(q){factors.unshift({name:'model',levels:pick(f.models).map(l=>({...l,label:f.names?.[l.value]||''}))});if(f.temps.trim())factors.push({name:'temperature',levels:xpLevels(f.temps.replaceAll(',','\n'))})}
  if(f.kind==='task')factors.unshift({name:'agent',levels:pick(f.agents).map(l=>({...l,label:f.names?.[l.value]||''}))});
  const what=q?{kind:'question',text:f.text}:f.kind==='task'?{kind:'task',tasks:f.tasks,text:f.extra}:{kind:'command',check:f.check,host:f.host,image:f.image,network:f.network,minutes:n(f.minutes),usd_each:money(f.each)};
  const measures=q?f.measures.filter(m=>m.name.trim()):f.kind==='command'?f.fields.split(',').map(x=>x.trim()).filter(Boolean).map(name=>({name})):[],known=[...measures.map(m=>m.name),...XP_OWN[f.kind],...XP_ALWAYS];
  return {name:f.name,question:f.question,expect:f.expect,what,factors,repeats:n(f.repeats),seed:n(f.seed),measures,main:known.includes(f.main)?f.main:'',better:f.better,failed_as:f.failed,compare:f.compare,baseline:f.base,revision:f.revision.trim()?n(f.revision):null,together:n(f.together),limits:{usd:f.free?null:money(f.usd),no_usd:f.free,hours:n(f.hours)}};
}
function xpFormOf(s,p,id){
  const f=xpNew(s),w=p.what||{},t=v=>v===undefined||v===null?'':String(v),list=ls=>{const x=(ls||[]).map(l=>t(l.value)+(l.expected?' => '+l.expected:''));return x.some(v=>v.includes('\n'))?x.join('\n---\n')+'\n---':x.join('\n')},own=w.kind==='question'?['model','temperature']:w.kind==='task'?['agent','task']:[],F=p.factors||[],lv=n=>(F.find(x=>x.name===n)||{levels:[]}).levels;
  Object.assign(f,{key:id,id,name:t(p.name),question:t(p.question),expect:t(p.expect),kind:w.kind||f.kind,repeats:t(p.repeats),seed:t(p.seed),main:t(p.main),better:t(p.better),failed:p.failed_as||'out',compare:t(p.compare),base:p.baseline||0,together:t(p.together||1),revision:t(p.revision),
    usd:t(p.limits?.usd),free:!!p.limits?.no_usd,hours:t(p.limits?.hours||24),factors:F.filter(x=>!own.includes(x.name)).map(x=>({name:x.name,text:list(x.levels)}))});
  if(w.kind==='command')Object.assign(f,{check:t(w.check),host:t(w.host),image:t(w.image),network:!!w.network,minutes:t(w.minutes),each:t(w.usd_each),fields:(p.measures||[]).map(m=>m.name).join(', ')});
  if(w.kind==='question')Object.assign(f,{text:t(w.text),models:lv('model').map(l=>l.value),temps:lv('temperature').map(l=>l.value).join(', '),measures:(p.measures||[]).map(m=>({...m}))});
  if(w.kind==='task')Object.assign(f,{tasks:w.tasks||[],extra:t(w.text),agents:lv('agent').map(l=>l.value)});
  return f;
}
/** What can be ticked, with what is ticked and not there any more, so that it can be unticked. */
function xpAll(rows,ticked){return [...rows,...ticked.filter(id=>!rows.some(r=>r.id===id)).map(id=>({id,label:`${id.split('|').slice(1).filter(Boolean).join(' ')||'One you chose'} (not there now)`}))]}
function xpForm(s,focus){
  const f=s.f,c=s.can,out=[],seq=++s.seq,again=id=>xpForm(s,id),set=key=>v=>{f[key]=v;look()};s.open='';clearTimeout(s.timer);xpKept.set(xpKey(s,f.key),f);
  f.names=Object.fromEntries([...c.writers,...c.agents].map(w=>[w.id,w.label.replace(/ \((?:uses your plan|stays on that computer|an online service|a model of your own)\)$/,'').slice(0,80)]));
  const said=el('div',undefined,'xp-said');said.setAttribute('role','status');let timer=0;
  const look=()=>{clearTimeout(timer);timer=setTimeout(async()=>{let r;const n=s.look=(s.look||0)+1;try{r=await api('experiment_check',{project_id:s.project,plan:xpPlan(f)})}catch(e){r={ok:false,problem:e.message}}if(n!==s.look||seq!==s.seq||!xpHere(s))return;f.last=r;xpSay(said,r)},400)};
  const part=title=>out.push(el('h3',title,'xp-h')),grid=(...x)=>{const g=el('div',undefined,'xp-grid');g.append(...x);return g};
  out.push(xpButton('Back to the list','sm ghost',()=>xpList(s,true)));
  out.push(xpField('What do you want to know?',xpInput('xp-question',f.question,set('question'),{rows:2,words:true,maxLength:1000,placeholder:'Does a lower temperature make the answers more reliable?'}),'',true));
  part('What runs');
  out.push(xpField('Kind',xpSelect('xp-kind',c.kinds.map(k=>[k.id,k.title]),f.kind,v=>{f.kind=v;f.main='';f.compare='';again('xp-kind')})));
  if(f.kind==='question'){
    if(!c.writers.length)out.push(el('p','No computer of yours can answer a question now, or the project\'s rules keep its text from them.','note small-note'));
    const box=el('fieldset',undefined,'xp-picks');box.append(el('legend','Models'));for(const w of xpAll(c.writers,f.models))box.append(xpTick('xp-m-'+w.id,w.label,f.models.includes(w.id),on=>{f.models=on?[...f.models,w.id]:f.models.filter(x=>x!==w.id);look()}));
    if(c.writers.length||f.models.length)out.push(box);
    out.push(xpField('The question to the model',xpInput('xp-text',f.text,set('text'),{rows:5,words:true,placeholder:'{style}\nIs this file harmful? Answer yes or no.\n\n{file}'}),'Write {name} where a setting belongs. The model has no tools and sees nothing but this text.',true));
  }else if(f.kind==='command'){
    if(!c.computers.length)out.push(el('p','No computer of yours holds this project yet. In a folder there: aihub.py init','note small-note'));
    const names=el('datalist');names.id='xp-checks';for(const x of c.checks){const o=el('option');o.value=x;names.append(o)}const check=xpInput('xp-check',f.check,v=>{f.check=v;steps();look()},{placeholder:'train'});check.setAttribute('list','xp-checks');
    out.push(grid(xpField('Computer',xpSelect('xp-host',c.computers.map(x=>[x.key,x.label+(x.online?'':' (off now)')]),f.host,set('host'))),xpField('Name of the check',check),xpField('Docker image',xpInput('xp-image',f.image,set('image')),'Empty: directly on the computer, not isolated')),names);
    const how=el('details',undefined,'xp-more'),code=el('pre',undefined,'xp-code'),steps=()=>{const fs=f.factors.map(x=>x.name.trim()).filter(Boolean);code.textContent=`aihub.py checks add ${f.check.trim()||'train'} "python3 aihub-trial/run.py python3 train.py ${(fs.length?fs:['rate']).map(x=>`--${x} {${x}}`).join(' ')} --seed {seed}"`};steps();s.steps=steps;
    how.append(el('summary','Set it up on that computer, once'),el('p','In the project\'s folder there, with your own program in place of train.py. The hub never sends a command: it only names this one and lays the settings beside your files.','muted small-note'),code,xpButton('Copy','sm',async()=>{if(!await copyText(code.textContent))throw Error('This browser did not let the page copy.');notice('Copied.')}),el('p','At the end your program prints its result as one line, such as {"accuracy": 0.91}. A field cost, in dollars, counts towards the limit.','muted small-note'));out.push(how);
  }else{
    const list=(title,all,key,id)=>{const box=el('fieldset',undefined,'xp-picks');box.append(el('legend',title));for(const x of xpAll(all.filter((y,i)=>i<40||f[key].includes(y.id)),f[key]))box.append(xpTick(id+x.id,x.title||x.label,f[key].includes(x.id),on=>{f[key]=on?[...f[key],x.id]:f[key].filter(y=>y!==x.id);look()}));return box};
    if(c.tasks.length||f.tasks.length)out.push(list('Tasks',c.tasks,'tasks','xp-t-'));else out.push(el('p','No finished task of this project has acceptance criteria the hub can check itself (a file, a text or a test).','note small-note'));
    if(c.agents.length||f.agents.length)out.push(list('Agents',c.agents,'agents','xp-a-'));else out.push(el('p','No agent works on the board yet (Settings, Tasks and board).','note small-note'));
    out.push(xpField('Extra instructions',xpInput('xp-extra',f.extra,set('extra'),{rows:2,words:true}),'Optional. Write {name} where a setting belongs.',true));
  }
  part(f.kind==='command'?'What varies':'What else varies');
  f.factors.forEach((x,i)=>{
    const row=el('div',undefined,'xp-factor'),gone=xpButton('Remove','sm ghost',()=>{f.factors.splice(i,1);again('xp-add')});gone.setAttribute('aria-label',`Remove ${x.name||'this one'}`);
    row.append(xpField('Name',xpInput('xp-f-'+i,x.name,v=>{x.name=v;s.steps&&f.kind==='command'&&s.steps();look()},{placeholder:f.kind==='question'?'style':'rate'})),xpField('Settings, one a line',xpInput('xp-l-'+i,x.text,v=>{x.text=v;look()},{rows:3,placeholder:f.kind==='question'?'2 + 2 => 4':'0.1\n0.5'})),gone);out.push(row);
  });
  const add=xpButton('Add something that varies','sm',()=>{f.factors.push({name:'',text:''});again('xp-f-'+(f.factors.length-1))},'xp-add');out.push(add);
  if(f.kind==='question')out.push(el('p','Behind => stands the right answer, where there is one. For settings of several lines, put a line with --- between them.','muted small-note'));
  part('What counts');
  if(f.kind==='command')out.push(xpField('Numbers your program prints',xpInput('xp-fields',f.fields,set('fields'),{placeholder:'accuracy, false_alarms'}),'The names of the fields, the most important first. Time and cost are measured too.',true));
  else if(f.kind==='question'){
    f.measures.forEach((m,i)=>{const row=el('div',undefined,'xp-factor is-short'),gone=xpButton('Remove','sm ghost',()=>{f.measures.splice(i,1);again('xp-add-m')});gone.setAttribute('aria-label',`Remove ${m.name||'this measure'}`);row.append(xpField('Name',xpInput('xp-n-'+i,m.name,v=>{if(f.main&&f.main===m.name)f.main=v;m.name=v;look()})),xpField('How the hub reads it',xpSelect('xp-h-'+i,c.hows.map(h=>[h.id,h.title]),m.how||'answer',v=>{m.how=v;look()})),gone);out.push(row)});
    out.push(xpButton('Add a measure','sm',()=>{f.measures.push({name:'',how:'number'});again('xp-n-'+(f.measures.length-1))},'xp-add-m'),el('p','The first one decides. Length, time and cost are measured too.','muted small-note'));
  }else out.push(el('p','Whether the task\'s own criteria are met, checked by the hub. Retries, time and cost are measured too.','muted small-note'));
  part('How much');
  const usd=xpInput('xp-usd',f.usd,set('usd'),{type:'number',min:0,step:'any'});usd.disabled=f.free;
  out.push(grid(xpField('Runs of each combination',xpInput('xp-repeats',f.repeats,set('repeats'),{type:'number',min:1,max:100})),xpField('Stop at, in dollars',usd,f.kind==='command'?'Works when your program prints a cost':''),xpField('Stop after, in hours',xpInput('xp-hours',f.hours,set('hours'),{type:'number',min:1,max:336}))));
  const more=el('details',undefined,'xp-more'),several=f.factors.filter(x=>x.name.trim()&&xpLevels(x.text).length>1).map(x=>x.name.trim());if(f.kind==='question'&&f.models.length>1)several.unshift('model');if(f.kind==='task'&&f.agents.length>1)several.unshift('agent');
  const all=f.last?.plan,levels=(all?.factors.find(x=>x.name===(f.compare||all.compare))||{levels:[]}).levels,mains=[...(all?.measures||[]).map(m=>m.name),...(f.kind==='question'?['length']:f.kind==='task'?['passed','criteria','retries']:[]),'seconds','cost'];
  more.open=!!s.more;more.ontoggle=()=>{const was=s.more;s.more=more.open;if(more.open&&!was)again('xp-name')};more.append(el('summary','More choices'),
    grid(xpField('Name of the experiment',xpInput('xp-name',f.name,set('name'),{maxLength:100}),'Empty: the question'),xpField('What do you expect?',xpInput('xp-expect',f.expect,set('expect'),{words:true}),'Kept with the results'),
      xpField('What decides',xpSelect('xp-main',[['','The first measure'],...mains.map(x=>[x,x])],mains.includes(f.main)?f.main:'',set('main'))),xpField('Better is',xpSelect('xp-better',[['','As usual for it'],['higher','More'],['lower','Less']],f.better,set('better'))),
      xpField('Compare the settings of',xpSelect('xp-compare',[['','Chosen by the hub'],...several.map(x=>[x,x])],several.includes(f.compare)?f.compare:'',v=>{f.compare=v;f.base=0;look();setTimeout(()=>{if(seq===s.seq&&xpHere(s))again('xp-compare')},900)})),xpField('With',xpSelect('xp-base',levels.length?levels.map((l,i)=>[String(i),l.label]):[['0','The first setting']],String(f.base<levels.length?f.base:0),v=>{f.base=Number(v);look()})),
      xpField('A failed run',xpSelect('xp-failed',[['out','Is left out of the averages'],['zero','Counts 0']],f.failed,set('failed'))),xpField('First seed',xpInput('xp-seed',f.seed,set('seed'),{type:'number',min:0}),'Run 1 gets it, run 2 the next one')));
  if(f.kind==='question')more.append(grid(xpField('Temperatures',xpInput('xp-temps',f.temps,set('temps'),{placeholder:'0, 0.7'}),'Only for models that run on your own computers')));
  if(f.kind==='command')more.append(grid(xpField('Revision',xpInput('xp-rev',f.revision,set('revision'),{type:'number',min:1,placeholder:String(c.revision)}),'Empty: the newest. Or vary "revision"'),xpField('Minutes a run may take',xpInput('xp-minutes',f.minutes,set('minutes'),{type:'number',min:1,max:240})),xpField('What a run costs, in dollars',xpInput('xp-each',f.each,set('each'),{type:'number',min:0,step:'any'}),'For the estimate')),xpTick('xp-net','The container may reach the internet',f.network,on=>{f.network=on;look()}));
  if(f.kind==='task')more.append(grid(xpField('At the same time',xpInput('xp-together',f.together,set('together'),{type:'number',min:1,max:4}))));
  more.append(xpTick('xp-free','No limit in dollars',f.free,on=>{f.free=on;usd.disabled=on;look()}));out.push(more,said);
  const acts=el('div',undefined,'actions start xp-acts'),save=async()=>{const r=await api('experiment_save',{project_id:s.project,plan:xpPlan(f),id:f.id});f.id=r.id;return r.id},done=()=>{xpKept.delete(xpKey(s,f.key));s.f=null};
  const go=async one=>{
    const r=await api('experiment_check',{project_id:s.project,plan:xpPlan(f)});f.last=r;xpSay(said,r);if(!r.ok)throw Error(r.problem);
    if(!await askYesNo({title:one?'Run one, then wait?':`Start ${countNoun(r.runs,'run')}?`,text:(one?'You see what a run gives and costs before the rest. ':'')+xpCost(r)+' From here on the plan stays as it is.',yes:one?'Run one':'Start'}))return;
    const v=await api('experiment_start',{id:await save(),one:!!one});done();if(!xpHere(s))return;s.seq++;s.open=v.id;s.shown=XP_SHOWN;xpShow(s,v,true);notice('Started.');
  };
  acts.append(xpButton('Start','primary',()=>go(false)),xpButton('Run one first','sm',()=>go(true)),xpButton('Save as a draft','sm',async()=>{await save();done();notice('Kept as a draft.');await xpList(s,true)}),xpButton('Throw away','sm ghost',async()=>{if(!await askYesNo({title:'Throw this plan away?',text:f.id?'The draft on the hub goes too.':'Nothing has run yet.',yes:'Throw away',danger:true}))return;if(f.id)await api('experiment_remove',{id:f.id});done();await xpList(s,true)}));
  out.push(acts);s.box.replaceChildren(...out);if(f.last)xpSay(said,f.last);look();if(focus&&$(focus))$(focus).focus({preventScroll:focus==='xp-question'});
}
function xpCost(r){const g=r.guess;return (g.usd===null?`What it costs is not known yet${g.unknown.length?` (${g.unknown.join(', ')})`:''}. `:g.usd===0?'It costs nothing. ':`About ${xpMoney(g.usd)}${g.basis.length?`, going by ${g.basis.join(' and ')}`:''}. `)+(g.seconds?`About ${xpSpan(g.seconds)}. `:'')+(r.plan.limits.usd?`It stops at ${xpMoney(r.plan.limits.usd)}.`:'No limit in dollars.')}
function xpSay(box,r){
  if(!r.ok){box.replaceChildren(el('p',r.problem+'.','muted'));return}
  const p=el('p');p.append(el('strong',countNoun(r.runs,'run')),`: ${countNoun(r.combinations,'combination')}, ${r.plan.repeats===1?'once':r.plan.repeats+' times'} each. `+xpCost(r));box.replaceChildren(p,...r.notes.map(n=>el('p',n,'muted small-note')));
}

/* ---- One experiment ---- */
function xpAgain(s,v,n){   // ask again while it runs, slower after a while, and only while somebody looks
  clearTimeout(s.timer);const seq=s.seq;
  s.timer=setTimeout(async()=>{
    if(!xpHere(s)||s.open!==v.id)return;if(document.hidden)return xpAgain(s,v,n);
    const got=await api('experiment_get',{id:v.id}).catch(()=>null);if(!xpHere(s)||s.open!==v.id||seq!==s.seq)return;   // pressed something meanwhile: that answer is newer
    const key=x=>JSON.stringify([x.state,x.why,x.wait,x.count]);if(got&&key(got)!==key(v))xpShow(s,got);else xpAgain(s,v,n+1);
  },n<20?XP_SOON:XP_LATER);
}
function xpShow(s,v,fresh){
  clearTimeout(s.timer);const out=[],head=el('h3',v.name,'xp-h'),over=v.count.done+v.count.failed+v.count.lost,main=v.measures.find(m=>m.main),was=fresh?{}:Object.fromEntries([...s.box.querySelectorAll('details')].map(d=>[d.dataset.key,d.open])),held=fresh?'':document.activeElement?.id||'';head.tabIndex=-1;
  const act=(op,more,say)=>async()=>{const seq=++s.seq,got=await api(op,{id:v.id,...more}).catch(e=>{if(seq===s.seq&&xpHere(s)&&s.open===v.id)xpAgain(s,v,0);throw e});if(!xpHere(s)||s.open!==v.id||seq!==s.seq)return;xpShow(s,got);if(say)notice(say)};
  out.push(xpButton('Back to the list','sm ghost',()=>xpList(s,true)),head);if(v.plan.question!==v.name)out.push(el('p',v.plan.question,'muted'));
  const bar=el('progress');bar.max=v.runs;bar.value=over;bar.setAttribute('aria-label','Runs that are over');
  const state=el('p',`${XP_STATES[v.state]}: ${over} of ${countNoun(v.runs,'run')}. `+[v.count.failed&&`${v.count.failed} failed.`,v.count.lost&&`${v.count.lost} did not run.`,(v.spent||v.plan.what.kind!=='command')&&`${xpMoney(v.spent)} used${v.unknown_cost?', and some of it is not known':''}.`,v.state==='running'&&v.ahead.seconds&&`About ${xpSpan(v.ahead.seconds)} to go.`].filter(Boolean).join(' '));state.setAttribute('role','status');
  out.push(bar,state);const why=v.state==='running'?v.wait:v.why;if(why)out.push(el('p',why,v.state==='paused'?'note small-note':'muted small-note'));
  const acts=el('div',undefined,'actions start xp-acts'),bad=v.count.failed+v.count.lost,limit=()=>v.limits.usd?`$${v.limits.usd}`:'none';
  if(v.state==='running')acts.append(xpButton('Stop','sm',act('experiment_stop',{}),'xp-stop'));
  if(v.state==='paused'&&over<v.runs)acts.append(xpButton('Go on','primary sm',async()=>{
    let limits=null;if(/limit|cost/i.test(v.why)){const a=typeof askText==='function'?await askText({title:'Go on with which limit?',label:'Stop at, in dollars, all runs together. Empty: no limit',value:String(v.limits.usd||''),yes:'Go on',maxlength:12}):null;if(a===null||a===undefined)return;const usd=String(a).trim();if(usd&&!(Number(usd)>0))throw Error('The limit is an amount in dollars');limits={usd:usd?Number(usd):null,no_usd:!usd,hours:v.limits.hours}}
    await act('experiment_go_on',limits?{limits}:{})()},'xp-go'));
  if(v.state!=='running'&&bad)acts.append(xpButton(`Try the ${bad} without a result again`,'sm',act('experiment_go_on',{again:true}),'xp-retry'));
  if(over)acts.append(xpButton('Download for a paper',v.state==='done'?'primary sm':'sm',async()=>{const r=await api('experiment_export',{id:v.id}),bytes=Uint8Array.from(atob(r.content_base64),c=>c.charCodeAt(0)),url=URL.createObjectURL(new Blob([bytes],{type:'application/zip'})),a=el('a');a.href=url;a.download=r.name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),60000)},'xp-down'));
  if(acts.children.length)out.push(acts);
  if(over){
    if(v.says.length){out.push(el('h4','What the runs say','xp-h'));for(const x of v.says)out.push(el('p',x,'xp-says'))}
    for(const n of v.notes)out.push(el('p',n,'muted small-note'));
    if(v.chart)out.push(xpStrips(v,main));
    out.push(xpTable(v));
  }
  const fold=(key,title,...body)=>{const d=el('details',undefined,'xp-more');d.dataset.key=key;d.open=!!was[key];d.append(el('summary',title),...body);out.push(d);return d};
  fold('runs','Every run',xpRuns(s,v));
  const list=el('ul',undefined,'xp-plan'),say=(k,t)=>{if(t){const li=el('li');li.append(el('strong',k+': '),t);list.append(li)}},w=v.plan.what;
  say('Fixed',`${typeof fmtDateTime==='function'?fmtDateTime(v.started):new Date(v.started*1000).toLocaleString()}, fingerprint ${v.fingerprint}`);say('Expected',v.plan.expect);say('Runs',w.kind==='command'?`${w.check} on ${v.fixed.computer}, ${w.image||'not in a container'}, revision ${v.fixed.revision}`:w.kind==='question'?w.text:w.text||'the task as it was');for(const x of v.plan.factors)say(x.name,x.levels.map(l=>l.label).join(', '));
  say('Decides',`${v.plan.main}, ${v.plan.better==='higher'?'more':'less'} is better`);say('Seeds',`${v.plan.seed} to ${v.plan.seed+v.repeats-1}, the same for every combination`);say('Limits',`${limit()} in dollars, ${v.limits.hours} hours`);
  const log=el('ul',undefined,'xp-plan');for(const x of v.log){const li=el('li');li.append(timeEl(x.at),' ',x.text);log.append(li)}
  fold('plan','The plan and what happened',list,log);
  const more=el('div',undefined,'actions start xp-acts');
  if(v.state!=='running')more.append(xpButton('Add runs','sm',async()=>{if(!await askYesNo({title:'Add as many runs again?',text:`${v.plan.repeats} more of each combination. Adding runs after a look at the results makes chance look like a result more often, so the results will say so.`,yes:'Add them'}))return;await act('experiment_more',{repeats:v.plan.repeats},'Added. Press Go on.')()},'xp-add-runs'));
  more.append(xpButton('Copy as a new one','sm',async()=>{const r=await api('experiment_copy',{id:v.id});s.can=null;await xpOpen(s,r.id)},'xp-copy'),xpButton('Delete','sm danger',async()=>{if(!await askYesNo({title:'Delete this experiment?',text:`Its ${countNoun(v.runs,'run')} and their raw data go too. Download them first if you may need them.`,yes:'Delete',danger:true}))return;await api('experiment_remove',{id:v.id});await xpList(s,true)},'xp-delete'));out.push(more);
  s.box.replaceChildren(...out);if(fresh)head.focus({preventScroll:true});else if(held&&$(held))$(held).focus({preventScroll:true});if(v.state==='running'||v.count.sent+v.count.running)xpAgain(s,v,0);
}
/** A strip per combination: every run a dot, the bar the 95 percent interval, the mark in it the average. The table under it says the same in numbers. */
function xpStrips(v,m){
  const box=el('figure',undefined,'xp-strips'),c=v.chart,at=x=>Math.max(0,Math.min(100,(x-c.low)/(c.high-c.low)*100)).toFixed(2)+'%';box.setAttribute('aria-label',`${m.title} of every run. The table below has the numbers.`);
  for(const t of v.table){
    const row=el('div',undefined,'xp-strip'),line=el('div',undefined,'xp-line'),d=t.measures[m.name];line.setAttribute('aria-hidden','true');
    for(const k of c.ticks){const g=el('i',undefined,'xp-tickline');g.style.left=at(k.at);line.append(g)}
    if(d&&d.ci){const b=el('i',undefined,'xp-ci');b.style.left=at(d.ci[0]);b.style.width=((Math.min(d.ci[1],c.high)-Math.max(d.ci[0],c.low))/(c.high-c.low)*100).toFixed(2)+'%';line.append(b)}
    t.points.forEach((p,i)=>{const o=el('i',undefined,'xp-dot xp-y'+(i%5));o.style.left=at(p.v);o.title=`Run ${p.round}: ${p.text}`;line.append(o)});
    if(d&&d.n){const o=el('i',undefined,'xp-mean');o.style.left=at(d.mean);o.title=`Average: ${d.text}`;line.append(o)}
    row.append(el('span',t.label,'xp-label'),line);box.append(row);
  }
  const foot=el('div',undefined,'xp-strip'),scale=el('div',undefined,'xp-scale');scale.setAttribute('aria-hidden','true');for(const k of c.ticks){const n=el('small',k.text);n.style.left=at(k.at);scale.append(n)}foot.append(el('span','','xp-label'),scale);
  box.append(foot,el('figcaption',`${m.title}. Each dot is a run, the bar the average and its 95 percent interval.`,'muted small-note'));return box;
}
function xpTable(v){
  const wrap=el('div',undefined,'table-wrap'),t=el('table',undefined,'data xp-table'),h=el('tr'),b=el('tbody'),hd=el('thead');wrap.tabIndex=0;wrap.setAttribute('role','region');wrap.setAttribute('aria-label','Results per setting');
  for(const x of ['Setting','Runs',...v.measures.map(m=>m.title)]){const c=el('th',x);c.scope='col';h.append(c)}hd.append(h);
  for(const r of v.table){const tr=el('tr'),th=el('th',r.label);th.scope='row';tr.append(th,el('td',`${r.done} of ${r.runs}`+(r.failed?`, ${r.failed} failed`:'')+(r.lost?`, ${r.lost} did not run`:'')),...v.measures.map(m=>el('td',r.measures[m.name]?.text||'none')));b.append(tr)}
  t.append(hd,b);wrap.append(t);return wrap;
}
function xpRuns(s,v){
  const box=el('div'),rows=el('div',undefined,'rows'),all=[...v.trials].sort((a,b)=>(b.finished||0)-(a.finished||0)||a.place-b.place),main=v.measures.find(m=>m.main);
  for(const t of all.slice(0,s.shown)){
    const row=el('div',undefined,'token-row'),d=el('div',undefined,'xp-run'),line=el('p'),val=v.table[t.combo].points.find(p=>p.run===t.id);line.append(el('strong',t.label),` · run ${t.round}`);
    d.append(line,el('p',[XP_RUN[t.state],val&&main&&`${main.title} ${val.text}`,t.tries&&countNoun(t.tries,'earlier try','earlier tries'),t.why].filter(Boolean).join(' · '),'muted small-note'));row.append(d);
    if(t.state!=='waiting'){const b=xpButton('Look','sm',async()=>{const r=await api('experiment_run_get',{id:v.id,run:t.id}),old=d.querySelector('.xp-raw');if(old){old.remove();s.raw.delete(t.id);return}
      const raw=el('div',undefined,'xp-raw');raw.append(el('p',[...r.settings.map(x=>`${x.name}: ${x.label}`),`seed ${r.seed}${r.facts.seed==='not given'?' (this model takes none)':''}`,r.facts.computer,r.facts.model||r.facts.asked,r.facts.image,r.seconds!==null&&`${r.seconds} s`,r.cost!==null&&xpMoney(r.cost)].filter(Boolean).join(' · '),'muted small-note'),el('pre',r.output||'It printed nothing.','xp-code'));
      for(const x of r.tries)raw.append(el('p',`Earlier: ${XP_RUN[x.state]||x.state}. ${x.why||''}`,'muted small-note'));if(r.task&&typeof boardOpen==='function')raw.append(xpButton('Open the task','sm ghost',async()=>{shut($('ptool-dialog'));await boardOpen(r.task)}));s.raw.set(t.id,raw);d.append(raw)},'xp-r-'+t.id);b.setAttribute('aria-label',`What run ${t.round} of ${t.label} gave`);if(s.raw.has(t.id))d.append(s.raw.get(t.id));row.append(b)}
    rows.append(row);
  }
  box.append(rows);if(all.length>s.shown)box.append(xpButton(`Show ${Math.min(XP_SHOWN,all.length-s.shown)} more`,'sm',()=>{s.shown+=XP_SHOWN;xpShow(s,v)},'xp-more-runs'));return box;
}
window.jumpToExtras=window.jumpToExtras||[];
window.jumpToExtras.push(()=>xpMay()?[{label:'Experiments: one question, many settings, run several times',hint:'Project',words:'experiment benchmark ablation compare models prompts seeds repeats statistics significance dissertation thesis paper research evaluate',run:run(async()=>{
  if(current&&currentView==='detail'&&typeof ptOpen==='function')return ptOpen('experiments');
  view('projects');notice('Open the project, then Tools, Experiments.');
})}]:[]);
