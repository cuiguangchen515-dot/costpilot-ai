import {solve} from './solve'
self.onmessage=(event:MessageEvent)=>{
  try{self.postMessage({result:solve(event.data)})}
  catch(e){self.postMessage({error:String(e)})}
}
