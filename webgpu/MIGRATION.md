# 靜音堂 WebGPU 改寫實驗（v0.10.39-webgpu-experimental）

基於 v0.10.38（WebGL 版，`../jingyintang/`，未更動）的實驗副本：
把渲染器從 Three.js `WebGLRenderer` 換成 `WebGPURenderer`，
判定／譜面／多人（MQTT+WebRTC）／碰撞／佈局完全不動。

## 怎麼跑

```bash
cd ~/workspace/projects/jingyintang-webgpu
python3 -m http.server 8901
# 開 http://127.0.0.1:8901/  （需要支援 WebGPU 的瀏覽器：
# 新版 Chrome/Edge + 硬體加速；?perf=1 ?time=18:10 照舊）
```

不能用 `file://` 直接開（ES module + importmap 需要 http）。
不支援 WebGPU 時頁面會顯示繁中錯誤訊息，不會靜默黑屏，
也不會偷偷退回 WebGL2 backend（實驗目的就是要真 WebGPU）。

## 策略

原版 `assets/vendor.js` 是 Three **r186** 的 classic-script 打包
（core + GLTFLoader/RoomEnvironment/EffectComposer 等 addons 掛在
`globalThis.THREE`）。WebGPU 版改用同版 r186 的官方 module 建置，
本地 vendor 在 `assets/three/`（免 CDN、免網路；MIT 授權見
`assets/three/LICENSE-three.txt`）：

- `three.webgpu.js` + `three.core.js` + `three.tsl.js`
- addons 只帶用到的五個：GLTFLoader、RoomEnvironment、
  BufferGeometryUtils、SkeletonUtils、BloomNode（TSL）
- importmap 把 `three` / `three/webgpu` / `three/tsl` /
  `three/addons/` 指到本地檔案；主程式改 `type="module"`，
  開頭把 addons 合併進 `THREE` 物件，遊戲本體的 `THREE.*`
  用法幾乎不用改（API 表面本來就小：1 個 ShaderMaterial、
  0 個 onBeforeCompile）。

## 改了什麼（index.html +121/−64 行）

1. **啟動**：主 IIFE 改 async；先檢查 `navigator.gpu` 與
   adapter（9 秒逾時，軟體 GPU 環境 adapter 請求會卡住），
   失敗就顯示繁中錯誤；`new THREE.WebGPURenderer(...)` 後
   `await renderer.init()` 才繼續建場景。GPU 執行期錯誤
   （unhandledrejection）也顯示在畫面上。
2. **天空**：唯一的 GLSL `ShaderMaterial` 漸層穹頂改
   `MeshBasicNodeMaterial` + TSL `colorNode`，數學相同；
   `skyUni` 顏色物件共用，日夜循環的 `.copy()` 更新照常流入。
3. **後製**：EffectComposer + RenderPass + UnrealBloomPass +
   ShaderPass(film) + OutputPass 整鏈換成 TSL
   `RenderPipeline`：`pass(scene,camera)` → `bloom()`
   （strength 0.30 / radius 0.55 / threshold 1.10 同 v0.10.38）
   → film（暖色 lift、vignette、grain，TSL 重寫；
   反向 smoothstep 在 WGSL 是 UB，改 `1-smoothstep`）。
   Tone mapping + sRGB 由 RenderPipeline 輸出段處理
   （取代 OutputPass）。Bloom/Film 開關改 uniform，
   設定面板與 `?bloom=0 ?film=0` 照常即時切換、不用重建。
4. **陰影**：`PCFSoftShadowMap` 在 WebGPU 建置已被移除，
   改 `PCFShadowMap`（`shadow.radius=2` 仍柔化）。
   靜態陰影圖的 `renderer.shadowMap.autoUpdate/needsUpdate`
   在 node 版不存在，改掛在光源上：
   `sunLight.shadow.autoUpdate=false`，四處刷新點改
   `sunLight.shadow.needsUpdate=true`（node shadow 有支援
   LightShadow 的 autoUpdate/needsUpdate）。
5. **API 差異**：`renderer.capabilities.getMaxAnisotropy()`
   → `renderer.getMaxAnisotropy()`；composer 的
   setPixelRatio/setSize 移除（RenderPipeline 跟隨 renderer 尺寸）；
   adaptive 解析度、`?perf=1` 面板（draws/tris 讀
   `renderer.info`）照舊。
6. 移除未再使用的 `assets/vendor.js`（865KB）；
   新增 `assets/three/`（3.9MB，未壓縮 module）。

## 驗證（本 VM 無真 GPU）

- 主 module 語法 `node --check` 通過。
- TSL node 圖（天空、bloom、film）在 Node 以 three@0.186.0
  實際建構通過；遊戲用到的材質/物件類別在 WebGPU 建置
  都有 node 版對應。
- Headless Chromium（SwiftShader Vulkan）載入：
  遊戲邏輯完整啟動（版本 log、perf 面板、互動提示、
  batch 224→15 都出現），但 SwiftShader 的 WebGPU device
  連 48-byte 的 `mappedAtCreation` buffer 都拒絕
  （`createBuffer failed... too large`）並掉 device
  （`Instance dropped in popErrorScope`），畫布無法渲染。
  最小對照組（單一 BoxGeometry + MeshBasicMaterial）
  在同環境同樣空白＋掉 device——是環境限制，不是遊戲程式問題。

## 未驗證（需真 GPU 裝置實測）

- 真 GPU 上的實際畫面：場景、陰影柔度、bloom/film 觀感、
  天空漸層、PMREM 環境光、VideoTexture（圓屏影片）、
  GLB 材質（node 版 MeshStandard/Physical 的表現差異）。
- 效能：draw call 數、靜態陰影是否真的只在刷新點重繪、
  adaptive 解析度行為、手機（POCO X6 Pro 的 Chrome WebGPU）。
- solo 實打判定、多人連線（程式未動，但 module 化後
  載入時序不同：主程式等 renderer.init() 才跑，
  MQTT/WebRTC 初始化延後到 GPU 就緒之後）。
- 設定面板實點切換陰影（會 traverse 全場景 material
  needsUpdate，node 版重編譯成本未知）。

## 風險／取捨

- 相容性倒退：WebGL 版手機/iOS 都能開；WebGPU 版需要
  新版 Chrome/Edge（Safari 需較新版本），且硬體加速要開。
- 檔案變大：assets/three 3.9MB（未壓縮）vs vendor.js 865KB；
  正式採用時應考慮壓縮/只帶需要的部分。
- Three 的 WebGPU/TSL 仍在快速演進，r186 之後 API 可能再變
  （如 PostProcessing 已改名 RenderPipeline）。
- 好處（待實測確認）：compute shader、TRAA、SSR、
  真 light probe 等月台原作的 WebGPU 手法從此有路可走。

## v0.10.38.1 室外光照打磨同步

使用者回饋「室外光照有點粗糙」：與 WebGL 版相同的室外打磨已同步到本副本（雙色票天空＋地平線暖色帶、fog 推遠、程序地面紋理、立面材質層次、招牌 emissive 下調、路燈夜間 glow/光池、車輛接觸影、film/bloom 下調）。天空暖色帶以 TSL colorNode 對應 GLSL 數學，bandI 為 UniformNode 由 applyDayNight 更新。WebGPU 真機畫面未驗證（headless 無 WebGPU adapter）。

## v0.10.38.2 黃昏月台化同步

使用者傳月台黃昏截圖「我想像月台這樣 很漂亮」：與 WebGL 版相同的黃昏改造已同步（太陽方位/仰角關鍵幀軌跡、17:24 金色強光橫掃、藍紫陰影面＋暖地面反彈、地面提亮暖灰、暖色遠景 fog、地平線輝光、光束隨方位、陰影 camera 收緊）。film split-toning 以 TSL 對應（lum 分離陰影藍紫/高光暖，split uniform 隨低太陽因子），觸控預設開 film（grain 仍關）。WebGPU 真機畫面未驗證（headless 無 adapter）。


v0.10.38.3 黃昏再濃一點（使用者原話「濃一點」）：與 WebGL 主專案同參數同步（17:24 太陽 4.8／0xff9e3d、split-toning 0.82＋黃昏飽和 TSL 對應、天空/霧/輝光/立面地面/招牌/bloom 同步），真 GPU 畫面未驗證。


v0.10.39 天氣（使用者原話「可以試試天氣功能」）＋v0.10.40 海（使用者原話「店面外圍一圈改海 面積不用太大 或海的盡頭用FOG遮」）：與 WebGL 主專案同參數同步，海面 shader 以 TSL 對應（波浪/Fresnel/glitter/泡沫/手動 fog），真 GPU 畫面未驗證。
