/* PDF.js for the library (Research library): started once, only from the plugin's own files. The screen's origin is opaque, so the worker comes through hub.worker and what
   the worker needs (letter tables, fonts, picture readers) by whole addresses of the plugin. Scripts inside a PDF never run: their sandbox is not even part of the plugin. */
import {pageText} from './text.mjs';
let lib=null;
const fail=(code,message)=>Object.assign(Error(message),{code});
export function engine(hub){
  lib||=import(hub.asset('vendor/pdf.min.mjs')).catch(e=>{lib=null;throw fail('reader',`The part that shows PDFs could not be started (${e.message}). An owner can get it again in Settings, Plugins.`)});return lib;
}
/** A worker of its own for each document; the first word it says tells that it runs. */
async function helper(hub){
  const w=hub.worker('vendor/pdf.worker.min.mjs');
  await new Promise((yes,no)=>{
    const late=setTimeout(()=>no(fail('reader','The part that shows PDFs did not start.')),20000),done=f=>x=>{clearTimeout(late);w.removeEventListener('message',ok);w.removeEventListener('error',bad);f(x)},ok=done(yes),bad=done(e=>{w.terminate();no(fail('reader',`The part that shows PDFs could not be started${e.message?' ('+e.message+')':''}.`))});
    w.addEventListener('message',ok);w.addEventListener('error',bad);
  });
  return w;
}
/** Opens a PDF from its bytes. password(again) asks the person and gives the word, or null to stop. -> {pdf, close} */
export async function openPdf(hub,bytes,{password}={}){
  if(!bytes?.byteLength)throw fail('empty','This file is empty.');
  const js=await engine(hub),w=await helper(hub).catch(()=>null);let stopped=false;
  if(!w){js.GlobalWorkerOptions.workerSrc=hub.asset('vendor/pdf.worker.min.mjs');await import(js.GlobalWorkerOptions.workerSrc).catch(e=>{throw fail('reader',`The part that shows PDFs could not be started (${e.message}). An owner can get it again in Settings, Plugins.`)})}   // no worker in this browser: PDF.js then reads the file on the page itself, a little slower
  const worker=js.PDFWorker.create(w?{port:w}:{});document.documentElement.dataset.reads=w?'apart':'here';
  const task=js.getDocument({data:new Uint8Array(bytes),worker,cMapUrl:hub.asset('vendor/cmaps/'),standardFontDataUrl:hub.asset('vendor/standard_fonts/'),wasmUrl:hub.asset('vendor/wasm/'),iccUrl:hub.asset('vendor/iccs/'),useWorkerFetch:true,enableXfa:false,verbosity:0});
  const close=async()=>{await Promise.race([task.destroy().catch(()=>{}),new Promise(r=>setTimeout(r,3000))]);worker.destroy();w?.terminate()};
  if(password)task.onPassword=async(again,why)=>{let word=null;try{word=await password(why===js.PasswordResponses.INCORRECT_PASSWORD)}catch{}stopped=word===null;again(stopped?Error('stopped'):word)};
  try{return {pdf:await task.promise,js,close}}
  catch(e){
    await close();
    if(stopped)throw fail('password','This PDF needs its password. Open it again when you have it.');
    if(e.name==='PasswordException')throw fail('password','This PDF is locked with a password.');
    if(e.name==='InvalidPDFException')throw fail('broken','This file is not a PDF, or it is damaged. Open it in another program to check it, and save it to the project again.');
    throw e;
  }
}
/** The words of the pages, each read once. */
export class Texts{
  constructor(pdf){this.pdf=pdf;this.kept=new Map()}
  get(n){let t=this.kept.get(n);if(!t){t=this.pdf.getPage(n).then(async page=>({...pageText(await page.getTextContent(),page.getViewport({scale:1})),n}));t.catch(()=>this.kept.delete(n));this.kept.set(n,t)}return t}
}
/** The PDF's own fields, as metadata.mjs reads them. */
export async function ownFields(pdf){const m=await pdf.getMetadata().catch(()=>null);return {info:m?.info||{},xmp:k=>m?.metadata?.get(k)||''}}
export const nextTurn=()=>new Promise(r=>setTimeout(r,0));
