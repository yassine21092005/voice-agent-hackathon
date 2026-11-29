# Léa · Inbound voice latency review · 24 November 2026

## 1. Status

Implemented and measured on local branch `fix/voice-latency`. Starting deployment `258dde0` was backed up as `backup/voice-before-latency-review`. The last functional change is `568ac38`. 50 of 50 final core calls passed their playback, semantic and tool checks. The live website continues to use its original running service. This branch is ready for deployment review.

## 2. Timeline

- **23 Nov, 21:14 — `cc3b263`.** The kit already streamed provider audio. Its utterance reader closed the Soniox stream before returning a final transcript.
- **24 Nov, 00:02–00:52 — `03cb95e`, nested import commits, `828796f`.** Night-desk context, prompt caching and a waiting phrase 600 ms after transcription were followed by the import of consent, ERP order tools and fixture recordings. The earlier local speed-only folder has no matching Git commit. It used a 140 ms prerecorded acknowledgement and a direct read-only stock path.
- **01:14 — `00495ec`, fusion-v2.** Jev, caller context and parallel read tools. The waiting timer still started after transcription.
- **02:45 — `6d575a1`.** The waiting timer moved to 200 ms after release. This snapshot also introduced French pronunciation processing, explicit voice settings and a 650 ms Soniox endpoint setting.
- **03:58–04:42 — `ee20f7e`, `4ab47de`.** The first is a sibling forecasting/tool change. The second is an independent snapshot containing Talia, direct openings and one acknowledgement after 1.25 s of an outstanding ERP lookup. Its entire AI tree is identical to published `5ccefee` and the starting revision `258dde0` (`5793c3ad`).
- **06:22–07:50 — `a205248`, `35f27bd`, `4f58fd5`, `a0c0a77`, `ed5e369`.** Sibling changes cover text-block flushing and voice guards, suppression of step narration, forecast-aware tools, tool-name wording and documentation. The Haiku commit title does not select the runtime model.
- **13:43–14:55 — `732ccfa`, `b547e46`, `e7b1fac`, `608da73`, `c091122`, `56dd16b`.** Line-ending normalization, the delivery merge, order cutoff guidance, checkout replay fixes, a final spoken fallback, and archived model measurements. These later sibling commits are outside the deployed `ayoub_web` ancestry.

The chronological file inventory includes the import commits individually, the fetched remote tips and the local sources. [Complete timeline](apps/ai/tests/voice_bench/TIMELINE.md) · [Speed-only source hashes](apps/ai/tests/voice_bench/speed-source.json)

## 3. Benchmark

Times below are **browser playback median/p90, in milliseconds**. The last column measures delivery of the first byte of the actual answer at the server. Each single-caller cell contains ten attempts.

| Scenario | Starting build | Speed-only (includes acknowledgement) | 200 ms acknowledgement build | Final delivery | Final useful answer bytes |
|---|---:|---:|---:|---:|---:|
| Identity | 2348/2496 | 161/165 | 216/220 | 222/390 | 204/368 |
| Stock | 3760/3922 | 162/165 | 215/217 | 430/544 | 412/525 |
| Reviewed approval | 1574/1737 | 160/164 | 215/220 | 195/229 | 178/213 |
| Out-of-stock alternatives | 4336/4490 | 160/164 | 216/217 | 457/510 | 442/495 |

Five simultaneous callers, two groups: playback **3045/3970 → 360/529 ms**, with 10/10 correct final calls. The local speed snapshot played acknowledgement audio at 161/166 ms and sent useful answer bytes at 1933/3405 ms. Final useful bytes under load: 337/516 ms.

All twelve delivery approvals, including two under simultaneous load, were independently read back as `confirmed` from the disposable ERP.

The final four-scenario suite had **40/40** individual and **10/10** concurrent playbacks below the guide’s 1.5 s target. **35/40** individual and **6/10** concurrent calls were below the 500 ms stretch target. The slower, model-dependent diagnostic calls have their own rows. In the exploratory final service run, the p90 was 1,719 ms for complaints and 3,243 ms for the other question. These observations exclude any promise of sub-500 ms responses across all conversations. Across all recorded runs there are 600 browser trials, plus independent provider probes.

<details>
<summary>Every scenario and stage, including historical builds and failed assertions</summary>

### Detailed measurements

All durations are milliseconds, median / nearest-rank p90. Playback is Chromium’s first playing event from push-to-talk release. Useful is the server’s first byte carrying the answer. Soniox is the residual finalization after release. Claude TTFT is the first nonempty streamed text, tool-JSON or thinking delta of the first model call. Tools is the sum of tool execution times. TTS first is first answer synthesis to its first byte, including a local cache hit. Loop includes ERP and model orchestration. TTS total is cumulative synthesis time. End is release to the complete server reply and at least one playback event. Stages overlap.

A dash means the stage was skipped or no observation was emitted. The table includes timings for all available events, including failed turns. Pass is the semantic and tool assertion with audible playback and no error. Check the pass count alongside each percentile. Small five-client scenario groups should be interpreted together with the pooled batch.

Build keys: current = 258dde0 (identical AI tree in 4ab47de / 5ccefee), speed = unversioned local snapshot, fusion = 00495ec, release-ack = 6d575a1, restored = afaa58c (shortcuts/cache), restored-final = a9743e6 (+ asynchronous finalization cleanup), delivery = the shipped branch with the handoff fix. Side branches: side-voice-guard = a205248 / Sonnet, side-haiku = the same source with the explicit historical Haiku override if available, side-narration = 35f27bd, side-tool-language = a0c0a77, side-scenario-fixes = 608da73, side-silence = c091122. Diagnostic rows use the same referenced build as their prefix.

The four main questions use identical trimmed French WAVs, paced as live audio in 100 ms frames, a fresh WebSocket per call, the same Chromium player, network, ERP fixture and actor protocol. The approval times the final spoken yes following a real fixture order review. The ERP owns the reservation. Different revisions used their own voice defaults and the same project provider credentials. The main suite uses a small ERP fixture without company markdown. The separate prompt probe includes the real project context markdown. Provider load, cache state, and the time of day can vary.

Clarification/handoff rows use two products sharing the alias loup and verify the complaint is pending in the ERP after the caller hangs up. Earlier exploratory diagnostics used the kit’s single matching loup product; the question-mark assertion could reject a valid stock answer in those runs. Only the matching two-product diagnostic is used for the clarification comparison.

The deployed baseline, both restoration steps and the final delivery use isolated, serialized playback runs. Following the request to finish faster, the extra Haiku override and matched clarification/handoff replays share the host. The last sibling revision may overlap these supplementary calls. Use those runs for correctness and approximate historical context; the headline speedup uses the isolated runs.

## 1 simultaneous caller

| Build | Scenario | Pass/n | Played | Useful | Soniox | Claude TTFT | ERP tools | TTS first | Loop | TTS total | End |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| current | Identity | 10/10 | 2348/2496 | 2334/2478 | 1298/1586 | 559/785 | — | 144/208 | 951/1180 | 634/755 | 2864/3010 |
| current | Stock | 10/10 | 3760/3922 | 3740/3906 | 1570/1616 | 850/880 | 22/28 | 212/268 | 1964/2114 | 516/570 | 4090/4169 |
| current | Approval | 10/10 | 1574/1737 | 1558/1723 | 1381/1543 | — | 10/14 | 156/172 | 12/15 | 199/216 | 1608/1774 |
| current | Alternatives | 10/10 | 4336/4490 | 4320/4476 | 1560/1611 | 835/912 | 26/30 | 201/282 | 2534/2696 | 1046/1147 | 5128/5358 |
| speed | Identity | 10/10 | 161/165 | 2342/2582 | 1328/1590 | 526/764 | — | 142/184 | 1099/1403 | 878/992 | 3066/3506 |
| speed | Stock | 10/10 | 162/165 | 1531/1869 | 1268/1648 | — | 26/28 | 192/231 | 28/31 | 410/461 | 1774/2069 |
| speed | Approval | 10/10 | 160/164 | 1522/1748 | 1317/1594 | — | 10/12 | 143/170 | 12/13 | 284/325 | 1606/1840 |
| speed | Alternatives | 10/10 | 160/164 | 3688/4324 | 1558/1670 | 880/1197 | 20/22 | 210/266 | 2006/2560 | 956/1076 | 4561/5063 |
| release-ack | Identity | 10/10 | 216/220 | 2350/2720 | 1438/1739 | 565/622 | — | 146/198 | 1018/1156 | 672/711 | 2855/3275 |
| release-ack | Stock | 10/10 | 215/217 | 4555/4905 | 1462/1600 | 1620/1711 | 21/24 | 190/275 | 2936/3086 | 650/695 | 5001/5327 |
| release-ack | Approval | 10/10 | 215/220 | 1451/1758 | 1283/1570 | — | 10/14 | 143/169 | 12/15 | 205/259 | 1592/1851 |
| release-ack | Alternatives | 10/10 | 216/217 | 4070/4591 | 1300/1541 | 888/1010 | 24/36 | 190/238 | 2512/3145 | 1036/1171 | 4980/5322 |
| fusion | Identity | 10/10 | 2200/2411 | 2390/2984 | 1280/1567 | 615/765 | — | 158/202 | 1150/1235 | — | 2790/3604 |
| fusion | Stock | 10/10 | 2009/2040 | 3646/4157 | 1364/1405 | 880/997 | 22/30 | 195/215 | 2130/2415 | — | 4445/4903 |
| fusion | Approval | 10/10 | 1526/1616 | 1508/1599 | 1338/1424 | — | 12/16 | 142/156 | 14/19 | — | 1600/1672 |
| fusion | Alternatives | 8/10 | 1984/2101 | 4504/5969 | 1354/1428 | 1556/2478 | 29/34 | 202/288 | 4220/4406 | — | 6732/7373 |
| restored | Identity | 10/10 | 1450/1562 | 1433/1534 | 1342/1532 | — | — | 0/0 | 0/1 | 14/27 | 1450/1562 |
| restored | Stock | 10/10 | 1668/1791 | 1654/1768 | 1328/1463 | — | 21/27 | 296/319 | 23/30 | 322/492 | 1696/1799 |
| restored | Approval | 10/10 | 1277/1634 | 1259/1614 | 1246/1390 | — | 10/12 | 0/0 | 12/14 | 10/12 | 1277/1634 |
| restored | Alternatives | 10/10 | 1647/1852 | 1632/1840 | 1377/1610 | — | 22/24 | 212/278 | 24/27 | 1052/1222 | 2449/2773 |
| restored-final | Identity | 10/10 | 216/1165 | 198/902 | 197/712 | — | — | 0/0 | 1/1 | 16/19 | 216/1254 |
| restored-final | Stock | 10/10 | 424/512 | 409/498 | 212/262 | — | 25/45 | 172/209 | 27/49 | 224/271 | 466/566 |
| restored-final | Approval | 10/10 | 200/318 | 183/297 | 169/212 | — | 10/15 | 0/0 | 12/16 | 10/15 | 200/318 |
| restored-final | Alternatives | 10/10 | 434/538 | 420/519 | 216/235 | — | 24/27 | 184/225 | 26/30 | 913/953 | 1115/1213 |
| delivery | Identity | 10/10 | 222/390 | 204/368 | 202/367 | — | — | 0/0 | 0/1 | 14/20 | 222/390 |
| delivery | Stock | 10/10 | 430/544 | 412/525 | 183/297 | — | 22/28 | 198/210 | 25/32 | 259/280 | 476/591 |
| delivery | Approval | 10/10 | 195/229 | 178/213 | 165/193 | — | 12/14 | 0/0 | 13/15 | 12/15 | 196/229 |
| delivery | Alternatives | 10/10 | 457/510 | 442/495 | 200/276 | — | 26/29 | 198/276 | 30/33 | 910/987 | 1132/1296 |
| side-voice-guard | Identity | 10/10 | 2592/2689 | 2634/2870 | 1548/1631 | 627/909 | — | 172/237 | 1002/1413 | — | 2960/3206 |
| side-voice-guard | Stock | 10/10 | 2286/2600 | 4750/5351 | 1268/1588 | 1704/2010 | 40/44 | 194/242 | 3267/3535 | — | 5274/6155 |
| side-voice-guard | Approval | 10/10 | 1684/1755 | 1670/1736 | 1517/1585 | — | 10/12 | 145/211 | 12/13 | — | 1738/1912 |
| side-voice-guard | Alternatives | 10/10 | 2605/2710 | 5576/6017 | 1590/1695 | 1930/2025 | 37/41 | 201/267 | 3828/4127 | — | 6192/6618 |
| side-haiku | Identity | 10/10 | 2321/2516 | 2306/2497 | 1422/1543 | 496/613 | — | 150/173 | 972/1118 | — | 2938/3216 |
| side-haiku | Stock | 10/10 | 2349/2595 | 3671/4328 | 1388/1579 | 1154/1356 | 39/56 | 181/336 | 2279/2592 | — | 4150/4652 |
| side-haiku | Approval | 10/10 | 1641/2384 | 1620/2363 | 1420/1920 | — | 12/21 | 176/215 | 12/23 | — | 1760/2405 |
| side-haiku | Alternatives | 10/10 | 2332/2699 | 4578/4898 | 1314/1685 | 1434/1557 | 42/51 | 202/224 | 3204/3803 | — | 5041/5619 |
| side-narration | Identity | 10/10 | 2562/2672 | 2618/2943 | 1542/1581 | 598/940 | — | 159/206 | 1028/1206 | — | 2953/3266 |
| side-narration | Stock | 10/10 | 2408/2525 | 3620/3808 | 1532/1576 | 823/953 | 36/50 | 178/318 | 1954/2110 | — | 4087/4293 |
| side-narration | Approval | 10/10 | 1500/1755 | 1478/1738 | 1308/1541 | — | 11/13 | 151/221 | 12/15 | — | 1550/1874 |
| side-narration | Alternatives | 6/10 | 2510/2594 | 3779/4582 | 1424/1570 | 958/1611 | 44/56 | 240/312 | 2219/3057 | — | 4214/5267 |
| side-tool-language | Identity | 10/10 | 2418/3011 | 2604/3065 | 1326/1964 | 628/800 | — | 155/222 | 1061/1169 | — | 2949/3497 |
| side-tool-language | Stock | 10/10 | 2574/2601 | 4538/4991 | 1558/1588 | 1450/1531 | 36/39 | 234/282 | 2840/3242 | — | 5109/5710 |
| side-tool-language | Approval | 10/10 | 1572/1793 | 1557/1773 | 1399/1544 | — | 11/13 | 139/168 | 12/15 | — | 1608/1807 |
| side-tool-language | Alternatives | 10/10 | 2245/2565 | 3737/3928 | 1282/1563 | 815/907 | 48/52 | 173/272 | 2142/2354 | — | 4346/4531 |
| side-scenario-fixes | Identity | 10/10 | 2310/2499 | 2326/2419 | 1264/1411 | 592/753 | — | 141/166 | 958/1117 | 448/517 | 2604/2739 |
| side-scenario-fixes | Stock | 10/10 | 2580/2656 | 4458/4765 | 1566/1641 | 1409/1619 | 36/51 | 212/234 | 2650/2991 | 576/635 | 4819/5148 |
| side-scenario-fixes | Approval | 10/10 | 1604/1793 | 1584/1778 | 1422/1623 | — | 11/13 | 144/170 | 12/15 | 192/230 | 1624/1838 |
| side-scenario-fixes | Alternatives | 1/10 | 2572/2730 | 3780/4031 | 1552/1712 | 1420/1601 | 42/42 | 180/215 | 2140/2472 | 470/678 | 4056/4501 |
| side-silence | Identity | 10/10 | 2410/3604 | 2394/3705 | 1412/1954 | 562/761 | — | 144/204 | 967/1336 | 462/582 | 2759/4202 |
| side-silence | Stock | 10/10 | 2573/2627 | 4498/5179 | 1556/1609 | 1594/1806 | 38/41 | 201/302 | 2745/3067 | 522/763 | 4924/5422 |
| side-silence | Approval | 10/10 | 1492/1808 | 1476/1790 | 1292/1607 | — | 12/18 | 153/186 | 14/21 | 212/247 | 1552/1813 |
| side-silence | Alternatives | 0/10 | 2292/2638 | 3480/3919 | 1274/1620 | 1368/1475 | — | 191/283 | 2054/2365 | 516/638 | 3916/4184 |
| current-diagnostics | Clarification | 3/3 | 4266/4744 | 4251/4516 | 1424/1656 | 779/785 | 18/34 | 237/252 | 2613/2642 | 746/806 | 4813/5078 |
| current-diagnostics | Complaint / handoff | 0/3 | 2591/2864 | 2578/2844 | 1331/1443 | 748/767 | — | 266/267 | 1261/1340 | 586/621 | 2939/3203 |
| restored-diagnostics | Clarification | 0/3 | 2781/3494 | 2763/3361 | 221/237 | 756/1101 | 18/33 | 194/385 | 2363/2758 | 576/952 | 3093/3933 |
| restored-diagnostics | Complaint / handoff | 2/3 | 1226/1457 | 1211/1440 | 144/185 | 602/622 | — | 204/349 | 1116/1133 | 559/780 | 1570/1874 |
| delivery-diagnostics | Clarification | 3/3 | 3199/3243 | 3090/3230 | 329/339 | 740/831 | 18/32 | 192/210 | 2594/2695 | 600/692 | 3507/3714 |
| delivery-diagnostics | Complaint / handoff | 3/3 | 1537/1719 | 1515/1706 | 134/167 | 817/970 | — | 304/323 | 1367/1578 | 777/888 | 1935/2274 |
| current-clarification-handoff | Clarification | 3/3 | 3585/6096 | 3569/5771 | 1324/2557 | 955/982 | 43/175 | 272/580 | 2091/2823 | 504/1280 | 3829/6480 |
| current-clarification-handoff | Complaint / handoff | 1/3 | 2418/3227 | 2401/3203 | 1314/1432 | 569/955 | — | 283/493 | 1019/1586 | 521/936 | 2649/3654 |
| delivery-clarification-handoff | Clarification | 3/3 | 2267/4288 | 2250/3887 | 311/1020 | 665/900 | 23/163 | 221/486 | 1756/2405 | 603/808 | 2640/4289 |
| delivery-clarification-handoff | Complaint / handoff | 3/3 | 1757/2207 | 1723/2185 | 254/414 | 937/1233 | — | 294/348 | 1455/1701 | 636/704 | 2156/2494 |

## 5 simultaneous callers

| Build | Scenario | Pass/n | Played | Useful | Soniox | Claude TTFT | ERP tools | TTS first | Loop | TTS total | End |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| current | Identity | 3/3 | 2478/2707 | 2458/2691 | 1295/1661 | 581/663 | — | 195/233 | 1058/1065 | 704/731 | 2959/3204 |
| current | Stock | 3/3 | 3916/3970 | 3900/3955 | 1579/1801 | 857/1203 | 21/30 | 134/231 | 1930/2194 | 460/558 | 4169/4188 |
| current | Approval | 2/2 | 1620/1807 | 1605/1793 | 1418/1565 | — | 12/14 | 172/215 | 13/15 | 210/239 | 1644/1819 |
| current | Alternatives | 2/2 | 4176/4559 | 4159/4542 | 1458/1603 | 752/790 | 36/53 | 206/249 | 2498/2692 | 1210/1313 | 5166/5609 |
| current | All | 10/10 | 3045/3970 | 3029/3955 | 1550/1661 | 734/1203 | 20/53 | 178/233 | 1382/2305 | 590/1107 | 3500/4723 |
| speed | Identity | 3/3 | 163/166 | 2500/2623 | 1534/1600 | 520/575 | — | 173/213 | 1054/1175 | 779/978 | 3034/3233 |
| speed | Stock | 3/3 | 161/170 | 1513/1708 | 1337/1554 | — | 24/27 | 145/152 | 26/29 | 319/365 | 1737/1885 |
| speed | Approval | 2/2 | 160/164 | 1732/1772 | 1540/1560 | — | 13/13 | 175/197 | 15/16 | 270/292 | 1830/1871 |
| speed | Alternatives | 2/2 | 158/158 | 3447/3489 | 1577/1593 | 788/854 | 22/23 | 182/188 | 1687/1750 | 948/949 | 4216/4263 |
| speed | All | 10/10 | 161/166 | 1933/3405 | 1544/1593 | 575/854 | 23/27 | 163/197 | 501/1624 | 552/949 | 2412/4170 |
| restored | Identity | 3/3 | 1308/1310 | 1281/1292 | 1277/1291 | — | — | 0/0 | 1/1 | 20/20 | 1309/1312 |
| restored | Stock | 3/3 | 1555/1644 | 1539/1629 | 1312/1345 | — | 29/48 | 177/284 | 32/54 | 220/419 | 1591/1767 |
| restored | Approval | 2/2 | 1312/1364 | 1292/1340 | 1278/1324 | — | 12/14 | 0/0 | 13/15 | 12/15 | 1312/1365 |
| restored | Alternatives | 2/2 | 1521/1627 | 1508/1613 | 1345/1442 | — | 18/20 | 141/148 | 21/22 | 843/845 | 2214/2315 |
| restored | All | 10/10 | 1390/1627 | 1371/1613 | 1284/1345 | — | 18/48 | 67/177 | 17/32 | 104/841 | 1424/2113 |
| restored-final | Identity | 3/3 | 154/259 | 137/234 | 135/232 | — | — | 0/0 | 1/1 | 16/20 | 156/259 |
| restored-final | Stock | 3/3 | 454/1117 | 437/1098 | 242/831 | — | 24/25 | 218/237 | 26/28 | 256/263 | 485/1121 |
| restored-final | Approval | 2/2 | 181/224 | 159/202 | 143/185 | — | 14/15 | 0/0 | 15/16 | 11/12 | 181/224 |
| restored-final | Alternatives | 2/2 | 416/504 | 396/481 | 210/292 | — | 20/21 | 164/167 | 21/22 | 829/850 | 1066/1128 |
| restored-final | All | 10/10 | 294/504 | 272/481 | 188/292 | — | 21/25 | 63/218 | 18/26 | 98/808 | 354/1121 |
| delivery | Identity | 3/3 | 201/372 | 185/353 | 183/352 | — | — | 0/0 | 1/1 | 15/16 | 202/373 |
| delivery | Stock | 3/3 | 529/549 | 516/534 | 312/348 | — | 27/31 | 173/272 | 30/34 | 238/491 | 584/756 |
| delivery | Approval | 2/2 | 296/348 | 271/321 | 258/310 | — | 10/12 | 0/0 | 12/13 | 11/13 | 296/349 |
| delivery | Alternatives | 2/2 | 417/500 | 400/481 | 236/321 | — | 20/20 | 142/147 | 22/23 | 832/885 | 1094/1233 |
| delivery | All | 10/10 | 360/529 | 337/516 | 268/348 | — | 20/31 | 65/173 | 17/30 | 96/780 | 462/954 |

## Provider and cache observations

| Build | Single calls | Claude calls | With prompt-cache reads | Median nonzero cache-read tokens | With acknowledgement | Distinct sessions / total |
|---|---:|---:|---:|---:|---:|---:|
| current | 40 | 50 | 30 | 20050.0 | 0 | 50/50 |
| speed | 40 | 30 | 19 | 12146 | 40 | 50/50 |
| release-ack | 40 | 50 | 30 | 19760.0 | 40 | 40/40 |
| fusion | 40 | 48 | 30 | 19220.0 | 25 | 40/40 |
| restored | 40 | 0 | 0 | — | 0 | 50/50 |
| restored-final | 40 | 0 | 0 | — | 0 | 50/50 |
| delivery | 40 | 0 | 0 | — | 0 | 50/50 |
| side-voice-guard | 40 | 50 | 29 | 25306 | 24 | 40/40 |
| side-haiku | 40 | 50 | 29 | 25266 | 21 | 40/40 |
| side-narration | 40 | 46 | 30 | 25522.0 | 20 | 40/40 |
| side-tool-language | 40 | 50 | 30 | 26594.0 | 24 | 40/40 |
| side-scenario-fixes | 40 | 41 | 30 | 14273.0 | 21 | 40/40 |
| side-silence | 40 | 40 | 30 | 14273.0 | 22 | 40/40 |
| current-diagnostics | 6 | 9 | 6 | 13394.5 | 0 | 6/6 |
| restored-diagnostics | 6 | 9 | 6 | 15092.5 | 0 | 6/6 |
| delivery-diagnostics | 6 | 9 | 6 | 10011.0 | 0 | 6/6 |
| current-clarification-handoff | 6 | 9 | 6 | 15135.5 | 0 | 6/6 |
| delivery-clarification-handoff | 6 | 9 | 6 | 10011.0 | 0 | 6/6 |

</details>

The repeatable report and individual numeric samples are included. [Full stage table](apps/ai/tests/voice_bench/MEASUREMENTS.md) · [Raw trials](apps/ai/tests/voice_bench/results/)

## 4. Root cause and attribution

1. **Soniox teardown was charged to recognition.** Since `cc3b263`, `apps/ai/app/services/utterance.py:65` closed the generator before returning its final transcript. Its provider context then awaited `ws.close()` in `apps/ai/app/clients/ws.py:29`. With the production 650 ms endpoint setting, the paired tests measured 195 ms to final words **plus 1,136 ms to close**. With the older endpoint default, the corresponding measurements were 167 and 1,121 ms. All twenty transcripts passed the identity-word check. The final inbound adapter starts processing after the provider’s final words, retains ownership of the closing stream, and still waits normally on an interrupted or failed partial stream. Soniox describes the final marker in its protocol. [Provider pairs](apps/ai/tests/voice_bench/results/provider-pairs.json) · [Soniox manual finalization](https://soniox.com/docs/stt/rt/manual-finalization)
2. **The earliest sound moved.** In `6d575a1`, `services/voice_session.py:235` and `services/fillers.py:17` scheduled audio 200 ms after release. In snapshot `4ab47de`, `services/voice_session.py:284` and `services/fillers.py:10` scheduled an occasional phrase after an ERP read had actually been outstanding for 1,250 ms. Playback for stock moved from 215 to 3,760 ms. Useful bytes moved independently from 4,555 to 3,740 ms. The 1,050 ms difference between the timer constants is not a per-call cost: the timers start at different events. The historical WAV build acknowledged all 50 calls. The final build used 0 acknowledgements across the same 50 calls.
3. **Common read-only questions took model round trips.** The unversioned speed folder contains a strict direct stock query in `apps/ai/app/agent/loop.py:101`. The deployed tree went from accepted-review handling to prompt construction at `258dde0:apps/ai/app/agent/loop.py:94`. The baseline emitted 63 measured Claude calls in 50 turns; the final four-scenario workload emitted 0. The three-build ablation, in median playback milliseconds (baseline → direct routes/cache → asynchronous close), was: Identity 2,348 → 1,450 → 216 | Stock 3,760 → 1,668 → 424 | Reviewed approval 1,574 → 1,277 → 200 | Out-of-stock alternatives 4,336 → 1,647 → 434. These are observed deployment differences including provider jitter. The code history does not prove a specific humanization commit removed the older local shortcut.
4. **Voice and pronunciation costs were small on these inputs.** Alternating the same French sentence ten times per condition gave first bytes of 146/202 ms on the legacy voice, 164/197 ms on Talia with provider defaults and 164/226 ms on Talia with the project settings. French normalization cost a median 0.048 ms per example sentence. Flash v2.5, the streaming MP3 format, HTTP connection reuse and sentence-level playback survived the humanization change. No extra full-answer buffering appeared in this branch comparison. The 650 ms endpoint setting changed paired finalization by a median 5.5 ms for this explicit-release recording.
5. **Prompt / model / logging.** `VOICE_RULES` increased from 5,327 to 5,728 characters between `6d575a1` and `4ab47de`; the 1,743-character base rules stayed the same. The current baseline recorded prompt-cache hits. With company context and the same tools, paired Claude TTFT was 558/753 ms for the earlier wording and 507/581 ms for the current wording (median/p90). The median within-pair change was -64 ms. Ten pairs on one network cannot establish a permanent provider penalty. The tested configuration uses Sonnet with low effort and the existing voice token ceiling. The caller’s block follows the static system cache breakpoint. Historical private model overrides and upstream load cannot be reconstructed from Git. Audit persistence happens after `agent_done` and does not explain a delay before first audio. [Prompt sizes](apps/ai/tests/voice_bench/results/prompt-lengths.json)

## 5. Restored and retained

The branch keeps Talia (Warm Soft Guide), ElevenLabs Flash v2.5 streaming MP3, French pronunciation, direct openings, polite clarification and the existing negotiation rules. The existing provider pool, 750-token voice ceiling, low Claude effort and static system/tool cache breakpoints remain in use. Actor and business-date differences can still produce different system prefixes in deployment. Only a known, complete, public phrase can enter the audio cache. A French approval clip is spoken only after the real confirm tool succeeds. Requests with a quantity correction, another unit, multiple products, a delivery constraint or an ambiguous reference continue through clarification or the full agent. No stock, prices, customer details or live offers are reused across calls.

For a demonstration judged solely on the earliest syllable, the historical 140 ms timer provides the lowest raw playback medians in this comparison. Its cost is an acknowledgement on every measured turn and a longer wait for the actual business answer. The delivered branch prioritizes the first useful answer in Léa’s voice and reserves a waiting phrase for a genuinely slow read.

- `apps/ai/app/agent/inbound.py` and `agent/loop.py` restrict direct responses to the inbound desk. An exact stock enquiry runs the existing search and offer tools, checks units, honors the ERP ambiguity margin and maintains tool history.
- `apps/ai/app/services/inbound_speech.py` streams finalized speech while Soniox closes and reuses complete public clips in the configured voice. `services/voice_session.py` activates this for the inbound socket, separates concurrent reconnects, and keeps the completed turn’s outbox write alive across hang-up.
- Stock approval still passes through `apps/ai/app/tools/orders.py:190` and the ERP transaction in `apps/backend/app/services/orders.py:414`. A previously heard approval clip never supplies consent, a review token or stock.

## 6. Tests and boundaries

- **175 AI tests passed** with one existing dependency deprecation warning; **39 ERP tests passed**. Coverage includes early interruption, STT fallback to the original recording, provider errors, stale consent and quantity, one winner for the final stock, callback handling, per-socket state and discarding interrupted cached audio.
- The core four tests ask who Léa is, check 4 kg of Saint-Jacques, confirm a distinct reviewed 0.1 kg draft, and request 1.5 kg of unavailable rascasse with deliverable alternatives. Two groups of five use distinct conversation IDs. Real provider requests are made against identical recordings and a disposable ERP.
- In the matched two-product alias tests, 3/3 final calls asked for clarification without ordering. Complaints followed by immediate hang-up appeared in Yves’s queue in 1/3 baseline trials and 3/3 final trials. An earlier pre-fix run classified all three complaints correctly but lost visibility of one audit for the full four-second observation window. A deterministic cancellation test interrupts the writer while persistence is in flight and verifies completion after the hang-up. Both the early sampling window and the single-match catalogue in exploratory diagnostics are disclosed in the detailed table.
- A Git comparison of 224 protected web, backend, shared and studio-related paths found zero changes. The shared `Speaker` syntax tree is identical. Only the incoming WebSocket enables the route shortcut. The tests did not call customers or write to an operational ERP.

## 7. Rollback

The original checkout and running site are still available. In this linked worktree use `git switch backup/voice-before-latency-review` to select the original code, and `git switch fix/voice-latency` to return. For comparisons from the feature branch use `--revision 258dde0`. No shared branch was reset, pushed or deleted.

## 8. Assumptions and measurement limits

The starting point is the verified published branch `team17/ayoub_web`. The speed-only folder is identified by its source digest. No historical copy of the private environment or provider-side model weights exists in Git, so the tests hold the current network and credentials constant. An independent snapshot cannot identify the original authoring commit for each change inside it. Earlier pre-review kits are included in the timeline; their approval protocols are incompatible with the current mandatory ERP review. The time between the trimmed last speech frame and the browser playing event models push-to-talk. Actual speaker output, human-rated naturalness, microphone capture, mobile hardware, background noise and hands-free endpoint silence were not measured in this run.

The published judging goal in `BRIEF.md:53` is “Délai fin de parole → premier son”. `GUIDE-VOIX.md:487` sets “moins de 1,5 s”. The 24-hour hackathon, five-minute slides and two-minute demo are project delivery constraints; this task changes the inbound service. The 5-second STT fallback, 12-second outer transcription/TTS waits, 30-second model timeout and 90-second quota cooldown were preserved. No retry or fixed waiting period was added to a caller’s response. Narrow read-only routes use a live ERP result. Exact millisecond attribution to every commit is unavailable for unrelated, imported or multi-change snapshots.

The same genuine ambiguous alias was clarified in all three starting and all three delivered calls. In this small, paired diagnostic, p90 first playback was 6,096 → 4,288 ms for clarification and 3,227 → 2,207 ms for complaints. These calls still require Claude and exceeded the guide’s 1.5 s target. The four-second post-hang-up poll found 1/3 original and 3/3 delivered complaints in Yves’s queue. The core before/after playback was isolated. The extra model-override and paired diagnostic recordings used the same host simultaneously to shorten the run. The model override is a historical comparison only. side-haiku passed 40/40 playback and tool assertions. side-silence passed 30/40 playback and tool assertions. side-scenario-fixes passed 31/40 playback and tool assertions. The checkout-replay sibling lacked the expected alternative-read tool trace on nine out-of-stock calls. This observation does not establish that it approved unavailable stock.

## 9. Listening checklist

Listen to the rendered Léa greeting, ask “Bonjour, qui êtes-vous ?”, then ask for available Saint-Jacques. On a reviewed disposable basket, say “oui, je confirme”, then try “non, plutôt cinq kilos” on a fresh review. Listen for a clear product, quantity and unit, one direct opening and a response that stops on interruption. For an ambiguous “loup”, supply a catalogue with two plausible references. Ask for Yves and hang up after a complaint, then verify the pending entry under Appels / Rappels. The WAV replays cover timing and tool use. A French-speaking listener can judge the warmth, pacing and pronunciation.

[Listen to Léa saying “Bonjour, je vous écoute.”](apps/ai/tests/voice_bench/results/provider-pairs.mp3)

## 10. Reproduce

Run from this linked worktree with Python 3.12+, Docker (or Docker in WSL on Windows), Chromium/Chrome and the kit’s three dev images. The existing private environment supplies Soniox, Anthropic and ElevenLabs. No new production dependency, key or environment variable is required. The live command uses provider quota and creates its own short-lived test ERP, database, network and browser profile. It never uses the site's operational database.

```powershell
python apps/ai/tests/voice_bench/run.py --env-file ../.env
```

Default is ten rounds for each of the four cases plus two groups of five simultaneous sessions. The command exits with an error on a semantic failure, missing audio, reused session ID, or p90 of first playback or useful answer at or above 1,500 ms. Use `--max-p90-ms 500` for the stretch target, `--revision 258dde0` for the baseline, `--source ..` for the earlier local speed folder, and `--chrome <path>` if needed. `--measure-only` records a comparison even when the threshold is missed. Numeric samples are written to `voice-benchmark.json` (or `--output`). Recheck saved measurements without provider calls with `python apps/ai/tests/voice_bench/run.py --check-results apps/ai/tests/voice_bench/results/delivery.json`. For endpoint/voice A/B use `--pairs-only`. For a prompt A/B with the project context files use `--prompt-pairs 6d575a1`. For actual clarification and complaint queue tests use `--diagnostics --rounds 3 --groups 0`. Historical comparisons need the corresponding Git objects.

---

<details>
<summary>Previous delivery recap · Prévisions</summary>

# Livraison · Prévisions d’origine

## 1. Statut

**Terminé sur la branche locale `feature/previsions-original`.** L’onglet existant est ouvert sur [Stocks → Prévisions](http://localhost:5186/stock?vue=previsions). Le travail a été enregistré en petits commits. La publication sur GitHub reste une opération distincte.

## 2. Salle des appels et reste du site

Avant et après, dans le même onglet, la salle affichait « Simulation anti-gaspi », « Studio d’entraînement », « Stock à écouler sous 48 h » et « Lancer une campagne ». « Tester en direct » a ouvert la préparation avec « Commencer l’appel », « Calculer la projection » et « Fermer (Échap) ». La fermeture et le retour par Stocks ont fonctionné. Aucun appel émis.

Git identifie **411 fichiers d’exécution, de configuration ou de test identiques** entre la sauvegarde et la livraison. Les 35 chemins ajoutés, modifiés ou retirés dans ces répertoires concernent exclusivement les prévisions. La liste donne le nom et l’identifiant du contenu de chaque fichier identique. Elle comprend `apps/web/src/pages/campaigns/{index,replay,studio}.tsx`, les pages Rappels, Voix, Catalogue et Stocks, le routeur, les composants UI, le thème, les fichiers de l’agent, les services partagés de stock et les manifests de dépendances. [Inventaire vérifiable](docs/verification/protected-runtime-files.tsv)

## 3. Original utilisé

Sur le compte indiqué, la correspondance publique est la **branche `prevision` du dépôt `team17`**, plus récente que `prevision-ancienne`. Commit complet `ed5e3691c5a8c8312ea6c080e630d7574e701bcf`. Le code de référence a tourné séparément sur une sauvegarde SQLite de la même société. [Source épinglée](https://github.com/aymanebouhsain-lgtm/team17/tree/ed5e3691c5a8c8312ea6c080e630d7574e701bcf/apps/web/src/pages/forecast)

## 4. Fidélité

| Repères | Résultat |
|---|---|
| 01. Titre, onglets, ordre et libellés | Identiques dans la page. Le cadre hôte diffère selon D1. |
| 02. Calendrier, horizon, choix produit et URL | Identiques. Comparaison interactive sur 7/14 jours, deux dates, rascasse et thon. |
| 03. Cartes, tri et produits calmes | Identiques. Texte intégral des deux pages comparé avant et après affichage des 41 produits calmes. |
| 04. Carte des risques, hachures et légende | Identiques. SVG, données et gestionnaires repris. |
| 05. Courbes demande/disponible, bande et unités | Identiques. Historique et séries projetées comparés pour chaque produit. |
| 06. Fiche, lien, stock, demande, arrivages et attente | Identiques. Sélection du thon vérifiée dans les deux interfaces. |
| 07. Saisonnalité | Identique. Séries et composant de rendu d’origine. |
| 08. Poissons de roche et limites de l’interprétation | Identiques. Texte et graphique comparés. |
| 09. Fiabilité, indicateurs, méthodes, tableau et graphique | Identiques. Texte visible et réponse JSON comparés. |
| 10. Rejeu des alertes, signaux, causes et déclencheurs | Identiques. Comparaison complète du rejeu. |
| 11. États, palette, typographie et mobile | Écarts mineurs D1 et D4. Le bouton « Réessayer » a ramené le vrai tableau après l’indisponibilité transitoire lors d’un redémarrage. |
| 12. Prévision de la demande | Identique sur l’historique mesurable. Modèle HAR, calendrier et quantiles d’origine. |
| 13. Projection FEFO, signaux et niveaux | Identiques. Les deux sites distinguent « Élevé », « Moyen », « Faible » et les ruptures connues. |
| 14. Scénarios exposés | Identiques sur le pack de l’équipe. Les sélecteurs et le rejeu constituent la simulation d’origine. |
| 15. Cadre du site et comparaisons aux deux tailles | Écart mineur D1. Les quatre paires de captures conservent le cadre de chaque site. |

[Grille écrite avant la copie, complétée avec les résultats](FIDELITY_CHECKLIST.md). Captures aux mêmes tailles en pixels CSS, **1440 × 901** et **391 × 845**. Chaque paire montre l’original à gauche et la copie à droite. [Risques ordinateur](docs/verification/comparaison-risques-desktop.jpg) · [Risques mobile](docs/verification/comparaison-risques-mobile.jpg) · [Méthode ordinateur](docs/verification/comparaison-methode-desktop.jpg) · [Méthode mobile](docs/verification/comparaison-methode-mobile.jpg)

## 5. Écarts consignés

- **D1.** L’entrée Stocks et l’en-tête de l’hôte sont conservés. Sur mobile les actions vocales, l’intitulé de navigation et certaines coupures de ligne diffèrent. Les composants et styles partagés sont identiques à la sauvegarde.
- **D2.** Les imports des sept composants, les hooks React Query et les contrats Pydantic/TypeScript sont locaux à la fonctionnalité.
- **D3.** Le proxy dédié relie les routes originales au processus en lecture seule. Un cache borné de réponses par génération SQLite accélère les consultations.
- **D4.** Un rejeu impossible renvoie HTTP 204 et active le message d’historique insuffisant prévu par la page d’origine. Il ne présente aucun taux artificiel.

[Journal détaillé des écarts avec fichiers et raisons](DEVIATIONS.md)

## 6. Données et chiffres

Date métier **24 novembre 2026**. La base de l’équipe contient 59 références dont 56 actives, 34 420 commandes, 37 463 lots, 261 288 mouvements de stock, 6 746 commandes fournisseurs et 1 242 événements fournisseurs. Les deux versions utilisent les mêmes unités et contrats. La copie lit six tables et les métadonnées au moyen d’une connexion SQLite et d’un volume en lecture seule. L’original de comparaison a utilisé un instantané séparé. Aucun écart de données détecté dans les réponses comparées.

Du 25 mai au 24 novembre 2026, les deux versions affichent **27,3 % d’erreur pondérée sur le lendemain**, **12,5 % sur le total de six jours** (15,5 % avec la semaine précédente), et **81,6 % des jours dans la fourchette 10–90 %**. Ce sont des mesures d’erreur et de couverture de demande. La précision des alertes de rupture est rapportée séparément dans Méthode.

## 7. Retrouver la version précédente

La branche `feature/previsions-simulation` reste à `1b65cd209f484d01fc7afc898339094d9d2fdf0d`. Depuis une copie propre du dépôt, utiliser `git switch feature/previsions-simulation` pour retrouver le simulateur et `git switch feature/previsions-original` pour cette livraison. Redémarrer les deux services de prévision/web après une bascule de branche sur un montage actif.

## 8. Tests et performances

- **134/134 réponses HTTP identiques** (statut et JSON complet). Vue d’ensemble, 56 produits sur 7 et 14 jours, deux dates décalées, risques par produit, rejeu, produit inconnu, mauvaise date, horizon invalide. [Comparateur relançable](apps/backend/tests/compare_forecast_servers.py)
- **24/24 tests backend**, dont 23 tests de la branche originale et un test d’intégration sur base jetable. Il couvre le cache, les erreurs, l’ajout d’un produit, le rafraîchissement transactionnel, une base vide et l’absence d’écriture par le worker. **12/12 tests web**, typecheck, build Vite et contrôle des composants de formulaire réussis. [Suite d’origine](apps/backend/tests/test_forecast.py) · [Test du worker](apps/backend/tests/test_forecast_worker.py)
- Deux onglets comparés dans Chrome. Les textes complets de Risques et de Méthode concordaient. Les captures contrôlent le rendu, les tests de services contrôlent les valeurs. Les états des infobulles ont aussi été comparés dans le code. Les gestes tactiles sur téléphone physique et le temps au premier son d’un appel fournisseur réel restent non mesurés.
- Médianes locales après mise en cache, sept GET successifs par route, décodage JSON inclus. Mesures sur le même réseau Docker. Ces nombres ne mesurent pas le chargement initial d’un historique ni le temps de rendu du navigateur.

| Requête | Original | Copie |
|---|---:|---:|
| Risques | 99,1 ms | 7,9 ms |
| Fiche produit | 23,3 ms | 4,4 ms |
| Méthode | 6,2 ms | 4,0 ms |

Build de la version précédente puis de la copie avec la même image. JavaScript d’entrée compressé gzip : 187 542 → 187 501 octets. CSS d’entrée : 10 213 → 10 085 octets. Module chargé à la demande pour la salle des appels : 12 924 → 12 981 octets (+57 après génération des bundles, sources identiques). Module Prévisions de la copie : 12 472 octets gzip. L’agent conserve son processus et ses routes.

## 9. Hypothèses, règles et limites

La correspondance de dépôt, le périmètre du site, la date métier, le cadre mobile et le test sans appel réel sont consignés dans le [journal des hypothèses](ASSUMPTIONS.md). Le brief prévoit 24 h pour le hackathon, cinq minutes de slides et deux minutes de vidéo. Aucune échéance spécifique à ce portage n’est indiquée. Les budgets vocaux documentés, dont l’objectif inférieur à 1,5 s entre fin de parole et premier son, demeurent dans leur service. [Brief](BRIEF.md) · [Délais du kit](docs/studio-delais.md)

## 10. Suggestions laissées à décision

1. Ajouter des libellés accessibles explicites aux sélecteurs et un parcours clavier aux cellules de la carte. Ces améliorations peuvent être proposées à la branche source pour maintenir la fidélité.
2. Si les deux expériences sont utiles, offrir ultérieurement un accès séparé au simulateur d’achat sauvegardé. La page livrée contient uniquement les vues de l’original.

## 11. Démarrage

Aucune nouvelle dépendance, clé ou variable à renseigner. Le worker et le proxy réutilisent `FORECAST_DB_PATH` et `FORECAST_TARGET` fournis par Compose. Aperçu sur [le port 5186](http://localhost:5186/stock?vue=previsions). Pour une autre installation, le [README](README.md) indique les ports isolés et la commande Docker Compose. Les deux conteneurs temporaires de référence sont arrêtés après vérification. Pour refaire la comparaison sur ce poste, utiliser `docker start previsions-reference-api previsions-reference-web`, puis ouvrir [la référence locale](http://localhost:5196/forecast).

</details>
