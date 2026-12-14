# atom 主线内核移植主记录

最后更新：2026-12-06  
当前阶段：触摸链路（V204-V212）和物理按键（V213/V214）已实机验收；
battery IIO（V198-V200）已修正为 4.44 V/0.29 A/37.3 °C。下一项是
完整发行版已达成（V228 修复触摸跟手性；剩余网络等收尾），s2idle 提前唤醒（RTC alarm /
PMIC 按键 IRQ 241）单独诊断；kexec/U-Boot/无 LK 冷启动暂缓。
当前状态：V129 已实机通过 Panfrost -> DMA-BUF -> Weston -> MediaTek
KMSRO -> DSI-1 全链路；V130/V131 完成 IOMMU/DMA 压力，V132/V138
完成 CDC ACM 和 xHCI host/U 盘只读。V159 修复 DSI PHY resume 后，
V188 完成 20/20 轮 s2idle；V192 完成 3/3 轮真实 panel
`unprepare`/`prepare`、`power_retained=0`、DCS 读成功，用户目视确认
每轮动画恢复。V204 最小 FT3518 驱动注册 input1/event1，V207
Weston/libinput 关联 DSI-1，V208/V209 simple-touch 正常，
V210/V211 suspend/resume 后触摸恢复；V214 keypad 注册 input0，
电源/音量上/音量下三键 evdev 已由 pstore 证实。V170-V178 的
RTC/PMIC 诊断保留为历史证据。

本文件只保留当前有效的事实、结论和证据入口。已被后续版本取代的逐版过程、
旧失败结论和旧候选哈希保存在完整历史快照：

`D:\820Linux\mainline\archive\PROJECT-STATUS-2026-12-01-full.md`

带日期的专题文档和 `dumps/` 中的实际日志仍是详细证据。发生冲突时，以当前
源码、最新实机日志和本文件为准，不再引用历史快照中的旧状态作为当前结论。

## 项目目标

- 设备：Redmi 10X 5G
- 型号：`M2004J7AC`
- 代号：`atom`
- 软件识别平台/公共代码命名：MT6873
- 软件 SoC 型号：MT6875（本机 GPU 分段对应 MT6875T）
- 市场 SoC：联发科天玑 820
- 目标：把主线 Linux 移植到设备，并逐项验证 SoC 公共代码、设备树、时钟、
  电源、串口、存储、USB、显示、IOMMU、GPU 和其他外设。

本项目是主线 Linux 硬件移植，不是高版本 Android 内核移植。Android 只用于
原厂行为参考、只读测试和 ADB 刷写/日志采集，不作为最终系统目标。

MT6875/MT6875T 是必须单独建模的硬件变体；`mt6873` 同时是厂商共享平台代码
命名。MT8192 是最有价值的同平台参考实现，但不能把 MT8192 的寄存器、时钟
ID、复位 ID、电源域、pinmux 或 compatible 直接视为本机可互换。

## 当前基线

```text
Linux 基线             v6.18.59
公开分支               ci/iommu-dma-v130
本地/远端 HEAD         a89c7b1
V180 Build Mainline    46925198075（success，无 compiler warning/error）
V180 kernel patch      MT6359 keys compatible 修正
V180 Image.gz SHA-256  abbee8d978a789946e158919e54b7c677f67c83e718b9bb876c34f13f69bc775
V180 DTB SHA-256       54c190274736d2f6d5b075ab479a1010260d674e7e53c043cfb00f08568cfff4
V180 initramfs SHA-256 9e8e5e66851518440b258102150d6ed0fc149d5babe1ea009676645fc0fac6bb（复用 V173B 干净 3 轮）
V180 image SHA-256     3de974ce00fe53832ba405d621555a7d53a1a44af59f373eae034786d95f1089
V180 recovery hash     bf7923e15044a491daea230f7520250b7fa6b0c560da94d3e16aa622bf8cd7d9（全分区，写后回读一致）
V179 Build Mainline    46915124939（success，无 compiler warning/error）
V179 kernel patch      DTS keys node + CONFIG_KEYBOARD_MTK_PMIC=y
V179 Image.gz SHA-256  f26ffb3456ece29d4d1a4a252bf6ac8cd698b96839b339dd478fc4432fe517d4
V179 DTB SHA-256       50448b941d46b96987ae6f35af9521ab527bfa72f3d1953b41c7e96f6482b057
V179 initramfs SHA-256 9e8e5e66851518440b258102150d6ed0fc149d5babe1ea009676645fc0fac6bb（复用 V173B 干净 3 轮）
V179 image SHA-256     2ba51345d777fd0f985b52ccf838bba5b045b561636a5d66b2b09a78dd3cc993
V179 recovery hash     3fa7699f910747ccd67a0064575268693385bd3e3af6f8fd17b962746a980952（全分区，写后回读一致）
V178 Build Mainline    46908176388（success，无 compiler warning/error）
V178 kernel patch      0087-rtc-mt6397-bbpu-clear-reload-v6.18.patch
V178 Image.gz SHA-256  725b6a58415da03d72a6ce87a806e0277a2f73786daf79f2bcd85d7717916868
V178 DTB SHA-256       c6fb78f73e4854c4e19d36704cfebc4c612e8e6e9411819124d6a6814f0675c5
V178 initramfs SHA-256 9e8e5e66851518440b258102150d6ed0fc149d5babe1ea009676645fc0fac6bb（复用 V173B 干净 3 轮）
V178 image SHA-256     ad90f8913f64f9d1eeb47952bfb21d0dfc250fd132c9c9fa8a4256d78447fafc
V178 recovery hash     91cc88e14049e42ab3030a7449130d56949dd1bc8db16164e961d5af6f3dc029（全分区，写后回读一致）
V177 Build Mainline    46901055043（success，无 compiler warning/error）
V177 kernel patch      0086-rtc-mt6397-dump-time-alarm-prot-v6.18.patch
V177 Image.gz SHA-256  be54ca0ba9667bd9e1fd64f488b813e1a741202efbe0d930d129bccc688636b7
V177 DTB SHA-256       c6fb78f73e4854c4e19d36704cfebc4c612e8e6e9411819124d6a6814f0675c5
V177 initramfs SHA-256 9e8e5e66851518440b258102150d6ed0fc149d5babe1ea009676645fc0fac6bb（复用 V173B 干净 3 轮）
V177 image SHA-256     3ac1868b1fbbf93f704740228ae1f130bf94db3b2939352e41cccd790c8c2260
V177 recovery hash     9432b695967e8713976c601c51b726ef6826b7ef37cc696f311a5be9b12f8bab（全分区，写后回读一致）
V176 Build Mainline    46895630209（success，无 compiler warning/error）
V176 kernel patch      0085-rtc-mt6397-clear-bbpu-2sec-ck-v6.18.patch
V176 Image.gz SHA-256  1911ea866c0dc6cccb3ce8fb58bf99474246bf1ff16be28bdd97da335aba3431
V176 DTB SHA-256       c6fb78f73e4854c4e19d36704cfebc4c612e8e6e9411819124d6a6814f0675c5
V176 initramfs SHA-256 9e8e5e66851518440b258102150d6ed0fc149d5babe1ea009676645fc0fac6bb（复用 V173B 干净 3 轮）
V176 image SHA-256     5dd17f0c34dcf2e564b42a873f38bdcd67a9dd0c205a38ca0de460d58a3082e6
V176 recovery hash     5e116989ab95f6b6b8668d9a4cf312e6edda81c07cef54733d1b31f6e0dec728（全分区，写后回读一致）
V175 Build Mainline    46889080531（success，无 compiler warning/error）
V175 kernel patch      0084-rtc-mt6397-preserve-irq-enables-v6.18.patch
V175 Image.gz SHA-256  6bff180b2475159ddb9bef7e9f5f712c11e7d52b27b314699df9da14e838bda5
V175 DTB SHA-256       c6fb78f73e4854c4e19d36704cfebc4c612e8e6e9411819124d6a6814f0675c5
V175 initramfs SHA-256 9e8e5e66851518440b258102150d6ed0fc149d5babe1ea009676645fc0fac6bb（复用 V173B 干净 3 轮）
V175 image SHA-256     ea426a0c56df66c7df7c5031fa30dca130114fcc594a2bb34d2374a363c4991d
V175 recovery hash     55251b0ca30db74328fd3059b1f38fbaf300ee3c14121a13b1f3a12e18772b7b（全分区，写后回读一致）
V174 Build Mainline    46883389005（success，无 compiler warning/error）
V174 Image.gz SHA-256  ff86b11c8a1277d484b3f927ee0cc10e5787c04061e01723c684301dde2e1627
V174 DTB SHA-256       c6fb78f73e4854c4e19d36704cfebc4c612e8e6e9411819124d6a6814f0675c5
V174 initramfs SHA-256 9e8e5e66851518440b258102150d6ed0fc149d5babe1ea009676645fc0fac6bb（复用 V173B 干净 3 轮）
V174 image SHA-256     7b64208a3a8307c2a798085961c962283a3c4b1ed44c29a606935e7122aaf02d
V174 recovery hash     8abbc71c7cb864799a1c6590cf732fbca41513693fda36d6bfa716dec6f42b4a（全分区，写后回读一致）
V173 Build Mainline    46875313552（success，无 compiler warning/error）
V173 kernel patches    0081 EINT214 dump + 0082 PMIC top/status dump
V173 Image.gz SHA-256  1e6b364af831ab85df0e32069e53b9fda7df5aecc17cb5d14db11b50bfd90d1a
V173 DTB SHA-256       c6fb78f73e4854c4e19d36704cfebc4c612e8e6e9411819124d6a6814f0675c5
V173B initramfs SHA-256 9e8e5e66851518440b258102150d6ed0fc149d5babe1ea009676645fc0fac6bb（干净 3 轮，无运行前 RTC）
V173B image SHA-256    933b259e75f8fc4564290e91569717e85e4edf87608aef039da2395c21657739
V173B recovery hash    0e3f40f2f76cda3385478faed4f3678d34826afc9198de3eb9c6b712c584b5a2（全分区，写后回读一致）
V172 Build Mainline    46870025812（success，无 compiler warning/error）
V172 kernel patch      0080-rtc-mt6397-clear-pwron-alarm-before-arm-v6.18.patch
V172 Image.gz SHA-256  262edb7f0821754242697553a8921a46ed0196d0d868d794ab62fce53fd2875f
V172 DTB SHA-256       c6fb78f73e4854c4e19d36704cfebc4c612e8e6e9411819124d6a6814f0675c5
V172 initramfs SHA-256 5febc5e5aa261a078ac5f3de2f64cfa5de3135f9a5fbf17e6bcfb14dc8571d4f（复用 V167 干净 3 轮）
V172 image SHA-256     49b2e40e2783b79c17965be00b39ecb6a3cbfdba1e2c1460c4c764133ffef11e
V172 recovery hash     6cdfbe1b97343dda6312e887fc0d7ff2990ee2a776c4877edd78beb7eb584b96（全分区，写后回读一致）
V171 kernel            复用 V170 Image.gz（83fcdbe8...）
V171 initramfs SHA-256 d852fa4e199247076e9b8a8803fc86e138f5fa21ee1a00fae29c8af8ac85b212
V171 image SHA-256     c6a24caf4a3e235740b87be73ae1f2d4ac37190c3946619fc98e06ce4632abd0
V171 recovery hash     94d2ce1b11ab1ad14d5c3d3e618f080c9bb354792890bce55ba68a0410f227aa（全分区，写后回读一致）
V170 Build Mainline    46860020143（success，无 compiler warning/error）
V170 Image.gz SHA-256  83fcdbe801004ea36e32e9980b400b4151e274b69674206de17a7b581cc6af57
V170 DTB SHA-256       c6fb78f73e4854c4e19d36704cfebc4c612e8e6e9411819124d6a6814f0675c5
V170 initramfs SHA-256 5febc5e5aa261a078ac5f3de2f64cfa5de3135f9a5fbf17e6bcfb14dc8571d4f（复用 V167）
V170 image SHA-256     b9351e5dfeef32d8a2236e2c72a7db25480b860d3d1c3576f59a65a1f16d3da7
V170 recovery hash     bf95c39334086e95a86d775165f7223a5d683f5f70cf6c4b773ad998b43dede2（全分区，写后回读一致）
V169 Build Mainline    46853813319（success，无 compiler warning/error）
V169 Image.gz SHA-256  c43241049dec14fbe3d16916223f765a5eb55e8f25b6811e6d4c74fa66f2165c
V169 DTB SHA-256       c6fb78f73e4854c4e19d36704cfebc4c612e8e6e9411819124d6a6814f0675c5
V169 initramfs SHA-256 5febc5e5aa261a078ac5f3de2f64cfa5de3135f9a5fbf17e6bcfb14dc8571d4f（复用 V167）
V169 image SHA-256     2e52e4b33f836173aa7412d37081f9dd41306363410e64caaf0f489f1a047291
V167 Build Mainline    46847222061（success，无 compiler warning/error）
V167 Image.gz SHA-256  0e51b58eb395eb474e5ab704333f74c7efc690e99e8504df7d12f389e4fa9580
V167 DTB SHA-256       c6fb78f73e4854c4e19d36704cfebc4c612e8e6e9411819124d6a6814f0675c5
V167 initramfs SHA-256 5febc5e5aa261a078ac5f3de2f64cfa5de3135f9a5fbf17e6bcfb14dc8571d4f
V167 image SHA-256     86c3bea998ba7628cf259cbfc1d54ad1e9dbfdf54b072b74455f0c5b7ab082ca
V166 Build Mainline    46829359320（success，无 compiler warning/error）
V166 Image.gz SHA-256  706e7ec922c156270c8508f22ae565d610fd687b041ce0c792be01da19fb3894
V166 DTB SHA-256       c6fb78f73e4854c4e19d36704cfebc4c612e8e6e9411819124d6a6814f0675c5
V166 initramfs SHA-256 4c2526895c0ac96bd641f3a367de42c773a97267caa433acf2e58c1b0fe9be06（复用 V165）
V166 image SHA-256     6314dff0dfdfea4370e819eb6db6c66c27b1b9e080dc055076ab156008f32a05
V162 Build Mainline    46820655077（success，无 compiler warning/error）
V162 Image.gz SHA-256  11afdc9d7d75756abbae03ea843e5f581dcfbb09d19caf8fe45ab28ed4ae2cc5
V162 DTB SHA-256       c6fb78f73e4854c4e19d36704cfebc4c612e8e6e9411819124d6a6814f0675c5
V162 initramfs SHA-256 5a2e74dd7860fde06b70a2a3eab883f00615df6128958dc55ad75f5b24d6abed（复用 V160）
V162 image SHA-256     485d13b4d5cc4a7f860de8dd3115b875ed4da65e000a13f4a249a80cde2016ce
V163 image SHA-256     b2642908b27cf4208683b6abc3d500b4efb39df4b935dd5a4b1906d4cee117ba
V163 initramfs SHA-256 c207ea9457bd85aa03d3de3985fdcbbc61a7ee628c9ffd7c4a77a742e8c94c27
V164 image SHA-256     9efd655f44b8c6c319d28929e16e00a65c30a49f3534565f6399c1e023f10cc7
V164 initramfs SHA-256 37d2ff786d84be05811879283def6bb843cfc71a4ddbee18602896b1750f4223
V165 image SHA-256     da66eafb90fe8c26e0ea10b8f12af22a9ec213b845a1818683bfcb29de2904d0
V165 initramfs SHA-256 4c2526895c0ac96bd641f3a367de42c773a97267caa433acf2e58c1b0fe9be06
V159 Build Mainline    46815008583（success，无 compiler warning/error）
V159 Image.gz SHA-256  70fc19edf88e3f98299e6fc99d90b5035b60d9fbae531108820b3371041b2a40
V159 DTB SHA-256       c6fb78f73e4854c4e19d36704cfebc4c612e8e6e9411819124d6a6814f0675c5
V159 initramfs SHA-256 f248a91c3d375483820c53e4f9f0b87efb34a171eea2cfe72267883cde2b0e64（复用 V156）
V159 image SHA-256     d92e5800e79d6ab66bc70b6370733468fd2cf1508b13c80c20facefe6c954e8c
V160 image SHA-256     fb2faead069f0256fddf179b5b94cbbde6ddd79bb9ca86a3433e74a49d7018d4
V160 initramfs SHA-256 5a2e74dd7860fde06b70a2a3eab883f00615df6128958dc55ad75f5b24d6abed
V161 image SHA-256     4c1fe86f9a3e8bebdfd3ffe66d3025ef428d9d0cc458fcb08e75e467b7221f9a
V158 Build Mainline    46809419089（success，无 compiler warning/error）
V158 Image.gz SHA-256  67ed63b9ddda5eb292988615995669b031df736825228b8fae287ac73f43974f
V158 DTB SHA-256       c6fb78f73e4854c4e19d36704cfebc4c612e8e6e9411819124d6a6814f0675c5
V158 initramfs SHA-256 f248a91c3d375483820c53e4f9f0b87efb34a171eea2cfe72267883cde2b0e64（复用 V156）
V158 image SHA-256     39737d6ddc430b17c0f646216225941676fc160559a9398bfe1f559f99f51918
V157 Build Mainline    46805325853（success，无 compiler warning/error）
V157 Image.gz SHA-256  c90b48788a3863de7ad4511c59198717581c122329f944056d64d3769cf04df8
V157 DTB SHA-256       c6fb78f73e4854c4e19d36704cfebc4c612e8e6e9411819124d6a6814f0675c5
V157 initramfs SHA-256 f248a91c3d375483820c53e4f9f0b87efb34a171eea2cfe72267883cde2b0e64（复用 V156）
V157 image SHA-256     f5c480de7f5e05d96f4050c421ff0efc22b344b4720d320830af072156d6753f
V156 Build Mainline    46800924847（success，无 compiler warning/error）
V156 Image.gz SHA-256  8aec6ef948414910946f10d714ca1b8f245cf02124c9950a34fe260a8c7a3160
V156 DTB SHA-256       c6fb78f73e4854c4e19d36704cfebc4c612e8e6e9411819124d6a6814f0675c5
V156 initramfs SHA-256 f248a91c3d375483820c53e4f9f0b87efb34a171eea2cfe72267883cde2b0e64
V156 image SHA-256     db123f0296aecb02917786d941b1bba146bf29b8f6938181a9897da754eb111b
V154 Build Mainline    46793860804（success，无 compiler warning/error）
V154 Image.gz SHA-256  d5a54247b07c053b89ca48ff2382eb103dd43636c16bb74fa954e1dddc5b744b
V154 DTB SHA-256       c6fb78f73e4854c4e19d36704cfebc4c612e8e6e9411819124d6a6814f0675c5
V154 initramfs SHA-256 976e14c7e9e83f0552091580836fcd34a5e688b25f85d63aeb9e15bbd83995a0
V154 image SHA-256     907a1a738f7b8bd5b614bb361be085267cd62371f7049072ee359a1468aa483d
V155 initramfs SHA-256 3ce324656b2c9e70d99fca68f6c9d61bfa7c6f4548495ad4c69e3d6e7dbaa587
V155 image SHA-256     54cdd1e4d82ee27f45fc30d1e794ee34fb57d514e0fff9ab7df134cdb91906eb
V153 Build Mainline    46706671670（success，无 compiler warning/error）
V153 Image.gz SHA-256  bd233020ede6bb014beb35fed1ee4b56e45541c59a108760177d3905e6a865a4
V153 DTB SHA-256       8c3620e128e9098a8321b79bb4e40fd6bbf16c943b6a5f3b689e6e5cff1461d2
V153 initramfs SHA-256 31a555785ba32e5c47911deac13dc97e7013861838cfdd6aee3685a9509aadc9
V153 image SHA-256     7f5ab1c3d022fa4ec84027f4e2270b1b58b6640e15fa75d6d7528b51bc38dea6（失败，仅保留历史）
以下 V139-V142 为历史记录，仅用于追溯；当前状态以上方 V154 为准。
V139 initramfs SHA-256 2e33ba6f373b72ede3927a29e8d7851ebd104f9c73e6b812f708fb1b4d9eb6da
V139 image SHA-256     a67b63a26e99ade32375d4ee682b385fefd6604af590b8406159a1436b07f9bb
V139 结果             无 RTC/power key 唤醒源；M4U /dev/mem 读取为空
V140 Build Mainline    46634671789（success）
V140 DT Check          46634679053（success）
V140 Image.gz SHA-256  d3092723e42caedd919bd5f41b837ca9634a86176490ed7cdde705ffece2ecd4
V140 DTB SHA-256       8c3620e128e9098a8321b79bb4e40fd6bbf16c943b6a5f3b689e6e5cff1461d2
V140 initramfs SHA-256 fc8ed402182db84cd74179dee5ad0fe7584395dae6ce002bce892d79ad0159b2
V140 image SHA-256     e3de7b0054ae44121228445045bdbe24f354d2567aaf793573a21e0bbcaeb96a
V140 结果              RTC 注册成功；wakealarm set/read/clear 通过；日期 2086-11-30
V141 initramfs SHA-256 d9a564cafb5f5fe694ce00ecc488aa16f0671eb80285ba02db989cee08ba4e1a
V141 image SHA-256     a656d892027ed3bafd700d09853d966177b95ed47d39b35ff6526c13ced2977c
V141 结果              s2idle 进入/退出和 RTC 唤醒成功；两处 scheduling-while-atomic
V142 Build Mainline    46645243036（success）
V142 DT Check          46649053991（success）
V142 Image.gz SHA-256  879091185df495e5ca8a8820acbd09238d6e9d1ada71932036ab39a3e91f95a0
V142 DTB SHA-256       8c3620e128e9098a8321b79bb4e40fd6bbf16c943b6a5f3b689e6e5cff1461d2
V142 initramfs SHA-256 0074dc8280580d055a203cb27a0e97b4ede4e5e82d718dfa3c97f66bae20ee12
V142 image SHA-256     4f955e81dcacebfba0503508909318f83a70e232007aa1bea7f6d6c8619eb8f2
当前 recovery 全分区   f761260832c08eac00b00f0800781d7eb695fb0f04bb9cca05a431800e96947d
原厂 recovery 备份     6a24c75e809bbae2dc062a91d922171a11cba261f6b0071bc93099ad73bd0fd6
boot                   c846d235aaf542516173637b400a0b3404095bae7653f5ab59c96e7c65c18868
misc                   9c2c7c8e810d97d5fa4206b867cfc8c30118eb3f01c63ca76a2a593267a74aae
dtbo                   02b659f09eb2744bcdd5a859238ff908b4cbaf1639259c9170f4c54159929a26
```

设备当前为原厂 Android，recovery 中保留 V169。V169 加入 PMIC
`wake_mask`/`int_con` 和 RTC `IRQ_EN`/`IRQ_STA` 日志（补丁 0077/0078）。
V169 镜像覆盖 recovery 前 22618112 字节，候选前缀回读与 V169 image
SHA-256 完全一致；写入前后候选范围外尾部哈希均为 `1c8f389b...`。
当前 recovery 全分区哈希为 `f7612608...`，boot、misc、dtbo 均未改变。
V159 已实机完成一次
suspend/resume 并恢复显示；V160 第 1 轮成功、第 2 轮 suspend 卡住。
V161 定位到卡点在 DSI poweroff 之后；V162 逐设备日志停在
`simple_pm_bus_suspend` 之后。V163 的 `late/noirq` 不是合法 pm_test
值；V164 的 `devices/platform` 均通过，cycle 2 完整 suspend 也成功，
cycle 3 卡在 s2idle 等唤醒。
V142 及更早的逐版哈希已
移入历史快照，不再作为当前状态引用。

每次刷机/启动前都必须重新检查设备、ADB、分区和当前 recovery 哈希，不能
直接沿用本文件的历史值。不要使用 `adb reboot recovery`；由用户手动进入
recovery。写回原厂 recovery 不需要单独确认；刷新诊断 recovery 仍按用户
当次授权执行。

## 当前里程碑

| 领域 | 状态 | 当前有效结论 | 仍未验证 |
|---|---|---|---|
| 构建与 recovery 流程 | 已建立并多次实机使用 | v6.18.59 完整构建、DTB/dt_table、recovery-only 测试、pstore/expdb 采集、原厂 recovery 写回 | 长期 CI 配额与公开/私有证据边界维护 |
| 内核启动/UART | 已硬件验证 | 主线内核启动到 initramfs；topckgen/infracfg/apmixed/UART0/UART1 绑定正确；ttyS0 console | 物理串口收发、长期 console |
| PMIC/SPMI/regulator | 已硬件验证 | MT6359 MFD/regulator、MT6315 VGPU、VSRAM；V110 修复 MFG ref parent；V115 满载电压稳定 | 完整 regulator coupling、冷启动时序、suspend/resume |
| UFS | 已硬件验证基础只读 + 文件系统可写（跨重启持久化已验证） | UFS host/PHY probe；3 LUN、60 分区；4 KiB 重复只读；分区签名；ext4/loop/APEX 只读；V215 只读挂载 `cust`(sdc58) 与 `cache`(sdc47)；V220 把 overlay upper 放到 `cache`（`upperdir=/cache/overlay-upper`），**一次重启后 `/root` 标记文件仍在 —— UFS 上的 ext4 写入与持久化已验证** | 裸扇区任意写入、多块/长时间写一致性、`cust` 改为可写挂载（当前仍 ro）、suspend/resume、错误恢复 |
| USB host/xHCI | 已硬件验证外接 U 盘 | xHCI/TPHY/IPPC probe；USB2/USB3 root hub；V138 SanDisk U 盘 high-speed 枚举、`/dev/sdd` 首 4 KiB 只读、OTG VBUS 5.05V | USB3 设备、热插拔、写入/文件系统、suspend/resume |
| USB device/gadget | 已硬件验证 CDC ACM | MTU3/T-PHY peripheral high-speed；Windows CDC ACM（COM9/COM10）；双向 PING/ACK；全程不拔线可枚举 | USB3 gadget、host/device 切换、热插拔、suspend/resume |
| I2C/SPI/MT6360 | 部分硬件验证 | I2C5/MT6360 拓扑、时钟、IRQ；I2C0 控制器和 pinmux 可工作 | 完整 pinmux/eINT 生命周期、所有板级消费者 |
| DSI/panel/KMS | 启动显示、20 轮 suspend/resume 和 3 轮真实 panel 断电/重初始化已验证 | S6E8FC01 panel attach；DSI-1 1080x2400@63.3；KMS page flip；背光七档；V76 12,000 次 flip；V159 DSI/PHY resume 修复；V188 20/20 轮；V192 3/3 轮 `power_retained=0` + DCS 成功 + 动画目视恢复 | DPMS 独立断电；完整 PQ；无 LK 冷启动（待实现/暂缓） |
| Weston/合成器 | 已硬件验证 | seatd + DRM backend；DSI-1 scanout；V127 四个 shm 窗口；V129 四个 dmabuf 窗口均实际可见 | 持久化桌面、真实应用、输入 seat |
| GPU/Panfrost | 已硬件验证 | V96 GLES 3.1/Mali-G57 MC5；V110 MFG 变频修复；V115 60 秒 902 MHz/718750 uV 稳定；V124 Weston Panfrost；V129 dmabuf 全链路 | GPU 与显示并发压力、IOMMU/DMA 错误恢复、suspend/resume |
| GPU DMA-BUF | V129 已实机通过 | 4 个 `weston-simple-dmabuf-egl` 全部存活；每个客户端持有 renderD128；job IRQ 0→8543；无 GBM/DUMB 错误、无 GPU/IOMMU fault；用户目视黑底移动彩色块 | 多 buffer/多格式/modifier 压力、fence/同步、buffer 泄漏 |
| IOMMU/DMA 压力 | 第一轮已实机通过 | V130/V131：dmabuf 902 MHz、job IRQ 20506、DMA-API `error_count=0`；V132：CDC ACM 3/3；V138：xHCI host、SanDisk U 盘 high-speed、首 4 KiB 读取、OTG VBUS 5.05V；UFS 32 次读取一致；dma-buf 结束 0 objects；无 GPU/IOMMU fault | M4U 页表/IOVA、错误注入/恢复、USB3、热插拔、长期稳定性 |
| 触摸/按键 | 触摸链路已验收 | V204：input1/event1，evdev MT-B；V207：libinput 关联 DSI-1；V208/V209：simple-touch 红/白点、双指/滑动正常；V210/V211：suspend/resume 后触摸恢复（post 531/568 条）；V212：IRQ 241=`mt6358-irq`，suspend 后 `top=2 status=0001` 属 PMIC 按键组，15 秒按键采集无事件 | 完整发行版；RTC/PMIC 提前唤醒归入按键线 |
| 物理按键 | V214 已构建、刷入；三键事件链已由最新 pstore 实机日志证实 | `mt6779-keypad` 为 input0、`mtk-pmic-keys` 为 input1；最新 `console-ramoops-2` 含 `source=power` 与 `source=volume`，IRQ 计数为 PMIC 1/1、keypad 4，随后正常 `sysrq_b` 重启。旧 `console.txt` 是未按键的早一轮副本 | 物理按键基础输入链路完成；若做按键唤醒，应另行验证 `wakeup-source`/s2idle，不与本轮 evdev 上报结论混淆 |
| 完整发行版 | 已进桌面、可交互登录；根文件系统仍未整体可写 | V215 把 `cache` 的 `/usr/bin`+`/usr/share` bind 进 overlay 后 `/bin/sh`/`mount`/`systemctl` 可用；V216 `switch_root` 让 systemd 257 当 PID 1；V219 经 USB ACM 取得 `[root@atom ~]#`（multi-user active、0 failed unit）；V220 overlay upper 移到 `cache`，一次重启后标记文件仍在；V221/V222 Weston 开机自启（DRM/DSI-1 1080x2400） | 持久化根文件系统（`cust` 仍 ro + overlay）、完整 `fstab` 与厂商单元、真实应用负载 |
| 摄像头/音频/无线等 | 未移植 | 已隔离不兼容的继承 MT8192 消费者 | 依据 MT6873 原厂资料逐个子系统推进 |

证据等级不能互相替代：

```text
源码存在
  < 补丁可应用
  < 编译通过
  < DTB 生成 / schema 通过
  < 启动器接受并交接内核
  < 内核启动成功
  < driver probe 成功
  < 实际硬件功能工作
  < suspend/resume、错误恢复和长期稳定
```

## 当前有效结论

### GPU 与显示

- V110 把 `mfg_ref_sel` 的父级限制为 `clk26m`，修复了自动 governor
  升频时的 Panfrost timeout/fault；实机 `clk_dbg` 为
  `parent=clk26m rate=26000000`。
- V115 在 902 MHz/718750 uV 下持续 60 秒，20 次采样稳定，job IRQ
  271768，VSRAM/MFG 电源域状态正确，无 fault。
- V119/V120 已让 Weston DRM backend 点亮 DSI-1；V124 用 Mesa KMSRO
  配对后 Weston 报告 `Mali-G57 MC5 (Panfrost)`，不再回退 llvmpipe。
- V127 的 4 个 `weston-simple-shm` 客户端全部存活，用户目视确认 4 个
  彩色动画窗口（2 个独立、2 个重叠），证明 Panfrost 合成后经 KMS/DSI
  实际输出像素。
- V128 的 dmabuf 客户端失败是客户端继承了
  `MESA_LOADER_DRIVER_OVERRIDE=mediatek`，落到 zink/kmsro，GBM handle
  取不到；不是内核 DMA/IOMMU 故障。
- V129 只把客户端覆盖为 `MESA_LOADER_DRIVER_OVERRIDE=panfrost`，内核和
  DTB 未变。实机 4 个 dmabuf 客户端全部存活，job IRQ 0→8543，无
  `failed to get gbm_bo_handle`、无 `CREATE_DUMB` 错误、无 GPU/IOMMU
  fault；用户目视确认 4 个黑底移动彩色块窗口。Panfrost -> DMA-BUF ->
  Weston -> MediaTek KMSRO -> DSI-1 全链路已验证。

### 系统 suspend/resume 与 panel 恢复

- V147：suspend 前 Weston 和 Panfrost dmabuf 正常；resume 后 Weston、
  客户端和 GPU job IRQ 继续工作，但实体 panel 黑屏。
- V148：补入 LK 的 `0x9F` 解锁/收尾序列，DCS 命令返回成功，仍黑屏。
- V149：resume 后 OVL IRQ 持续增长；DSI IRQ 只在命令传输时增长，不能
  证明视频帧在输出。
- V150：改用 LK/s6e8fc01 完整初始化表。启动时 `0x0A`/`0x04` DCS 读成功；
  resume 后读回 `-62`，并出现 `Wait DSI IRQ(0x00000003) Timeout`。
- V151：保留 panel VIBR、enable 和 reset GPIO（VIBR 3.0 V、GPIO29/42
  为高），resume 读回仍 `-62`。
- V152：resume 后杀掉并重启 Weston，强制新 KMS modeset；Weston 重启成功，
  面板仍不响应。旧 modeset/Weston 状态已被排除。
- V153：只对 `mediatek,mt6873-dsi` 跳过 poweroff 的 lane0/clock ULPS。
  实机 pstore 停在 `PM: suspend entry` / `Suspending console`，没有
  panel disable 或 resume 段；该版本不可用，0069 已从公开补丁中删除。
- 2026-12-02 用户提供的 MT6873 SoC 参考 PDF：第 1 页框图显示 MT6360
  参与 LCM/背光，第 2/22 页参考设计则明确画出 I2C-6 的 LCM Gate Driver
  为 RT4801A/RT4801HWSC（7-bit `0x3e`）。该 PDF 不是 atom 专用板图，
  只能作为地址和器件候选的参考，不能替代实机读回。
- V154：恢复 I2C6 控制器并加入只读 `i2cbias` 工具，在 suspend 前后读取
  `0x3e/0x3f/0x39` 的寄存器。实机运行后 `/dev/i2c-6` 返回 `ENOENT`，
  bias 没有读到；resume 仍出现 panel `0x0a/0x04` 读 `-62` 和 DSI IRQ
  超时，但 pstore 有完整 resume 段，说明 suspend 本身已恢复。
- V155：复用 V154 的 Image.gz/DTB，只改 initramfs；枚举
  `/dev/i2c-*` 和 `/sys/class/i2c-dev/*/name`，逐个把 `i2cbias` 指向
  每个 adapter。实机只有 `i2c-0/1/2` 三个 `i2c-mt65xx` adapter；
  `0x3e/0x3f/0x39` 在三个 bus 上全部 NACK，resume 仍 DCS 超时。
  因此 atom 上没有可访问的 RT4801。
- V156：在 `s6e8fc01_enable` 后、DSI 视频已启动时再读 `0x0A/0x04`。
  实机启动时两次读都成功（`0x0A=0x9d`、`0x04=06 00 00`，包括视频启动后的
  post-enable 读）；resume 后同样的四个读全部 `-62`，并出现
  `Wait DSI IRQ(0x00000003) Timeout`。这排除了“读得太早”和 panel 上电前
  不能读，说明 resume 后整个 DSI 命令/LP RX 路径失效。
- V155 已证明 atom 上 `0x3e` 在三个 I2C adapter 全部 NACK；V156 进一步
  证明 panel 本身在启动后能响应 DCS 读。因此 resume 黑屏不能再归因于
  panel 初始化表或“读命令时机”；该结论直接导向 V157 的 DSI ULPS 修复。
- V157：对照原厂 MT6873 `mtk_dsi.c`，补入完整 ULPS 序列：enter 清
  `SLEEPIN_ULPS_DONE`、关 `LC_HS_TX_EN`、置 `LDX_ULPM_AS_L0`/
  `LD0_ULPM_EN`/`LC_ULPM_EN` 并轮询 `BIT(15)`；exit 做 DPHY reset、
  `SLEEPOUT_START`、`SLEEP_MODE`、`DSI_TIME_CON0` wake-up 周期，
  轮询 `SLEEPOUT_DONE` 后再 reset engine。原厂 `data_rate` 是 MHz，
  主线是 Hz，补丁已按 `data_rate / 8192000 + 1` 换算，避免 32 位溢出。
  构建 run `46805325853` 成功，DTB 未变；实机两次启动都在第一屏后黑屏。
  pstore 明确显示 panel prepare 期间
  `mtk_dsi_lane_ready` 解引用空指针崩溃：`dsi->dev` 在 probe 中从未赋值，
  0065 的调试日志一直显示为 `(NULL device *)`，V157 新增的
  `of_device_is_compatible(dsi->dev->of_node, ...)` 把它变成致命错误。
- V158：补丁 0073 在 `mtk_dsi_probe` 中补 `dsi->dev = dev;`，让 0065 的
  日志和 V157 的 MT6873 判断都使用真实设备指针。该版本用于首次真正执行
  完整 ULPS 序列。构建 run `46809419089` 成功，DTB 未变；镜像已刷入
  recovery 并回读一致。实机启动后彩色窗口正常，suspend 后 resume 仍黑屏；
  ULPS enter/exit 均无超时，DSI `intsta` 与启动时同为 `0x800000c0`，
  PLL 寄存器也恢复到启动值，但 panel `0x0a/0x04` 读仍全部 `-62`。这说明
  ULPS 控制器序列已执行，剩余差异在 PHY 的 LP 通道状态。
- V159：补丁 0074 对照原厂 PHY 操作补入 MT6873 的 `LPTX_PRE_OE` 和
  `SW_CTL_EN` 恢复：power-on 时置 10 个 `SW_LPTX_PRE_OE` 位并清除 5 个
  `SW_CTL_EN`，power-off 时反向操作。主线原先在 PLL prepare 中把
  `SW_CTL_EN` 置 1 后从不清除，而启动时 PLL 已由 LK 使能、prepare 直接
  返回，因此只有 resume 会落入软件控制态；这与“启动正常、resume 后
  LP 读失败”的现象一致。构建 run `46815008583` 成功，DTB 未变；镜像已
  刷入 recovery 并回读一致。实机 suspend `s2idle` 正常退出；resume 后
  panel `0x0A=0x9d`、`0x04=06 00 00`，post-enable 两次读也全部成功，
  无 `Wait DSI IRQ` 或 ULPS 超时；用户目视确认日志和动画重新出现。
  V159 证明系统 suspend/resume 后 DSI/panel 显示链可恢复。
- V160：复用 V159 的 Image.gz/DTB，只改 initramfs 为连续 3 次
  s2idle suspend/resume（每次 RTC 15 秒唤醒），用于确认 V159 不是偶然
  成功，并检查每轮 panel DCS 读、ULPS、GPU/IOMMU fault。实机结果：
  第 1 轮 suspend/resume 成功，panel 四次 DCS 读全部正常；第 2 轮
  suspend 卡在 `printk: Suspending console(s)`，没有 `PM: suspend exit`，
  随后设备复位。说明单次恢复已成立，但连续 suspend 的第二次进入仍有
  状态/回调问题。
- V161：复用 V159 内核和 V160 initramfs，只在 cmdline 增加
  `no_console_suspend pm_debug_messages initcall_debug`，用于保留
  第 2 轮 suspend 的完整控制台和逐设备 PM 日志。实机确认第 2 轮已走完
  panel `0x28/0x10`、DSI poweroff 和 PHY unprepare（`poweroff: done
  refcount=0`），随后才卡住；但当前配置没有 `CONFIG_PM_SLEEP_DEBUG`，
  所以没有逐设备 `calling ...` 日志，无法确定下一个设备。
- V162：在 recovery-only debug config 中启用 `CONFIG_PM_DEBUG`、
  `CONFIG_PM_SLEEP_DEBUG`、`CONFIG_PM_ADVANCED_DEBUG` 和
  `CONFIG_DPM_WATCHDOG`。`initcall_debug` 会打开 `pm_print_times`，
  在每个 suspend 回调前打印 `calling <func> @ pid, parent: <parent>`；
  若回调卡住，DPM watchdog 会 panic 并把设备名留在 pstore。
  构建 run `46820655077` 成功；Image.gz 中已确认存在 `pm_print_times`
  和 `calling %ps` 字符串，说明 `CONFIG_PM_SLEEP_DEBUG` 生效。
  `Power management watchdog` 字符串不存在，`CONFIG_DPM_WATCHDOG`
  未生效，本轮以 `pm_print_times` 日志为准。实机第 2 轮 suspend 最后
  一条完成的回调是 `simple_pm_bus_suspend`（noirq 阶段），之后无任何
  `calling ...` 或 PM 阶段日志，看门狗复位。
- V163：复用 V162 内核，只改 initramfs：第 1 轮完整 resume 后依次执行
  `pm_test=devices/late/noirq/core`，每步失败会停在对应
  `pm_test_<stage>_begin` 之后，从而判断卡在设备、late、noirq 还是
  core 阶段。实机发现 `pm_test=devices` 通过，但 `late/noirq` 不是合法
  pm_test 值，写入失败后实际又做了一次真实 suspend，因此仍卡住。
- V164：复用 V162 内核，把阶段名改为内核实际支持的
  `devices/platform/processors/core`，并记录每次写入的返回码。镜像已
  刷入 recovery 并回读一致。实机结果：`devices` 和 `platform` 都通过；
  cycle 1、cycle 2 完整 s2idle suspend/resume 都成功，cycle 3 在设备
  noirq 回调全部完成后卡在 `s2idle_loop`，没有 RTC 唤醒。
- V165：复用 V162 内核，先做 5 次不挂起的 RTC 闹钟重复测试（每次
  2 秒后触发），记录 `mt6397-rtc` IRQ 计数和 `wakealarm` 回读；再跑
  3 次 s2idle 循环并在每轮记录 RTC IRQ 前后计数。用于区分 RTC 闹钟
  本身不能重复触发，还是 s2idle 唤醒路径卡住。实机结果：5 次纯 RTC
  闹钟全部触发（IRQ 64→69）；cycle 1 s2idle 成功（IRQ 69→70），cycle 2
  在设备 noirq 完成后不再被 RTC 唤醒。说明 RTC 闹钟本身可重复，问题在
  第一次 suspend/resume 后的 PMIC 唤醒配置。
- V166：补丁 0075 对照原厂 PMIC 唤醒顺序，在 `mtk_rtc_probe()` 中提前
  `enable_irq_wake(rtc->irq)` 并让 RTC 的 suspend/resume 不再切换 wake；
  这样 PMIC notifier 在 `PM_SUSPEND_PREPARE` 写 `wake_mask` 时 RTC alarm
  位已经置位。主线把原厂 MFD `.suspend` 改成早于设备 suspend 的 notifier，
  是这次顺序问题的直接原因。构建 run `46829359320` 成功，DTB 未变；
  镜像已刷入 recovery 并回读一致。实机结果：5 次纯 RTC 闹钟仍全部触发，
  cycle 1 s2idle 成功（IRQ 69→70），cycle 2 仍在设备 noirq 完成后不再
  被唤醒。说明仅提前置 RTC wake 位还不够，需要确认 alarm IRQ 是否真的
  在卡住的那一轮触发。
- V167：补丁 0076 在 `mtk_rtc_irq_handler_thread()` 的 alarm 分支加
  `alarm IRQ fired` 日志，用于确认 cycle 2 的 RTC alarm IRQ 是否到达
  CPU。若没有该日志，问题在 PMIC alarm 到 GIC 的唤醒链；若有日志但
  不 resume，问题在 s2idle 唤醒/恢复路径。构建 run `46847222061` 成功；
  镜像已刷入 recovery 并回读一致。实机结果：5 次纯 RTC 测试和 cycle 1
  唤醒都打印了 `alarm IRQ fired`；cycle 2 的 alarm 时间到达后没有该日志。
  结论：第二轮失败点是 PMIC/RTC alarm IRQ 没有产生，不是 s2idle resume
  路径。
- V169：补丁 0077 在 PMIC notifier 中打印 `wake_mask`、`irq_masks_cur`
  和实际读回的 `int_con`；补丁 0078 在 `mtk_rtc_set_alarm()` 后打印
  `RTC_IRQ_EN`、`RTC_IRQ_STA` 和 `alm->enabled`。用于确认 cycle 2 的
  alarm 是否真的在硬件中使能，以及 PMIC wake 位是否被写入。构建 run
  `46853813319` 成功；镜像已刷入 recovery 并回读一致。实机结果：第一次
  `set_alarm` 读到 `irqen=0000000d`，后续都读到 0，但 5 次纯 RTC 和
  cycle 1 仍能触发 alarm，说明 `RTC_IRQ_EN` 读回不能代表 one-shot alarm
  实际状态。PMIC `wake=`/`int_con=` 日志完全没出现，因为 atom 的 MT6359
  走 `mt6358-irq.c`，0077 改的 `mt6397-irq.c` 不适用。
- V170：补丁 0079 在 `mt6358_irq_init()` 注册 `PM_POST_SUSPEND` notifier，
  resume 后按 `enable_hwirq[]` 重新写入所有 PMIC 中断使能寄存器，并打印
  suspend/resume 前后的 `en_reg`。这是针对“第一次 resume 后 PMIC IRQ
  enable 丢失、第二次 RTC alarm 不产生中断”的直接修复。构建 run
  `46860020143` 成功；镜像 SHA-256 为
  `b9351e5dfeef32d8a2236e2c72a7db25480b860d3d1c3576f59a65a1f16d3da7`，
  已刷入 recovery 并回读一致，写后 recovery 全分区哈希为
  `bf95c39334086e95a86d775165f7223a5d683f5f70cf6c4b773ad998b43dede2`，
  `boot`、`misc`、`dtbo` 哈希未变。实机结果：5 次纯 RTC 和 cycle 1
  仍正常；cycle 1 suspend 前、resume before/after、cycle 2 suspend 前
  RTC 所在 `top=3 reg=0` 均为 `en=0001`，说明 PMIC 子中断 enable 没有
  丢失，0079 的恢复写入是空操作。cycle 2 alarm 时间到后仍无
  `alarm IRQ fired`，系统停在 s2idle。证据见
  `D:\820Linux\dumps\display-mt6358-irq-restore-v170-20261202\20261202-185522\`。
- V171：只改 initramfs，复用 V170 内核。在 cycle 1 resume 后、cycle 2
  suspend 前再跑 3 次纯 RTC alarm，并增加 EINT/RTC 的 wake 源快照。
  目的：如果 resume 后 alarm 仍能触发，问题在 PMIC EINT/唤醒路径；
  如果不能再触发，问题在第一次 resume 破坏了 RTC alarm 状态。镜像
  SHA-256 为
  `c6a24caf4a3e235740b87be73ae1f2d4ac37190c3946619fc98e06ce4632abd0`，
  已刷入 recovery 并回读一致，写后 recovery 全分区哈希为
  `94d2ce1b11ab1ad14d5c3d3e618f080c9bb354792890bce55ba68a0410f227aa`。
  实机结果：5 次纯 RTC 和 cycle 1 正常；cycle 1 resume 后补跑的
  3 次纯 RTC 也全部触发（IRQ 70→73）；随后 cycle 2、cycle 3 都成功
  suspend/resume，RTC IRQ 73→74→75，面板和动画恢复，Weston 存活。
  这证明后续一次运行时 alarm 会清掉第一次 suspend alarm 留下的
  pending 状态，workaround 有效。证据见
  `D:\820Linux\dumps\display-mt6358-postresume-v171-20261202\20261202-191400\`。
  原厂 4.14 RTC 的 `hal_rtc_clear_alarm()` 会在设置新 alarm 前清除
  `RTC_PDN2_PWRON_ALARM`，主线 `mtk_rtc_set_alarm()` 没有这一步；
  V172 已把该 clear-then-arm 序列做成补丁 0080。
- V172：补丁 0080 在 `mtk_rtc_set_alarm()` 开头清除
  `RTC_IRQ_EN_AL`、`RTC_PDN2_PWRON_ALARM`，触发 WRTGR 并读清
  `RTC_IRQ_STA`，然后再写新 alarm；同时打印 `pdn2_before` 和
`clear_sta`。构建 run `46870025812`（commit `69f5a3b`）成功，无
  compiler warning/error；Image.gz SHA-256 为
  `262edb7f0821754242697553a8921a46ed0196d0d868d794ab62fce53fd2875f`，
  镜像 SHA-256 为
  `49b2e40e2783b79c17965be00b39ecb6a3cbfdba1e2c1460c4c764133ffef11e`，
  已刷入 recovery 并回读一致，写后 recovery 全分区哈希为
  `6cdfbe1b97343dda6312e887fc0d7ff2990ee2a776c4877edd78beb7eb584b96`，
  `boot`、`misc`、`dtbo` 未变。V172 initramfs 复用 V167 的干净
  3 轮流程，不再带 V171 的 post-resume alarm workaround。实机结果：
  cycle 1 正常，cycle 2 仍不能唤醒；每次 `set_alarm` 的
  `pdn2_before=00000201`（bit 4 `PWRON_ALARM` 未置位）、
  `clear_sta=00000000`。这否定了“stale `RTC_PDN2_PWRON_ALARM` 是
  根因”的假设；0080 不是有效修复，后续整理时应移除。证据见
  `D:\820Linux\dumps\display-rtc-pwron-clear-v172-20261202\20261202-194506\`。
- V173：只加诊断，不改 RTC 逻辑。补丁 0081 在
  `mtk_eint_do_suspend()/resume()` 前后 dump EINT 214 的
  `wake/cur/stat/mask/sens/pol`，并在 EINT 214 中断进入时打印；
  补丁 0082 在 PMIC suspend/resume dump 中增加
  `top_status` 和各 top 组 `sta=`，并在 PMIC IRQ handler 打印
  `top_status`、在 sub-handler 打印 `sta_reg/status`。initramfs
  使用干净 3 轮流程，并修正 wake 源快照为读取 `"enabled"`。
  构建 run `46875313552`（commit `0d1254e`）成功，无 compiler
  warning/error；Image.gz SHA-256 为
  `1e6b364af831ab85df0e32069e53b9fda7df5aecc17cb5d14db11b50bfd90d1a`。
  为避免运行前 5 次 RTC alarm 污染证据，最终刷入的是 V173B 干净
  initramfs：`clean_rtc_pre_tests=0`，直接进入 3 轮 s2idle。
  V173B image SHA-256 为
  `933b259e75f8fc4564290e91569717e85e4edf87608aef039da2395c21657739`，
  已刷入 recovery 并回读一致，写后 recovery 全分区哈希为
  `0e3f40f2f76cda3385478faed4f3678d34826afc9198de3eb9c6b712c584b5a2`，
  `boot`、`misc`、`dtbo` 未变。实机结果：cycle 1 正常，cycle 2 仍
  不能唤醒。关键现场：cycle 2 suspend 前 EINT 214
  `wake=00400000 cur=00400000 stat=00000000 mask=ffbfffff
  sens=ffffffff pol=00400000`，PMIC `top_status=0000`、
  `top=3 en=0001 sta=0000`；cycle 1 resume 时 EINT 214 中断和 PMIC
  `top_status=0008`、`sp top=3 sta_reg=0534 status=0001` 都正常。
  这说明 EINT/PMIC 在 cycle 2 前已经正确 armed，剩余疑点集中到
  “RTC alarm 是否真的写进硬件”。证据见
  `D:\820Linux\dumps\display-eint-diag-v173b-20261202\20261202-202407\`。
- V174：补丁 0083 在 RTC probe、`set_alarm` 后、suspend、resume 时
  dump `RTC_IRQ_EN/STA/AL_MASK/PDN2/BBPU`，用于确认 cycle 2 的
  alarm 是否真正 armed，以及上一次 suspend alarm 是否在硬件里留下
  状态。构建 run `46883389005`（commit `f51a685`）成功，无 compiler
  warning/error；Image.gz SHA-256 为
  `ff86b11c8a1277d484b3f927ee0cc10e5787c04061e01723c684301dde2e1627`，
  镜像 SHA-256 为
  `7b64208a3a8307c2a798085961c962283a3c4b1ed44c29a606935e7122aaf02d`，
  已刷入 recovery 并回读一致，写后 recovery 全分区哈希为
  `8abbc71c7cb864799a1c6590cf732fbca41513693fda36d6bfa716dec6f42b4a`，
  `boot`、`misc`、`dtbo` 未变。实机结果：
  - probe：`irqen=000d irqsta=0000 almask=0010 pdn2=0201 bbpu=0001`
  - cycle 1 set_alarm/suspend：`irqen=000d bbpu=0001`；resume：
    `irqen=0000 bbpu=0081`
  - cycle 2 set_alarm/suspend：`irqen=0005 bbpu=0081`，随后不能唤醒
  根因是主线 alarm handler 把 `RTC_IRQ_STA`（状态）当作 enable 写回
  `RTC_IRQ_EN`：`irqen = irqsta & ~RTC_IRQ_EN_AL`。cycle 1 后把
  `RTC_IRQ_EN_LP`（bit 3）一起清掉，cycle 2 只剩 `ONESHOT_AL`
  （`0005`），低功耗 alarm 路径失效；原厂是读 `RTC_IRQ_EN` 后只清
  AL 位。证据见
  `D:\820Linux\dumps\display-rtc-regs-v174-20261202\20261202-210718\`。
- V175：补丁 0084 修正 `mtk_rtc_irq_handler_thread()`，改为读取当前
  `RTC_IRQ_EN`、只清 `RTC_IRQ_EN_AL`，保留 LP/ONESHOT 等其他
  enable 位，再写回并 trigger。构建 run `46889080531`（commit
  `165775b`）成功，无 compiler warning/error；Image.gz SHA-256 为
  `6bff180b2475159ddb9bef7e9f5f712c11e7d52b27b314699df9da14e838bda5`，
  镜像 SHA-256 为
  `ea426a0c56df66c7df7c5031fa30dca130114fcc594a2bb34d2374a363c4991d`，
  已刷入 recovery 并回读一致，写后 recovery 全分区哈希为
  `55251b0ca30db74328fd3059b1f38fbaf300ee3c14121a13b1f3a12e18772b7b`，
  `boot`、`misc`、`dtbo` 未变。initramfs 继续使用 V173B 干净 3 轮；
  实机结果：cycle 1 正常，resume 后 `irqen=000c`（LP+ONESHOT），
  cycle 2 set_alarm/suspend `irqen=000d`（LP 已保留），但 cycle 2
  仍然不能唤醒。也就是说 0084 修好了 LP 丢失，但不是最后根因。
  此时 cycle 1 与 cycle 2 的 RTC 状态只剩一个差异：`bbpu` 从
  `0001` 变成 `0081`，即 `RTC_BBPU_2SEC_CK_SEL`（bit 7）在第一次
  resume 后被置上。证据见
  `D:\820Linux\dumps\display-rtc-lp-fix-v175-20261202\20261202-214601\`。
- V176：补丁 0085 在 `mtk_rtc_set_alarm()` 开头用
  `RTC_BBPU_KEY | RTC_BBPU_2SEC_CK_SEL` 清 bit 7，并 trigger，
  然后再走现有 alarm 设置流程。目标是把 cycle 2 的 `bbpu` 恢复成
  `0001`，让 1 Hz alarm comparator 重新工作。构建 run
  `46895630209`（commit `5492728`）成功，无 compiler warning/error；
  Image.gz SHA-256 为
  `1911ea866c0dc6cccb3ce8fb58bf99474246bf1ff16be28bdd97da335aba3431`，
  镜像 SHA-256 为
  `5dd17f0c34dcf2e564b42a873f38bdcd67a9dd0c205a38ca0de460d58a3082e6`，
  已刷入 recovery 并回读一致，写后 recovery 全分区哈希为
  `5e116989ab95f6b6b8668d9a4cf312e6edda81c07cef54733d1b31f6e0dec728`，
  `boot`、`misc`、`dtbo` 未变。initramfs 继续用 V173B 干净 3 轮；
  实机结果：cycle 1 正常；cycle 1 resume 后 `irqen=000c`、
  `bbpu=0081`；cycle 2 set_alarm/suspend `irqen=000d`、`bbpu=0081`，
  仍然不能唤醒。0085 清 BBPU bit 7 没有改变读回值，说明这个写
  没有生效或目标寄存器不对。
  GPT 复核指出 `RTC_BBPU_2SEC_CK_SEL` 实际属于 `RTC_AL_SEC`
  （0x5A0）而不是 `RTC_BBPU`（0x588），因此 `bbpu=0081` 不能按
  2SEC_CK_SEL 解读。0085 需要重新评估/移除。证据见
  `D:\820Linux\dumps\display-bbpu-2sec-v176-20261202\20261202-221416\`。
- V177：补丁 0086 在现有 RTC dump 中增加：
  `RTC_TC_SEC/MIN/HOU/DOM/MTH/YEA` 当前时间、`RTC_AL_SEC/.../YEA`
  alarm 时间、`RTC_PROT`。这样可以确认 cycle 2 的 AL_SEC bit 7
  （真正的 2SEC_CK_SEL）状态、alarm 时间是否写进硬件、RTC 时间是否
  在走，以及写保护状态。构建 run `46901055043`（commit `1dd00d5`）
  成功，无 compiler warning/error；Image.gz SHA-256 为
  `be54ca0ba9667bd9e1fd64f488b813e1a741202efbe0d930d129bccc688636b7`，
  镜像 SHA-256 为
  `3ac1868b1fbbf93f704740228ae1f130bf94db3b2939352e41cccd790c8c2260`，
  已刷入 recovery 并回读一致，写后 recovery 全分区哈希为
  `9432b695967e8713976c601c51b726ef6826b7ef37cc696f311a5be9b12f8bab`，
  `boot`、`misc`、`dtbo` 未变。实机结果：
  - cycle 1/2 的 `al=` 都正确等于目标时间，`tc=` 持续推进
  - `prot=9136`，写保护处于解锁状态
  - `al[0]`（RTC_AL_SEC）bit 7 为 0，2SEC_CK_SEL 不是问题
  - 唯一异常仍是 `bbpu` 从 `0001` 变为 `0081`
  因此 RTC alarm 时间、时钟、写保护和 IRQ enable 都正常；剩余差异
  只有 BBPU 的 bit 7 状态。证据见
  `D:\820Linux\dumps\display-rtc-prot-v177-20261202\20261202-225114\`。
- V178：补丁 0087 用原厂 `RTC_BBPU = KEY|CLR|PWREN` 后 trigger、
  再 `KEY|RELOAD` 后 trigger 的完整序列，替代 0085 的
  `regmap_update_bits`；目标是把 BBPU 从 `0081` 清回 `0001`，
  同时不破坏 RTC 时间和 alarm。构建 run `46908176388`（commit
  `8fed070`）成功，无 compiler warning/error；Image.gz SHA-256 为
  `725b6a58415da03d72a6ce87a806e0277a2f73786daf79f2bcd85d7717916868`，
  镜像 SHA-256 为
  `ad90f8913f64f9d1eeb47952bfb21d0dfc250fd132c9c9fa8a4256d78447fafc`，
  已刷入 recovery 并回读一致，写后 recovery 全分区哈希为
  `91cc88e14049e42ab3030a7449130d56949dd1bc8db16164e961d5af6f3dc029`，
  `boot`、`misc`、`dtbo` 未变。实机结果：clear/reload 后
  `bbpu=0003`，cycle 1 resume 后 `bbpu=0083`，cycle 2
  set_alarm/suspend 仍为 `0083`；bit 7 没有被清掉。`tc/al/prot`
  全部正确，alarm 目标在 14 秒后，cycle 2 仍不唤醒。0087 无效，
  和 0085 一起后续移除。证据见
  `D:\820Linux\dumps\display-bbpu-reload-v178-20261202\20261202-232538\`。
- V179（准备）：加 `mediatek,mt6358-keys` 节点、`KEY_POWER` 头文件和
  `CONFIG_KEYBOARD_MTK_PMIC=y`，作为独立对照。cycle 2 suspend 后
  由用户按电源键；能唤醒说明 PMIC/EINT 通用路径正常，问题在 RTC
  alarm，不能唤醒则问题在唤醒路径。构建 run `46915124939`（commit
  `d0dde0d`）成功，无 compiler warning/error；Image.gz SHA-256 为
  `f26ffb3456ece29d4d1a4a252bf6ac8cd698b96839b339dd478fc4432fe517d4`，
  DTB SHA-256 为
  `50448b941d46b96987ae6f35af9521ab527bfa72f3d1953b41c7e96f6482b057`，
  镜像 SHA-256 为
  `2ba51345d777fd0f985b52ccf838bba5b045b561636a5d66b2b09a78dd3cc993`，
  已刷入 recovery 并回读一致，写后 recovery 全分区哈希为
  `3fa7699f910747ccd67a0064575268693385bd3e3af6f8fd17b962746a980952`，
  `boot`、`misc`、`dtbo` 未变。实机结果：第二次黑屏后按电源键
  不能唤醒。日志显示 `mt6359-keys: Failed to locate of_node [id: -1]`：
  DTS 用了 `mediatek,mt6358-keys`，但 MT6359 MFD cell 匹配的是
  `mediatek,mt6359-keys`，所以 keys 平台设备没有 of_node，按键驱动
  没有真正注册。V179 不能作为唤醒路径的结论。证据见
  `D:\820Linux\dumps\display-pwrkey-control-v179-20261203\20261203-002217\`。
- V180：把 keys compatible 改为 `mediatek,mt6359-keys`，匹配 MT6359
  MFD cell 和 v6.18 `mtk-pmic-keys` 的 `mt6359_regs`。构建 run
  `46925198075`（commit `a89c7b1`）成功，无 compiler warning/error；
  Image.gz SHA-256 为
  `abbee8d978a789946e158919e54b7c677f67c83e718b9bb876c34f13f69bc775`，
  DTB SHA-256 为
  `54c190274736d2f6d5b075ab479a1010260d674e7e53c043cfb00f08568cfff4`，
  镜像 SHA-256 为
  `3de974ce00fe53832ba405d621555a7d53a1a44af59f373eae034786d95f1089`，
  已刷入 recovery 并回读一致，写后 recovery 全分区哈希为
  `bf7923e15044a491daea230f7520250b7fa6b0c560da94d3e16aa622bf8cd7d9`，
  `boot`、`misc`、`dtbo` 未变。等待手动启动；在第二次动画后的黑屏
  等 3～5 秒按一下电源键，验证键驱动是否真正绑定。
- V180 实机结果：第二次黑屏后约 10～15 秒设备自动重启；`expdb` 中出现
  `[pmic_check_rst] AP Watchdog` 和 `[pmic_wdt_set] TOP_RST_MISC=0x225`。
  `TOP_RST_MISC` bit0 为 `RG_WDTRSTB_EN`，bit2 为 `WDTRSTB_STATUS`，
  说明 cycle 2 没有正常唤醒，最终由 AP watchdog 复位。证据见
  `D:\820Linux\dumps\display-pwrkey-v180b-20261203\20261203-093735\`。
- V181：不改内核，只在 initramfs 中打开并保持 `/dev/watchdog`，使
  `watchdog_active=true`，让 `mtk_wdt_suspend` 在 s2idle 前真正停止 AP
  watchdog，resume 时再由 `mtk_wdt_resume` 启动。复用 V180 内核和 DTB；
  initramfs SHA-256 为
  `44b8066144145f2092d8584576651e9251619a51088d14012d3f10c486566ec4`，
  镜像 SHA-256 为
  `8586dacbb487ddf24c308f5874bd766ed66158aae3fbc93f2b002c358cea0a1b`，
  已刷入 recovery 并回读一致，写后 recovery 全分区哈希为
  `4b982c24074177f389a0faf4ec1471b041ef903263341f3cd48019baa35e6ee6`，
  `boot`、`misc`、`dtbo` 未变。等待手动启动，先确认日志中的
  `ap_watchdog_keeper=opened`。
- V181 实机结果：`cycle_1/2/3_suspend_return_rc=0`，RTC alarm 每轮按时
  唤醒，原 Weston 和三个 dmabuf 客户端在 resume 后仍 alive；AP watchdog
  在第二次黑屏后不再复位。随后测试脚本主动 kill 旧 Weston 并启动新
  Weston，触发 Panfrost `AS_ACTIVE bit stuck` / `gpu soft reset timed
  out` 循环并最终硬件复位。该复位发生在强制 Weston 重启之后，不属于
  suspend/resume 路径失败。证据见
  `D:\820Linux\dumps\display-pwrkey-v181-20261203\20261203-120702\`。
- V181 首次启动失败过一次：重打包时 `/init` 被写成 CRLF，内核报
  `Failed to execute /init (error -2)`，随后回退到 `/sbin/init` 并卡在
  诊断日志。已把 `/init` 规范为 LF 后重新打包、重刷；当前刷入的是修正版。
  这次误启动的附带证据是：短按电源键时 PMIC `0x91c` 出现
  `status=0001`（按下）和 `status=0004`（释放），说明电源键 IRQ 和
  MT6359 PSC 路径在运行时是通的，之前失败点不在按键硬件本身。
- V180/V181 的 watchdog 归因已经明确：MT6359 `TOP_RST_MISC` 的 bit0 是
  `RG_WDTRSTB_EN`，bit2 是 `WDTRSTB_STATUS`，bit5 是
  `RG_WDTRSTB_DEB`；`0x225` 表示 PMIC 已使能 watchdog reset 输入并
  锁存了一次 AP watchdog 复位。PMIC 这里不是独立计时器，实际复位源是
  SoC/AP watchdog。厂商 `mtk_wdt` 的 suspend 只在
  `watchdog_active` 为真时停表；V180 initramfs 没有 Android `watchdogd`
  那样的用户态打开者，所以 active=false，suspend 没有停表。V181 的
  `/dev/watchdog` keeper 就是为验证这一点。
- V182：复用 V181 内核/DTB，只改 initramfs：连续 5 轮 s2idle，保留原
  Weston 和客户端，不再执行强制 Weston 重启。实机结果：
  `cycle_2/3/4/5_suspend_return_rc=0`（cycle 1 更早，已被环形日志覆盖），
  `weston_after_resume=alive`、三个 `pre_client_after_resume=alive`、
  `weston_restart=skipped`、`post_resume_as_active_stuck=0`、
  `post_resume_gpu_soft_reset_timeout=0`、`test_complete=yes`。最后
  `sysrq: Trigger a crash` / `Kernel panic - not syncing: sysrq triggered
  crash` 是测试脚本计划内的 controlled panic；第五次动画在 panic 前停住
  是预期现象。镜像 SHA-256 为
  `5c6cab618033d0072a2c79e5f606012283260c5e250c0b2bd6ea5ad35965658f`，
  recovery 写后全分区哈希为
  `c4b0c263f313a460072b147e02a4313192fcaa8e84965b58e095448ad3e535dd`。
  证据见 `D:\820Linux\dumps\display-pwrkey-v182-20261203\20261203-121551\`。
- V183：保持 V182 的 watchdog keeper 和 5 轮流程，第 1/2/4/5 轮仍用
  15 秒 RTC alarm，第 3 轮改为 60 秒安全 alarm；第三次黑屏后由用户按住
  电源键 2～3 秒。脚本记录第 3 轮 `wake_delta`、RTC IRQ delta、key IRQ
  delta，以及 IRQ 214/241/254/256 的 wake 状态。镜像 SHA-256 为
  `dda6c20ac325f6301eb26e0ebafcf4944e2d86949b279e8b5c71699dc43dcccb`，
  recovery 写后全分区哈希为
  `26cfcf5c49373467f11b44ad87d503d9959982f8d831cae0b7cb9005cb3c9875`。
  该轮只验证电源键能否从 s2idle 唤醒，不再强制重启 Weston。
- V183 实机结果：cycle 3 `wake_delta=7`、`rtc_irq_delta=0`、
  `key_irq_delta=1`，说明第 3 次黑屏由电源键唤醒，60 秒 RTC 只是兜底；
  用户在第 4/5 轮继续按电源键，`wake_delta=4/3`、`rtc_irq_delta=0`、
  `key_irq_delta=2/2`，同样由电源键唤醒。cycle 2 未按键，
  `wake_delta=14`、`rtc_irq_delta=1`，由 RTC 正常唤醒。
  `irq_wake_pre_cycle3[254/256]=disabled`，但
  `irq_wake_pre_cycle3[241]=enabled`；电源键是通过已使能唤醒的 PMIC
  父中断 241 唤醒 SoC，子中断 254/256 在 resume 后再处理。因此不能只用
  子 IRQ 的 wake 状态判断电源键是否可唤醒。`test_complete=yes`，最后
  仍是计划内 controlled panic；`post_resume_as_active_stuck=0`、
  `post_resume_gpu_soft_reset_timeout=0`。证据见
  `D:\820Linux\dumps\display-pwrkey-v183-20261203\20261203-122905\`。
- V184：保持 watchdog keeper 和原 Weston/客户端，做 10 轮 suspend/resume；
  第 1/2/4/5/6/8/9/10 轮用 15 秒 RTC alarm，第 3/7 轮用 60 秒 RTC
  安全 alarm 并由用户按电源键 2～3 秒唤醒。脚本逐轮记录 `wake_delta`、
  RTC IRQ delta、key IRQ delta；第 10 轮后仍保持 20 秒，再记录
  `AS_ACTIVE`/GPU reset 计数并执行计划内 controlled panic。镜像 SHA-256 为
  `ed7dbdd91e225b2e082d079cf1dd053b185ae82f12a98ac25259d6be270e9837`，
  recovery 写后全分区哈希为
  `e23931393d985193550a43a818fe86433489c3741cdd4b87fd00e0b7b0550027`。
- V184 实机结果：10 轮全部返回，cycle 7 `wake_delta=9`、
  `rtc_irq_delta=0`、`key_irq_delta=2`，确认第 7 轮由电源键唤醒；
  cycle 8/9/10 均为 `wake_delta=15`、`rtc_irq_delta=1`、
  `key_irq_delta=0`，由 RTC 正常唤醒。用户在第 3 轮也按电源键并
  立即亮屏；第 3 轮日志已被环形 console 缓冲区覆盖，但同一路径在第 7
  轮有直接寄存器/IRQ 证据。`post_resume_as_active_stuck=0`、
  `post_resume_gpu_soft_reset_timeout=0`、`test_complete=yes`，最后为
  计划内 controlled panic。证据见
  `D:\820Linux\dumps\display-pwrkey-v184-20261203\20261203-132356\`。
- V185：新增内核补丁
  `0088-watchdog-mtk-stop-hw-running-on-suspend-v6.18.patch`，让
  `mtk_wdt_suspend` 在 `watchdog_active` 或 `watchdog_hw_running` 为真时
  都停止 watchdog；若只是 bootloader 留下、没有用户态 owner，则同时
  清 `WDOG_HW_RUNNING`，resume 不自动重启。Build Mainline run
  `47042751613` 成功，`mtk_wdt.o` 实际编译，日志无 compiler
  warning/error。Image.gz SHA-256 为
  `f1d107c9f7b5e653d415e67b9bd4cf5464d38560d56f60f1958e9da860783f5f`，
  initramfs SHA-256 为
  `22fbee285819043e3bc2ac56dd373f6558c943933002f808b84887d575d017be`，
  镜像 SHA-256 为
  `f0768d001426cb097e0b82cd10459264770a65ee3ae656ea652ed6f858a70167`，
  recovery 写后全分区哈希为
  `271515ec2b68818506f0a41619a17feba51942aad5b3f1ee99132144f4a33073`。
  本轮 initramfs **不打开** `/dev/watchdog`，只保留
  `ap_watchdog_keeper=disabled_for_kernel_wdt_test`，用于证明内核 patch
  本身能阻止第二次黑屏后的 AP watchdog 复位。
- V185 实机结果：5 轮全部返回，`cycle_5_suspend_return_rc=0`，
  `test_complete=yes`；即使 initramfs 没有 `/dev/watchdog` keeper，
  也没有再出现第二次黑屏后的 AP watchdog 复位。日志中 83.1s 的
  `sysrq: Trigger a crash` / `Kernel panic - not syncing: sysrq
  triggered crash` 是计划内 controlled panic。由于 `panic=0`，且内核
  patch 已停掉 bootloader watchdog，panic 后屏幕停在最后一帧、不会
  自动重启；用户长按电源键重启是预期操作，不是脚本卡死。
  `bootreason=reboot_longkey` 也确认是手动长按复位。证据见
  `D:\820Linux\dumps\display-pwrkey-v185-20261203\20261203-144625\`。
- V186：新增静态 AArch64 工具 `tools/powerkey-blank.c`，监听
  `mtk-pmic-keys` 的 `KEY_POWER`，通过 sysfs 背光
  `/sys/class/backlight/*/brightness` 在 0 和保存值之间切换，实现最小
  “亮屏按键关屏/再按恢复”。这是可见关屏的最小策略，不是完整 DPMS；
  在 Weston 持有 DRM master 时由独立进程直接 `drmModeSetCrtc` 会和
  compositor 争用 master，完整 DPMS 留给后续 Weston/电源管理集成。
  Build Mainline run `47053455936` 成功，helper SHA-256 为
  `c5c99cff6534ec712db85d049eec47438e47860168b8d15ea0a5a24e04cd624f`，
  Kernel `7a7dd2c84afa578cc737aa6e63f3765a1b4e128ceb3c8e4b0dee210a8f4856fe`，
  initramfs `04d7c1251445c86ee2fc1892cd78fdd2a8ff0168cd094c75580d5bcffc91bbff`，
  镜像 `1e510fbb4bf5a9fc470810f5ed977a6b218b7af6a53a2a9efe0e85226a92d513`，
  recovery 写后全分区哈希
  `64de81aba206ec34372edbb852321095879378df8110867c621c6848bd5705e7`。
  测试脚本在 suspend 前停止 helper、resume 后重启并丢弃唤醒键事件，
  避免刚唤醒就再次关屏；5 轮结束后用 `sysrq b` 自动重启，不再依赖
  `panic=0` 后的手动长按。
- V187：只把 V186 的 helper 启动和 8+8 秒 blank 测试窗口从
  `pre_suspend_hold` 之后提前到 Weston/客户端刚起来时，复用 V186
  kernel、DTB 和 helper。镜像 SHA-256 为
  `9f309b26f77007bfb72472e5539484f6c12e2141e26787edb54749e33af722d0`，
  recovery 写后全分区哈希为
  `6c379e52f49aa5c760e58fcf3dbd4981dfa5d09a9c31de7aea67fadd161d0356`。
  V186 已证明 helper 在 suspend/resume 后能正常 blank/restore；V187
  待确认的是第一次动画期间是否已经启动成功，若日志出现
  `powerkey_blank=no_backlight/no_input`，需要给 helper 增加等待/重试。
- V187 实机结果：第一次动画期间 helper 已生效；用户按了约 8～10 次
  电源键，对应约 4～5 次手动息屏/亮屏，均正常。日志中 helper 每次
  resume 后均为 `powerkey_blank=ready input=/dev/input/event0
  backlight=/sys/class/backlight/14010000.dsi.0/brightness`，没有
  `no_input` 或 `no_backlight`。早期 blank/restore 行被环形 console
  缓冲区覆盖，但实机操作和后续 helper ready/stop 记录一致。证据见
  `D:\820Linux\dumps\display-pwrkey-v187-20261203\20261203-182823\`。
- V188：复用 V187 kernel/DTB/helper，只改 initramfs 做 20 轮 RTC
  suspend/resume；每轮 suspend 前停止 helper、resume 后重启。前后增加
  `dma_buf`、`MemFree/MemAvailable/Slab`、Panfrost job IRQ 快照，用来
  看 buffer/内存泄漏。20 轮后保持 20 秒，再 `sysrq b` 自动重启。
  镜像 SHA-256 为
  `1793ea21fbbf393a356c9dc9fa542225875f861793eb5b6f8e9c3c170972dc04`，
  recovery 写后全分区哈希为
  `e3b677408b5fc3b6f306e0c0bfc88d7e73029aabbdc46b93c7bb60b03068c925`。
- V188 实机结果：20/20 轮全部返回，`cycle_20_suspend_return_rc=0`；
  `post_resume_as_active_stuck=0`、`test_complete=yes`、`rebooting=sysrq_b`
  自动重启。结束后 `dma_buf_post_cycles=Total 1 devices attached`，
  `MemFree=5499960 kB`、`Slab=20584 kB`，Panfrost job IRQ 继续增长；
  早期 `dma_buf_pre_cycles`/`meminfo_pre_cycles` 被环形 console 覆盖，
  因此只能确认结束值和 20 轮稳定，不能做严格前后差值。证据见
  `D:\820Linux\dumps\display-pwrkey-v188-20261203\20261203-184713\`。
- V189：只读 panel bias 探针，复用 V188 kernel/DTB，initramfs 只挂载
  proc/sys/dev/debugfs，枚举 I2C adapter，调用 `i2cbias` 读取
  0x3e/0x3f/0x39，并记录 VIBR/GPIO29/GPIO42/panel DT 状态，最后
  `sysrq b` 自动重启。镜像 SHA-256 为
  `45bea1ff8a0601a26057018114e9f9d08dbb47829e89cb080e520ffa2c1a1df8`，
  recovery 写后全分区哈希为
  `5f3d4f29a864d932bff63e106ea7610b6324a83c0a80a4305e135b1b8d2640f6`。
  本轮不写任何 bias 寄存器，只确认 I2C6/0x3e 是否可访问。
- V189 实机结果：系统只注册 `i2c-0/1/2`，没有 `/dev/i2c-6`；
  `i2c-2` 的 device 为 `11f01000.i2c`，即硬件 I2C6。对
  `0x3e/0x3f/0x39` 的读取全部返回 `-6`，日志为
  `transfer ACK error, irq_stat=0x3`。`vibr` 为 3.0V enabled，
  GPIO29/42 为高，panel DCS `0x0a=0x9d`、`0x04=06 00 00` 读取正常。
  因此只能确认“当前这些地址没有 ACK”，不能据此断言 bias 芯片不存在或
  一定缺 ENP；也不能用 DCS 读成功证明 bias 供电完整。证据见
  `D:\820Linux\dumps\display-bias-v189-20261203\20261203-190107\`。
- V190：改为纯只读 GPIO/mux/pinctrl 审计，不导出/不切换任何 GPIO。
  记录 GPIO28/29/42 的 debugfs 状态、pinctrl 的 pinmux/pinconf/
  gpio-ranges、I2C6 的只读 probe、VIBR 和 panel DTS；随后 `sysrq b`。
  镜像 SHA-256 为
  `eb8366b198ff833b5312efb16bfb5b5098b2364bf9d2538d0ef30fba011116c6`，
  recovery 写后全分区哈希为
  `baee4348ea66bb2fc71c019d59d147d285a2ba6dc44c2ed71696dcf366a68da4`。
  在 GPIO 映射和极性确认前，不做 ENP/ENN 强制切换。
- V190 实机结果：GPIO28 为 `(MUX UNCLAIMED) (GPIO UNCLAIMED)`，
  pinconf 显示 `pin output (1 level)`；GPIO29/42 分别由
  `pinctrl_paris:541/554` 占用并输出高；VIBR 3.0V enabled；panel
  DCS `0x0a=0x9d`、`0x04=06 00 00` 正常。V190 的 `i2c6_bus` 因
  `readlink` 只返回 `../../../i2c-2` 而显示 absent；V189 已确认
  `i2c-2` 对应 `11f01000.i2c`，0x3e/3f/39 仍 NACK。当前只能把
  GPIO28 作为“很可能是 LK 留下的 bias ENP”线索，不能仅凭编号认定；
  证据见
  `D:\820Linux\dumps\display-bias-v190-20261203\20261203-192523\`。
- V191：厂商 s6e8fc01 电源生命周期静态审计完成。atom 的
  `xiaomi-mt6873-common.dtsi` 只定义 GPIO29 `pm-enable` 和 GPIO42
  `reset`；`atom_user_defconfig` 未启用 RT5081/MT6370 DSV；厂商
  s6e8fc01 驱动使用 VIBR 3.0V + GPIO29 + GPIO42，不使用 GPIO28 或
  `bias-gpios`。LK 的 `lcd_bias_enp0_gpio`/`enn0_gpio` 是通用 FDT
  属性名，atom 内嵌 LK DTB 和厂商 atom DTS 都没有这些属性，因此
  GPIO28 不能作为已确认 ENP。新增
  `0089-drm-panel-s6e8fc01-full-power-cycle-v6.18.patch`，恢复厂商完整
  初始化表，并让 `unprepare` 真正关闭 VIBR、GPIO29 和 reset；保留
  V159 的 DSI PHY 修复不动。审计记录见
  `mainline/V191-PANEL-POWER-AUDIT.md`。
- V192：0089 已由 Build Mainline run `47106585664` 编译成功，
  build log 无 compiler warning/error。kernel SHA-256
  `fe7509512281a135cc6ac01c3d137d902a4571f8118734a6c60b7c3352f65c8b`，
  DTB `54c190274736d2f6d5b075ab479a1010260d674e7e53c043cfb00f08568cfff4`，
  recovery 镜像 `7d9067f2bcb6ab403b9dc33cb019df824c371d8f1e882352487eeda88e3d18cb`。
  recovery-only 写入和回读通过，分区写入后哈希
  `fd0a8b325ab747e1bff0f40fc8f7548f5c639d197d4ed08dd35a6fc63fddf1ee`；
  `boot`/`misc`/`dtbo` 未修改，设备未重启。测试 initramfs 会先做
  3 次 DRM DPMS off/on，再做 3 轮 s2idle + RTC 唤醒。需要用户手动
  “音量上 + 电源”进入 recovery；禁止 `adb reboot recovery`。
- V192 实机结果：测试完整跑完，`test_complete=yes`、`rebooting=sysrq_b`、
  `sysrq: Resetting`；自动回 Android 是受控重启。三轮 s2idle 均
  `return_rc=0`，每轮都出现 `unprepare ... power_retained=0` 和
  `prepare ... prepared=1`，初始化后 DCS `0x0a=0x9d`、`0x04=06 00 00`
  及 post-enable 读全部成功。DPMS off/on 阶段没有捕获到对应的
  `unprepare`/`prepare`，不能算已验证的面板电源切断；真实断电证据
  来自三轮 s2idle。用户已目视确认每轮 resume 后动画恢复。证据见
  `D:\820Linux\dumps\display-panel-power-v192-20261203\20261203-210342\`。
- V194：完成无 LK panel 初始化只读审计。LK 的
  `mt_disp_drv.c` 无条件调用 `primary_display_init()`，后者调用
  `disp_lcm_init()`，再执行 panel 的 `init_power`/`init`；没有找到
  bootarg、环境变量或设备树跳过开关。v6.18.59 arm64 `defconfig`
  包含 `CONFIG_KEXEC=y`/`CONFIG_KEXEC_FILE=y`，但当前 initramfs
  没有 `kexec` 工具。随后从 V192 `Image.gz` 的 embedded config
  确认 `CONFIG_KEXEC=y`、`CONFIG_KEXEC_FILE=y`、
  `CONFIG_KEXEC_CORE=y`，且 `CONFIG_KEXEC_SIG` 未启用；内核侧
  能力已确认。已决定暂缓静态 kexec 用户态、load-only 和
  “第一个内核 unprepare panel + kexec 第二内核”的受控实验；该实验
  仍不等于无 LK 冷启动，且当前 LK/V192 已满足日常使用。恢复条件见
  “暂缓/待实现”。审计记录见
  `mainline/V194-NO-LK-PANEL-AUDIT.md`。
- V195：完成 MT6360 充电/USB Type-C/PD/电池只读静态审计。主线已有
  MT6360 MFD、`mt6360-chg`、`mt6360-tcpc` 和 OTG VBUS regulator；
  V192 日志证明 `mt6360` 位于 Linux `i2c-0`/0x34，三个子驱动已 probe。
  主线没有 MT6359 电量计/电池 power_supply；`mt6359-auxadc` 仍是模块，
  `mt6360-adc` 未启用；充电器不设置 ICHG/CV/IEOC/MIVR/AICR，VINOVP
  默认 6.5 V（原厂 14.5 V）。已构建并刷入只读 V195 recovery 镜像
  （镜像 SHA-256 `945389fa...`，recovery 分区写入后
  `03b4d064...`）。实机完成两次插拔：`mt6360-chg` 的
  `online`/`status`/`charge_type` 随插拔正确变化，
  `tcpm-source-psy` 报告 5 V/3 A，`port0` 为 device/sink；
  但没有观察到 `pd_revision`，`usb_type` 始终 Unknown，AICR/ICHG
  仍是 500 mA、CV 4.35 V、IEOC 250 mA。没有 battery power_supply。
  审计记录见 `mainline/V195-CHARGER-PD-BATTERY-AUDIT.md`，实机结果见
  `mainline/V195-CHARGER-PD-BATTERY-RESULT.md`。
- V196：已构建并刷入受控充电策略测试镜像。复用 V192 内核/DTB，
  只通过 `/sys/class/power_supply/mt6360-chg` 写入 AICR 1.5 A、
  ICHG 2 A、CV 4.45 V、IEOC 200 mA、MIVR 4.4 V，逐项回读并观察
  插入后的 `status`/`charge_type`/`tcpm-source-psy`。实机发现
  power_supply class 名称实际是 `mt6360-chg.3.auto`，脚本写成
  `mt6360-chg`，五项写入全部 `rc=1`，未完成策略验证。已修正为
  V196B（`mt6360-chg*` 自动匹配，拔出提示重复 10 次）。V196B
  镜像 SHA-256 `0a54d3c0...`，recovery 分区写入后
  `5293914d...`；等待手动进入 recovery 并插入 5 V/2 A 以上充电器。
  记录见 `mainline/V196-CHARGER-POLICY.md` 和
  `mainline/V196-CHARGER-POLICY-RESULT.md`。
- V196B 实机结果：`mt6360-chg.3.auto` 路径正确；ICHG 2 A、
  CV 4.45 V、IEOC 200 mA 写入后保持；AICR 写入 1.5 A 后约 40 ms
  回落到 200 mA，并在 90 秒内保持。高功率充电器确认 PD 5 V/3 A
  （`tcpm-source-psy` 为 `[PD]`）。`usb_type` 仍 Unknown，没有
  battery power_supply。为区分 MIVR 环路和 AICC，已构建并刷入
  V197：MIVR 4.0/4.5 V × AICR 1.0/1.5 A 四组，写入后立即/1 s/3 s
  回读，最后保持 30 秒。V197 镜像 SHA-256 `19f041ff...`，
  recovery 分区写入后 `9010a9e3...`。记录见
  `mainline/V196B-CHARGER-POLICY-RESULT.md`。
- V197 实机结果：AICR 1.0 A/1.5 A 在四组 MIVR 4.0/4.5 V 测试中
  都能保持；最后一组 AICR 1.5 A 连续保持 30 秒，同时 ICHG 2 A、
  CV 4.45 V、IEOC 200 mA 保持，`status=Charging`、
  `charge_type=Fast`、`tcpm-source-psy` 5 V/3 A `[PD]`。
  V196B 的 200 mA 回落是写入顺序问题：先写 AICR 再写 MIVR 会被
  重新评估覆盖；先写 ICHG/CV/IEOC、再写 MIVR、最后写 AICR 即可
  保持。`input_voltage_limit` 写 4.0 V 回读仍为 4.5 V，MIVR 实际
  没有改变，但不再影响 AICR。记录见
  `mainline/V197-MIVR-AICR-RESULT.md`。已新增用户态
  `atom-mainline-linux/tools/charger-policy.sh`，按
  ICHG/CV/IEOC → AICR 的顺序写入，并在插入后重应用；仅做语法
  检查，尚未在完整系统中运行。
- V198：电池 IIO 已实施。PMIC 下增加 `adc` 节点，启用
  `CONFIG_MEDIATEK_MT6359_AUXADC=y` 和
  `CONFIG_GENERIC_ADC_BATTERY=y`，增加 `simple-battery` 和
  `adc-battery`，消费 `VBAT`/`IBAT`/`BAT_TEMP`。Build Mainline
  run `47145269930` 成功；DT Check run `47147003395` 成功，已把
  `mediatek,mt6359-auxadc.yaml`、`adc-battery.yaml`、`battery.yaml`
  加入 schema 列表。`Image.gz` SHA-256 `61488320...`，DTB
  `c5b9fcfb...`；V198 recovery 镜像 `08366f89...`，写入后
  recovery 分区 `e369b7f3...`。实机电池 IIO 测试尚未执行。
- V198 实机结果：`mainline_battery` 出现，Discharging/Charging
  随插拔变化，`temp` 约 39–40 °C 合理；但 MT6359 AUXADC 的
  VBAT/IBAT 是 impedance 原始寄存器值，`adc-battery` 读出的
  voltage_now 达 1.5e9 µV、current_now 出现 ±1000 A 级错误。
  原因是 `mt6359_read_imp()` 返回原始 IMP3/FGADC 值，scale
  6300 再乘 1000 不适合 `adc-battery`。已改为 V199：使用
  MT6360 ADC 的 VBAT（通道 4）/IBAT（通道 6），MT6359
  BAT_TEMP 继续做温度；启用 `CONFIG_MEDIATEK_MT6360_ADC=y`，
  增加 `mt6360_adc` 节点和 `mediatek,mt6360-adc.yaml` schema。
  记录见 `mainline/V198-BATTERY-IIO-RESULT.md`。
- V199：MT6360 ADC 电池验证镜像已构建并刷入。Build Mainline
  run `47247138766` 成功；DT Check run `47243897756` 成功。
  `Image.gz` SHA-256 `43ff16d0...`，DTB `59fc8a25...`；V199
  recovery 镜像 `2c0dfeef...`，写入后 recovery 分区
  `a36cb528...`。测试脚本会记录 `mainline_battery` 的
  voltage/current/temp/status，以及 MT6360/MT6359 ADC 的
  raw/scale 和驱动绑定。记录见 `mainline/V199-BATTERY-ADC.md`。
- V199 实机结果：`mt6360-adc.2.auto`、`mt6359-auxadc`、
  `generic-adc-battery` 均绑定；`mainline_battery` 状态/温度正常，
  但电压/电流仍大 1000 倍。Android 厂商 MT6360 ADC 的
  `in_voltage4_input=4417500`（µV）、`in_current6_input=285000`
  （µA），确认 processed 值已经是 µV/µA。V200 增加
  `0090-power-supply-adc-battery-add-micro-unit-property-v6.18.patch`
  和 `iio-values-are-micro` 属性，设置后 `adc-battery` 不再乘 1000。
  Build Mainline run `47266651484` 成功；V200 recovery 镜像
  `2cf94dec...`，写入后 recovery 分区 `58917e31...`。实机测试
  待执行，DT Check `47266699728` 状态见 CI。
- V200 实机通过：`mainline_battery` 单位修正生效。
  `bat_boot` 4.295 V/2.5 mA，`bat_t0` 4.24375 V/1.1625 A，
  `bat_t5` 4.44375 V/0.3175 A，`bat_final` 4.44375 V/0.2875 A，
  温度 37.3 °C；`status=Charging`；`mt6360-chg` AICR 1.5 A、
  ICHG 2 A、CV 4.45 V、IEOC 200 mA；`tcpm-source-psy` 5 V/3 A
  `[PD]`。这符合 90% 电量下的 CV 收敛。电池 IIO 已完成。
  证据见 `dumps/battery-units-v200-20261204/20261204-125245/`，
  记录见 `mainline/V200-BATTERY-UNITS.md`。DT Check
  `47266699728` 仍在 CI 队列/运行中。

### 存储、USB 与输入

- UFS 已完成三个 LUN、60 个 GPT 分区、4 KiB 重复只读、分区签名、
  ext4/loop/APEX 只读；没有写入、持久化文件系统或 suspend/resume 证据。
- USB host/xHCI 已创建 USB2/USB3 root hub；USB device 已用 CDC ACM
  完成 Windows COM9/COM10 双向 PING/ACK，且全程不拔线可枚举。尚无 USB3
  gadget、host/device 切换、热插拔或 suspend/resume。
- 触摸链路已确认 I2C0（`11f00000` = `i2c-1`）、VTP 3.3 V、VIO18
  1.8 V、GPIO20 reset、GPIO21 IRQ；V203 在 0x38 读到 FT3518
  CHIP_ID 0x54/0x52、FW 0x0a、VENDOR 0x48，6/6 读取成功。V204
  最小驱动已实机注册 `FocalTech FT3518 Touchscreen`（input1/event1，
  1080x2400），25 秒 evdev 捕获到完整 MT-B 单点事件。V207 确认
  Weston/libinput 识别并关联 DSI-1；V208/V209 的 simple-touch
  红/白点、双指和滑动均正常。V210/V211 在 suspend/resume 后
  仍收到 531/568 条 evdev 事件；V222 后实测持续滑动时 FT3518 中断约
  11.5 次/秒、evdev SYN 约 5 次/秒，明显低于常见 60-120 Hz 上报率；
  已排除串口控制台打印（loglevel=1 后仍相同），瓶颈在触控控制器
  上报或驱动处理而非 evdev 拥塞；本内核无 tracefs/i2c-tools，原厂 DTS
  触摸节点也没有上报率配置，主线驱动未加载原厂触摸固件/配置，原厂 Android 同屏实测 90 秒 11551 次 SYN（约 128 Hz），证明硬件可达高上报率，
  主线侧是瓶颈（可能是 I2C 传输耗时或 IRQF_ONESHOT 屏蔽期间边沿被合并，
  V223 计时诊断显示 IRQ 处理本身只需约 0.6-0.7 ms，但上报呈突发状
  （成串 8 次约 5 ms、串间约 350 ms），平均值仍约 11 Hz；因此瓶颈是
  芯片上报配置而非驱动耗时，V224 对比确认主线与原厂的 0x81/0x85/0x86/0x88 完全相同
  （0x25/0x80/0x01/0x12），芯片配置不是差异来源；计时显示中断成串、多数字段
  points=0，怀疑 INT 未被读操作正确清除导致空转，后台反汇编分析确认原厂中断只读不写、读 0x00 起 63 字节即覆盖 0x3E 清中断，
  与主线等价；唯一显著差异是原厂先读 0xE1（FOD）。V225 加入 0xE1 读取后
  行为不变（平均约 14 次/秒，fod=ff 为主），D1 已排除；PM QoS（V226，cpu_latency_qos）也无改善。V228 把触摸 INT 改为 `IRQ_TYPE_LEVEL_LOW` 并让驱动从 DTS 取触发类型后，`/proc/interrupts` 显示 Level，20 秒 14418 次中断（约 720 次/秒）且连续出现 `points=1`；用户确认单指/双指跟手、单点无延迟。根因是 edge 触发在 IRQF_ONESHOT mask 期间的边沿不可重放而丢失。V230 增加相同帧去重后，约 65% 的中断（dup=7188 vs n=3897）被丢弃不再上报；硬件中断总数仍由芯片的重复 INT 行为决定。剩余候选为 I2C 重试、
  固件异常态恢复和 EINT 触发/去抖配置；原厂 fw 版本 0x0a、report_rate 寄存器 0x88=0x12；两次 s2idle 窗仅约 1.18 秒，
  分别由 RTC alarm 提前触发和 PMIC IRQ 241 唤醒，属于独立的
  suspend 问题。触摸线已收尾；物理按键已完成 V213 静态审计和
  V214 DTS/配置；V214 已构建并实机验证，电源键、
  音量上、音量下均有 evdev 事件。
- Arch rootfs 的 `/usr/bin`、`/usr/share` 实际存放在 `cache` 分区
  （`/dev/block/sdc47`），`cust` 只保留库和配置。V215 只读挂载两者并把
  cache 目录 bind 到 overlay 的 `/usr/bin`、`/usr/share` 后，`/bin/sh`、
  `mount`、`systemctl` 均可用，systemd 已执行 multi-user 事务
  （`atom-systemd-ready.service` 的 marker 已运行）。`systemctl is-active`
  从 systemd PID namespace 外查询会被私有 socket 以 unprivileged client
  拒绝，这是测试脚本检查方式的问题，不代表 systemd 未启动。完整发行版
  V216 已用 `switch_root` 让 systemd 257 作为 PID 1 运行：sysinit、timers、usb-gadget target 均到达，`atom-boot-done.service` 在 multi-user 后 60 秒自动重启成功。当前仍是 cust 只读 + tmpfs overlay，`fstab` 和厂商单元暂时屏蔽；持久化根文件系统、交互登录和真实应用仍未验证。V219 已通过 USB ACM 取得 `[root@atom ~]#`：PID 1 为 systemd、`multi-user.target` active、0 个 failed unit、UDC 状态 `configured`，并从串口执行了 `id`（uid=0）。V220 已把 overlay upper 放到 `cache`（`upperdir=/cache/overlay-upper`），并限制 journald 为 volatile/16M；一次重启后 `/root` 标记文件仍在，持久化已验证。V221 在完整发行版中启动 Weston（DRM/DSI-1 1080x2400），`weston-simple-touch` 红点跟手、`weston-terminal` 双击全屏/还原均正常。V222 把 Weston 固化为 `atom-weston.service` 并默认启用，去掉测试用自动重启定时器；开机即显示 Weston 桌面，触摸红点可用但跟手性一般（与既有结论一致，非回归）。rootfs 问题不能反过来当作内核故障。

## IOMMU/DMA 完整性（阶段性验证）

V129 已经证明“有一条 GPU -> 显示 -> panel 的 DMA-BUF 路径能工作”，但还
没有证明所有子系统的 DMA 映射、IOVA、TLB、buffer 生命周期和错误恢复都
符合硬件拓扑。下一阶段不再继续堆显示功能，先把 DMA 正确性做扎实。

V130 已实机通过：诊断内核启用 `CONFIG_DMA_API_DEBUG=y` 和
`CONFIG_IOMMU_DEBUGFS=y`，initramfs 完成 2 轮 dmabuf 客户端和
客户端前后 UFS 多块只读。8 个客户端全部存活、902 MHz/718750 uV、
job IRQ 20506；UFS 32 次 4 KiB 读取全部一致；dma-buf 结束时
0 objects/0 bytes；没有 `DMA-API:` 错误、GPU/IOMMU fault 或 reset。
`/sys/kernel/debug/iommu` 顶层存在，但 mtk-iommu 没有创建驱动级
debugfs 条目。

V131 复用 V130 的 Image.gz/DTB，只替换 initramfs：单轮 4 个 dmabuf
客户端、job IRQ 8449、902 MHz/718750 uV，结束恢复 358 MHz/562500 uV；
UFS 32 次 4 KiB 读取仍全部一致。DMA-API 实际计数为
`error_count=0`、`all_errors=0`、`disabled=N`；`num_errors=1` 是
“最多显示 1 条错误”的阈值，不是错误数。`nr_total_entries=65536`，
`min_free_entries=65277`，结束时 `num_free_entries=65519`（17 个
常驻映射）。`/sys/kernel/debug/iommu` 只有 `.`/`..`，mtk-iommu
没有驱动级 debugfs 条目。

V132 复用 V130 的 Image.gz/DTB，只替换 initramfs：最小 CDC ACM
gadget（VID 1d6b/PID 0104）。Windows 侧 COM10 三组
`ATOM-V132-PING/ACK` 全部通过；设备侧 `gadget_bind=ok`，
UDC 到 `configured / high-speed`，`cdc_ack_count=3`。DMA-API
`error_count=0`、`all_errors=0`、`disabled=N`；dma-buf 仍
0 objects/0 bytes；无 USB/GPU/IOMMU fault。

V133 使用从 V130 DTB 派生的 host-mode DTB：xHCI okay、MTU3 disabled、
`usb-otg-vbus` 通过 phandle 接到 xHCI `vbus-supply`，Type-C
`try-power-role` 改为 source。initramfs 等待 removable U 盘，读取
首 4 KiB 做只读 DMA/哈希，并采集 DMA-API 计数。已刷入 recovery，
等待用户接 OTG+U 盘后启动。

V133 实机失败：`xhci-mtk 11200000.usb: probe with driver xhci-mtk
failed with error -2`，没有 root hub，U 盘未枚举。根因是给 xHCI
直接加 `vbus-supply = <&usb-otg-vbus>` 后 regulator 解析失败。

V134 修正：移除 xHCI 的 `vbus-supply`/`usb-otg-vbus` phandle，
改为 `vusb33-supply = <&mt6359_vusb>`，保留 Type-C
`try-power-role = "source"`，由 TCPM/charger 控制 OTG VBUS；
init 增加 `usb-otg-vbus`/`vusb` regulator 和 Type-C role 日志。
已刷入 recovery，等待接 OTG+U 盘启动。

V134 实机仍失败：xHCI probe 仍为 -2，但 Type-C 已显示
`data_role=host`、`power_role=source`，`vusb` enabled、
`usb-otg-vbus` disabled，U 盘未枚举。

V135 把 xHCI 节点改成 V13 host 节点的形式：compatible
`mediatek,mt6873-xhci` + `mediatek,mtk-xhci`；使用普通
`interrupts = <0 0x61 4>`；删除 `interrupts-extended`、
`wakeup-source`、`mediatek,syscon-wakeup`、`vbus-supply`、
`vusb33-supply`；保留 xHCI okay、MTU3 disabled、Type-C source。
已刷入 recovery，等待再次接 OTG+U 盘启动。

V135 实机失败，但找到了确切原因：
`clk: couldn't get parent clock 0 for /soc/usb@11200000`，
随后 xHCI probe -2。原因是 xHCI 节点仍保留 MT8192 的
`assigned-clocks`/`assigned-clock-parents`，在当前 MT6873 provider
上不可解析。Type-C 仍为 host/source，`usb-otg-vbus` disabled，
U 盘灯不亮。

V136 在 V135 基础上删除 xHCI 的 `assigned-clocks` 和
`assigned-clock-parents`，保留 V13 风格 compatible/interrupts 和
MTU3 disabled、Type-C source。已刷入 recovery，等待再次接
OTG+U 盘启动。

V136 未单独上机，直接合并成 V137：在 V136 基础上把
`usb-otg-vbus` 加 phandle 并接到 xHCI 的 `vbus-supply`，让 xHCI
probe 时主动 enable OTG VBUS。保留 Type-C source、V13 风格
compatible/interrupts、删除 assigned-clocks。已刷入 recovery，
等待接 OTG+U 盘启动。

V137 实机过了 assigned-clock/regulator，但停在：
`xhci-mtk 11200000.usb: error -ENXIO: IRQ index 0 not found`。
原因是当前正式 DTB 的 GIC `#interrupt-cells = 4`，而 V135–V137
沿用了 V13 的 3-cell `interrupts`。

V138 把 xHCI `interrupts` 改成 4-cell `<0 0x61 4 0>`，保留
V137 的 `vbus-supply`、删除 assigned-clocks、MTU3 disabled 和
Type-C source。V138 实机通过：xHCI 注册 bus1/2 和 IRQ 313，
`usb-otg-vbus` enabled 5050000 uV/num_users=1；SanDisk Extreme Pro
以 high-speed 枚举为 `/dev/sdd`，`removable=1`，首 4 KiB 只读
SHA-256 `8dc1b4a7...`，MBR 头 `33 c0 8e...`。DMA-API
`error_count=0`，dma-buf 0 objects，无 USB/GPU/IOMMU fault。
用户观察到 U 盘灯亮。

V139 盘点完成：`power_state=freeze mem disk`、
`mem_sleep=s2idle [deep]`、`wakeup_count=7`。wakeup source 只有
MTU3 USB、MT6360 charger/TCPC 和 TCPM source PSY，
没有 RTC 或 power key；`/sys/class/rtc` 为空。
IOMMU group 0 = OVL0/OVL0-2L/RDMA；genpd 中 DISP on，
M4U/LARB/OVL0 active，RDMA/OVL1 suspended。
`/dev/mem` 存在但 M4U/LARB 只读字节为空，受 strict devmem/权限限制。

V140 给 MT6359 PMIC 加了 RTC 子节点（`mediatek,mt6358-rtc`），
并在 atom config 打开 `CONFIG_RTC_DRV_MT6397=y`。
Build Mainline `46634671789` 和 DT Check `46634679053` 均成功。
实机 RTC 注册为 `mt6397-rtc mt6359-rtc`，`/sys/class/rtc/rtc0`
存在，wakeup=enabled；20 秒 wakealarm 设置、回读、清除全部成功。
RTC 日期读到 2086-11-30（计时值不对，但不影响相对唤醒测试）。

V141 是第一次受控 suspend：设置当前 RTC +15 秒 wakealarm，执行
`echo freeze > /sys/power/state`，等待 RTC 唤醒，随后采集
`PM:`/suspend/resume 日志并受控 panic。实机结果：`PM: suspend entry
(s2idle)` 到 `PM: suspend exit` 约 0.5 秒，RTC epoch 前进约 14 秒，
`suspend_return_rc=0`，`wakeup_count` 7→12。也就是说 s2idle 和 RTC
唤醒本身成功。但日志出现两处 `BUG: scheduling while atomic`：
第一处来自 MT6873 MIPI TX PLL 在 `clk_ops.enable` 内调用
`usleep_range()`；第二处来自 `s6e8fc01_prepare()`，高度怀疑是第一处
破坏 preempt/IRQ 状态后的级联告警。V141 采集后设备已回 Android。

V142 修复 MIPI TX PLL：把带延时的上电/下电序列从
`.enable/.disable` 移到允许睡眠的 `.prepare/.unprepare`，硬件寄存器
序列不变；同时更新源码级 DT 检查器。Build Mainline `46645243036`
和 DT Check `46649053991` 均成功。V142 镜像已刷入 recovery，候选
前缀回读 `4f955e...` 与 image SHA-256 完全一致；等待用户手动启动
验证是否还有 `scheduling while atomic`、taint W 以及 DSI resume 状态。

### 已知拓扑

- MediaTek DRM：OVL0/OVL0-2L/RDMA 进入共享 IOMMU group 0；
  `1401d000.m4u` 绑定 `14003000.larb` 和 `14004000.larb`。
- GPU：Panfrost 使用自己的 GPU MMU（`panfrost-mmu` IRQ），不经过
  MediaTek M4U。
- UFS/USB：当前正式 DTS 没有给 UFS 或 USB 节点声明 `iommus` 消费者；
  这不等于它们没有 DMA，只表示当前 DT 未把它们接入 M4U 翻译。
- 现有证据：V129 dmabuf 路径无 IOMMU fault；V13 xHCI root hub；
  V36 CDC ACM 双向；V4/V5 UFS 只读；V68 有 M4U 寄存器快照。

### 验收矩阵

| 子系统 | 要验证的内容 | 当前状态 |
|---|---|---|
| Panfrost | GPU buffer mapping、job、MMU fault | V129 job 正常；MMU 压力和 fault 恢复未验证 |
| MediaTek DRM | framebuffer DMA、OVL/RDMA 实际读取 | V127/V129 已间接验证 pixel output；显式 DMA debug 未做 |
| GPU -> KMS | DMA-BUF 导入、共享映射、同步 | V129 已验证基本路径；多 buffer/fence 未验证 |
| UFS | 数据缓冲区 DMA、长时间读写一致性 | 4 KiB 只读已验证；V220 经 `cache` 的 ext4 写入与跨重启持久化已验证；DMA 层面的多块/长时间读写未验证 |
| USB Host | xHCI DMA、外设实际传输 | root hub 已验证；实际外设传输未验证 |
| USB Gadget | MTU3 DMA、buffer 生命周期 | CDC ACM 已验证；压力和错误恢复未验证 |

### 四阶段测试

1. 正常映射/解除映射：记录 IOVA、DMA 地址、buffer 生命周期和释放后的
   `/sys/kernel/debug/dma_buf/bufinfo`。
2. 多 buffer 并发：多格式/多 modifier、反复分配释放，检查泄漏、fence
   和隐式同步。
3. GPU + 显示同时运行：dmabuf 客户端持续渲染，同时做 KMS page flip；
   检查 Panfrost job、M4U、IOMMU fault 计数。
4. 错误恢复：先做可控超时/内存压力，不故意破坏生产 IOVA 映射；需要
   fault 注入时必须在隔离环境进行。

### V130 诊断建议

- 构建一个诊断内核，启用 `CONFIG_DMA_API_DEBUG=y` 和
  `CONFIG_DMA_API_DEBUG_SG=y`；如 v6.18 支持，同时启用
  `CONFIG_IOMMU_DEBUGFS=y`。这些选项只用于诊断，不作为最终生产配置。
- initramfs 采集 `/sys/kernel/debug/iommu`、`/sys/kernel/debug/dma-api`、
  `/sys/kernel/debug/dma_buf/bufinfo`、M4U/LARB 寄存器和 Panfrost MMU
  状态。
- 复用 V129 的 dmabuf 客户端做多 buffer/多格式压力；另做 UFS 多块只读
  一致性；USB 需要主机侧配合时单独安排。
- 先做只读和正常压力，不为了制造 fault 而破坏生产 IOVA 映射。
- 详细设计、配置依赖和四阶段入口：
  `D:\820Linux\mainline\IOMMU-DMA-PLAN-2026-12-01.md`

## 待完成队列

已完成并从队列移除：IOMMU/DMA 压力（V130/V131）、20 轮
suspend/resume（V188）、独立 panel 上电/重初始化（V192）、
USB host/device 基础链路（V132/V138）、电池 IIO（V200）、
触摸链路（V204-V212）和物理按键（V213/V214）。

1. **完整发行版（当前优先级）**
   - V228 已修复触摸跟手性（level 触发）；剩余网络、重复读帧优化
     和默认 shell 等收尾项，可按需继续。
   - rootfs 问题不能反过来当作内核故障。

2. **s2idle 提前唤醒诊断**
   - 触摸和按键已恢复，但 s2idle 窗仍约 1.18 秒，唤醒源为
     RTC alarm / PMIC 按键 IRQ 241。需要区分真实按键按下/释放、
     RTC 提前触发和 PMIC key/release pending。

3. **电池容量/百分比（可选）**
   - 当前 `adc-battery` 只报告电压/电流/温度/状态，不提供 capacity；
     需要 OCV 表、简单估算或专用 gauge 驱动。

4. **充电协议补齐（可选，非阻塞）**
   - BC1.2 `usb_type` 仍 Unknown；主线当前只请求 5 V/3 A。
   - 9 V/12 V PD 需要增加 sink PDO 并把 VINOVP 提到 14.5 V；
     用户已确认“能充就行”，暂不作为优先项。

- **GPU 稳定性（记录，待后续单独处理）**：V228 会话中 Panfrost 反复报
  `AS_ACTIVE bit stuck`、`gpu soft reset timed out, attempting hard reset`，
  Weston 卡死并占满 CPU。与 V188 时期同类现象一致，尚未定位根因；
  与触摸链路无关，不要在触摸收尾中混入修改。

5. **USB3 gadget / host 热插拔 / suspend-resume**
   - USB2 gadget、xHCI U 盘只读已通过；USB3、热插拔重复枚举和
     带线 suspend/resume 仍未验证。

6. **其他板级外设**
   - 摄像头、音频、多媒体、传感器、Wi-Fi/connsys 等按独立证据链推进。

## 仓库与额度策略

- 公开仓库是源码、补丁、DTS、检查工具和 CI 的主入口：
  `https://github.com/a776058959/atom-mainline-linux`
- 私有证据环境保存敏感日志、设备状态、原厂二进制样本和历史证据。
- 不把私有历史直接推送到公开仓库；不提交 ROM/rootfs、设备序列号、
  日志或原厂 DTB/DTBO 二进制。
- 不因为公开 Actions 免费就重复运行完整构建；每次只跑覆盖当前改动的
  最小构建和 DT 检查。

## 下一步

1. 读取 `AGENTS.md`、本文件和公开仓库 `AGENTS.md`。
2. 检查公开仓库、私有证据仓库和用户已有改动；禁止 reset/clean。
3. V191 已完成厂商 Panel 电源时序审计：atom 使用 VIBR 3.0V、
   GPIO29 `pm-enable`、GPIO42 `reset`，没有证据支持 GPIO28 ENP。
   不再按 GPIO28/bias GPIO 方向做强制切换。
4. V194 审计已确认 LK 当前没有跳过 panel 初始化的开关；V194A 已从
   `Image.gz` embedded config 确认内核 `KEXEC`/`KEXEC_FILE` 可用。
   kexec 第二内核、U-Boot/UEFI、修改 LK 和 DPMS 均暂缓，记录到
   “暂缓/待实现”；当前不再做第二内核验证，也不修改 LK/boot。
5. V195 已完成实机只读采集：基本充电和 Type-C sink 工作，但
   AICR/ICHG/CV/IEOC 仍是芯片默认值，BC1.2 分类未生效，没有 PD
   partner，也没有电池 power_supply。V196B 证明 ICHG 2 A、
   CV 4.45 V、IEOC 200 mA 可写；V197 证明 AICR 1.5 A 在正确顺序下
  可保持 30 秒，高功率充电器确认 PD 5 V/3 A。用户态策略脚本
  `tools/charger-policy.sh` 已加入并做语法检查。V198/V199/V200
  已完成电池 IIO：`mainline_battery` 现在报告 4.44 V/0.29 A/
  37.3 °C，90% 电量下 CV 收敛符合预期。用户已确认“能充就行”，
  快充协议/低电量对比/BC1.2/9 V PD 暂列为可选，不再作为当前优先项。
  详细分析见 `mainline/V198-BATTERY-IIO-RESULT.md`、
  `mainline/V199-BATTERY-ADC.md` 和
  `mainline/V200-BATTERY-UNITS.md`。
6. 触摸链路已验收：V204 驱动/evdev，V207 Weston/libinput，
   V208/V209 simple-touch，V210/V211 suspend/resume 后触摸恢复
   （post 531/568 条）。两次 s2idle 窗约 1.18 秒，分别由 RTC
   alarm 和 PMIC IRQ 241 提前唤醒，作为独立 suspend 问题跟踪。
   物理按键已完成 V213 静态审计；V214 已补
   `mediatek,mt6873-keypad` 节点、8×9 音量键表和
   `CONFIG_KEYBOARD_MT6779`，并已实机验证三键 evdev 上报。
   详见
   `mainline/V204-TOUCH-DRIVER.md`、`V205-V207-WESTON-SEAT.md`、
   `V208-V209-WESTON-TOUCH-CLIENT.md`、`V210-V211-TOUCH-RESUME.md`、
   `V213-BUTTONS-AUDIT.md` 和
   `atom-mainline-linux/mainline/V214-BUTTONS-DTS.md`。
   - 下一项：完整发行版（当前优先级）；s2idle 提前唤醒
     （RTC/PMIC 按键 IRQ）单独诊断。

## 暂缓/待实现

- **kexec 第二内核验证**：暂缓。仅在需要验证无 LK 冷启动、kexec
  快速迭代/kdump、或启动链替换时恢复。
- **U-Boot 直接替换 LK**：长期候选；当前没有 MT6873 U-Boot 目标，
  需要板级移植、LK 头部/加载地址/认证检查和 BROM 救砖路径。
- **EDK2/TF-A**：长期候选；edk2-mtk 已归档，当前没有 MT6873 支持。
- **原厂 LK 二进制 patch**：暂缓；恢复前必须确认 `img_auth_required`、
  ARM/Thumb 函数地址、校验和、完整备份和 BROM 恢复路径。
- **DPMS 独立断电**：暂缓；当前由 s2idle 的真实 panel 电源循环覆盖，
  桌面息屏/省电路径后续再做。

## 证据入口

当前基线：

- 公开源码/CI：`https://github.com/a776058959/atom-mainline-linux`
- 当前构建 artifact：
  `D:\820Linux\local-build\v6.18.59-20261203-v192-panel-powercycle\artifact-47106585664\`
- V170 PMIC IRQ 恢复镜像与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261202-v170-mt6358-irq-restore\`
- V170 否定结果证据：
  `D:\820Linux\dumps\display-mt6358-irq-restore-v170-20261202\20261202-185522\`
- V171 resume 后 RTC 判别镜像与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261202-v171-postresume-rtc\`
- V171 三轮成功与 workaround 证据：
  `D:\820Linux\dumps\display-mt6358-postresume-v171-20261202\20261202-191400\`
- V172 RTC clear-then-arm 构建与测试资产：
  `D:\820Linux\local-build\v6.18.59-20261202-v172-rtc-pwron-clear\`
- V172 否定 PDN2 假设的证据：
  `D:\820Linux\dumps\display-rtc-pwron-clear-v172-20261202\20261202-194506\`
- V173 EINT/PMIC 诊断资产：
  `D:\820Linux\local-build\v6.18.59-20261202-v173-eint-diag\`
- V173B 干净 EINT/PMIC 诊断资产：
  `D:\820Linux\local-build\v6.18.59-20261202-v173b-clean-eint-diag\`
- V174 RTC 寄存器快照构建与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261202-v174-rtc-regs\`
- V174 RTC LP-enable 根因证据：
  `D:\820Linux\dumps\display-rtc-regs-v174-20261202\20261202-210718\`
- V175 RTC LP-enable 修复构建与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261202-v175-rtc-lp-fix\`
- V175 LP 修复生效但 cycle 2 仍失败的证据：
  `D:\820Linux\dumps\display-rtc-lp-fix-v175-20261202\20261202-214601\`
- V176 BBPU 2SEC_CK_SEL 修复构建资产：
  `D:\820Linux\local-build\v6.18.59-20261202-v176-bbpu-2sec\`
- V176 失败与 BBPU 清零未生效证据：
  `D:\820Linux\dumps\display-bbpu-2sec-v176-20261202\20261202-221416\`
- V177 RTC TC/AL/PROT 诊断构建资产：
  `D:\820Linux\local-build\v6.18.59-20261202-v177-rtc-prot\`
- V177 RTC TC/AL/PROT 实机证据：
  `D:\820Linux\dumps\display-rtc-prot-v177-20261202\20261202-225114\`
- V178 BBPU clear/reload 修复构建资产：
  `D:\820Linux\local-build\v6.18.59-20261202-v178-bbpu-reload\`
- V179 PMIC 电源键对照构建与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261202-v179-pwrkey-control\`
- V180 MT6359 PMIC keys compatible 修复构建与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261203-v180-pwrkey-fix\`
- V181 AP watchdog keeper 构建与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261203-v181-watchdog\`
- V182 五轮 s2idle 构建与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261203-v182-stable-suspend\`
- V181 三轮成功、强制 Weston 重启后 GPU 复位证据：
  `D:\820Linux\dumps\display-pwrkey-v181-20261203\20261203-120702\`
- V182 五轮成功与计划内 panic 证据：
  `D:\820Linux\dumps\display-pwrkey-v182-20261203\20261203-121551\`
- V183 电源键唤醒测试构建与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261203-v183-pwrkey-wake\`
- V183 电源键唤醒证据：
  `D:\820Linux\dumps\display-pwrkey-v183-20261203\20261203-122905\`
- V184 十轮混合唤醒构建与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261203-v184-10cycle\`
- V184 十轮成功证据：
  `D:\820Linux\dumps\display-pwrkey-v184-20261203\20261203-132356\`
- V185 内核 watchdog 修复构建、artifact 与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261203-v185-kernel-wdt\`
- V185 五轮无 keeper 成功与计划内 panic 证据：
  `D:\820Linux\dumps\display-pwrkey-v185-20261203\20261203-144625\`
- V186 helper 构建、artifact 与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261203-v186-powerblank\`
- V187 early-start 镜像与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261203-v187-powerblank-early\`
- V187 early-start 实机证据：
  `D:\820Linux\dumps\display-pwrkey-v187-20261203\20261203-182823\`
- V188 二十轮长稳镜像与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261203-v188-20cycle\`
- V188 二十轮实机证据：
  `D:\820Linux\dumps\display-pwrkey-v188-20261203\20261203-184713\`
- V189 bias 探针镜像与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261203-v189-bias-probe\`
- V189 I2C6/0x3e 实机证据：
  `D:\820Linux\dumps\display-bias-v189-20261203\20261203-190107\`
- V190 只读 GPIO/bias 审计镜像与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261203-v190-bias-gpio\`
- V190 GPIO/pinctrl 实机证据：
  `D:\820Linux\dumps\display-bias-v190-20261203\20261203-192523\`
- V191 厂商 Panel 电源生命周期审计：
  `D:\820Linux\mainline\V191-PANEL-POWER-AUDIT.md`
- V194 无 LK Panel 初始化可行性审计：
  `D:\820Linux\mainline\V194-NO-LK-PANEL-AUDIT.md`
- V195 充电/USB PD/电池审计：
  `D:\820Linux\mainline\V195-CHARGER-PD-BATTERY-AUDIT.md`
- V195 实机结果：
  `D:\820Linux\mainline\V195-CHARGER-PD-BATTERY-RESULT.md`
- V195 只读 recovery 镜像与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261203-v195-charger-audit\`
- V195 实机 pstore：
  `D:\820Linux\dumps\charger-pd-v195-20261203\20261203-223550\`
- V196 受控充电策略测试：
  `D:\820Linux\mainline\V196-CHARGER-POLICY.md`
- V196 失败结果与 V196B 修正：
  `D:\820Linux\mainline\V196-CHARGER-POLICY-RESULT.md`
- V196B 实机结果与 V197 计划：
  `D:\820Linux\mainline\V196B-CHARGER-POLICY-RESULT.md`
- V197 实机结果：
  `D:\820Linux\mainline\V197-MIVR-AICR-RESULT.md`
- V196 镜像与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261203-v196-charger-policy\`
- V196B 修正镜像与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261203-v196b-charger-policy\`
- V197 MIVR/AICR 判别镜像与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261203-v197-mivr-aicr\`
- V197 实机 pstore：
  `D:\820Linux\dumps\charger-mivr-v197-20261203\20261203-233835\`
- V198 电池 IIO 计划与构建结果：
  `D:\820Linux\mainline\V198-BATTERY-IIO-PLAN.md`
- V198 电池 IIO 实机结果：
  `D:\820Linux\mainline\V198-BATTERY-IIO-RESULT.md`
- V199 MT6360 ADC 电池验证：
  `D:\820Linux\mainline\V199-BATTERY-ADC.md`
- V200 微单位修正：
  `D:\820Linux\mainline\V200-BATTERY-UNITS.md`
- V198 构建 artifact：
  `D:\820Linux\local-build\v6.18.59-20261204-v198-battery-iio\artifact-47145269930\`
- V198 recovery 镜像与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261204-v198-battery-iio\`
- V198 实机 pstore：
  `D:\820Linux\dumps\battery-iio-v198-20261204\20261204-092324\`
- V199 构建 artifact：
  `D:\820Linux\local-build\v6.18.59-20261204-v199-battery-adc\artifact-47247138766\`
- V199 recovery 镜像与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261204-v199-battery-adc\`
- V199 实机 pstore：
  `D:\820Linux\dumps\battery-adc-v199-20261204\20261204-122024\`
- V200 构建 artifact：
  `D:\820Linux\local-build\v6.18.59-20261204-v200-battery-units\artifact-47266651484\`
- V200 recovery 镜像与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261204-v200-battery-units\`
- V200 实机 pstore：
  `D:\820Linux\dumps\battery-units-v200-20261204\20261204-125245\`
- 用户态 charger 策略脚本：
  `D:\820Linux\atom-mainline-linux\tools\charger-policy.sh`
- V192 构建 artifact：
  `D:\820Linux\local-build\v6.18.59-20261203-v192-panel-powercycle\artifact-47106585664\`
- V192 recovery 镜像与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261203-v192-panel-powercycle\`
- V192 实机结果与 pstore：
  `D:\820Linux\dumps\display-panel-power-v192-20261203\20261203-210342\`
- V180 自动重启与 AP watchdog 证据：
  `D:\820Linux\dumps\display-pwrkey-v180b-20261203\20261203-093735\`
- V173B 实机证据（clean 3 轮、cycle 2 失败）：
  `D:\820Linux\dumps\display-eint-diag-v173b-20261202\20261202-202407\`
- V159 recovery、组装和刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261202-v159-phy-lptx\`
- V160 三次循环 initramfs、镜像与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261202-v160-suspend-loop\`
- V161 suspend-debug 镜像与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261202-v161-suspend-debug\`
- V162 PM-debug 镜像与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261202-v162-pm-debug\`
- V163 pm_test 阶段隔离镜像与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261202-v163-pm-test\`
- V164 合法阶段 pm_test 镜像与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261202-v164-pm-test2\`
- V165 RTC 重复测试镜像与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261202-v165-rtc-repeat\`
- V166 RTC wake 顺序修复镜像与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261202-v166-rtc-wake\`
- V167 RTC alarm IRQ 诊断镜像与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261202-v167-rtc-irq-log\`
- V169 PMIC/RTC 寄存器诊断镜像与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261202-v169-pmic-rtc-log\`
- V156 实机 post-enable 证据：`D:\820Linux\dumps\display-panel-post-read-v156-20261202\20261202-113713\`
- V157 空指针崩溃证据：`D:\820Linux\dumps\display-ulps-v157-20261202\20261202-121959\console-ramoops-2`
- V158 resume 仍失败证据：`D:\820Linux\dumps\display-ulps-v158-20261202\20261202-124857\`
- V159 resume 显示恢复证据：`D:\820Linux\dumps\display-phy-lptx-v159-20261202\20261202-133726\`
- V160 第 2 轮 suspend 卡住证据：`D:\820Linux\dumps\display-suspend-loop-v160-20261202\20261202-134631\`
- V161 第 2 轮卡在 DSI poweroff 之后的证据：`D:\820Linux\dumps\display-suspend-debug-v161-20261202\20261202-135327\`
- V162 第 2 轮最后回调 `simple_pm_bus_suspend` 的证据：`D:\820Linux\dumps\display-pm-debug-v162-20261202\20261202-143213\`
- V163 `pm_test=devices` 通过、`late` 写入失败的证据：`D:\820Linux\dumps\display-pm-test-v163-20261202\20261202-144046\`
- V164 devices/platform 通过、cycle 3 s2idle 卡住的证据：`D:\820Linux\dumps\display-pm-test2-v164-20261202\20261202-144800\`
- V165 RTC 5/5 触发、cycle 2 不再唤醒的证据：`D:\820Linux\dumps\display-rtc-repeat-v165-20261202\20261202-145712\`
- V167 cycle 2 无 `alarm IRQ fired` 的证据：`D:\820Linux\dumps\display-rtc-irq-v167-20261202\20261202-173955\`
- V169 `set_alarm` 寄存器以 / MT6359 走 mt6358-irq 的证据：`D:\820Linux\dumps\display-pmic-rtc-v169-20261202\20261202-181631\`
- V157 DTB 已由完整构建生成；未单独运行 DT Check
- V154 实机 bias 探针日志：`D:\820Linux\dumps\display-bias-v154-20261202\20261202-104943\`
- V155 实机 I2C bus 扫描日志：`D:\820Linux\dumps\display-bias-v155-20261202\20261202-105946\`
- V156 recovery 与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261202-v156-panel-post-read\`
- V155 initramfs、recovery 与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261202-v155-i2c-bus-scan\`
- V152 resume 黑屏证据：`D:\820Linux\dumps\display-weston-restart-v152-20261202\20261202-010954\`
- MT6873 SoC 参考原理图（不是 atom 专用板图）：
  `D:\MT6873_MT6190_MT6635_MT6359_MT6360_MT6315_UFS_LPDDR4X_V04\MT6873_MT6190_MT6635_MT6359_MT6360_MT6315_UFS_LPDDR4X_V04.pdf`
- V147-V151 resume 证据分别位于 `D:\820Linux\dumps\display-*-v14[7-9]-20261201\`、
  `D:\820Linux\dumps\display-panel-lk-init-v150-20261202\` 和
  `D:\820Linux\dumps\display-panel-power-v151-20261202\`
- V110 基线本地资产：`D:\820Linux\local-build\v6.18.59-20261130-v110-ref-parents\`
- V115 持续 902 MHz 证据：`D:\820Linux\dumps\gpu-sustained-v115-20261201\`
- V129 本地资产：`D:\820Linux\local-build\v6.18.59-20261201-v129-dmabuf-panfrost\`
- V140 RTC 本地资产：`D:\820Linux\local-build\v6.18.59-20261201-v140-rtc-wakealarm\`
- V141 s2idle 本地资产与日志：`D:\820Linux\local-build\v6.18.59-20261201-v141-suspend-freeze\`、
  `D:\820Linux\dumps\suspend-v141-20261201\20261201-200214\`
- V142 修复本地资产：`D:\820Linux\local-build\v6.18.59-20261201-v142-suspend-fix\`

关键实机证据：

- V129 dmabuf 日志与结果：`D:\820Linux\dumps\gpu-dmabuf-v129-20261201\20261201-143900\`
- V130 本地资产、构建 artifact 与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261201-v130-iommu-dma\`
- V130 Build Mainline artifact：
  `D:\820Linux\local-build\v6.18.59-20261201-v130-iommu-dma\artifact-46595339498\`
- V130 刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261201-v130-iommu-dma\flash-result-20261201-152948.txt`
- V130 诊断说明与待采集目录：`D:\820Linux\dumps\iommu-dma-v130-20261201\`
- V130 实机日志与结果：
  `D:\820Linux\dumps\iommu-dma-v130-20261201\20261201-173408\`
- V131 本地资产、镜像与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261201-v131-iommu-counters\`
- V131 实机日志与结果：
  `D:\820Linux\dumps\iommu-dma-v131-20261201\20261201-174608\`
- V132 本地资产、镜像与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261201-v132-usb-dma\`
- V132 设备日志与结果：
  `D:\820Linux\dumps\usb-dma-v132-20261201\20261201-175753\`
- V138 设备日志与结果：
  `D:\820Linux\dumps\usb-host-v138-20261201\20261201-185953\`
- V139 本地资产与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261201-v139-pm-iommu\`
- V140 本地资产、构建 artifact 与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261201-v140-rtc-wakealarm\`
- V141 本地资产、镜像与刷入记录：
  `D:\820Linux\local-build\v6.18.59-20261201-v141-suspend-freeze\`
- V127 shm 日志与结果：`D:\820Linux\dumps\gpu-shm-v127-20261201\20261201-135515\`
- V110 MFG ref parent 修复证据：`D:\820Linux\dumps\gpu-ref-parents-v110-20261201\`
- V115 持续 902 MHz 证据：`D:\820Linux\dumps\gpu-sustained-v115-20261201\`
- GPU OPP/regulator 设计说明：`D:\820Linux\mainline\GPU-OPP-PLAN-2026-11-30.md`
- UFS 只读证据：`D:\820Linux\dumps\ufs-block-read-20261121\20261121-174835\`
  和 `D:\820Linux\dumps\ufs-partition-map-20261121\20261121-180445\`
- USB xHCI/CDC ACM 证据：`D:\820Linux\dumps\usb-xhci-v13-20261122\20261122-003523\`
  和 `D:\820Linux\dumps\usb-cdc-v36-20261123\`
- 项目工作规则和已知构建事实：`D:\820Linux\AGENTS.md`
- 历史完整快照（旧逐版过程、旧失败结论、旧哈希）：
  `D:\820Linux\mainline\archive\PROJECT-STATUS-2026-12-01-full.md`
- 历史调查与专题：`D:\820Linux\mainline\FINDINGS-2026-10-21.md`、
  `D:\820Linux\mainline\MT6873-MT8192-COMPAT-MATRIX-2026-11-19.md`、
  `D:\820Linux\mainline\ARCH-ROOTFS-INPUT-SURVEY-2026-11-29.md`
- 各子系统构建/硬件记录：`D:\820Linux\ci-repo-ufs-ci\mainline\`
- 原厂 recovery 备份：
  `D:\820Linux\local-build\v6.18.59-20261121-ufs-probe\pretest\backups-current\recovery.img`

## 证据等级

源码存在、编译通过、DTB 生成、启动成功、probe 成功、实际功能工作和
长期稳定性是不同层级，不能互相替代。任何没有实际运行的测试都必须标记为
“未验证”。
