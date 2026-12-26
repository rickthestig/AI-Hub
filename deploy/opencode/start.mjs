// The only credential in this container expires with the isolated task network.
import {readFileSync, writeFileSync, mkdirSync, existsSync, symlinkSync, accessSync, constants} from 'node:fs';
import {spawn} from 'node:child_process';
import {createServer} from 'node:http';
const token = readFileSync('/run/secrets/session_password','utf8').trim();
const id = process.env.WORKER_MODEL;
const [provider, model] = id.split('/');
// Hub 1.137.0: Codex or Claude Code on the account's own plan (docs/plan-signins.md). The receiver runs `codex exec` or `claude -p` in this
// container itself; OpenCode does not start and gets no sign-in. This keeps the container up and answers the health check (401, as
// OpenCode's server does) until the lifetime ends.
const PLAN_MODELS = ['codex/default', 'claude/sonnet', 'claude/opus'];
if (PLAN_MODELS.includes(id)) {
  if (token.length < 32) throw Error('Invalid worker configuration');
  const holder = createServer((req, res) => { res.writeHead(401); res.end(); });
  holder.listen(4096, '127.0.0.1');
  process.on('SIGTERM', () => process.exit(0));
  setTimeout(() => process.exit(0), Number(process.env.LIFETIME) * 1000).unref();
} else {
// Hub 1.216.0: a provider from the hub's list (Settings, Infrastructure, Model providers for Docker workers). The receiver (client
// aihub-1.89.0) passes the endpoint's own model id in UPSTREAM_MODEL and the model's limits in MODEL_CONTEXT and MODEL_OUTPUT; the
// gateway forwards to the provider's address. With UPSTREAM_MODEL empty the three models below are the only ones, as before.
const listed = (process.env.UPSTREAM_MODEL || '').trim();
const upstream = listed || {
  'deeprelay/deepseek-v4.1-flash': 'deepseek-v4.1-flash',
  'vibe/mistral-large-4': 'mistral-large-4',
  'vibe/glm-5.3': 'zai-glm-5-3'
}[id];
if (!upstream || !provider || !model || token.length < 32) throw Error('Invalid worker configuration');
const limitOf = (name, fallback) => { const n = Number(process.env[name]); return listed && Number.isInteger(n) && n > 0 ? n : fallback; };
const config = {model:id, providers:{[provider]:{
  package:'@opencode/ai/providers/openai-compatible',
  settings:{baseURL:'http://gateway:8080/'+provider+'/v1',apiKey:token},
  models:{[model]:{name:model,modelID:upstream,capabilities:{tools:true,input:['text'],output:['text']},
    limit:{context:limitOf('MODEL_CONTEXT',provider==='vibe'?1048576:200000),output:limitOf('MODEL_OUTPUT',32000)}}}
}}};
// Hub 1.131.0: the OpenCode config the hub gives this board work (MCP servers, instructions, agents, formatters...), mounted read-only
// by the receiver (client aihub-1.64.0). The hub already left out the fields it owns; they are dropped here too, so the model, its
// gateway and the server's settings always stay the hub's. Keys come from /run/aihub-keys through {file:...} in the config itself.
const HUB_OWNED=['model','small_model','provider','providers','server','share','autoupdate','permission','username','disabled_providers','enabled_providers','$schema'];
const userFile='/task/user-config/opencode-user.json';
if (existsSync(userFile)) {
  let user;
  try { user=JSON.parse(readFileSync(userFile,'utf8')); } catch { throw Error('The hub\'s OpenCode config is not valid JSON'); }
  if (!user || typeof user!=='object' || Array.isArray(user)) throw Error('The hub\'s OpenCode config is not an object');
  for (const k of HUB_OWNED) delete user[k];
  Object.assign(config,user,{model:config.model,providers:config.providers});
}
const dir='/tmp/home/.config/opencode';
mkdirSync(dir,{recursive:true});
writeFileSync(dir+'/opencode.jsonc', JSON.stringify(config),{mode:0o600});
// Hub 1.110.0: the hub's skill store, mounted read-only by the receiver, is where OpenCode looks for skills.
if (existsSync('/task/skills/.aihub-skills')) symlinkSync('/task/skills', dir+'/skills');
// Hub 1.130.0: package downloads (uv, pip, npm, corepack) are cached on disk in /task/cache, a folder the receiver makes for this
// attempt and removes after it (client aihub-1.63.0). An older receiver mounts nothing writable there, so they stay in /tmp, which counts
// against the container's memory.
function writable(path) {
  try { accessSync(path, constants.W_OK); return true; } catch { return false; }
}
const cache = writable('/task/cache') ? '/task/cache' : '/tmp/home/.cache';
mkdirSync(cache,{recursive:true});
const caches = {XDG_CACHE_HOME:cache, UV_CACHE_DIR:cache+'/uv', PIP_CACHE_DIR:cache+'/pip', npm_config_cache:cache+'/npm',
  COREPACK_HOME:cache+'/corepack', GOCACHE:cache+'/go-build', GOMODCACHE:cache+'/go-mod'};
// Hub 1.283.0: the project's own opencode.json and .opencode stay out of a run with nobody there (client aihub-1.100.0, contained.py).
const own = process.env.PROJECT_SETTINGS==='leave' ? {OPENCODE_DISABLE_PROJECT_CONFIG:'1'} : {};
const proc=spawn('opencode',['serve','--hostname','0.0.0.0','--port','4096'],{
  env:{...process.env,...caches,...own,OPENCODE_SERVER_PASSWORD:token},stdio:'inherit'});
proc.on('exit',code=>process.exit(code??1));
process.on('SIGTERM',()=>proc.kill('SIGTERM'));
setTimeout(()=>proc.kill('SIGKILL'),Number(process.env.LIFETIME)*1000).unref();
}
