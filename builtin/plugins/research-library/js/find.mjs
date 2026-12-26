/* Find in a paper (Research library): the words of all pages, page by page from the one in view, with next and previous. Case, accents and broken words do not count. */
import {el,box,iconButton,input} from './ui.mjs';
import {findAll,fold} from './text.mjs';
export class Finder{
  constructor({texts,pages,repaint}){
    Object.assign(this,{texts,pages,repaint,hits:[],at:-1,run:0,words:''});
    this.said=el('span','','muted');this.said.setAttribute('role','status');this.field=input('',{type:'search',placeholder:'Find in this paper'});this.field.setAttribute('aria-label','Find in this paper');
    let wait=0;this.field.oninput=()=>{clearTimeout(wait);wait=setTimeout(()=>this.start(this.field.value),180)};
    this.field.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();clearTimeout(wait);if(this.field.value!==this.words)this.start(this.field.value);else this.step(e.shiftKey?-1:1)}else if(e.key==='Escape'){e.preventDefault();this.close()}};
    this.node=box('rl-find',this.field,iconButton('up','The one before',()=>this.step(-1)),iconButton('down','The next one',()=>this.step(1)),this.said,iconButton('close','Close',()=>this.close()));this.node.hidden=true;this.node.setAttribute('role','search');
  }
  open(){this.node.hidden=false;this.field.focus();this.field.select()}
  close(){this.node.hidden=true;this.run++;this.hits=[];this.at=-1;this.words='';this.repaint();this.pages.node.focus()}
  on(n){return this.hits.filter(h=>h.n===n).map(h=>({...h,now:h===this.hits[this.at]}))}
  async start(words){
    const run=++this.run,count=this.pages.pdf.numPages,from=this.pages.now;this.words=words;this.hits=[];this.at=-1;this.repaint();if(!fold(words).text){this.said.textContent='';return}
    this.said.textContent='Looking';let failed=0;
    for(let k=0;k<count;k++){
      const n=(from-1+k)%count+1;let t;try{t=await this.texts.get(n)}catch{failed++;continue}if(run!==this.run)return;
      t.folded||=fold(t.text);const got=findAll(t.text,words,t.folded,500).map(([start,end])=>({n,start,end}));
      if(got.length){const now=this.hits[this.at];this.hits.push(...got);this.hits.sort((a,b)=>a.n-b.n||a.start-b.start);if(now)this.at=this.hits.indexOf(now);else{this.at=this.hits.indexOf(got[0]);this.show()}this.repaint(n);this.say(k<count-1)}
      if(k%8===7)await new Promise(r=>setTimeout(r,0));if(run!==this.run)return;
    }
    this.say(false);if(failed)this.said.textContent+=`. ${failed} pages could not be read`;
  }
  say(more){this.said.textContent=this.hits.length?`${this.at+1} of ${this.hits.length}${more?' so far':''}`:more?'Looking':'Not found'}
  step(d){if(!this.hits.length)return;const was=this.hits[this.at].n;this.at=(this.at+d+this.hits.length)%this.hits.length;this.show();this.repaint(was);this.say(false)}
  async show(){const h=this.hits[this.at];if(!h)return;const t=await this.texts.get(h.n);this.pages.show(h.n,this.pages.rects(h.n,h.start,h.end,t)[0]);this.repaint(h.n)}
}
