/* Makes papers searchable (Research library): the words of every page go into the collection pages, one item a page, so that people's and agents' search finds them.
   One paper after another; how far it came is kept, so it can stop at any page and go on later, also in another tab. */
import {openPdf,Texts,ownFields,nextTurn} from './pdf.mjs';
import {fromPdf} from './metadata.mjs';
import {pageItem} from './describe.mjs';
import {isScan} from './text.mjs';
const AT_ONCE=25,MOST=20000;
export class Indexer{
  constructor(lib){this.lib=lib;this.hub=lib.hub;this.marks=new Map();this.state=null;this.heard=new Set()}
  on(f){this.heard.add(f);return()=>this.heard.delete(f)}
  tell(){for(const f of [...this.heard])f(this.state)}
  async load(){for(const i of await this.hub.data.all('indexed'))this.marks.set(i.id,i.value)}
  done(row){const m=this.marks.get(row.id);return !!m&&m.hash===row.file?.hash&&(m.done||!!m.why)}
  left(){return this.lib.rows.filter(r=>r.file&&!this.done(r))}
  async mark(id,v){this.marks.set(id,v);await this.hub.data.put('indexed',id,v,{title:'',text:''})}
  /** The pages of one open PDF. goOn() false stops it after the pages in hand. */
  async pages(row,pdf,texts,goOn=()=>true,step=()=>{}){
    const hash=row.file.hash,was=this.marks.get(row.id),count=pdf.numPages;let from=was?.hash===hash?was.pages||0:0;
    if(was?.hash===hash&&was.done)return true;
    const paper=()=>this.lib.paper(row.id),letters=[];
    while(from<count){
      if(!goOn())return false;
      const items=[];
      for(let n=from+1;n<=Math.min(count,from+AT_ONCE);n++){const t=(await texts.get(n)).text.slice(0,MOST);letters.push(t);if(t.trim())items.push(pageItem(paper(),n,t));await nextTurn();if(!goOn())return false}
      if(items.length)await this.hub.data.putMany('pages',items);
      from=Math.min(count,from+AT_ONCE);await this.mark(row.id,{hash,pages:from,count});step(from,count);
    }
    if(was&&was.hash!==hash&&was.pages>count)await this.hub.data.remove('pages',Array.from({length:Math.min(200,was.pages-count)},(_,i)=>pageItem(paper(),count+1+i,'').id));
    await this.mark(row.id,{hash,pages:count,count,done:true,...(isScan(letters)?{scan:true}:{})});return true;
  }
  /** Title, authors and the rest from the PDF, where nothing is known yet. */
  async fields(row,pdf,texts){
    const pages=[await texts.get(1)];if(pdf.numPages>1)pages.push(await texts.get(2));
    return this.lib.found(row.id,fromPdf({...await ownFields(pdf),pages}));
  }
  stop(){if(!this.state||this.state.stop)return;this.state.stop=true;this.tell()}
  /** Works through all papers that are left. -> {done, failed:[{id,why}], stopped} */
  async all(rows=this.left()){
    if(this.state)return null;
    const s=this.state={at:0,of:rows.length,title:'',page:0,count:0,stop:false},failed=[];let done=0;this.tell();
    try{
      for(const row of rows){
        if(s.stop)break;
        Object.assign(s,{at:s.at+1,title:this.lib.paper(row.id).title||row.file.path.split('/').pop(),page:0,count:0});this.tell();let open=null;
        try{
          open=await openPdf(this.hub,await this.hub.files.bytes(row.file.path));const texts=new Texts(open.pdf);
          await this.fields(row,open.pdf,texts);
          if(await this.pages(row,open.pdf,texts,()=>!s.stop,(p,c)=>{s.page=p;s.count=c;this.tell()}))done++;
        }catch(e){
          if(['full','offline','closed','off','not_approved','reader'].includes(e.code))throw e;
          failed.push({id:row.id,why:e.message});if(['password','broken','empty'].includes(e.code))await this.mark(row.id,{hash:row.file.hash,why:e.code}).catch(()=>{});
        }finally{await open?.close()}
      }
      return {done,failed,stopped:s.stop};
    }finally{this.state=null;this.tell()}
  }
}
