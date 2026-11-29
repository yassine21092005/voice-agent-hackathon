import { useEffect, useRef, useState } from "react";
import type { StudioAudio, StudioSample } from "@kit/shared";
import { Headphones, Download, Volume2 } from "lucide-react";
import { Button, Segmented } from "@/ui";
import { localTrack } from "@/features/assistant/studio-recording";

export async function api<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(path,{method:body===undefined?"GET":"POST",headers:{"content-type":"application/json"},
    body:body===undefined?undefined:JSON.stringify(body), signal:AbortSignal.timeout(12000)});
  const data=await res.json();
  if(!res.ok)throw Error(typeof data.detail==="string"?data.detail:"Vérifiez les paramètres puis réessayez.");
  return data as T;
}
const base=(id:string)=>"/ai/studio/sample/"+encodeURIComponent(id);
export const prepare=(id:string,regenerate=false)=>api<StudioAudio>(base(id)+"/audio?regenerate="+regenerate,{});
const rates=["0.75","1","1.25","1.5"];
export function Replay({id,initial}:{id:string;initial?:StudioSample}){
  const [sample,setSample]=useState(initial),[state,setState]=useState<StudioAudio>(),[open,setOpen]=useState(false);
  const [error,setError]=useState(""),[rate,setRate]=useState("1"),[line,setLine]=useState(-1);
  const [original,setOriginal]=useState(""),[textUrl,setTextUrl]=useState("");
  const player=useRef<HTMLAudioElement>(null);
  const version=useRef(0);
  async function load(force=false){
    const n=++version.current;
    setOpen(true);setError("");
    try{
      const s=initial??await api<StudioSample>(base(id));
      if(n!==version.current)return;
      setSample(s);
      const local=await localTrack(id).catch(()=>undefined);
      if(n!==version.current)return;
      if(local){setOriginal(URL.createObjectURL(local.blob));setState({status:"ready",key:id,progress:100,offsets:local.offsets});return;}
      if(!s.lines.length){setError("Aucun échange enregistré pour cet appel.");return;}
      const audio=await prepare(id,force);
      if(n===version.current)setState(audio);
    }catch(e){if(n===version.current)setError((e as Error).message);}
  }
  useEffect(()=>()=>{version.current++;},[]);
  useEffect(()=>()=>{if(original)URL.revokeObjectURL(original);},[original]);
  useEffect(()=>{
    if(!sample)return;
    const url=URL.createObjectURL(new Blob([sample.lines.map(l=>(l.who==="agent"?"Léa":"Client")+" · "+l.text).join("\n")],{type:"text/plain;charset=utf-8"}));
    setTextUrl(url);return()=>URL.revokeObjectURL(url);
  },[sample]);
  useEffect(()=>{
    if(state?.status!=="working"&&state?.status!=="queued")return;
    let live=true;
    const timer=setTimeout(()=>api<StudioAudio>(base(id)+"/audio").then(s=>{if(live)setState(s);})
      .catch(()=>{if(live){setError("Connexion interrompue. Le texte reste disponible.");setState(undefined);}}),750);
    return()=>{live=false;clearTimeout(timer);};
  },[id,state]);
  const offsets=state?.offsets??[],src=original||base(id)+"/download?v="+state?.key;
  if(!open)return <Button size="sm" onClick={()=>void load()}><Headphones size={14}/>Écouter la conversation</Button>;
  return <div className="space-y-2 rounded-[6px] border border-border bg-card p-3">
    <div className="flex items-center justify-between gap-2"><strong className="flex gap-2"><Volume2 size={16}/>Écouter la conversation</strong>
      <Button size="sm" variant="ghost" onClick={()=>{version.current++;setOpen(false);}}>Fermer</Button></div>
    {sample&&<p className="text-xs text-muted-foreground">{sample.profile} · {sample.outcome} · {original?"Enregistrement local autorisé":"Voix de synthèse"}</p>}
    <div role="status">{error||state?.message||(!state?"Ouverture…":state.status==="queued"?"En file d’attente":state.status==="working"?"Préparation de l’audio · "+state.progress+" %":"")}</div>
    {state?.status==="ready"&&<><audio controls preload="metadata" className="w-full" aria-label="Lecture de la conversation" ref={player} src={src}
      onTimeUpdate={e=>{const t=e.currentTarget.currentTime;setLine(offsets.reduce((n,o,i)=>o>=0&&o<=t?i:n,-1));}}
      onLoadedMetadata={e=>{e.currentTarget.playbackRate=Number(rate);}}/>
      <Segmented value={rate} onChange={v=>{setRate(v);if(player.current)player.current.playbackRate=Number(v);}} options={rates.map(id=>({id,label:id+"×"}))}/>
      <a className="ml-2 inline-flex items-center gap-1 text-primary underline" href={src} download="conversation.wav"><Download size={13}/>Audio</a></>}
    <div className="max-h-60 space-y-1 overflow-auto">{sample?.lines.map((l,i)=><button key={i} type="button" disabled={offsets[i]==null||offsets[i]<0}
      aria-current={line===i?"true":undefined} onClick={()=>{if(player.current)player.current.currentTime=offsets[i];}}
      className={"block w-full rounded-[4px] border-l-2 p-2 text-left text-xs "+(l.who==="agent"?"border-violet":"border-primary")+(line===i?" bg-row-selected font-medium":"")}>
      <strong>{l.who==="agent"?"Léa":"Client"}</strong> {l.tag&&<span className="text-muted-foreground"> · {l.tag}</span>}<br/>{l.text}</button>)}</div>
    <div className="flex flex-wrap items-center gap-3">{textUrl&&<a className="text-primary underline" href={textUrl} download="conversation.txt">Télécharger le texte</a>}
      {!original&&state&&["ready","failed"].includes(state.status)&&<Button size="sm" onClick={()=>void load(true)}>Régénérer</Button>}</div>
  </div>;
}
