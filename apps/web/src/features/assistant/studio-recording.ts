/** Opt-in only. Store actual microphone and synthesized clips locally, with their original timing. */
interface Clip { chunks: BlobPart[]; at: number; who: "client" | "agent"; end?: number }
export interface LocalTrack { blob: Blob; offsets: number[]; at: number }
async function database() {
  return new Promise<IDBDatabase>((resolve,reject) => {
    const request = indexedDB.open("studio-recordings",1);
    request.onupgradeneeded = () => request.result.createObjectStore("tracks");
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}
export async function localTrack(id: string): Promise<LocalTrack | undefined> {
  const db = await database();
  return new Promise((resolve,reject) => {
    const tx = db.transaction("tracks","readwrite"), store = tx.objectStore("tracks");
    const cursor = store.openCursor();
    cursor.onsuccess = () => { const c=cursor.result; if(c){ if(Date.now()-c.value.at > 7*86400000)c.delete(); c.continue(); } };
    const q=store.get(id);
    tx.oncomplete=() => { db.close(); resolve(q.result && Date.now()-q.result.at < 7*86400000 ? q.result : undefined); };
    tx.onerror=() => { db.close(); reject(tx.error); };
  });
}
export class StudioRecording {
  private clips: Clip[] = [];
  private agent?: Clip;
  private caller?: Clip;
  private start = performance.now();
  private now() { return (performance.now()-this.start)/1000; }
  startAgent(mime:string) { if(mime.startsWith("audio/")) { this.agent={chunks:[],at:this.now(),who:"agent"}; this.clips.push(this.agent); } }
  playing() { if(this.agent)this.agent.at=this.now(); }
  agentChunk(chunk:ArrayBuffer) { this.agent?.chunks.push(chunk); }
  endAgent() { if(this.agent){ this.agent.end=this.now(); this.agent=undefined; } }
  startCaller() { this.caller={chunks:[],at:this.now(),who:"client"}; this.clips.push(this.caller); }
  callerChunk(data:Blob) { this.caller?.chunks.push(data); }
  endCaller() { if(this.caller){ this.caller.end=this.now(); this.caller=undefined; } }
  typed() { this.clips.push({chunks:[],at:this.now(),who:"client"}); }
  async save(id:string,lines:{who:string}[]) {
    this.endAgent(); this.endCaller();
    const clips=this.clips.filter(c=>c.chunks.length);
    if(!clips.length)return false;
    const rate=16000, duration=Math.min(185,Math.max(...clips.map(c=>c.end ?? c.at))+.1);
    const mix=new OfflineAudioContext(1,Math.max(1,Math.ceil(duration*rate)),rate);
    const offsets:number[]=[];
    let cursor = 0;
    for(const line of lines) {
      const index=this.clips.findIndex((c,i)=>i>=cursor && line.who===c.who);
      if(index<0){offsets.push(-1);continue;}
      cursor=index+1;
      offsets.push(this.clips[index].at);
    }
    for(const c of clips) {
      const raw=await new Blob(c.chunks).arrayBuffer();
      const buffer=await mix.decodeAudioData(raw);
      const source=mix.createBufferSource(); source.buffer=buffer; source.connect(mix.destination);
      source.start(c.at,0,Math.min(buffer.duration,Math.max(.01,(c.end ?? duration)-c.at)));
    }
    const pcm=(await mix.startRendering()).getChannelData(0);
    const bytes=new ArrayBuffer(44+pcm.length*2), d=new DataView(bytes);
    const word=(at:number,s:string)=>[...s].forEach((x,i)=>d.setUint8(at+i,x.charCodeAt(0)));
    word(0,"RIFF");d.setUint32(4,36+pcm.length*2,true);word(8,"WAVEfmt ");d.setUint32(16,16,true);
    d.setUint16(20,1,true);d.setUint16(22,1,true);d.setUint32(24,rate,true);d.setUint32(28,rate*2,true);
    d.setUint16(32,2,true);d.setUint16(34,16,true);word(36,"data");d.setUint32(40,pcm.length*2,true);
    pcm.forEach((v,i)=>d.setInt16(44+i*2,Math.max(-1,Math.min(1,v))*32767,true));
    const db=await database();
    await new Promise<void>((resolve,reject)=>{const tx=db.transaction("tracks","readwrite");
      tx.objectStore("tracks").put({blob:new Blob([bytes],{type:"audio/wav"}),offsets,at:Date.now()},id);
      tx.oncomplete=()=>{db.close();resolve();};tx.onerror=()=>{db.close();reject(tx.error);};});
    return true;
  }
}
