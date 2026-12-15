// The only credential in this container expires with the isolated task network.
import {readFileSync, writeFileSync, mkdirSync, existsSync, symlinkSync} from 'node:fs';
import {spawn} from 'node:child_process';
const token = readFileSync('/run/secrets/session_password','utf8').trim();
const id = process.env.WORKER_MODEL;
const [provider, model] = id.split('/');
const upstream = {
  'deeprelay/deepseek-v4.1-flash': 'deepseek-v4.1-flash',
  'vibe/mistral-large-4': 'mistral-large-4',
  'vibe/glm-5.3': 'zai-glm-5-3'
}[id];
if (!upstream || token.length < 32) throw Error('Invalid worker configuration');
const config = {model:id, providers:{[provider]:{
  package:'@opencode/ai/providers/openai-compatible',
  settings:{baseURL:'http://gateway:8080/'+provider+'/v1',apiKey:token},
  models:{[model]:{name:model,modelID:upstream,capabilities:{tools:true,input:['text'],output:['text']},
    limit:{context:provider==='vibe'?1048576:200000,output:32000}}}
}}};
const dir='/tmp/home/.config/opencode';
mkdirSync(dir,{recursive:true});
writeFileSync(dir+'/opencode.jsonc', JSON.stringify(config),{mode:0o600});
// Hub 1.110.0: the hub's skill store, mounted read-only by the receiver, is where OpenCode looks for skills.
if (existsSync('/task/skills/.aihub-skills')) symlinkSync('/task/skills', dir+'/skills');
const proc=spawn('opencode',['serve','--hostname','0.0.0.0','--port','4096'],{
  env:{...process.env,OPENCODE_SERVER_PASSWORD:token},stdio:'inherit'});
proc.on('exit',code=>process.exit(code??1));
process.on('SIGTERM',()=>proc.kill('SIGTERM'));
setTimeout(()=>proc.kill('SIGKILL'),Number(process.env.LIFETIME)*1000).unref();
