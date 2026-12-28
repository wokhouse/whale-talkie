# N20 supply review — 12 finished units

**All 42 SMT codes clear the quantity screen and the 100-piece stock preference.** 89 placements per unit, 1,068 fitted across 12, 1,284 pieces screened after per-code allowances. The tightest stock is the 470 Ω pair 2D02WGF4700TCE / C425354: 147 available against 17 screened. The exact TS5A22362DRCR / C2673211 switch has 202 against 12; WM8904CGEFL/RV / C323845 has 1,026 against 12. No substitutions.

**Use 20 Ω, not 22 Ω.** [Cirrus WM8904 Rev 4.1](https://statics.cirrus.com/pubs/proDatasheet/WM8904_Rev4.1.pdf#page=177), p. 177, Figure 71 labels R1–R4 `20R` and C6–C9 `0.1uF`. Page 178 note 3 requires a series RC branch to ground near each enabled output. Two branches here for HPOUTL/R; leave LINEOUTL/R disabled and unused. These are figure labels, not board references. The figure shows ball coordinates, not the QFN pin map. Table 95 lists GRM188R61A225KE34D for C15/C16; check effective capacitance at 2 V separately for the proposed third use at C14 (≥1 µF) and C15/C16 (≥2 µF each). Stock does not qualify that choice.

## Basis and limits

Observed 2026-12-27 16:25:30–16:26:00 PT (UTC−08:00). Public [JLCPCB assembly search](https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList/v2), POST keyword = C number, currentPage 1, pageSize 50, searchType 2. Matched both componentCode and componentModelEn exactly. C5438410 succeeded on retry after HTTP 429. Per-row timestamps, response hashes, manufacturer, package and links in stock.csv.

Quantities: positive entries in n19-simplification/purchasing.csv, WM8904CGEFL/RV column. Candidate codes from n19-simplification/stock.csv and whale-talkie-n19-art/BOM.csv. No old stock carried forward. The N20 build reconciles this snapshot against the generated BOM and placement set in `test_privacy.py` and `verify.py`. Pool by code: need = max(12 × per unit + lossNumber, leastPatchNumber). Loss and minimum are API piece counts, not rates or guaranteed checkout requirements. Zero means reported zero. The separate 100-piece preference applies to listed stock, not a purchase minimum.

RT1 is a separate hand part: 12 needed, assembly listing only, loose supply unconfirmed. R17 remains open. The 22 Ω row is lookup only. Battery, mechanics and bare board excluded. No reservation, upload, order, process eligibility or assembly approval. Recheck exact codes, service, attrition and stock at quote.

## Inventory (pieces)

Scope | Exact MPN | JLCPCB | Per unit | Fitted ×12 | Loss | Min | Need | Stock | PT
---|---|---|---:|---:|---:|---:|---:|---:|---
SMT | 0603WAF3300T5E | C23138 | 1 | 12 | 10 | 20 | 22 | 3607700 | 16:25:44
SMT | 2D02WGF4700TCE | C425354 | 1 | 12 | 5 | 10 | 17 | 147 | 16:25:44
SMT | 2N7002BKS,115 | C68181 | 1 | 12 | 4 | 5 | 16 | 18857 | 16:25:44
SMT | 4D02WGF5101TCE | C425290 | 1 | 12 | 10 | 20 | 22 | 9682 | 16:25:44
SMT | 4D03WGF2201T5E | C414564 | 1 | 12 | 0 | 0 | 12 | 16380 | 16:25:45
SMT | 74LVC2G125DP,125 | C513290 | 1 | 12 | 0 | 5 | 12 | 573 | 16:25:44
SMT | ALS-PT19-315C/L177/TR8 | C146233 | 1 | 12 | 5 | 5 | 17 | 17149 | 16:25:45
SMT | AP2112K-1.8TRG1 | C176944 | 1 | 12 | 0 | 5 | 12 | 19457 | 16:25:45
SMT | AP2112K-3.3TRG1 | C51118 | 1 | 12 | 0 | 5 | 12 | 42226 | 16:25:45
SMT | APTF1616LSEEZGKQBKC | C3019103 | 1 | 12 | 0 | 2 | 12 | 1916 | 16:25:45
SMT | ATTINY202-SSNR | C2052951 | 1 | 12 | 0 | 0 | 12 | 5458 | 16:25:45
SMT | B3FS-1010P | C231324 | 1 | 12 | 0 | 5 | 12 | 1927 | 16:25:45
SMT | BQ25185DLHR | C19725033 | 1 | 12 | 0 | 0 | 12 | 12352 | 16:25:46
SMT | CL10B104KB8NNNC | C1591 | 13 | 156 | 14 | 20 | 170 | 1839894 | 16:25:46
SMT | CL10B105KA8NNNC | C29936 | 2 | 24 | 10 | 20 | 34 | 3223469 | 16:25:46
SMT | CL21A106KAYNNNE | C15850 | 2 | 24 | 10 | 20 | 34 | 9605682 | 16:25:46
SMT | CL21A475KPFNNNE | C96454 | 8 | 96 | 6 | 20 | 102 | 9028 | 16:25:46
SMT | CL31A226KPHNNNE | C5672 | 1 | 12 | 8 | 5 | 20 | 238557 | 16:25:47
SMT | E6C0603SEAC1UDA | C375450 | 1 | 12 | 10 | 20 | 22 | 1289 | 16:25:47
SMT | ESP32-MINI-1-N4 | C2980305 | 1 | 12 | 0 | 0 | 12 | 258 | 16:25:47
SMT | GRM188R61A225KE34D | C86013 | 3 | 36 | 10 | 20 | 46 | 22144 | 16:25:47
SMT | JS102011SAQN | C221660 | 1 | 12 | 0 | 2 | 12 | 2506 | 16:25:47
SMT | MSM261DHT006 | C51928215 | 2 | 24 | 0 | 0 | 24 | 4304 | 16:25:47
SMT | PESD5V0S1BA,115 | C19224 | 3 | 36 | 6 | 20 | 42 | 194416 | 16:25:47
SMT | PJ-342B-TX-SMT | C388632 | 1 | 12 | 0 | 2 | 12 | 3006 | 16:25:47
SMT | RC0603FR-0710KL | C98220 | 11 | 132 | 15 | 20 | 147 | 10583877 | 16:25:48
SMT | RC0603FR-0711KL | C137801 | 1 | 12 | 10 | 20 | 22 | 431886 | 16:25:48
SMT | RC0603FR-0712KL | C114659 | 2 | 24 | 10 | 20 | 34 | 1461330 | 16:25:48
SMT | RC0603FR-0718KL | C114610 | 1 | 12 | 10 | 20 | 22 | 396077 | 16:25:48
SMT | RC0603FR-071KL | C22548 | 3 | 36 | 10 | 20 | 46 | 9096722 | 16:25:49
SMT | RC0603FR-0720RL | C125758 | 2 | 24 | 10 | 20 | 34 | 1116792 | 16:25:49
SMT | RC0603FR-072K2L | C114662 | 2 | 24 | 10 | 20 | 34 | 3456729 | 16:25:49
SMT | RC0603FR-072KL | C105576 | 1 | 12 | 10 | 20 | 22 | 774897 | 16:25:49
SMT | RC0603FR-0733RL | C108661 | 1 | 12 | 10 | 20 | 22 | 2249075 | 16:25:49
SMT | RC0603FR-0747KL | C105579 | 6 | 72 | 10 | 20 | 82 | 10098619 | 16:25:49
SMT | SN74LVC1G98DCKR | C485081 | 1 | 12 | 2 | 5 | 14 | 2422 | 16:25:50
SMT | TLV7012DDFR | C2871502 | 1 | 12 | 0 | 2 | 12 | 454 | 16:25:50
SMT | TPD2E2U06DRLR | C1972959 | 2 | 24 | 1 | 5 | 25 | 10932 | 16:25:50
SMT | TS5A22362DRCR | C2673211 | 1 | 12 | 0 | 0 | 12 | 202 | 16:25:30
SMT | USB4135-GF-A | C5438410 | 1 | 12 | 0 | 0 | 12 | 8537 | 16:26:00
SMT | WM8904CGEFL/RV | C323845 | 1 | 12 | 0 | 0 | 12 | 1026 | 16:25:30
SMT | XY-S2B-PH-SM4-TB | C54582899 | 1 | 12 | 0 | 2 | 12 | 562 | 16:25:50
HAND RT1 | NTCLE413E2103F404A | C17215901 | 1 | 12 | 0 | 0 | 12 | 232 | 16:25:50
22 ohm excluded | RC0603FR-0722RL | C107701 | 0 | 0 | 10 | 20 | — | 807780 | 16:25:50
