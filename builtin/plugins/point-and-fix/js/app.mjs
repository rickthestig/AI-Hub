/* The app to point at: which previews run, starting one, picking, and the way with a picture, which always works. */
import {el,box,button,run} from './ui.mjs';
export class AppPart{
  constructor(app){
    this.app=app;this.hub=app.hub;this.node=box('panel pf-app');this.list=null;this.shown=null;this.picking=false;this.key='';this.node.append(el('span',undefined,'skel'));
    this.hub.on('preview',p=>{
      if(p.state==='closed'){if(this.shown===p.id)this.shown=null}else if(p.slot!=='before')this.shown=p.id;
      this.picking=!!p.picking;this.draw();
    });
    const file=this.file=el('input');file.type='file';file.accept='image/png,image/jpeg,image/webp';file.hidden=true;file.setAttribute('aria-label','A picture of the app');file.onchange=()=>{const f=file.files[0];file.value='';if(f)this.picture(f)};
    addEventListener('paste',e=>{const f=[...e.clipboardData?.files||[]].find(f=>f.type.startsWith('image/'));if(f){e.preventDefault();this.picture(f)}});
    addEventListener('dragover',e=>{if(e.dataTransfer?.types?.includes('Files'))e.preventDefault()});addEventListener('drop',e=>{const f=e.dataTransfer?.files?.[0];if(f){e.preventDefault();this.picture(f)}});
  }
  picture(f){if(this.app.mayKeep&&!document.querySelector('dialog[open]'))return run(null,()=>this.app.notes.fromPicture(f))}
  async look(){this.list=await this.hub.previews.list().catch(e=>{if(e.code==='offline')throw e;return {on:false,why:e.message,previews:[],can_start:false,start_why:'',revision:0}});this.draw()}
  async show(id,o){await this.hub.previews.show(id,o);this.shown=id;this.draw()}
  async start(){const r=await this.hub.previews.start();if(!r)return;await this.look();await this.show(r.id)}
  async pick(on){await this.hub.previews.pick(on);this.picking=on;this.draw()}
  /** What a picked thing was seen in. */
  seen(id){return this.list?.previews.find(p=>p.id===id)?.revision||0}
  draw(){
    const l=this.list;if(!l)return;const key=JSON.stringify([l.on,l.why,l.can_start,l.start_why,l.revision,this.shown,this.picking,l.previews.map(p=>[p.id,p.state,p.words,p.title])]);if(key===this.key)return;this.key=key;
    const had=this.node.contains(document.activeElement)?document.activeElement.dataset.k:'',b=(k,...a)=>{const n=button(...a);n.dataset.k=k;return n},pictureButton=cls=>this.app.mayKeep?b('file','Use a picture',()=>this.file.click(),{cls}):null,kids=[],on=l.previews.find(p=>p.id===this.shown);
    if(!this.app.mayKeep)kids.push(el('p','You can look at what was noted and sent here. Making notes needs the right to change this project.','muted'));
    if(l.on&&on){
      kids.push(el('h2',this.picking?'Click what is wrong':'Your app is open'),el('p',this.picking?'Each click in the app becomes a note below. Turn picking off to use the app.':'Go to the page you mean, then press Pick and click what is wrong.','muted'),
        box('row',this.app.mayKeep?b('pick',this.picking?'Stop picking':'Pick',()=>this.pick(!this.picking),{cls:this.picking?'':'primary'}):null,b('hide','Close the app',async()=>{await this.hub.previews.hide();this.shown=null;this.draw()}),pictureButton('ghost')));
      if(on.revision&&on.revision<l.revision)kids.push(el('p',`The app shows revision ${on.revision}. The project is at ${l.revision} now.`,'muted'),l.can_start?b('newer','Start a newer one',()=>this.start(),{cls:'sm'}):null);
    }else if(l.on){
      kids.push(el('h2','Point at your app'),el('p',l.previews.length?'Open the app, click what is wrong, and say what should change.':'Start the app, click what is wrong, and say what should change.','muted'));
      for(const p of l.previews)kids.push(box('row pf-run',box('grow',el('strong',p.title),el('div',p.words?p.words+'.':`Running on ${p.computer}`,'muted')),b('show'+p.id,'Open',()=>this.show(p.id),{cls:'sm primary',title:'Open '+p.title}),this.app.mayStart&&p.own?b('stop'+p.id,'Stop',async()=>{await this.hub.previews.stop(p.id);await this.look()},{cls:'sm ghost',title:'Stop '+p.title}):null));
      kids.push(box('row',l.can_start?b('start',l.previews.some(p=>p.revision)?'Start it anew':'Start a preview of this project',()=>this.start(),{cls:l.previews.length?'':'primary'}):null,pictureButton(l.previews.length||l.can_start?'':'primary')));
      if(!l.can_start&&l.start_why)kids.push(el('p',l.start_why+'.','muted'));
    }else kids.push(el('h2','Point at a picture of your app'),el('p','Take a screenshot of your app, then paste it here, drop it here or choose it. Mark what is wrong and say what should change.','muted'),this.app.mayKeep?box('row',pictureButton('primary')):null,el('p',`To click in the running app instead: ${l.why}.`,'muted pf-why'));
    this.node.replaceChildren(...kids.filter(Boolean),this.file);if(had)this.node.querySelector(`[data-k="${had}"]`)?.focus();
  }
}
