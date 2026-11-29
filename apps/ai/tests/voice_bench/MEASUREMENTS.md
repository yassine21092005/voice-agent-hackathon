# Voice benchmark measurements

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
