## Per query: time, bytes and roles (through the CMR API, switch on)

### vnp46a1.bigbox.all.ps10

| State | n | CMR-Took ms | ES took ms | Reads | MB read | Request-cache hits |
|---|---:|---|---|---|---|---:|
| cold | 3 | 2,497 [2,494-2,498] | 2,466 [2,461-2,468] | 3,226 [3,225-3,230] | 337 [337-337] | 0 |
| swarm | 3 | 104 [95-180] | 77 [68-148] | 32 [32-32] | 2 [2-2] | 0 |
| warm | 9 | 93 [72-131] | 72 [48-108] | 0 [0-0] | 0 [0-0] | 0 |

| Role (median MB) | Cold | Structures warm |
|---|---:|---:|
| script column (ords-bin) | 162.9 | 0.0 |
| rectangle filters (mbr/lr) | 64.6 | 0.0 |
| collection term | 0.7 | 0.0 |
| sort keys | 27.4 | 0.1 |
| fetch (stored fields, _version) | 1.3 | 1.3 |
| read-ahead into unused fields | 80.6 | 0.9 |

File types, cold (mean MB): doc values 213.9; points data 112.9; postings 8.2; stored fields 1.3; terms dictionary 1.2

### vnp46a1.bigbox.all.ps0

| State | n | CMR-Took ms | ES took ms | Reads | MB read | Request-cache hits |
|---|---:|---|---|---|---|---:|
| cold | 3 | 2,157 [2,152-2,170] | 2,141 [2,131-2,146] | 2,778 [2,777-2,780] | 290 [290-291] | 0 |
| swarm | 3 | 71 [68-84] | 60 [50-70] | 13 [13-13] | 0 [0-0] | 0 |
| warm | 9 | 104 [62-248] | 93 [48-127] | 0 [0-0] | 0 [0-0] | 0 |

| Role (median MB) | Cold | Structures warm |
|---|---:|---:|
| script column (ords-bin) | 162.9 | 0.0 |
| rectangle filters (mbr/lr) | 57.4 | 0.0 |
| collection term | 0.7 | 0.0 |
| sort keys | 5.9 | 0.0 |
| read-ahead into unused fields | 63.6 | 0.1 |

File types, cold (mean MB): doc values 173.9; points data 107.2; postings 8.2; terms dictionary 1.1

### mod09ga.bigbox.all.ps10

| State | n | CMR-Took ms | ES took ms | Reads | MB read | Request-cache hits |
|---|---:|---|---|---|---|---:|
| cold | 3 | 3,482 [3,481-3,503] | 3,452 [3,435-3,469] | 4,690 [4,688-4,709] | 469 [469-469] | 0 |
| swarm | 3 | 69 [63-92] | 45 [40-63] | 78 [78-78] | 6 [6-6] | 0 |
| warm | 9 | 77 [46-155] | 54 [31-129] | 0 [0-18] | 0 [0-2] | 0 |

| Role (median MB) | Cold | Structures warm |
|---|---:|---:|
| script column (ords-bin) | 166.6 | 0.0 |
| rectangle filters (mbr/lr) | 105.0 | 0.2 |
| collection term | 2.5 | 0.0 |
| sort keys | 39.0 | 0.1 |
| fetch (stored fields, _version) | 1.4 | 1.3 |
| read-ahead into unused fields | 154.1 | 4.7 |

File types, cold (mean MB): doc values 281.6; points data 140.1; postings 32.0; terms dictionary 13.7; stored fields 1.4; terms index 0.0; points index 0.0

### mod09ga.bigbox.all.ps0

| State | n | CMR-Took ms | ES took ms | Reads | MB read | Request-cache hits |
|---|---:|---|---|---|---|---:|
| cold | 3 | 2,969 [2,963-3,002] | 2,953 [2,942-2,979] | 4,020 [4,020-4,020] | 402 [402-402] | 0 |
| swarm | 3 | 64 [47-88] | 48 [33-67] | 61 [61-61] | 4 [4-4] | 0 |
| warm | 9 | 69 [41-155] | 53 [30-143] | 0 [0-18] | 0 [0-2] | 0 |

| Role (median MB) | Cold | Structures warm |
|---|---:|---:|
| script column (ords-bin) | 166.6 | 0.0 |
| rectangle filters (mbr/lr) | 94.4 | 0.1 |
| collection term | 2.4 | 0.0 |
| sort keys | 9.0 | 0.0 |
| read-ahead into unused fields | 129.8 | 4.0 |

File types, cold (mean MB): doc values 220.9; points data 135.5; postings 32.1; terms dictionary 13.7; stored fields 0.1

### mod09ga.point.all.ps10

| State | n | CMR-Took ms | ES took ms | Reads | MB read | Request-cache hits |
|---|---:|---|---|---|---|---:|
| cold | 3 | 3,370 [3,368-3,374] | 3,343 [3,332-3,345] | 4,369 [4,369-4,372] | 450 [450-450] | 0 |
| swarm | 3 | 83 [83-105] | 57 [57-79] | 52 [52-52] | 4 [4-4] | 0 |
| warm | 9 | 105 [65-180] | 86 [41-153] | 0 [0-2] | 0 [0-0] | 0 |

| Role (median MB) | Cold | Structures warm |
|---|---:|---:|
| script column (ords-bin) | 167.1 | 0.0 |
| rectangle filters (mbr/lr) | 92.2 | 0.3 |
| collection term | 2.5 | 0.0 |
| sort keys | 36.4 | 0.2 |
| fetch (stored fields, _version) | 1.3 | 1.3 |
| read-ahead into unused fields | 150.7 | 2.3 |

File types, cold (mean MB): doc values 269.7; points data 135.0; postings 30.6; terms dictionary 13.7; stored fields 1.3

### mod09ga.point.all.ps0

| State | n | CMR-Took ms | ES took ms | Reads | MB read | Request-cache hits |
|---|---:|---|---|---|---|---:|
| cold | 3 | 2,860 [2,857-2,861] | 2,844 [2,839-2,845] | 3,725 [3,722-3,727] | 383 [383-383] | 0 |
| swarm | 3 | 70 [60-142] | 54 [45-125] | 35 [35-35] | 2 [2-2] | 0 |
| warm | 9 | 78 [50-108] | 66 [39-97] | 1 [0-4] | 0 [0-0] | 0 |

| Role (median MB) | Cold | Structures warm |
|---|---:|---:|
| script column (ords-bin) | 167.1 | 0.0 |
| rectangle filters (mbr/lr) | 81.1 | 0.1 |
| collection term | 2.4 | 0.0 |
| sort keys | 5.5 | 0.0 |
| read-ahead into unused fields | 126.6 | 1.8 |

File types, cold (mean MB): doc values 207.3; points data 131.0; postings 30.7; terms dictionary 13.7; stored fields 0.0

### s1bursts.bigbox.all.ps10

| State | n | CMR-Took ms | ES took ms | Reads | MB read | Request-cache hits |
|---|---:|---|---|---|---|---:|
| cold | 3 | 3,471 [3,467-3,477] | 3,444 [3,441-3,444] | 4,248 [4,247-4,278] | 461 [461-461] | 0 |
| swarm | 3 | 478 [471-479] | 448 [445-450] | 889 [889-889] | 75 [75-75] | 0 |
| warm | 9 | 62 [33-99] | 45 [18-61] | 8 [0-22] | 1 [0-2] | 0 |

| Role (median MB) | Cold | Structures warm |
|---|---:|---:|
| script column (ords-bin) | 127.0 | 43.9 |
| rectangle filters (mbr/lr) | 133.1 | 17.7 |
| collection term | 0.3 | 0.0 |
| sort keys | 45.9 | 0.7 |
| fetch (stored fields, _version) | 1.3 | 1.3 |
| read-ahead into unused fields | 152.8 | 11.5 |

File types, cold (mean MB): doc values 258.9; points data 153.7; terms dictionary 26.9; postings 19.9; stored fields 1.3

### s1bursts.bigbox.all.ps0

| State | n | CMR-Took ms | ES took ms | Reads | MB read | Request-cache hits |
|---|---:|---|---|---|---|---:|
| cold | 3 | 2,871 [2,856-2,880] | 2,855 [2,841-2,864] | 3,587 [3,587-3,590] | 389 [389-389] | 0 |
| swarm | 3 | 465 [461-474] | 454 [442-464] | 857 [857-857] | 72 [72-72] | 0 |
| warm | 9 | 44 [23-57] | 32 [13-43] | 6 [0-22] | 1 [0-2] | 0 |

| Role (median MB) | Cold | Structures warm |
|---|---:|---:|
| script column (ords-bin) | 126.9 | 43.9 |
| rectangle filters (mbr/lr) | 123.9 | 17.7 |
| collection term | 0.2 | 0.0 |
| sort keys | 8.3 | 0.4 |
| read-ahead into unused fields | 129.9 | 9.6 |

File types, cold (mean MB): doc values 192.3; points data 150.0; terms dictionary 26.9; postings 19.9; stored fields 0.0

### vnp46a1.bigbox.t30.ps10

| State | n | CMR-Took ms | ES took ms | Reads | MB read | Request-cache hits |
|---|---:|---|---|---|---|---:|
| cold | 3 | 1,674 [1,673-1,675] | 1,647 [1,643-1,653] | 2,065 [2,063-2,101] | 228 [228-230] | 0 |
| swarm | 3 | 57 [51-57] | 33 [29-35] | 28 [28-28] | 3 [3-3] | 0 |
| warm | 9 | 50 [42-170] | 31 [25-147] | 0 [0-0] | 0 [0-0] | 0 |

| Role (median MB) | Cold | Structures warm |
|---|---:|---:|
| script column (ords-bin) | 36.8 | 0.0 |
| rectangle filters (mbr/lr) | 69.1 | 0.0 |
| temporal filter | 34.4 | 0.4 |
| collection term | 0.7 | 0.0 |
| sort keys | 13.4 | 0.2 |
| fetch (stored fields, _version) | 1.3 | 1.3 |
| read-ahead into unused fields | 72.7 | 0.7 |

File types, cold (mean MB): points data 126.8; doc values 91.3; postings 8.2; stored fields 1.5; terms dictionary 1.2

### vnp46a1.bigbox.t30.ps0

| State | n | CMR-Took ms | ES took ms | Reads | MB read | Request-cache hits |
|---|---:|---|---|---|---|---:|
| cold | 3 | 1,463 [1,451-1,477] | 1,439 [1,434-1,465] | 1,829 [1,826-1,833] | 201 [201-201] | 0 |
| swarm | 3 | 47 [47-50] | 31 [31-37] | 11 [11-11] | 1 [1-1] | 0 |
| warm | 9 | 43 [36-141] | 29 [23-130] | 0 [0-0] | 0 [0-0] | 0 |

| Role (median MB) | Cold | Structures warm |
|---|---:|---:|
| script column (ords-bin) | 36.7 | 0.0 |
| rectangle filters (mbr/lr) | 64.8 | 0.0 |
| temporal filter | 34.1 | 0.4 |
| collection term | 0.7 | 0.0 |
| sort keys | 4.5 | 0.0 |
| read-ahead into unused fields | 60.2 | 0.2 |

File types, cold (mean MB): points data 126.9; doc values 64.6; postings 8.2; terms dictionary 1.2; stored fields 0.1

### vnp46a1.none.all.ps10

| State | n | CMR-Took ms | ES took ms | Reads | MB read | Request-cache hits |
|---|---:|---|---|---|---|---:|
| cold | 3 | 457 [450-463] | 437 [429-442] | 626 [625-630] | 68 [68-68] | 0 |
| swarm | 3 | 142 [138-152] | 123 [118-133] | 140 [140-140] | 15 [15-15] | 0 |
| warm | 9 | 37 [32-88] | 20 [17-70] | 0 [0-0] | 0 [0-0] | 0 |

| Role (median MB) | Cold | Structures warm |
|---|---:|---:|
| collection term | 0.7 | 0.0 |
| sort keys | 18.9 | 1.2 |
| fetch (stored fields, _version) | 1.3 | 1.3 |
| read-ahead into unused fields | 46.9 | 12.4 |

File types, cold (mean MB): doc values 47.4; postings 14.2; terms dictionary 5.0; stored fields 1.3

### vnp46a1.none.all.ps0

| State | n | CMR-Took ms | ES took ms | Reads | MB read | Request-cache hits |
|---|---:|---|---|---|---|---:|
| cold | 3 | 16 [16-17] | 5 [5-5] | 24 [24-24] | 1 [1-1] | 0 |
| swarm | 3 | 13 [11-13] | 2 [1-3] | 0 [0-0] | 0 [0-0] | 0 |
| warm | 9 | 10 [9-21] | 1 [1-11] | 0 [0-10] | 0 [0-0] | 45 |

| Role (median MB) | Cold | Structures warm |
|---|---:|---:|
| read-ahead into unused fields | 0.9 | 0.0 |

File types, cold (mean MB): terms dictionary 0.9

## Check against cgroup io.stat (every attributed sample)

| Run | Query | State | Samples | io.stat MB (median) | Attributed / io.stat (min-max) | To a file type | To a named field |
|---|---|---|---:|---:|---|---:|---:|
| t3a-main | vnp46a1.bigbox.all.ps10 | cold | 3 | 337.5 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-main | vnp46a1.bigbox.all.ps10 | swarm | 3 | 2.4 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-main | vnp46a1.bigbox.all.ps0 | cold | 3 | 290.4 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-main | vnp46a1.bigbox.all.ps0 | swarm | 3 | 0.1 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-main | mod09ga.bigbox.all.ps10 | cold | 3 | 468.7 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-main | mod09ga.bigbox.all.ps10 | swarm | 3 | 6.3 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-main | mod09ga.bigbox.all.ps0 | cold | 3 | 402.4 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-main | mod09ga.bigbox.all.ps0 | swarm | 3 | 4.2 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-main | mod09ga.point.all.ps10 | cold | 3 | 450.3 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-main | mod09ga.point.all.ps10 | swarm | 3 | 4.1 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-main | mod09ga.point.all.ps0 | cold | 3 | 382.8 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-main | mod09ga.point.all.ps0 | swarm | 3 | 1.9 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-main | s1bursts.bigbox.all.ps10 | cold | 3 | 460.6 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-main | s1bursts.bigbox.all.ps10 | swarm | 3 | 75.1 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-main | s1bursts.bigbox.all.ps0 | cold | 3 | 389.3 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-main | s1bursts.bigbox.all.ps0 | swarm | 3 | 71.6 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-main | vnp46a1.bigbox.t30.ps10 | cold | 3 | 228.5 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-main | vnp46a1.bigbox.t30.ps10 | swarm | 3 | 2.6 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-main | vnp46a1.bigbox.t30.ps0 | cold | 3 | 201.0 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-main | vnp46a1.bigbox.t30.ps0 | swarm | 3 | 0.5 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-main | vnp46a1.none.all.ps10 | cold | 3 | 67.9 | 0.999-0.999 | 100.0% | 100.0% |
| t3a-main | vnp46a1.none.all.ps10 | swarm | 3 | 14.9 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-main | vnp46a1.none.all.ps0 | cold | 3 | 1.0 | 0.912-0.912 | 100.0% | 100.0% |
| t3a-q2 | vnp46a1.bigbox.all.ps10 | cold | 3 | 337.6 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-q2 | vnp46a1.bigbox.all.ps10 | swarm | 3 | 2.4 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-q2 | vnp46a1.bigbox.all.ps10 noscript | cold | 3 | 165.3 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-q2 | vnp46a1.bigbox.all.ps10 noscript | swarm | 3 | 2.3 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-q2 | mod09ga.bigbox.all.ps10 | cold | 3 | 468.7 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-q2 | mod09ga.bigbox.all.ps10 | swarm | 3 | 6.3 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-q2 | mod09ga.bigbox.all.ps10 noscript | cold | 3 | 288.3 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-q2 | mod09ga.bigbox.all.ps10 noscript | swarm | 3 | 6.3 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-q2 | mod09ga.point.all.ps10 | cold | 3 | 450.4 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-q2 | mod09ga.point.all.ps10 | swarm | 3 | 4.1 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-q2 | mod09ga.point.all.ps10 noscript | cold | 3 | 265.8 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-q2 | mod09ga.point.all.ps10 noscript | swarm | 3 | 4.0 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-q2 | s1bursts.bigbox.all.ps10 | cold | 3 | 460.6 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-q2 | s1bursts.bigbox.all.ps10 | swarm | 3 | 75.1 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-q2 | s1bursts.bigbox.all.ps10 noscript | cold | 3 | 330.3 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-q2 | s1bursts.bigbox.all.ps10 noscript | swarm | 3 | 29.4 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-q2 | vnp46a1.bigbox.t30.ps10 | cold | 3 | 228.5 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-q2 | vnp46a1.bigbox.t30.ps10 | swarm | 3 | 2.6 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-q2 | vnp46a1.bigbox.t30.ps10 noscript | cold | 3 | 188.0 | 0.999-0.999 | 100.0% | 100.0% |
| t3a-q2 | vnp46a1.bigbox.t30.ps10 noscript | swarm | 3 | 2.5 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-q4 | vnp46a1.none.all.ps10 @1_c2980666614_laads | cold | 6 | 67.8 | 0.999-0.999 | 100.0% | 100.0% |
| t3a-q4 | vnp46a1.point.all.ps10 @1_c2980666614_laads | cold | 6 | 157.3 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-q4 | vnp46a1.bigbox.t30.ps10 @1_c2980666614_laads | cold | 6 | 226.6 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-q4 | vnp46a1.none.all.ps10 @t3a_diag_copy | cold | 3 | 65.6 | 0.999-0.999 | 100.0% | 100.0% |
| t3a-q4 | vnp46a1.point.all.ps10 @t3a_diag_copy | cold | 3 | 154.0 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-q4 | vnp46a1.bigbox.t30.ps10 @t3a_diag_copy | cold | 3 | 219.7 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-q4 | vnp46a1.none.all.ps10 @t3a_diag_noords | cold | 3 | 67.1 | 0.999-0.999 | 100.0% | 100.0% |
| t3a-q4 | vnp46a1.point.all.ps10 @t3a_diag_noords | cold | 3 | 137.0 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-q4 | vnp46a1.bigbox.t30.ps10 @t3a_diag_noords | cold | 3 | 204.4 | 1.000-1.000 | 100.0% | 100.0% |
| t3a-q4 | vnp46a1.none.all.ps10 @t3a_diag_copy_m1 | cold | 3 | 25.8 | 0.998-0.998 | 100.0% | 100.0% |
| t3a-q4 | vnp46a1.point.all.ps10 @t3a_diag_copy_m1 | cold | 3 | 64.4 | 0.999-0.999 | 100.0% | 100.0% |
| t3a-q4 | vnp46a1.bigbox.t30.ps10 @t3a_diag_copy_m1 | cold | 3 | 121.1 | 0.999-0.999 | 100.0% | 100.0% |
| t3a-q4 | vnp46a1.none.all.ps10 @t3a_diag_noords_m1 | cold | 3 | 26.1 | 0.998-0.998 | 100.0% | 100.0% |
| t3a-q4 | vnp46a1.point.all.ps10 @t3a_diag_noords_m1 | cold | 3 | 64.3 | 0.999-0.999 | 100.0% | 100.0% |
| t3a-q4 | vnp46a1.bigbox.t30.ps10 @t3a_diag_noords_m1 | cold | 3 | 120.7 | 0.999-0.999 | 100.0% | 100.0% |
| t3a-q4 | vnp46a1.none.all.ps10 @t3a_diag_excl_m1 | cold | 3 | 25.7 | 0.998-0.998 | 100.0% | 100.0% |
| t3a-q4 | vnp46a1.point.all.ps10 @t3a_diag_excl_m1 | cold | 3 | 64.1 | 0.999-0.999 | 100.0% | 100.0% |
| t3a-q4 | vnp46a1.bigbox.t30.ps10 @t3a_diag_excl_m1 | cold | 3 | 121.4 | 0.999-0.999 | 100.0% | 100.0% |

## Q2: ceiling for 3b/3c (direct replay, full minus no-script)

| Query | State | ES took full | ES took no-script | Ceiling ms | MB full | MB no-script | Ceiling MB | ords-bin MB (attributed) | Hits full / no-script |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| vnp46a1.bigbox.all.ps10 | cold | 2,468 [2,458-2,475] | 1,159 [1,151-1,171] | 1,309 | 337.6 | 165.3 | 172.3 | 162.9 | 136,426 / 136,426 |
| vnp46a1.bigbox.all.ps10 | swarm | 87 [64-88] | 38 [32-42] | 49 | 2.4 | 2.3 | 0.1 | 0.0 | 136,426 / 136,426 |
| vnp46a1.bigbox.all.ps10 | warm | 80 [52-161] | 23 [15-50] | 57 | 0.0 | 0.0 | 0.0 | - | 136,426 / 136,426 |
| mod09ga.bigbox.all.ps10 | cold | 3,472 [3,467-3,473] | 2,131 [2,062-2,138] | 1,341 | 468.7 | 288.3 | 180.5 | 166.6 | 127,500 / 127,500 |
| mod09ga.bigbox.all.ps10 | swarm | 42 [37-48] | 28 [26-28] | 14 | 6.3 | 6.3 | 0.0 | 0.0 | 127,500 / 127,500 |
| mod09ga.bigbox.all.ps10 | warm | 57 [39-141] | 46 [25-134] | 11 | 0.0 | 0.0 | 0.0 | - | 127,500 / 127,500 |
| mod09ga.point.all.ps10 | cold | 3,355 [3,348-3,375] | 1,969 [1,948-1,975] | 1,386 | 450.4 | 265.8 | 184.6 | 167.1 | 12,188 / 23,438 |
| mod09ga.point.all.ps10 | swarm | 47 [47-107] | 25 [22-29] | 22 | 4.1 | 4.0 | 0.1 | 0.0 | 12,188 / 23,438 |
| mod09ga.point.all.ps10 | warm | 73 [43-107] | 53 [19-66] | 20 | 0.0 | 0.0 | 0.0 | - | 12,188 / 23,438 |
| s1bursts.bigbox.all.ps10 | cold | 3,445 [3,444-3,447] | 2,465 [2,457-2,480] | 980 | 460.6 | 330.3 | 130.2 | 127.0 | 189,800 / 189,800 |
| s1bursts.bigbox.all.ps10 | swarm | 444 [443-461] | 153 [152-154] | 291 | 75.1 | 29.4 | 45.7 | 43.9 | 189,800 / 189,800 |
| s1bursts.bigbox.all.ps10 | warm | 39 [17-49] | 46 [16-113] | -7 | 0.8 | 1.7 | -0.9 | - | 189,800 / 189,800 |
| vnp46a1.bigbox.t30.ps10 | cold | 1,656 [1,651-1,662] | 1,356 [1,353-1,368] | 300 | 228.5 | 188.0 | 40.5 | 36.8 | 850 / 850 |
| vnp46a1.bigbox.t30.ps10 | swarm | 29 [28-57] | 28 [26-33] | 1 | 2.6 | 2.5 | 0.1 | 0.0 | 850 / 850 |
| vnp46a1.bigbox.t30.ps10 | warm | 27 [25-91] | 28 [24-118] | -1 | 0.0 | 0.0 | 0.0 | - | 850 / 850 |

## Q4: controls by index, cold, switch-off request (median [min-max])

| Query | Index / source | Mode | n | ES took ms | CMR-Took ms | Reads | MB read |
|---|---|---|---:|---|---|---|---|
| vnp46a1.none.all.ps10 | Task 1 master index (em-ra128-3000) | api | 2 | 382 [376-387] | 406 [403-409] | 592 [592-593] | 60 [60-60] |
| vnp46a1.none.all.ps10 | Task 2 branch index (t2-ra128-3000-off) | api | 5 | 483 [480-494] | 506 [499-513] | 627 [624-628] | 68 [68-68] |
| vnp46a1.none.all.ps10 | 1_c2980666614_laads | api | 3 | 440 [440-443] | 462 [460-464] | 627 [622-628] | 68 [68-68] |
| vnp46a1.none.all.ps10 | 1_c2980666614_laads | direct | 3 | 448 [443-448] | - | 626 [623-630] | 68 [68-68] |
| vnp46a1.none.all.ps10 | t3a_diag_copy | direct | 3 | 442 [437-455] | - | 598 [597-643] | 66 [66-67] |
| vnp46a1.none.all.ps10 | t3a_diag_noords | direct | 3 | 443 [443-444] | - | 631 [630-659] | 67 [67-68] |
| vnp46a1.none.all.ps10 | t3a_diag_copy_m1 | direct | 3 | 122 [116-134] | - | 280 [280-281] | 26 [26-26] |
| vnp46a1.none.all.ps10 | t3a_diag_noords_m1 | direct | 3 | 144 [133-156] | - | 282 [282-283] | 26 [26-26] |
| vnp46a1.none.all.ps10 | t3a_diag_excl_m1 | direct | 3 | 147 [106-154] | - | 277 [277-277] | 26 [26-26] |
| vnp46a1.point.all.ps10 | Task 1 master index (em-ra128-3000) | api | 2 | 886 [881-890] | 918 [918-919] | 1,154 [1,153-1,155] | 122 [122-122] |
| vnp46a1.point.all.ps10 | Task 2 branch index (t2-ra128-3000-off) | api | 5 | 1,171 [1,164-1,174] | 1,198 [1,194-1,204] | 1,416 [1,414-1,423] | 157 [157-157] |
| vnp46a1.point.all.ps10 | 1_c2980666614_laads | api | 3 | 1,136 [1,133-1,141] | 1,164 [1,162-1,168] | 1,418 [1,416-1,421] | 157 [157-157] |
| vnp46a1.point.all.ps10 | 1_c2980666614_laads | direct | 3 | 1,141 [1,135-1,153] | - | 1,420 [1,418-1,422] | 157 [157-157] |
| vnp46a1.point.all.ps10 | t3a_diag_copy | direct | 3 | 1,056 [1,055-1,059] | - | 1,354 [1,354-1,363] | 154 [154-154] |
| vnp46a1.point.all.ps10 | t3a_diag_noords | direct | 3 | 957 [955-958] | - | 1,195 [1,194-1,206] | 137 [137-137] |
| vnp46a1.point.all.ps10 | t3a_diag_copy_m1 | direct | 3 | 352 [350-357] | - | 583 [583-585] | 64 [64-64] |
| vnp46a1.point.all.ps10 | t3a_diag_noords_m1 | direct | 3 | 365 [350-373] | - | 576 [576-578] | 64 [64-64] |
| vnp46a1.point.all.ps10 | t3a_diag_excl_m1 | direct | 3 | 356 [350-362] | - | 564 [564-567] | 64 [64-64] |
| vnp46a1.bigbox.t30.ps10 | Task 1 master index (em-ra128-3000) | api | 2 | 1,380 [1,374-1,387] | 1,408 [1,402-1,413] | 1,706 [1,703-1,710] | 189 [189-189] |
| vnp46a1.bigbox.t30.ps10 | Task 2 branch index (t2-ra128-3000-off) | api | 5 | 1,674 [1,671-1,680] | 1,703 [1,698-1,703] | 2,039 [2,037-2,046] | 226 [226-227] |
| vnp46a1.bigbox.t30.ps10 | 1_c2980666614_laads | api | 3 | 1,650 [1,648-1,666] | 1,674 [1,673-1,698] | 2,043 [2,040-2,043] | 227 [226-227] |
| vnp46a1.bigbox.t30.ps10 | 1_c2980666614_laads | direct | 3 | 1,657 [1,647-1,659] | - | 2,039 [2,039-2,049] | 227 [227-227] |
| vnp46a1.bigbox.t30.ps10 | t3a_diag_copy | direct | 3 | 1,561 [1,554-1,562] | - | 1,962 [1,961-1,972] | 220 [220-220] |
| vnp46a1.bigbox.t30.ps10 | t3a_diag_noords | direct | 3 | 1,460 [1,456-1,478] | - | 1,885 [1,884-1,891] | 204 [204-205] |
| vnp46a1.bigbox.t30.ps10 | t3a_diag_copy_m1 | direct | 3 | 852 [849-860] | - | 1,030 [1,030-1,030] | 121 [121-121] |
| vnp46a1.bigbox.t30.ps10 | t3a_diag_noords_m1 | direct | 3 | 847 [842-851] | - | 1,032 [1,032-1,037] | 121 [121-121] |
| vnp46a1.bigbox.t30.ps10 | t3a_diag_excl_m1 | direct | 3 | 854 [840-866] | - | 1,027 [1,027-1,027] | 121 [121-121] |

### Q4: bytes by role, cold, median MB

| Query | Role | 1_c2980666614_laads | t3a_diag_copy | t3a_diag_noords | t3a_diag_copy_m1 | t3a_diag_noords_m1 | t3a_diag_excl_m1 |
|---|---|---:|---:|---:|---:|---:|---:|
| vnp46a1.none.all.ps10 | collection term | 0.7 | 0.7 | 0.7 | 0.7 | 0.7 | 0.7 |
| vnp46a1.none.all.ps10 | sort keys | 18.9 | 16.9 | 16.9 | 18.8 | 19.3 | 19.0 |
| vnp46a1.none.all.ps10 | fetch (stored fields, _version) | 1.3 | 1.3 | 1.3 | 1.6 | 1.6 | 1.6 |
| vnp46a1.none.all.ps10 | read-ahead into unused fields | 46.9 | 46.7 | 48.1 | 4.7 | 4.5 | 4.5 |
| vnp46a1.point.all.ps10 | rectangle filters (mbr/lr) | 60.5 | 61.4 | 56.4 | 37.1 | 36.4 | 37.1 |
| vnp46a1.point.all.ps10 | collection term | 0.7 | 0.7 | 0.7 | 0.7 | 0.7 | 0.7 |
| vnp46a1.point.all.ps10 | sort keys | 28.3 | 15.1 | 15.6 | 17.1 | 17.6 | 16.8 |
| vnp46a1.point.all.ps10 | fetch (stored fields, _version) | 1.3 | 1.3 | 1.2 | 1.6 | 1.6 | 1.6 |
| vnp46a1.point.all.ps10 | read-ahead into unused fields | 66.5 | 75.5 | 63.1 | 8.0 | 8.0 | 7.9 |
| vnp46a1.bigbox.t30.ps10 | rectangle filters (mbr/lr) | 69.1 | 63.7 | 60.8 | 41.7 | 40.7 | 41.9 |
| vnp46a1.bigbox.t30.ps10 | temporal filter | 34.4 | 30.2 | 29.9 | 21.2 | 20.1 | 21.2 |
| vnp46a1.bigbox.t30.ps10 | collection term | 0.7 | 0.7 | 0.7 | 0.7 | 0.7 | 0.7 |
| vnp46a1.bigbox.t30.ps10 | sort keys | 13.4 | 9.4 | 9.2 | 10.1 | 10.8 | 10.0 |
| vnp46a1.bigbox.t30.ps10 | fetch (stored fields, _version) | 39.6 | 39.7 | 39.6 | 39.7 | 40.0 | 40.0 |
| vnp46a1.bigbox.t30.ps10 | read-ahead into unused fields | 69.4 | 76.0 | 64.1 | 7.6 | 8.3 | 7.5 |

### Q4: largest per-field differences, original minus t3a_diag_noords, cold, median MB

- vnp46a1.none.all.ps10: native-id-lowercase [doc values] +4.4; mbr-south-doc-values [doc values] +2.7; mbr-west-doc-values [doc values] +2.6; native-id-lowercase [doc values] +1.7; platform-sn-lowercase [doc values] +1.7; mbr-north-doc-values [doc values] +1.5
- vnp46a1.point.all.ps10: end-date [points data] +6.2; start-date-doc-values [points data] +5.8; native-id-lowercase [doc values] +4.8; end-date-doc-values [points data] +4.5; concept-seq-id-long [points data] +4.5; production-date [points data] +3.9
- vnp46a1.bigbox.t30.ps10: production-date [points data] +5.8; mbr-east [points data] +4.7; end-date [points data] +4.1; concept-seq-id-long [points data] +3.7; mbr-south-doc-values [doc values] +2.7; lr-south [points data] +2.6

