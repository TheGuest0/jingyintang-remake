# NOTICE — 第三方程式碼出處與授權

## MajdataPlay（GPL-3.0）

miamia XD 遊玩引擎（`index.html` 內 SimaiParser / ChartModel / AudioClock /
InputPanel / NoteRenderer / JudgeEngine / ScoreResult / SpectateSync 段落）
移植／改作自 MajdataPlay 的遊玩相關程式碼：

- 來源：https://github.com/TeamMajdata/MajdataPlay
- 授權：GNU General Public License v3.0，全文見同目錄 `LICENSE`。
- 使用者於 2026-12-22 明示接受 GPL-3.0 並同意複製／移植。
- 移植對應（C# → 本專案 JS，2026-12-22 修改）：
  - `Assets/Scripts/Scenes/Game/Misc/Parsing/SimaiSlideTranslator.cs`
    → slide 形狀語意：`<`／`>` 上下半規則（起點在上半 keys 7,8,1,2 時
    `>` 順時針、否則逆時針，`<` 相反）、`p`/`pp` 逆時針、`q`/`qq`
    順時針（P=CCW、Q=CW）、形狀合法性檢查（`-` 不可相鄰、`^` 不可
    同點／對點、`v` 不可對點、`s`/`z`/`w` 須對點、`V` 拐點隔一鍵）。
  - `Assets/Scripts/Scenes/Game/Utils/SlideTables.cs`
    → slide 判定區（judge queue／檢查點依序清除）概念。
  - 模組分工（解析／音符／判定／觸控映射／呈現分離）照 MajdataPlay。
- 未搬入整個 Unity 專案與無關場景；呈現、觸控與音訊為 web 版改作
  （Canvas 2D、Pointer Events、WebAudio）。
- 吉祥物 xxlb 圖／語音為 All Rights Reserved，**未使用、未複製**。

本專案完整對應原始碼公開於 https://github.com/TheGuest0/jingyintang
（本 repo），依 GPL-3.0 散布。

## 第三方子模組核對（2026-12-22，GitHub API 查證）

MajdataPlay 的子模組**皆未納入本版**，對應功能改以 web 標準自寫：

| 子模組 | 授權（GitHub 標示） | 本版處理 |
|---|---|---|
| TeamMajdata/HidSharp | NOASSERTION（HID 裝置庫） | 未使用；觸控用 Pointer Events 自寫 |
| TeamMajdata/ManagedBass | NOASSERTION（BASS 音訊 wrapper） | 未使用；音訊用 WebAudio 自寫 |
| TeamMajdata/MajRadar | GPL-3.0 | 未使用（譜面雷達分析不在本版範圍） |
| TeamMajdata/UniTask | MIT | 未使用（Unity async，web 不需要） |
| TeamMajdata/MajFFmpeg | GPL-3.0 | 未使用（影片播放不在本版範圍） |

## 其他

- Three.js（`assets/vendor.js`）：MIT License，Copyright © Three.js authors。
- 判定環 `assets/outline.png`、機台／角色模型、CRIMSON OVERDRIVE 音檔
  與測試譜面為本專案自有／使用者提供素材，不屬 MajdataPlay。
- miamia XD 音符 skin 圖檔 `assets/skins/`（TouchSkins／TouchHoldSkins／
  SlideSkins／StarSkins／WifiSkins，2026-12-22 使用者上傳 `Skins.zip`
  提供，原話「樣式都在裡面了」）：由使用者提供、照原圖使用，
  不屬 MajdataPlay 程式碼移植範圍。
- 路人貓 `assets/catnanora.glb`（使用者上傳 `catnanora_v1.0.zip`
  提供，經 Blender 整理/手伸長/放大）與貓店員
  `assets/cat-clerk.glb`（路人貓加頭髮眼鏡衣服，Blender 建模）：
  使用者提供/指定使用。

- Space Harrier Main Theme [Reborn] 曲目包（maidata.txt + bg.png + track.mp3）由使用者上傳 `114.zip` 並指定加入正式版選歌清單；譜面解析自 maidata inote_2–5，原始檔保留於 `assets/space-harrier-maidata.txt`。

## norio/tokyo-platform (MIT)
Puddle ripple model, wave-slope texture generation, water
fresnel/film parameters, patina decay-map generation,
scene-capture PMREM probe approach and footstep audio
parameters are quoted/adapted from norio/tokyo-platform
(src/ripples.ts, src/water.ts, src/audio.ts, src/patina.ts,
src/illumination.ts, src/optics.ts), MIT License.
No artwork assets (probe data, posters, VRM) are used.
Puddle footstep sample: freesound j1987, CC0.
