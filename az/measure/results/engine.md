# Engine measurements for the AlphaZero design review

Written by `az/measure/measure.cpp` (`az-measure --games 10000 --stress-games 2000 --sample 20000 --seed 1`).
Initial position: 402 + 402 pieces, 2 + 2 royals.

## 1. Legal moves per position

`plain`: the engine's random player with the 3-ply mate checker. `avoid`: the same with `--avoid`.
`quiet`: no mate checker, uniform over the moves that capture nothing, 4,000 plies. `quiet+`: the same,
and half of the time only promoting moves. The last two are stress tests: nothing is traded.

| | plain | avoid | quiet | quiet+ |
| --- | --- | --- | --- | --- |
| games | 10000 | 10000 | 2000 | 2000 |
| positions | 10341061 | 11407858 | 8000000 | 8000000 |
| games decided / drawn / at the limit | 10000 / 0 / 0 | 9991 / 0 / 9 | 0 / 0 / 2000 | 0 / 0 / 2000 |
| pieces on the board, mean | 435 | 422 | 804 | 804 |
| legal moves, mean | 1430 | 1433 | 1117 | 1135 |
| legal moves, 50 % | 1414 | 1423 | 1165 | 1180 |
| legal moves, 90 % | 1937 | 1943 | 1356 | 1392 |
| legal moves, 99 % | 2431 | 2433 | 1479 | 1527 |
| legal moves, 99.9 % | 2837 | 2835 | 1573 | 1623 |
| legal moves, 99.99 % | 3179 | 3199 | 1662 | 1701 |
| legal moves, maximum | 3770 (ply 1609) | 4040 (ply 951) | 1827 (ply 3753) | 1837 (ply 3262) |
| positions with more than 2,048 / 4,096 moves | 6.254 % / 0.0000 % | 6.454 % / 0.0000 % | 0.000 % / 0.0000 % | 0.000 % / 0.0000 % |
| emptied squares per position (the pooled list), mean | 438.5 | 420.5 | 1815.7 | 1864.1 |
| emptied squares per position, maximum | 2479 | 2501 | 2907 | 2678 |
| emptied squares of one move, maximum | 35 | 35 | 32 | 29 |
| moves that capture nothing | 86.17 % | 86.51 % | 60.47 % | 58.54 % |
| moves that empty 1 / 2 / 3 or more squares | 8.68 / 1.387 / 3.7581 % | 8.59 / 1.347 / 3.5495 % | 18.35 / 1.103 / 20.0707 % | 20.67 / 1.006 / 19.7881 % |
| moves with more than one landing | 0.20 % | 0.19 % | 1.77 % | 1.67 % |
| promoting moves | 3.80 % | 3.74 % | 5.00 % | 3.10 % |
| moves that return to their start, per position | 1.09 | 1.08 | 3.95 | 3.86 |
| positions with a pass | 79.9 % | 78.8 % | 98.5 % | 98.5 % |
| mover has 1 / 2 / 3 royals | 0.6 / 99.4 / 0.0 % | 5.4 / 94.6 / 0.0 % | 0.0 / 100.0 / 0.0 % | 0.0 / 100.0 / 0.0 % |
| mover in check (all its royals can be captured) | 0.10 % | 0.16 % | 0.00 % | 0.01 % |
| mover can capture a royal / all royals | 25.37 / 0.10 % | 24.51 / 0.09 % | 18.73 / 0.00 % | 37.42 / 0.01 % |
| games in which a royal is captured; mean ply of the first capture | 10000; 1022 | 10000; 1025 | 0; 0 | 0; 0 |
| decided games: mean plies from the first royal capture to the end | 11.6 | 110.6 | 0.0 | 0.0 |
| decided games won by the side that captured the first royal | 99.3 % | 92.7 % | 0.0 % | 0.0 % |
| positions checked for equal tuples / with two moves of equal tuple | 1292605 / 0 | 1425958 / 0 | 1000000 / 0 | 1000000 / 0 |
| returning moves (no promotion) another piece could make instead | 40.6 % of 355358 | 40.6 % of 381302 | 24.5 % of 996775 | 24.7 % of 980435 |
| positions with such a move | 44.5 % of 323127 | 43.3 % of 356466 | 96.5 % of 250000 | 95.7 % of 250000 |

Mean and maximum of the number of legal moves by ply:

| plies | plain | avoid | quiet | quiet+ |
| --- | --- | --- | --- | --- |
| 0 to 249 | 1057, 2735 (2422757) | 1057, 2860 (2446883) | 572, 1058 (500000) | 570, 1070 (500000) |
| 250 to 499 | 1411, 3546 (2177176) | 1412, 3222 (2256772) | 794, 1218 (500000) | 801, 1320 (500000) |
| 500 to 749 | 1526, 3669 (1820435) | 1527, 3830 (1946351) | 909, 1522 (500000) | 919, 1507 (500000) |
| 750 to 999 | 1601, 3729 (1387090) | 1603, 4040 (1550986) | 987, 1496 (500000) | 996, 1601 (500000) |
| 1000 to 1249 | 1649, 3497 (975118) | 1649, 3759 (1128892) | 1046, 1614 (500000) | 1054, 1796 (500000) |
| 1250 to 1499 | 1674, 3634 (642283) | 1664, 3843 (762485) | 1092, 1610 (500000) | 1103, 1724 (500000) |
| 1500 to 1749 | 1678, 3770 (394912) | 1661, 3626 (500067) | 1129, 1636 (500000) | 1143, 1728 (500000) |
| 1750 to 1999 | 1643, 3585 (226574) | 1624, 3187 (308222) | 1162, 1669 (500000) | 1178, 1776 (500000) |
| 2000 to 2249 | 1605, 3431 (128601) | 1564, 3219 (180872) | 1192, 1697 (500000) | 1210, 1812 (500000) |
| 2250 to 2499 | 1541, 3401 (74885) | 1496, 3086 (108174) | 1218, 1768 (500000) | 1239, 1729 (500000) |
| 2500 to 2749 | 1463, 3176 (42117) | 1420, 2855 (66889) | 1242, 1752 (500000) | 1265, 1778 (500000) |
| 2750 to 2999 | 1353, 2752 (22279) | 1326, 3360 (39137) | 1265, 1809 (500000) | 1291, 1778 (500000) |
| 3000 and later | 997, 2853 (26834) | 598, 2997 (112128) | 1318, 1827 (2000000) | 1349, 1837 (2000000) |

(mean, maximum, and the number of positions in brackets)

Share of positions by number of legal moves:

| legal moves | plain | avoid | quiet | quiet+ |
| --- | --- | --- | --- | --- |
| 0 to 499 | 1.102 % | 1.526 % | 1.709 % | 1.805 % |
| 500 to 999 | 11.308 % | 10.737 % | 22.890 % | 21.990 % |
| 1000 to 1499 | 46.352 % | 45.652 % | 74.780 % | 74.459 % |
| 1500 to 1999 | 33.528 % | 34.143 % | 0.621 % | 1.746 % |
| 2000 to 2499 | 7.015 % | 7.242 % | 0.000 % | 0.000 % |
| 2500 to 2999 | 0.660 % | 0.664 % | 0.000 % | 0.000 % |
| 3000 to 3499 | 0.034 % | 0.034 % | 0.000 % | 0.000 % |
| 3500 to 3999 | 0.001 % | 0.002 % | 0.000 % | 0.000 % |
| 4000 to 4499 | 0.000 % | 0.000 % | 0.000 % | 0.000 % |

Positions with the most legal moves:

- `plain`, 3770 moves at ply 1609: `lawttdwl3bc2edwdfn2+GDgo1kigo8sr7/rcfa6rtuh3ok3cp1lefu4wn3lt4wm1/gcsgug4rnbownfpru7gs2rsfcrufmfpbolnra1rr1ugsg1/sccekn1rw1hovtctdbsrgl1TE9db3ctox2ck2vbwh/1sh8cr+FP+PE4co1kr2pmglcucrls2fhflsw2+RH1/wcwhhrrockpi2fd2subn1co2ds3fr2suygpn1ab1sm2hlkn1/tcvwsxowpsfl8bb6is3om2cs1dn2sxvw1/ecvren+CN2cs10+WGfk+vg1gs5so1+fg1ow2bl1/sk2RN9+FG4sl12rv1vsss1/rh29+HN+GL1vm2/papa1pa2pa8it1pa10+YS7/4pa4pa+rxpa+dh3sk19/26US3te5/36/23hm12/36/21bi14/36/17fk17+PE/7+hn24+VG3/6gg5fu23/1+FP29+ca4/35TC/PA3PA31/2VMPA2PA10+fo7+BL6+pePA2/5RV16+UG13/6VH20HO1CS6/CHSSENVSOW7+CT1WR7FK8+rg2SS1/EC7GV24HR1SH/TCVWSXDN3SL2+oc13YG9VWVR/WCWHHL14DV10AB2PS1CE2/1SHCETD6GL8SI4RU2RPBO1+wg2BI2/SCVB1SMCKLT2DB7COSQ7SR3CTRTCKPIKN1VB/RCGCSGPI7RUOK2WG1DE5RS2LI5RWSGGCSC/2TS3FM1CRUHSN1UTRBBDLESI1GO2sp3SN2MSBCRAFW1UGFARC/LA2WL1FN4EDCDGVFKRS1GOKICPRI2WD2EDFNUH3FIWLTDWTLA w - 1610`
- `avoid`, 4040 moves at ply 951: `la1wtwl3bc1fn4rscpgo1sigo1rsfkfucdedfnuhbc1+BGfiwlrrtsla/6rm2bo1+ID1LP4nk1wrbdrbutgvsnusrpms1fmlmystdwerc/gc1ugrr3rn1db4wg4wg3okrufpwnbo1ln2rwugsggc/scvb+YSrwckrt2wd1srfc2gs6gs+DH2srdbctoxholtck2vbsc/shce2sw6ct2fg2+rx7cr2vtfw1sw2cesh/wc1hr1+pe1wnoxuh5wa6+LC7+LP2kn1whwc/tcvw32vwtc/7te26blec/1vr1wi18OS5bm3wi3/32fo2sk/8+LB6fg11ss3+BSpa3/18hm16RH/3+mh6+OC25/14cb8+ch12/10CT25/ec4RL3+VG26/13SP3+HN18/2vm3+RR20so8/1cn3HM4sq25/33+pe2/4ch2vh21km6/36/+lb6+fp1fi26/11+ca24/1PA2PA31/5SKCN2DK8SO5BB7PA1PASK/6VH4gg5hn12vh1VM3/CHSSFH1RVFT1HSWO3SF1TICL3IR3OM7RVWI1SSWC/EC3OWSL2BM7RD3CL3SU6OW2SX1/TCBL1DN1CSEW1YKPNOM1CCWAOR5IW1CC2RB3HO2DN1VW1/WCWHVWSMPSABHOVTFD3GSISFRKR7SB5GV4WH1/SHCE10GLRLVO4GG14CESH/SCVB1PICKFL1OX1DB6WM6LIGL5RACKPIKN1SC/GC7CT5FCSI6RI3+ls3RW2UGSGGC/RCWE1YSFWRA1MSRP+rgSN1+hsRBBDWR1NKDESIWG3UT1LS2FN1+bg1TDFARC/LATSRRWLFILMTEBCUHFNED1FUFKRSLEGOKICPGOFK5US1BCTERMFIWL1WTLA w - 952`
- `quiet`, 1827 moves at ply 3753: `lawtrrwlfirmtebcuhfnedwdfufkrsgugocpkmle1bdfkfucdedfnuhbctelmfiwlrrtsla/rcfatdysfwrafmmsrpussngvutrb1GMridekigorsfgrbutgvsnusrpmsfmrafwystd1rc/gcsgugrwbgrg+HFrnbownfpruok2sdfgwgnkwrsiwgpe1rufpwnbolnltrgbgrwugsgwe/scvbknpickpuhortctdbsrglpefc1cowm1cowmidgdlifccudb1ctoxhopuckpi1bivb/1cebiroswycoxvtsols1cuucrl3+GWdvtf1gsrlucsrokcrsovtmhycsw1roscwc/shwhhrsmpswbflmhfdpncrsulibnfr1vo1sirdkr+SEwabnsuygglfdie2pssmhlgc1/wcvwsx1fhibabieykbmomyg1wa1cl1gdph1vois1orccyk1pnflwbibfhdnsxcesh/tcvr1owdncgcs+CNbt1ocsfccvg+DHid1gr1sq1bb1wuomocbtlssl2owenknwh1/ec2en2+LP1ew1easbstor1sqiwrd2cl1+CBeb2wsdkab+BScgvp1sstcvw/1ss1+LCsl2dkws+OSbbnb3is1iriw1br3sfea+HNbmwo2movsbl2/1sk1mo1vp1pa1cnpapm3it3tiit1vlst+HS2pask2rv+LBwi2/1hnvsrvftpa1wo1pa1pa1dssp3pafr1paCN2+BR1kt1ew2pacs2/1papa1pa1pa1pa6pa3pa2pa1bspa4papaRV3/pa1wiWI1vh6pati6pa1lu1pa3+MOpa4pa1/rhMO1pa9pa2pa1irgs3lh1gbpa2+RX3pa1vm/1dh3vm1DO1ch4pa2paYC1do6CB5foec1/LB8ktgb3+FO2DO3DO6pa7/1cm5PA12IR2paLU3DO6pa/27hm3FTPA3/1PAPA3+CH+chdo2ld3dogg6gm5do2+FO3/7WOPA11HF2PA8ftlc1lb/pgdh1SK2PA1PG5PA9sp1hn2hf1hf2PA1/5PAFT9PA2IR2GRLHPAFEPAvh1tf1PA4/2os1PAVH3PAGBPA3PA2+caPAPA1+RH2GB1PA2PA1+DHPA2/PASS+gwPASE3DK2hs1TI1ITfePAPA2lpPA1VL+se1HSPAPAVH+hsOSosIBPA/ECCH4VM1cbKTPA1PAPACMbsvlIW1LIITPABR2PA+cbWO4CG2SK/1HN1RVCG1+lbPNBTOM+lpSTSPVL1LP+foVO1TFCLBBSPKTgtEADKEW1YC1CS2+cn1/BL1VSDN1IBMHVPBM1EABSBBOREB1RD1+rx1RDTI1STCCBTMH1SL2VPWIVSVMVR/TC1ENSXCSFH1EWYKSFOCWU1GDSQIS+brTF1PHDSSQORSF1OCWS2+LDFHOWENSSVWEC/WCVW3OWSLABWSYGDBCC1FRVOIWCL4ISSBNBYGPNYKBM1ABWB1DN2TC/SHWHHLSM1PSWBVTFD2SUBNWAWMFCCA+se1GTGDFRWABNSUOMLSFDIESWOXSMSXHRWHWC/1SCBIRO1SWIEHOOXSOLSCUUCRLLIIDKRGW1VGHMGSRLUCCUCR1SOVT1FLPSROBICESH/CEVBKNPICKPUFL1CTCRSRGL1OKGS1COGGDVWMIDFGFCRUGLDBCT1RTHOPUCKPIKNVBSC/GCSGUGRWBGRGLTLNBOWNFPRU+gwPEWGFGNKKMDECOSIWGPEOKSRFPWNBORNRGRABGRWUGSGGC/RCWETDYSFWRAFMMSRPUSSNGVUTRBBDWRSIPM1RIGUSDRBUTGVSNUSRPMSFMFW1YSTDFARC/LATSRRWLFILMTEBCUHFNEDCDFUFKRSLEGOKICPGO1RSFKFUWDEDFNUHBCTERMFIWLRRWTLA w - 3754`
- `quiet+`, 1837 moves at ply 3262: `lawtrrwlfirmtebcuhfnedwdfufkrsrigocpdekilersfkfucdedfnuhbctelmfiwlrrtsla/rcfatdysfwrafmmsrpussngvutrbsdgusipmnkgo1sirbutgvsnusrpmsfmrafwystdwerc/gcsgugrwbgrgrtrnbownfppegl1liwgco1vgco1wrpeokrufp1wnlnltrgbgrwugsggc/scvbknpickpuhooxctdbsrruok1+ldgsfggg1+SE+GWwglifcglsrctbooxhopuckpiknvbsc/shcebirosw+GWmhvtsolscrcuucrlvo1id1dvbdtfvorluccudblssovtmhycswrobish1/wcwhhrsmpswbfliefdpnygomsu2gdfcdsclwmFEgdgrwusucrpnfdieflwbpssmhlwhce/tcsx+HF1fhibabewwsyk2nbbnwafrhmkm2fr1bnorygomykwsewab1fhdnvwblwc/ecvrPGdnowyc1slbmbtocsf+CN1sqis3+lu2waccsfocbtbmslcgow1sxentcec/vsvwenhncgcsvp+OSwoktea+CHsborticlrdiwrd2sqkr1bbea4vp1ibss+LP1/sk2vm7+LBcc2it3iweb2tistkt+LB1dkcs1rvvsLH2/pa1chmofovhrvft+CBbbpalpgs3pa5issppa+fo+LP2vhpa2vm1sk/1sspalbpapa1hs1pa3stsp7papa1pa1os1pa1papa+DHlcpa/3pa3papa3paphpapase2irit4gb7papa1/3MO2paDO2+CBpa2fg2papa1papa1+HF4pa1mowiwo3/1pa+RH+HS3LC2gb+FO1pa1VL+FO1+tf1vl+rh2lh1papa3+MO4/+ca3wi1do10ir1pa+CH1+DH5+LD3DO3/HM31do2ch/8fe+br3dk6TFBSDO8+dh4/+gw7HN4wm5do+id15/7+BR19SE8/11+CA1do5PA2PA1PA7WI2PA/2pg5+dh9PA7+ft3PA1PA3/1PA1PA4osvl1PA1PA+hf2PA1FR+RX1+brPA1GBPA5GM3/1GTPA4PAPAPAGB2DOBRPA4PA3VLFT3PA1PA3+gw/PA1SK1PAPAPAWOBS1PA1KT3PA1IR+rxIT1SP+cn1PA1PAPA1RV+TFVPPAPA1/gm2WIVM1DK1IB1+cb1PA1PARD2+cbIR1PA1DK2+lb1+hnVH1CN2+hs1/1EC+bsRV1VP2FDSL+cnSTLUSP1IT6STPH1KTcmHS3+lp2SKEC/1SSVSDNFT1VHEW2EA1+hfSFTIID2IWRDSQTIOR2EAOSWOSL1CS+bsVSVMSSTC/TCBLENFH1CG1WSBMBTOC1BBORSQIS+se1CM1FGCL1BBSFOC1WS1BMCGOWHN1ENVR/SHVWWHOWSX1ABCSYK1OMCCWUFRWARLCLVG2GDWA1NBCCOMBTYKEWABIBFHDNSXYCWH/1WCHLSMPSWBFLIE1PNYGSUBNEB1KR1IW1IS1VOSBBNSUYGPNFDIEFL1PSSMHRVWWC/CE1BIROSWYCMHVTSOLSCRCUUC1VOGD1gtGRGSIDFC1UCCUCRLSSOVTMHSWWBROBICESH/SCVBKNPICKPUHOOXCTDBSRGLLIFCGSCO2DSGGWMWGRLLIGLSRDBCTOXHOPUCKPIKNVBSC/GCSGUGRWBGRGLTLNBOWNFPRUOKPEWGWMNKKMDVCOFG1PEOKRUFPWNBORNRTRGBGRWUGSGGC/RCWETDYSFWRAFMMSRPUSSNGVUTRBBDWRSIPMDESIGUSDRBUTGVSNUSRPMSFMRAFWYSTDFARC/LATSRRWLFILMTEBCUHFNEDCDFUFKRSLEGOKICPGORIRSFKFUWDEDFNUHBCTERMFIWLRRWTLA b - 3263`

## 2. Cost per position

AMD Ryzen Threadripper 2990WX, one thread, the machine otherwise idle.

### Timings on positions of `plain`

19968 positions, 1428 legal moves per position on average. One thread; best of 3 passes.

| operation | microseconds per position | nanoseconds per legal move |
| --- | --- | --- |
| one legal move list (`generateLegal`) | 26.8 | 18.8 |
| two move lists (mover, and the opponent with the side to move switched) and the four count planes of 3.2 | 58.7 | 41.1 |
| make and unmake of every legal move | 40.7 | 28.5 |
| royal-safety pass: make, `canCaptureAllRoyals` for the opponent, unmake, for every legal move | 188.7 | 132.2 |
| the same pass with a second test: does the move give check | 325.1 | 227.7 |
| per-royal pass: after every legal move, the number of the mover's royals that could be captured | 1838.2 | 1287.2 |
| the same with the possible attackers of each royal listed once per position (same counts) | 312.7 | 219.0 |
| `findWinIn1`, then `findWinIn3` if there is none | 347.8 | 243.6 |
| "defended" by pairwise attack tests (no generator change), mover's pieces only | 272.4 | 190.7 |

- Royal-safety pass per position: median 179, 90 % 254, 99 % 373, maximum 3220 microseconds.
- Mover has one royal: 120 positions, 815.6 microseconds per position, 509 ns per move.
- Mover has two or three royals: 19848 positions, 185.9 microseconds per position, 130 ns per move.
- Moves that leave all of the mover's royals capturable: 0.131 % of the legal moves; 0.50 % of the positions have at least one, 0.095 % have nothing else.
- Moves that leave at least one of the mover's royals capturable: 27.08 % of the legal moves. A royal of the mover can be captured as the position stands in 25.23 % of the positions.
- Moves that give check: 0.158 % of the legal moves.
- Positions with a win in 1: 0.13 %; with a win in 3 and no win in 1: 0.08 %.
- Mover's pieces that another of its pieces could recapture on: 95.9 % of 217 pieces per position.

### Timings on positions of `avoid`

19968 positions, 1430 legal moves per position on average. One thread; best of 3 passes.

| operation | microseconds per position | nanoseconds per legal move |
| --- | --- | --- |
| one legal move list (`generateLegal`) | 26.4 | 18.5 |
| two move lists (mover, and the opponent with the side to move switched) and the four count planes of 3.2 | 57.8 | 40.4 |
| make and unmake of every legal move | 40.4 | 28.2 |
| royal-safety pass: make, `canCaptureAllRoyals` for the opponent, unmake, for every legal move | 214.6 | 150.1 |
| the same pass with a second test: does the move give check | 376.8 | 263.5 |
| per-royal pass: after every legal move, the number of the mover's royals that could be captured | 1746.1 | 1221.1 |
| the same with the possible attackers of each royal listed once per position (same counts) | 300.3 | 210.0 |
| `findWinIn1`, then `findWinIn3` if there is none | 369.4 | 258.3 |
| "defended" by pairwise attack tests (no generator change), mover's pieces only | 260.4 | 182.1 |

- Royal-safety pass per position: median 179, 90 % 269, 99 % 1126, maximum 2354 microseconds.
- Mover has one royal: 1094 positions, 775.8 microseconds per position, 519 ns per move.
- Mover has two or three royals: 18874 positions, 182.1 microseconds per position, 128 ns per move.
- Moves that leave all of the mover's royals capturable: 0.232 % of the legal moves; 3.51 % of the positions have at least one, 0.110 % have nothing else.
- Moves that leave at least one of the mover's royals capturable: 26.49 % of the legal moves. A royal of the mover can be captured as the position stands in 24.70 % of the positions.
- Moves that give check: 0.176 % of the legal moves.
- Positions with a win in 1: 0.09 %; with a win in 3 and no win in 1: 0.09 %.
- Mover's pieces that another of its pieces could recapture on: 95.7 % of 211 pieces per position.

### Timings on positions of `quiet`

19968 positions, 1117 legal moves per position on average. One thread; best of 3 passes.

| operation | microseconds per position | nanoseconds per legal move |
| --- | --- | --- |
| one legal move list (`generateLegal`) | 36.5 | 32.6 |
| two move lists (mover, and the opponent with the side to move switched) and the four count planes of 3.2 | 81.6 | 73.1 |
| make and unmake of every legal move | 50.3 | 45.0 |
| royal-safety pass: make, `canCaptureAllRoyals` for the opponent, unmake, for every legal move | 166.5 | 149.1 |
| the same pass with a second test: does the move give check | 279.0 | 249.8 |
| per-royal pass: after every legal move, the number of the mover's royals that could be captured | 2821.2 | 2525.5 |
| the same with the possible attackers of each royal listed once per position (same counts) | 567.2 | 507.7 |
| `findWinIn1`, then `findWinIn3` if there is none | 405.8 | 363.2 |
| "defended" by pairwise attack tests (no generator change), mover's pieces only | 756.8 | 677.4 |

- Royal-safety pass per position: median 165, 90 % 205, 99 % 236, maximum 1607 microseconds.
- Mover has two or three royals: 19968 positions, 166.5 microseconds per position, 149 ns per move.
- Moves that leave all of the mover's royals capturable: 0.011 % of the legal moves; 0.03 % of the positions have at least one, 0.000 % have nothing else.
- Moves that leave at least one of the mover's royals capturable: 20.86 % of the legal moves. A royal of the mover can be captured as the position stands in 18.76 % of the positions.
- Moves that give check: 0.028 % of the legal moves.
- Positions with a win in 1: 0.01 %; with a win in 3 and no win in 1: 0.57 %.
- Mover's pieces that another of its pieces could recapture on: 95.8 % of 402 pieces per position.
