import { useEffect, useRef, useState } from "react";
import { Headphones, Leaf, Mic, Phone, PhoneOff, Radio, SlidersHorizontal } from "lucide-react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { StudioConfig, StudioForecast, StudioSample } from "@kit/shared";
import { Button, Dot, Input, Money, Section, Select, SidePanel } from "@/ui";
import { useVoiceSession } from "@/features/assistant/useVoiceSession";
import { StudioRecording } from "@/features/assistant/studio-recording";
import { api, prepare, Replay } from "./replay";

const presets = { Prudent:[10,8,6], Équilibré:[18,5,12], Écoulement:[30,3,20] };
const profiles=["libre","enthousiaste","négociateur","pressé","méfiant","fidèle","malentendant"];
const options=(names:string[])=>names.map(value=>({value,label:value}));
type Lot={productId:string;name:string};
function Field({title,children}:{title:string;children:React.ReactNode}){
  return <label className="flex min-w-0 flex-col gap-1 text-xs text-secondary-foreground">{title}{children}</label>;
}
export function Studio({lots,productId,setProduct}:{lots:Lot[];productId:string;setProduct:(s:string)=>void}){
  const qc=useQueryClient();
  const history=useQuery({queryKey:["studio-history"],queryFn:()=>api<StudioSample[]>("/ai/studio/history")});
  const [show,setShow]=useState(false),[ticket,setTicket]=useState(""),[error,setError]=useState(""),[busy,setBusy]=useState(false);
  const [opt,setOpt]=useState(false),[preset,setPreset]=useState("Équilibré"),[report,setReport]=useState<StudioForecast>();
  const [batch,setBatch]=useState(""),[archive,setArchive]=useState(false);
  const [values,setValues]=useState<Omit<StudioConfig,"productId">>({opening:0,ceiling:18,markup:5,limit:12,seed:17,
    profile:"libre",persona:"chaleureuse",difficulty:"standard",apiCost:.04,phoneCost:.02});
  function set(k:keyof typeof values,v:string|number){setValues(x=>({...x,[k]:v}));}
  async function run(live:boolean){
    setBusy(true);setError("");
    try{
      await history.refetch({throwOnError:true});
      const body={...values,productId};
      if(live){const r=await api<{ticket:string}>("/ai/studio/start",body);setTicket(r.ticket);}
      else {setReport(await api<StudioForecast>("/ai/studio/forecast",body));await qc.invalidateQueries({queryKey:["studio-history"]});}
    }catch(e){setError((e as Error).message);}finally{setBusy(false);}
  }
  async function prewarm(){
    if(!report)return;
    const rows=report.calls.filter(s=>s.lines.length).sort((a,b)=>(a.outcome==="accepté"?a.offer.total:0)-(b.outcome==="accepté"?b.offer.total:0));
    const ids=new Set([rows[0],rows[Math.floor(rows.length/2)],rows.at(-1)].filter(Boolean).map(x=>x!.id));
    try{for(const id of ids)await prepare(id);setBatch(ids.size+" exemples demandés. Ouvrez le lecteur pour suivre la préparation.");}
    catch(e){setBatch((e as Error).message);}
  }
  return <Section title="Simulation anti-gaspi" bodyClassName="rounded-[6px] border border-border bg-card">
    <div className="flex flex-wrap items-center justify-between gap-3 border-l-2 border-violet p-4">
      <div><h3 className="flex items-center gap-2 font-semibold"><Radio size={17} className="text-violet"/>Studio d’entraînement</h3>
      <p className="mt-1 text-xs text-muted-foreground">Jouez le client ou comparez des offres sur les lots disponibles. Aucun appel téléphonique ni mouvement de stock.</p></div>
      <div className="flex flex-wrap gap-2"><Button onClick={()=>setArchive(v=>!v)}><Headphones size={14}/>Historique des essais</Button>
      <Button onClick={()=>setShow(true)}><SlidersHorizontal size={14}/>Simuler une campagne</Button>
      <Button variant="primary" onClick={()=>setShow(true)}><Phone size={14}/>Tester en direct</Button></div></div>
    {archive&&<div className="space-y-2 border-t p-3">{!history.data?.length&&<p>Aucun essai enregistré sur ce navigateur.</p>}
      {history.data?.map(s=><div key={s.id} className="space-y-1 border-b border-border pb-2"><strong>{s.product}</strong> · {s.profile} · {s.outcome}<div><Replay id={s.id} initial={s}/></div></div>)}</div>}
    {show&&<SidePanel id="training-studio" title={ticket?"Appel de simulation":"Simulation anti-gaspi"} subtitle="Studio d’entraînement · Léa" onClose={()=>{setTicket("");setShow(false);void history.refetch();}}>
      {ticket?<Live key={ticket} ticket={ticket} opt={opt} profile={values.profile} difficulty={values.difficulty} done={()=>{setTicket("");void history.refetch();}}/>:
      <div className="space-y-4 p-4"><Field title="Lot à proposer"><Select aria-label="Lot à proposer" value={productId} onChange={setProduct} options={lots.map(l=>({value:l.productId,label:l.name}))}/></Field>
      <Field title="Stratégie"><Select value={preset} onChange={v=>{const [ceiling,markup,limit]=presets[v as keyof typeof presets];setPreset(v);setValues(x=>({...x,ceiling,markup,limit,opening:0}));}} options={options(Object.keys(presets))}/></Field>
      <div className="grid grid-cols-2 gap-3">{([["opening","Remise initiale (%)",0,40],["ceiling","Remise maximale (%)",0,40],["markup","Marge sur coût min. (%)",3,50],
      ["limit","Appels par lot et par scénario",1,60],["seed","Graine reproductible",0,1000000],["apiCost","Budget API par appel (€)",0,10],["phoneCost","Téléphonie estimée (€)",0,10]] as const).map(([k,t,min,max])=>
        <Field key={k} title={t}><Input type="number" min={min} max={max} step={k.endsWith("Cost")?".01":"1"} value={values[k]} onChange={e=>set(k,Number(e.target.value))}/></Field>)}
        <Field title="Voix de Léa"><Select value={values.persona} onChange={v=>set("persona",v)} options={options(["chaleureuse","posée"])}/></Field>
        <Field title="Votre rôle"><Select value={values.profile} onChange={v=>set("profile",v)} options={options(profiles)}/></Field>
        <Field title="Difficulté"><Select value={values.difficulty} onChange={v=>set("difficulty",v)} options={options(["standard","difficile"])}/></Field></div>
      <div className="space-y-2 rounded-[4px] bg-muted p-3 text-xs leading-5"><p>Parlez avec un casque. Le micro transmet votre voix au service de transcription uniquement quand vous parlez. Vous pouvez tout saisir au clavier. Les textes des essais sont conservés sept jours.</p>
      <label className="flex items-start gap-2"><input type="checkbox" checked={opt} onChange={e=>setOpt(e.target.checked)}/>Conserver aussi l’audio original sur cet appareil pendant sept jours.</label></div>
      <div className="flex flex-wrap gap-2"><Button variant="primary" disabled={busy||!productId} onClick={()=>void run(true)}><Phone size={14}/>Commencer l’appel</Button>
      <Button disabled={busy||!productId} onClick={()=>void run(false)}><Leaf size={14}/>Calculer la projection</Button></div>
      {!lots.length&&<p role="status">Aucun lot disponible pour cet essai.</p>}{busy&&<p role="status">Préparation de l’offre…</p>}{error&&<p role="alert">{error}</p>}
      {report&&<div className="space-y-3 border-t border-border pt-3"><h3 className="font-semibold">Bilan anti-gaspi estimé</h3>
        <p>{report.recoveredQty} {report.unit} sauvés · ventes <Money value={report.revenue}/> · valeur au coût du lot écoulé <Money value={report.avoidedCost}/></p>
        <p>Marge <Money value={report.margin}/> · API <Money value={report.apiCost}/> · téléphonie <Money value={report.phoneCost}/></p>
        <p className="font-semibold">Gain net <Money value={report.net}/> · retour sur frais {(report.roi*100).toFixed(0)} %</p>
        <p className="text-xs text-muted-foreground">Fourchette simulée 5–95 % sur 100 tirages : <Money value={report.interval[0]}/> à <Money value={report.interval[1]}/>. Hypothèse de perte intégrale du lot invendu. Probabilités illustratives selon l’historique et le profil.</p>
        <Button size="sm" onClick={()=>void prewarm()}>Préparer trois exemples audio</Button>{batch&&<p role="status">{batch}</p>}
        {report.calls.map(s=><div key={s.id} className="space-y-1 border-t border-border pt-2"><p>{s.profile} · {s.outcome}</p><Replay id={s.id} initial={s}/></div>)}</div>}</div>}
    </SidePanel>}</Section>;
}

function Live({ticket,opt,done,profile,difficulty}:{ticket:string;opt:boolean;done:()=>void;profile:string;difficulty:string}){
  const [capture]=useState(()=>opt?new StudioRecording():undefined);
  const v=useVoiceSession(undefined,ticket,capture),sample=v.studioSample;
  const [input,setInput]=useState(""),[muted,setMuted]=useState(false),[elapsed,setElapsed]=useState(0),[saved,setSaved]=useState("");
  const savedId=useRef("");
  const [demo,setDemo]=useState(0),[playing,setPlaying]=useState(false),[demoError,setDemoError]=useState("");
  async function example(){
    setPlaying(true);setDemoError("");
    try{const res=await fetch("/ai/studio/example-voice/"+encodeURIComponent(profile==="libre"?"négociateur":profile)+"/"+demo,{signal:AbortSignal.timeout(10000)});
      if(!res.ok)throw Error("Exemple vocal indisponible. Utilisez le clavier.");
      await v.playExample(await res.blob());setDemo(n=>n+1);
    }catch(e){setDemoError((e as Error).message);}finally{setPlaying(false);}
  }
  useEffect(()=>{if(v.conn==="offline")return;const t=setInterval(()=>setElapsed(n=>n+1),1000);return()=>clearInterval(t);},[v.conn]);
  useEffect(()=>{if(v.conn!=="offline"||v.activity==="speaking"||!capture||!sample||savedId.current===sample.id)return;savedId.current=sample.id;
    void capture.save(sample.id,sample.lines).then(ok=>setSaved(ok?"Audio original conservé sur cet appareil.":"Aucun son enregistré.")).catch(()=>setSaved("Audio original indisponible. Le texte est conservé."));},[v.conn,v.activity,sample,capture]);
  const over=v.conn==="offline",status=over?"Terminé":({idle:"À votre écoute",thinking:"Réflexion",recording:"Micro ouvert",speaking:"Léa parle"}[v.activity]);
  return <div className="space-y-4 p-4"><div className="flex items-center justify-between"><strong className="flex items-center gap-2"><Dot tone={over?"muted":"violet"}/>{status}</strong><span className="num">{elapsed} s / 180 s</span></div>
    <p className="text-xs text-muted-foreground">Votre rôle : {profile}. {difficulty==="difficile"?"Demandez une concession puis interrompez la relecture.":"Essayez une objection avant de donner votre réponse."}</p>
    {sample&&<div className="rounded-[4px] border-l-2 border-primary bg-row-selected p-3"><strong>{sample.product}</strong><p>{sample.offer.qty} {sample.unit} · <Money value={sample.offer.price}/> par unité · remise {sample.offer.discount} %</p><p>Total HT <Money value={sample.offer.total}/></p></div>}
    <div role="log" aria-live="polite" className="max-h-64 space-y-2 overflow-auto">{sample?.lines.map((l,i)=><p key={i} className="text-xs"><strong className={l.who==="agent"?"text-violet":"text-primary"}>{l.who==="agent"?"Léa":"Vous"}</strong> · {l.text}</p>)}
    {v.turns.at(-1)?.caller.status==="recording"&&<p>{v.turns.at(-1)?.caller.text}</p>}</div>
    {v.lastError&&<p role="status">{v.lastError}</p>}{(v.mic==="denied"||v.mic==="unsupported")&&<p role="status">Micro indisponible. Continuez au clavier. Le micro nécessite HTTPS ou localhost.</p>}
    {!over?<><div className="flex flex-wrap gap-2"><Button disabled={muted||v.conn!=="ready"} variant="primary" onClick={()=>v.activity==="recording"?v.stopTalking():void v.startTalking(true)}><Mic size={14}/>{v.activity==="recording"?"Terminer ma phrase":"Prendre la parole"}</Button>
      <Button onClick={()=>{v.stopTalking();v.muteMic(!muted);setMuted(!muted);}}>{muted?"Réactiver le micro":"Couper le micro"}</Button>
      <Button variant="danger" onClick={v.hangup}><PhoneOff size={14}/>Raccrocher</Button></div>
      <form className="flex gap-2" onSubmit={e=>{e.preventDefault();v.sendText(input);setInput("");}}><Input aria-label="Réponse au clavier" placeholder="Répondre au clavier…" maxLength={800} value={input} onChange={e=>setInput(e.target.value)}/><Button type="submit" disabled={!input.trim()||v.conn!=="ready"}>Envoyer</Button></form></>:
      <div className="space-y-2"><strong>Résultat · {sample?.outcome??"Connexion interrompue"}</strong>
      {sample?.score!=null&&<><p>Grille de dialogue {sample.score}/5 · limites de l’offre vérifiées · {sample.durationS} s.</p>{sample.evidence?.map(t=><p key={t}>{t}</p>)}{sample.tips.map(t=><p key={t}>• {t}</p>)}</>}
      {saved&&<p>{saved}</p>}{sample&&<Replay id={sample.id} initial={sample}/>}<Button onClick={done}>Retour au studio</Button></div>}
    {!over&&<details className="text-xs"><summary>Essai avec un client de synthèse</summary><p className="my-2">Un exemple parlé traverse la même chaîne que le micro. Attendez la réponse entre les répliques.</p>
      <Button size="sm" disabled={playing||demo>=3||v.conn!=="ready"||v.activity==="recording"||v.activity==="thinking"} onClick={()=>void example()}>{playing?"Lecture du client…":"Jouer la réplique "+Math.min(3,demo+1)+" / 3"}</Button>{demoError&&<p role="status">{demoError}</p>}</details>}
    <details className="text-xs"><summary>Latence de lecture</summary>{v.turns.map(t=><p key={t.id}>Tour {t.id} · lecture {t.perceivedMs??"—"} ms · transcription {t.timings?.sttMs??"—"} ms · interprétation {t.timings?.llmTotalMs??"—"} ms · synthèse (1er octet / total) {t.timings?.ttsFirstByteMs??"—"} / {t.timings?.ttsTotalMs??"—"} ms</p>)}</details>
  </div>;
}
