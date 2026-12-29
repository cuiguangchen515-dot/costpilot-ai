// For reproducible local checks. No outbound network, workers, or child processes.
const deny=()=>{throw Error('Offline regression: network and process creation disabled')}
for(const m of ['http','https','net','tls','dgram','dns','child_process']){
 const mod=require('node:'+m)
 for(const k of ['request','get','connect','createConnection','createServer','createSocket','lookup','resolve','exec','execFile','spawn','fork','execSync','spawnSync','execFileSync'])if(typeof mod[k]==='function')mod[k]=deny
}
require('node:net').Socket.prototype.connect=deny
global.fetch=deny; global.WebSocket=deny
