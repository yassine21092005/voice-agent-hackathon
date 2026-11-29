# Repères temporels du projet et du studio

Extraits des sources à la date de cette branche. Les valeurs de transport sont des plafonds techniques. Les latences du guide sont des objectifs à mesurer. Les délais métier du jeu de données dépendent du client et du produit.

## Défi et objectifs

- BRIEF.md L3 — 24 heures pour construire un agent vocal qui fait un vrai travail dans l'ERP d'un grossiste alimentaire.
- BRIEF.md L77 — appel, repo d'équipe. Comptez 20 à 30 minutes la première fois.
- BRIEF.md L92 — 1. **Choisir le problème (H0 → H2).** Lisez les fiches clients (`data/context/clients/`) et les documents de
- BRIEF.md L96 — 2. **Écrire vos scénarios de test (H2 → H3).** 5 à 10 appels réalistes, dont des cas difficiles : client
- BRIEF.md L99 — 3. **Faire marcher le parcours de bout en bout (H3 → H8).** Vraies clés, vrai micro, un appel complet qui
- BRIEF.md L101 — 4. **Mesurer, puis améliorer (H8 → H20).** Notez la latence, le coût et les erreurs de chaque scénario.
- BRIEF.md L103 — 5. **Préparer la démo (H20 → H24).** Gelez le code, enregistrez la vidéo, préparez les slides, répétez la démo
- BRIEF.md L144 — À rendre avant la fin des 24 h :
- BRIEF.md L150 — - [ ] **Les slides** : 5 minutes maximum.
- BRIEF.md L151 — - [ ] **Une vidéo** de démo : 2 minutes maximum, un vrai appel de bout en bout.
- BRIEF.md L172 — - Bloqués plus de 20 minutes ? Venez voir l'équipe Stockline. On est là pour ça.
- GUIDE-VOIX.md L116 — | Endpointing | fin réelle de la parole → le système *décide* que l'appelant a fini | push-to-talk : 0 (le relâchement) ; VAD : le silence attendu |
- GUIDE-VOIX.md L144 — La page **Voix** affiche ces valeurs par tour et leur moyenne (`pages/voice/metrics.tsx`) : vert sous 1,5 s, orange
- GUIDE-VOIX.md L487 — Cible : **moins de 1,5 s** de la fin de parole au premier son (le vert de la page Voix). Ce tableau est un budget
- GUIDE-VOIX.md L493 — | Endpointing | 0 (push-to-talk) | 0 en push-to-talk ; 300–800 ms en VAD | 4.2 |
- GUIDE-VOIX.md L494 — | STT après fin de parole | 3,4–4,9 s **avant la transcription en direct** ; maintenant : texte final quelques centaines de ms après le relâchement (à remesurer) | ≈ 0,2–0,5 s | 4.1 (fait), vocabulaire |
- GUIDE-VOIX.md L495 — | Premier son de l'agent après le transcript | ≈ 4,2–4,4 s (LLM + outil) | ≈ 0,5–0,8 s | filler 4.7, cache 4.4, modèle 4.5, préchargement 4.6 |
- GUIDE-VOIX.md L496 — | TTS premier octet | 170–370 ms (chaud), 1,9 s (froid) | ≈ 0,2–0,3 s, jamais froid | 4.9 |
- GUIDE-VOIX.md L497 — | **Total** | **8,4 s (commande), 9,6 s (voix)**, avant la transcription en direct | **< 1,5 s** | |

## Limites et temporisations en service

- `apps/ai/app/agent/loop.py:46` — `async with asyncio.timeout(30):`
- `apps/ai/app/agent/prompts.py:107` — `if _meta_cache and time.monotonic() - _meta_cache[0] < 60:`
- `apps/ai/app/agent/prompts.py:111` — `res = await erp_http().get(f"{settings.erp_api_url}/api/meta", timeout=2)`
- `apps/ai/app/clients/http.py:20` — `_client = httpx.AsyncClient(timeout=httpx.Timeout(120, connect=10))`
- `apps/ai/app/clients/jev.py:79` — `timeout: float = 10.0,  # a decision is fast; don't let one hang a voice turn`
- `apps/ai/app/clients/mock_llm.py:411` — `await asyncio.sleep(0.008)  # feels like streaming`
- `apps/ai/app/clients/ws.py:19` — `ws = await connect(url, additional_headers=headers, max_size=None, open_timeout=10)`
- `apps/ai/app/routers/studio.py:37` — `async with asyncio.timeout(5):`
- `apps/ai/app/routers/studio.py:46` — `store.quota(identity, req.client.host, "projection", 60)`
- `apps/ai/app/routers/studio.py:58` — `store.quota(identity, req.client.host, "appel", 8)`
- `apps/ai/app/routers/studio.py:110` — `store.quota(identity, req.client.host, "voix-exemple", 18)`
- `apps/ai/app/routers/studio.py:114` — `async with asyncio.timeout(8):`
- `apps/ai/app/services/campaigns.py:37` — `MAX_AGENT_TURNS = 9`
- `apps/ai/app/services/campaigns.py:238` — `async with asyncio.timeout(175):`
- `apps/ai/app/services/campaigns.py:277` — `gate = asyncio.Semaphore(8)`
- `apps/ai/app/services/campaigns.py:373` — `async with asyncio.timeout(30):`
- `apps/ai/app/services/fillers.py` — `DELAY_S = 1.25` à compter d’une consultation ERP en cours. Une seule annonce d’attente par conversation. Les mesures historiques à 0,20 s incluaient une annonce dès la transcription.
- `apps/ai/app/services/studio_live.py:26` — `DURATION = 180`
- `apps/ai/app/services/studio_live.py:27` — `SILENCE = 40`
- `apps/ai/app/services/studio_live.py:28` — `MAX_TURNS = 12`
- `apps/ai/app/services/studio_live.py:67` — `async with asyncio.timeout(3):`
- `apps/ai/app/services/studio_live.py:123` — `frame = await asyncio.wait_for(self.ws.receive(), min(wait, 1))`
- `apps/ai/app/services/studio_live.py:131` — `and time.monotonic() - self.last_input > 24`
- `apps/ai/app/services/studio_live.py:134` — `self.start_turn(silence=True)`
- `apps/ai/app/services/studio_live.py:268` — `async with asyncio.timeout(4):`
- `apps/ai/app/services/studio_live.py:288` — `async def run_turn(self, conv, text=None, utterance=None, silence=False):`
- `apps/ai/app/services/studio_live.py:296` — `text = (await asyncio.wait_for(utterance.text(), 6)).strip()`
- `apps/ai/app/services/studio_live.py:339` — `await asyncio.wait_for(speaker.finish(), 10)`
- `apps/ai/app/services/studio_replay.py:27` — `gate = asyncio.Semaphore(2)`
- `apps/ai/app/services/studio_replay.py:91` — `studio_store.quota(owner, host, "audio", 12)`
- `apps/ai/app/services/studio_replay.py:105` — `async with asyncio.timeout(100), gate:`
- `apps/ai/app/services/studio_replay.py:112` — `async with asyncio.timeout(10):`
- `apps/ai/app/services/studio_replay.py:135` — `"until": time.monotonic() + 90,`
- `apps/ai/app/services/studio_store.py:13` — `RETENTION = 7 * 86400`
- `apps/ai/app/services/studio_store.py:19` — `db = sqlite3.connect(ROOT / "training.sqlite", timeout=2)`
- `apps/ai/app/services/studio_store.py:30` — `db.execute("DELETE FROM usage WHERE at < ?", (time.time() - 3600,))`
- `apps/ai/app/services/studio_store.py:31` — `db.execute("DELETE FROM ticket WHERE at < ?", (time.time() - 60,))`
- `apps/ai/app/services/studio_store.py:48` — `ttl = 900 if confirm else 50`
- `apps/ai/app/services/studio_store.py:63` — `buckets = [(f"{owner}:{action}", maximum), (f"{host}:{action}", maximum * 5)]`
- `apps/ai/app/services/utterance.py:24` — `FINAL_TIMEOUT_S = 5.0  # after audio_end, how long to wait for the live stream's final words before the fallback`
- `apps/ai/app/services/voice_audit.py:26` — `await asyncio.wait_for(record_voice_turn.fn(ctx, record), 3)`
- `apps/ai/app/services/voice_audit.py:57` — `await asyncio.sleep(10)`
- `apps/ai/app/services/voice_session.py:178` — `cutoff = time.monotonic() - 12 * 3600`
- `apps/ai/app/services/voice_session.py:253` — `text = await asyncio.wait_for(utterance.text(), timeout=12)`
- `apps/ai/app/services/voice_session.py:500` — `async with asyncio.timeout(12):`
- `apps/ai/app/services/voice_session.py:514` — `self.cooldowns[provider] = (time.monotonic() + 90, self.failure_code)`
- `apps/ai/app/tools/erp.py:33` — `_http, _http_loop = httpx.AsyncClient(timeout=10), loop`
- `apps/backend/app/routers/buyer.py:86` — `event = await asyncio.wait_for(queue.get(), 15)`
- `apps/backend/app/routers/system.py:113` — `ev = await asyncio.wait_for(queue.get(), timeout=15)`
- `apps/backend/app/services/buyer.py:18` — `crud.buyer_links.put({"id": hashlib.sha256(token.encode()).hexdigest(), "orderId": id, "expires": time.time() + 12 * 3600})`
- `apps/backend/app/services/campaigns.py:137` — `if calendar_date.fromisoformat(date).weekday() >= 5 or not (600 <= minute < 780 or 840 <= minute < 1200):`
- `apps/web/src/features/assistant/ai-client.ts:33` — `refetchInterval: (q) => (q.state.status === "error" ? 5_000 : 60_000),`
- `apps/web/src/features/assistant/silence-endpoint.ts:10` — `if (now - this.voiceSince >= 120) this.lastVoice = now;`
- `apps/web/src/features/assistant/silence-endpoint.ts:14` — `if (now - this.start >= 30000) return true;`
- `apps/web/src/features/assistant/silence-endpoint.ts:15` — `return this.lastVoice === undefined ? now - this.start >= 7000 : now - this.lastVoice >= 700;`
- `apps/web/src/features/assistant/studio-recording.ts:41` — `const rate=16000, duration=Math.min(185,Math.max(...clips.map(c=>c.end ?? c.at))+.1);`
- `apps/web/src/features/assistant/useVoiceSession.ts:224` — `if (alive.current && !studioTicket) window.setTimeout(() => { if (ws.current === sock) connect(); }, 3000);`
- `apps/web/src/pages/campaigns/index.tsx:118` — `refetchInterval: (q) => (q.state.data && ["scoring", "running"].includes(q.state.data.status) ? 700 : false),`
- `apps/web/src/pages/campaigns/replay.tsx:9` — `body:body===undefined?undefined:JSON.stringify(body), signal:AbortSignal.timeout(12000)});`
- `apps/web/src/pages/campaigns/studio.tsx:84` — `try{const res=await fetch("/ai/studio/example-voice/"+encodeURIComponent(profile==="libre"?"négociateur":profile)+"/"+demo,{signal:AbortSignal.timeout(10000)});`
- `docker-compose.yml:14` — `command: uvicorn app.main:app --host 0.0.0.0 --port 4000 --reload --reload-dir app --timeout-graceful-shutdown 2`
- `docker-compose.yml:25` — `test: ["CMD", "python", "-c", "import urllib.request,sys; urllib.request.urlopen('http://localhost:4000/api/meta', timeout=2)"]`
- `docker-compose.yml:26` — `interval: 5s`
- `docker-compose.yml:27` — `timeout: 3s`
- `docker-compose.yml:28` — `retries: 40`
- `docker-compose.yml:34` — `command: uvicorn app.main:app --host 0.0.0.0 --port 4100 --reload --reload-dir app --timeout-graceful-shutdown 2`
- `docker-compose.yml:49` — `test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:4100/health', timeout=2)"]`
- `docker-compose.yml:50` — `interval: 5s`
- `docker-compose.yml:51` — `timeout: 3s`
- `docker-compose.yml:52` — `retries: 40`

## Horloge métier et quotas

La date des lots, des livraisons et des contacts provient de `meta.today`. Les fenêtres de prospection fictives sont 10–13 h et 14–20 h, en semaine. Le studio interactif reste disponible à toute heure. Les prix du jour, heures de criée, délais de préparation et exceptions par client figurent dans `data/context/02-journee-type.md`, `data/context/05-prix-et-credit.md` et les fiches clients. Le planning du standard entrant (20 h–4 h) décrit le fonctionnement métier.

Les plafonds réels des comptes Soniox, ElevenLabs et Anthropic dépendent du compte. Le dépôt ne contient ni quota contractuel ni garantie de disponibilité.
